//! Opt-in local invocation transport. Only the operator can submit artifacts.
use super::*;
use anyhow::{Context, Result, bail, ensure};
use inference_programs::catalog::{Catalog, Output, Selection};
use serde::Deserialize;
use std::{collections::BTreeMap, io::Read, path::Path};
use tokio::sync::{Semaphore, oneshot};

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Access {
    capacity: usize,
    operators: Vec<String>,
    #[serde(default)]
    clients: BTreeMap<String, Vec<String>>,
}

struct Caller {
    digest: String,
    operator: bool,
}
impl Access {
    fn authenticate(&self, auth: &str) -> Option<Caller> {
        let digest = crate::profiles::bearer_digest(auth)?;
        let operator = self.operators.contains(&digest);
        (operator || self.clients.contains_key(&digest)).then_some(Caller { digest, operator })
    }
    fn allows(&self, caller: &Caller, mode: &str) -> bool {
        caller.operator
            || self
                .clients
                .get(&caller.digest)
                .is_some_and(|modes| modes.iter().any(|m| m == mode.split('@').next().unwrap()))
    }
}

pub struct Inference {
    access: Access,
    catalog: Catalog,
    retained: Mutex<VecDeque<(String, Value)>>,
    permits: Arc<Semaphore>,
}

pub(super) fn handles(path: &str) -> bool {
    matches!(
        path.split('/').collect::<Vec<_>>().as_slice(),
        ["", "v1", "programs" | "modes" | "invocations" | "infer", ..]
    )
}

impl Inference {
    pub fn load(path: &Path) -> Result<Self> {
        let mut data = Vec::new();
        std::fs::File::open(path)?
            .take(inference_programs::MAX_BYTES as u64 + 1)
            .read_to_end(&mut data)?;
        ensure!(
            data.len() <= inference_programs::MAX_BYTES,
            "inference policy too large"
        );
        let access: Access = serde_json::from_slice(&data)?;
        let capacity = access.capacity;
        ensure!(
            (1..=Semaphore::MAX_PERMITS).contains(&capacity),
            "invalid inference capacity"
        );
        ensure!(
            !access.operators.is_empty()
                && access
                    .operators
                    .iter()
                    .chain(access.clients.keys())
                    .all(|d| d.len() == 64
                        && d.bytes()
                            .all(|b| b.is_ascii_digit() || matches!(b, b'a'..=b'f'))),
            "expected lower-case credential digests"
        );
        Ok(Self {
            access,
            catalog: Catalog::active(capacity),
            retained: Default::default(),
            permits: Arc::new(Semaphore::new(capacity)),
        })
    }

    fn retain(&self, caller: Caller, summary: Value) {
        let mut results = self.retained.lock().unwrap();
        if results.len() >= self.access.capacity {
            results.pop_front();
        }
        results.push_back((caller.digest, summary));
    }

    fn summary(&self, caller: &Caller, id: &str) -> Option<Value> {
        self.retained
            .lock()
            .unwrap()
            .iter()
            .find(|(owner, v)| owner == &caller.digest && v["id"] == id)
            .map(|(_, v)| v.clone())
    }

    pub(super) fn handle(
        &self,
        ctx: &Arc<SrvCtx>,
        method: &str,
        path: &str,
        auth: &str,
        body: &[u8],
    ) -> Response<Body> {
        let Some(caller) = self.access.authenticate(auth) else {
            return err_resp("inference credential required", StatusCode::FORBIDDEN);
        };
        self.route(ctx, method, path, caller, body)
            .unwrap_or_else(|e| err_resp(&format!("{e:#}"), StatusCode::BAD_REQUEST))
    }

    fn route(
        &self,
        ctx: &Arc<SrvCtx>,
        method: &str,
        path: &str,
        caller: Caller,
        body: &[u8],
    ) -> Result<Response<Body>> {
        let parts = path.split('/').collect::<Vec<_>>();
        let op = caller.operator;
        let data = match (method, parts.as_slice()) {
            ("GET", ["", "v1", "programs"]) if op => Value::Array(self.catalog.programs()),
            ("GET", ["", "v1", "modes"]) => Value::Array(
                self.catalog
                    .modes()
                    .into_iter()
                    .filter(|m| self.access.allows(&caller, m["name"].as_str().unwrap()))
                    .collect(),
            ),
            ("POST", ["", "v1", "programs"]) if op => {
                self.catalog.register(serde_json::from_slice(body)?)?
            }
            ("POST", ["", "v1", "modes"]) if op => {
                self.catalog.publish(serde_json::from_slice(body)?)?
            }
            ("DELETE", ["", "v1", table @ ("modes" | "programs"), reference]) if op => {
                self.catalog.remove(*table == "modes", reference)?;
                json!({"removed":reference})
            }
            ("GET", ["", "v1", "invocations", id]) => self
                .summary(&caller, id)
                .context("invocation unavailable")?,
            ("POST", ["", "v1", "infer"]) => {
                return self.invoke(ctx, caller, serde_json::from_slice(body)?);
            }
            ("POST", ["", "v1", "modes", name, "warmup"]) if op => {
                let mut v: Value = serde_json::from_slice(body)?;
                ensure!(v.is_object(), "expected warmup options");
                v["mode"] = json!(name);
                if v.get("input").is_none() && v.get("messages").is_none() {
                    v["input"] = json!("Warm up");
                }
                return self.invoke(ctx, caller, v);
            }
            _ => return Ok(err_resp("operation unavailable", StatusCode::FORBIDDEN)),
        };
        Ok(full_json(data))
    }

    fn invoke(&self, ctx: &Arc<SrvCtx>, caller: Caller, mut v: Value) -> Result<Response<Body>> {
        let permit = self
            .permits
            .clone()
            .try_acquire_owned()
            .context("inference capacity reached")?;
        let obj = v.as_object_mut().context("expected invocation object")?;
        if let Some(params) = obj.remove("parameters") {
            for (k, val) in params.as_object().context("expected parameters object")? {
                ensure!(
                    matches!(
                        k.as_str(),
                        "temperature"
                            | "top_p"
                            | "top_k"
                            | "min_p"
                            | "seed"
                            | "max_tokens"
                            | "max_output_tokens"
                            | "max_completion_tokens"
                    ),
                    "unknown generation parameter {k}"
                );
                ensure!(
                    obj.insert(k.clone(), val.clone()).is_none(),
                    "duplicate parameter {k}"
                );
            }
        }
        for (key, value) in obj.iter() {
            match key.as_str() {
                "temperature" | "min_p" | "top_p" => {
                    let n = value
                        .as_f64()
                        .context("expected numeric sampling parameter")?
                        as f32;
                    ensure!(
                        n.is_finite() && n >= 0. && (key == "temperature" || n <= 1.),
                        "invalid {key}"
                    );
                }
                "top_k" => ensure!(
                    value.as_u64().is_some_and(|n| u32::try_from(n).is_ok()),
                    "invalid top_k"
                ),
                "seed" => ensure!(value.is_u64() || value.is_i64(), "expected integer seed"),
                "max_tokens" | "max_output_tokens" | "max_completion_tokens" => {
                    ensure!(value.is_u64(), "expected token count")
                }
                "input" | "model" | "mode" | "messages" | "stream" | "programs" | "tools" => {}
                _ => bail!("unknown invocation field {key}"),
            }
        }
        let selection = match (obj.remove("mode"), obj.remove("programs")) {
            (Some(Value::String(name)), None) if self.access.allows(&caller, &name) => {
                Selection::Mode(name)
            }
            (None, Some(programs)) if caller.operator => {
                Selection::Programs(serde_json::from_value(programs)?)
            }
            _ => bail!("one authorized mode or operator program list required"),
        };
        ensure!(
            obj.get("model")
                .is_none_or(|m| m == "default" || m == "qwen4" || m == &ctx.model_name),
            "model unavailable"
        );
        ensure!(
            obj.get("stream").is_none_or(|s| s == true),
            "inference requires streaming"
        );
        if let Some(input) = obj.remove("input") {
            ensure!(
                input.is_string() && !obj.contains_key("messages"),
                "supply input text or messages"
            );
            obj.insert("messages".into(), json!([{"role":"user","content":input}]));
        }
        let msgs = v["messages"].as_array().context("messages required")?;
        ensure!(
            !msgs.is_empty()
                && msgs.iter().all(|m| {
                    let text = m["content"].is_string();
                    match m["role"].as_str() {
                        Some("user" | "system") => text,
                        Some("assistant") => {
                            text || (m["content"].is_null() && m["tool_calls"].is_array())
                        }
                        Some("tool") => text && m["tool_call_id"].is_string(),
                        _ => false,
                    }
                }),
            "expected text or tool messages"
        );
        if let Some(tools) = v.get("tools") {
            ensure!(
                tools
                    .as_array()
                    .is_some_and(|a| a.iter().all(|tool| tool["type"] == "function"
                        && tool["function"]["name"].is_string()
                        && tool["function"]["parameters"].is_object())),
                "expected function tools"
            );
        }
        let (messages, images) =
            parse_messages_mm(&v["messages"]).map_err(|(_, msg)| anyhow::anyhow!(msg))?;
        let req = GenReq {
            messages,
            system: None,
            max_new: crate::responses::resolve_max_new(&v, ctx.max_model_len as usize),
            sample: requested_sampling(&v),
            stream: true,
            reasoning_effort: Some("none".into()),
        };
        let prepared = prepare_prompt(
            &ctx.tok,
            ctx.dialect,
            ctx.is_qwen4,
            &ctx.extra_stops,
            None,
            &req,
            images,
            Some(&v),
        )
        .map_err(|(_, msg)| anyhow::anyhow!(msg))?;
        let prompt = prepared.ids.len();
        let limit = req
            .max_new
            .min((ctx.max_model_len as usize).saturating_sub(prompt + 1));
        ensure!(limit > 0, "no room for generation");
        let temperature = req.sample.as_ref().map_or(0., |(cfg, _)| cfg.temp);
        let (request, out) = self.catalog.bind(selection, prompt, limit, temperature)?;
        let (done, completed) = oneshot::channel();
        let report = crate::WorkerReport {
            operator: caller.operator,
            done,
        };
        let (job, rx) = enqueue_prepared(
            ctx.clone(),
            prepared,
            limit,
            req.sample,
            Some(request),
            Some(report),
        );
        let (sx, resp) = sse_channel(job.cancel.clone());
        let shared = ctx.clone();
        tokio::spawn(async move {
            let _permit = permit;
            let stream = InvocationStream {
                id: out.id.clone(),
                sx,
                seq: 0,
            };
            let api = shared.inference.as_ref().unwrap();
            stream.run(api, caller, job, rx, completed, out).await;
        });
        Ok(resp)
    }
}

struct InvocationStream {
    id: String,
    sx: SseSender,
    seq: u64,
}
struct InvocationSink<'a> {
    stream: &'a mut InvocationStream,
    out: &'a Output,
}

impl ChatSink for InvocationSink<'_> {
    fn emit(&mut self, delta: OpenAiDelta) -> bool {
        self.stream.delta(delta) && self.out.drain().all(|event| self.stream.queue(event))
    }

    fn tool_body(&mut self, index: usize, text: &str, first: bool) -> Option<bool> {
        // Drafts are display only. The existing parser alone emits tool.call.
        let call_id = format!("call_{}_{index}", self.stream.id);
        let queued = self.stream.queue(json!({
            "type":"tool.delta", "call_id":call_id, "text":text, "first":first,
        }));
        Some(queued && self.out.drain().all(|event| self.stream.queue(event)))
    }
}

impl InvocationStream {
    fn queue(&mut self, mut event: Value) -> bool {
        event["id"] = json!(self.id);
        event["seq"] = json!(self.seq);
        self.seq += 1;
        self.sx.queue(format!(
            "event: {}\ndata: {event}\n\n",
            event["type"].as_str().unwrap()
        ))
    }
    async fn send(&mut self, event: Value) -> bool {
        self.queue(event) && self.sx.flush().await
    }
    async fn final_drain(&mut self, out: &Output) -> bool {
        for event in out.drain() {
            if !self.send(event).await {
                return false;
            }
        }
        true
    }
    fn delta(&mut self, delta: OpenAiDelta) -> bool {
        let event = match delta {
            OpenAiDelta::Content(text) => json!({"type":"text.delta","text":text}),
            OpenAiDelta::Reasoning(_) => return true,
            OpenAiDelta::ToolCall {
                index,
                name,
                arguments,
            } => {
                // The shared driver serializes an already parsed Qwen object.
                let arguments: Value =
                    serde_json::from_str(&arguments).expect("serialized Qwen arguments");
                json!({"type":"tool.call","call_id":format!("call_{}_{index}",self.id),"name":name,"arguments":arguments})
            }
        };
        self.queue(event)
    }
    async fn run(
        mut self,
        api: &Inference,
        caller: Caller,
        job: Arc<Job>,
        rx: mpsc::UnboundedReceiver<u32>,
        completed: oneshot::Receiver<Option<Value>>,
        out: Output,
    ) {
        if !self
            .send(
                json!({"type":"inference.start","mode":out.mode,"model":job.model,
            "programs":out.references(),"probes":out.probes()}),
            )
            .await
        {
            return;
        }
        let sx = self.sx.clone();
        let (n, finish, _) = drive_openai_chat_stream_inner(
            &job.tok,
            job.split_reasoning,
            job.qwen4_thinking_open,
            job.is_inkling,
            job.inkling_thinking_open,
            job.max_new,
            Vec::new(),
            rx,
            Some(&sx),
            &mut InvocationSink {
                stream: &mut self,
                out: &out,
            },
        )
        .await;
        if sx.tx.is_closed() {
            return;
        }
        let Ok(Some(mut complete)) = completed.await else {
            self.send(json!({"type":"inference.error","message":"generation did not finish"}))
                .await;
            return;
        };
        complete["finish_reason"] = json!(finish);
        if !self.final_drain(&out).await {
            return;
        }
        let mut results = out.results();
        for result in &mut results {
            result["id"] = json!(self.id);
            result["seq"] = json!(self.seq);
            if !self.send(result.clone()).await {
                return;
            }
        }
        complete["type"] = json!("inference.complete");
        complete["id"] = json!(self.id);
        complete["seq"] = json!(self.seq);
        complete["mode_revision"] = out.mode["revision"].clone();
        complete["usage"] = json!({"prompt_tokens":job.prompt_tokens,"completion_tokens":n,
            "total_tokens":job.prompt_tokens+n,"cached_tokens":job.cached_tokens.load(Ordering::Acquire)});
        api.retain(
            caller,
            json!({"id":out.id,"results":results,"complete":complete}),
        );
        self.send(complete).await;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fixture() -> Inference {
        let digest = |k| crate::profiles::bearer_digest(k).unwrap();
        Inference {
            access: Access {
                capacity: 1,
                operators: vec![digest("Bearer test")],
                clients: BTreeMap::from([(digest("Bearer client"), vec!["Fast".into()])]),
            },
            catalog: Catalog::new(Default::default(), 1),
            retained: Default::default(),
            permits: Arc::new(Semaphore::new(1)),
        }
    }

    #[test]
    fn mode_grants_and_retention_are_owner_scoped() {
        let api = fixture();
        let identity = |key| api.access.authenticate(key).unwrap();
        assert!(api.access.authenticate("Bearer unknown").is_none());
        let c = identity("Bearer client");
        assert!(api.access.allows(&c, "Fast@1"));
        assert!(!api.access.allows(&c, "Faster"));
        let op = identity("Bearer test");
        assert!(op.operator && !c.operator);
        api.retain(identity("Bearer client"), json!({"id":"a"}));
        assert!(api.summary(&op, "a").is_none());
        assert!(api.summary(&c, "a").is_some());
        api.retain(identity("Bearer test"), json!({"id":"b"}));
        assert!(api.summary(&c, "a").is_none());
        assert!(api.summary(&op, "b").is_some());
    }

    #[tokio::test]
    async fn call_is_structured_and_sequenced_with_text() {
        let (sx, _body) = sse_channel(Arc::new(AtomicBool::new(false)));
        let mut stream = InvocationStream {
            id: "7".into(),
            sx,
            seq: 0,
        };
        assert!(stream.delta(OpenAiDelta::Content("Reading".into())));
        assert!(stream.delta(OpenAiDelta::ToolCall {
            index: 0,
            name: "read_file".into(),
            arguments: json!({"path":"sum.py"}).to_string()
        }));
        let pending = stream.sx.outbox.lock().unwrap();
        let call: Value = serde_json::from_str(pending[1].split_once("data: ").unwrap().1).unwrap();
        assert_eq!(
            call,
            json!({"type":"tool.call","name":"read_file","arguments":{"path":"sum.py"},"call_id":"call_7_0","seq":1,"id":"7"})
        );
    }

    #[tokio::test]
    async fn tool_draft_drains_program_events_before_a_parser_result() {
        let def = serde_json::from_value(json!([{
            "name":"trace","artifact":{"version":1,"hook":"delivery_id","code":[
                {"line":1,"op":{"field":[0,"index"]}},
                {"line":1,"op":{"emit":[0]}}
            ]}
        }]))
        .unwrap();
        let (request, out) = fixture()
            .catalog
            .bind(Selection::Programs(def), 1, 1, 0.)
            .unwrap();
        let (sx, _body) = sse_channel(Arc::new(AtomicBool::new(false)));
        let mut stream = InvocationStream {
            id: "7".into(),
            sx,
            seq: 0,
        };
        let mut sink = InvocationSink {
            stream: &mut stream,
            out: &out,
        };
        {
            let _binding = request.enter();
            inference_programs::Session::begin().observe("delivery_id", &[("index", 0.)]);
        }
        assert_eq!(sink.tool_body(0, "<fun", true), Some(true));
        assert_eq!(sink.tool_body(0, "ction=run_js>", false), Some(true));
        let frames: Vec<Value> = stream
            .sx
            .outbox
            .lock()
            .unwrap()
            .iter()
            .map(|s| serde_json::from_str(s.split_once("data: ").unwrap().1).unwrap())
            .collect();
        assert_eq!(frames.len(), 3);
        assert_eq!(
            frames[0],
            json!({"type":"tool.delta","first":true,"call_id":"call_7_0",
            "text":"<fun","seq":0,"id":"7"})
        );
        assert_eq!(frames[1]["type"], "program.event");
        assert_eq!(frames[2]["call_id"], "call_7_0");
        assert_eq!(frames[2]["first"], false);
        assert_eq!(frames[2]["seq"], 2);
    }

    #[tokio::test]
    async fn logits_pages_drain_on_text_tool_and_silent_completion() {
        let def = serde_json::from_value(json!([{
            "name":"Margins","artifact":{"version":1,"hook":"logits","code":[
                {"line":1,"op":{"rows_state":["rows",null]}},
                {"line":2,"op":"top2"},{"line":2,"op":"margin"},
                {"line":3,"op":{"rows_count":"rows"}},
                {"line":4,"op":{"rows_event":["closeChoice",[1070596096,0]]}}
            ]},"events":{"logits":{"channel":"closeChoice","fields":["head","row","gap"]}},
            "results":["rows"],"result_types":{"rows":"counter"}
        }])).unwrap();
        let (mut request, out) = fixture().catalog.bind(Selection::Programs(def), 1, 1, 0.).unwrap();
        let (sx, _body) = sse_channel(Arc::new(AtomicBool::new(false)));
        let mut stream = InvocationStream { id: out.id.clone(), sx, seq: 0 };
        let mut sink = InvocationSink { stream: &mut stream, out: &out };
        let session = request.programs();
        session.publish_probe(0, &[(0, 0.)], 0);
        assert!(sink.emit(OpenAiDelta::Content("Hello".into())));
        session.publish_probe(1, &[(1, 0.125)], 0);
        assert_eq!(sink.tool_body(0, "<function=", true), Some(true));
        session.publish_probe(2, &[(0, 0.)], 0);
        session.finish_probe(4, &[], false);
        assert_eq!(stream.seq, 4);
        assert!(stream.final_drain(&out).await);
        assert_eq!(stream.seq, 5);
        assert!(out.drain().next().is_none());
        assert_eq!(out.results()[0]["probe"], out.probes()[0]);
        assert_eq!(out.results()[0]["probe_complete"], true);
    }

    #[tokio::test]
    async fn disconnect_closes_invocation_sender() {
        let cancel = Arc::new(AtomicBool::new(false));
        let (sx, body) = sse_channel(cancel.clone());
        let mut stream = InvocationStream {
            id: "123".into(),
            sx,
            seq: 0,
        };
        assert!(stream.send(json!({"type":"inference.start"})).await);
        drop(body);
        assert!(!stream.send(json!({"type":"text.delta","text":"a"})).await);
        assert!(cancel.load(Ordering::Acquire));
    }
}
