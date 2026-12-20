//! Local operator catalog for Qwen4 application decoding. Never accept a
//! program, tool tuple or profile path from the HTTP request.
use crate::qwen4_chat::{self, Qwen4ToolCall};
use anyhow::{Context, Result, ensure};
use inference_programs::{
    MAX_BYTES,
    application::{Profile, Vocabulary},
};
use serde::Deserialize;
use serde_json::{Map, Value};
use sha2::{Digest, Sha256};
use std::{
    collections::BTreeMap,
    fs::File,
    io::Read,
    path::PathBuf,
    sync::{Arc, Mutex, Weak},
};
use tokenizer::Tokenizer;

pub(crate) fn bearer_digest(authorization: &str) -> Option<String> {
    let key = authorization.strip_prefix("Bearer ").filter(|s| !s.is_empty())?;
    Some(format!("{:x}", Sha256::digest(key.as_bytes())))
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Document {
    model: String,
    max_work: usize,
    max_pinned_profiles: usize,
    access: BTreeMap<String, Vec<String>>,
    profiles: BTreeMap<String, Spec>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Spec {
    #[serde(default)]
    outputs: Vec<String>,
    tools: Option<Value>,
    #[serde(default)]
    calls: Vec<Call>,
    sampler: Option<Value>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Call {
    name: String,
    arguments: Map<String, Value>,
}

fn tool_body(call: Call, tools: &Value) -> Result<String> {
    let function = tools
        .as_array()
        .context("tools must be an array")?
        .iter()
        .find(|t| t["type"] == "function" && t["function"]["name"] == call.name)
        .map(|t| &t["function"])
        .context("profile call uses an undeclared tool")?;
    let params = &function["parameters"];
    for key in params["required"].as_array().into_iter().flatten() {
        ensure!(
            call.arguments
                .contains_key(key.as_str().context("invalid required field")?),
            "missing tool argument"
        );
    }
    for (k, v) in &call.arguments {
        let decl = &params["properties"][k];
        let typed = match decl["type"].as_str() {
            Some("string") => v.is_string(),
            Some("boolean") => v.is_boolean(),
            Some("integer") => v.is_i64() || v.is_u64(),
            Some("number") => v.is_number(),
            Some("null") => v.is_null(),
            Some("array") => v.is_array(),
            Some("object") => v.is_object(),
            _ => false,
        };
        ensure!(
            typed
                && decl["enum"]
                    .as_array()
                    .is_none_or(|allowed| allowed.contains(v)),
            "invalid tool argument {k}"
        );
    }
    let tc = Qwen4ToolCall {
        id: None,
        name: call.name.clone(),
        arguments: call.arguments.clone().into_iter().collect(),
    };
    let body = format!("\n{}", qwen4_chat::tool_body(&tc));
    ensure!(
        qwen4_chat::parse_tool_call_markup(&body) == Some((call.name, call.arguments)),
        "ambiguous Qwen4 tool encoding"
    );
    Ok(body)
}

struct Catalog {
    revision: u64,
    source: Vec<u8>,
    access: BTreeMap<String, Vec<String>>,
    entries: BTreeMap<String, (Arc<Profile>, Option<Value>)>,
    pinned: Vec<Weak<Profile>>,
}

impl Catalog {
    fn compile(
        source: Vec<u8>,
        model: &str,
        tok: &Tokenizer,
        revision: u64,
        mut pinned: Vec<Weak<Profile>>,
    ) -> Result<Self> {
        let mut doc: Document = serde_json::from_slice(&source)?;
        ensure!(doc.model == model, "profile model mismatch");
        ensure!(
            pinned.len() + doc.profiles.len() <= doc.max_pinned_profiles,
            "too many pinned profiles"
        );
        let mut entries = BTreeMap::new();
        let is_stop = |id| id == tok.eos() || tok.extra_stops().contains(&id);
        let vocab = Vocabulary::new(
            (0..tok.vocab_size() as u32)
                .filter(|&id| !is_stop(id) && !tok.is_special_id(id))
                .filter_map(|id| tok.token_bytes_slice(id).map(|bytes| (id, bytes))),
        );
        for (name, spec) in doc.profiles {
            let mut words = spec.outputs;
            let delimiters = if let Some(tools) = &spec.tools {
                ensure!(
                    words.is_empty() && !spec.calls.is_empty(),
                    "tool profile requires only calls"
                );
                let special = |s| {
                    tok.special_id(s)
                        .filter(|&id| !is_stop(id))
                        .context("missing Qwen4 tool delimiter")
                };
                let pair = (
                    special(qwen4_chat::TOOL_CALL_O)?,
                    special(qwen4_chat::TOOL_CALL_C)?,
                );
                for call in spec.calls {
                    let body = tool_body(call, tools)?;
                    let mut ids = vec![pair.0];
                    ids.extend(tok.encode_no_special(&body)?);
                    ids.push(pair.1);
                    let parsed = qwen4_chat::parse_qwen4_generated_ids(tok, &ids, false);
                    ensure!(
                        parsed.tool_calls.len() == 1
                            && parsed.tool_calls.first()
                                == qwen4_chat::parse_tool_call_markup(&body).as_ref(),
                        "tool failed tokenizer round trip"
                    );
                    words.push(body);
                }
                Some(pair)
            } else {
                ensure!(spec.calls.is_empty(), "calls require tool declarations");
                None
            };
            let sampler = spec.sampler.map(|s| serde_json::to_vec(&s)).transpose()?;
            let profile = Profile::compile(
                &vocab,
                &words,
                delimiters,
                revision,
                sampler.as_deref(),
                &mut doc.max_work,
            )?;
            pinned.push(Arc::downgrade(&profile));
            entries.insert(name, (profile, spec.tools));
        }
        Ok(Self {
            source,
            revision,
            entries,
            pinned,
            access: doc.access,
        })
    }
}

/// Reload a replaced file at admission, leaving queued requests bound to their original Arc.
pub struct Profiles {
    path: PathBuf,
    catalog: Mutex<Catalog>,
}
impl Profiles {
    fn read(path: &PathBuf) -> Result<Vec<u8>> {
        let mut source = Vec::new();
        File::open(path)?
            .take((MAX_BYTES + 1) as u64)
            .read_to_end(&mut source)?;
        ensure!(
            source.len() <= MAX_BYTES,
            "profile catalog exceeds artifact budget"
        );
        Ok(source)
    }
    pub fn load(path: PathBuf, model: &str, tok: &Tokenizer) -> Result<Self> {
        let catalog = Catalog::compile(Self::read(&path)?, model, tok, 1, vec![])?;
        Ok(Self {
            path,
            catalog: Mutex::new(catalog),
        })
    }
    pub fn resolve(
        &self,
        model: &str,
        tok: &Tokenizer,
        authorization: &str,
        name: &str,
        tools: Option<&Value>,
    ) -> Result<Arc<Profile>> {
        let digest = bearer_digest(authorization).context("missing profile credential")?;
        let mut catalog = self.catalog.lock().unwrap();
        let source = Self::read(&self.path)?;
        if catalog.source != source {
            let pinned = catalog
                .pinned
                .iter()
                .filter(|p| p.strong_count() > 0)
                .cloned()
                .collect();
            *catalog = Catalog::compile(source, model, tok, catalog.revision + 1, pinned)?;
        }
        ensure!(
            catalog
                .access
                .get(&digest)
                .is_some_and(|names| names.iter().any(|n| n == name)),
            "unauthorized profile"
        );
        let (profile, contract) = catalog.entries.get(name).context("unknown profile")?;
        ensure!(contract.as_ref() == tools, "tool contract mismatch");
        Ok(profile.clone())
    }
}
