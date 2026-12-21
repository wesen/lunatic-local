//! Verified, bounded inference programs. Only scalar views cross this boundary.
use anyhow::{Context, Result, bail, ensure};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{
    collections::BTreeMap,
    sync::{
        Arc, Mutex, OnceLock, RwLock,
        atomic::{AtomicU64, Ordering},
    },
};

pub mod catalog;
mod logit;
mod rows;
mod probe;
pub use rows::{RowEvent, RowHistogram, RowPlan};
pub use logit::{LogitMap, LogitOp};
#[cfg(unix)]
pub mod control;
pub mod application;
pub mod activation;

pub const SCHEMA: &str = include_str!("../schema.json");
fn schemas() -> &'static BTreeMap<String, Vec<String>> {
    static MAP: OnceLock<BTreeMap<String, Vec<String>>> = OnceLock::new();
    MAP.get_or_init(|| serde_json::from_str(SCHEMA).unwrap())
}

// Resource budget per revision. Flat instruction stream with forward jumps.
pub const MAX_BYTES: usize = 65536;
const MAX_OPS: usize = 256;
const MAX_PROGRAMS: usize = 16;
pub const MAX_BUCKETS: usize = 256;
const REGISTERS: usize = 32;
type Cell = u8;
#[derive(Deserialize, Serialize, Debug, Clone)]
#[serde(rename_all = "snake_case")]
enum Op {
    RowsState(String, Option<(String, Vec<[u32; 2]>)>),
    Top2,
    Margin,
    RowsCount(String),
    RowsHistogram(String),
    RowsEvent(String, [u32; 2]),
    MulBits(u32),
    ClampBits(u32, u32),
    Field(Cell, String),
    Const(Cell, f32),
    Binary(Cell, String, Cell, Cell),
    JumpFalse(Cell, usize),
    Jump(usize),
    Add(String, Cell, Cell),
    Histogram(String, Cell, Cell),
    Emit(Vec<Cell>),
    Remember(Vec<Cell>),
    Trigger(String),
    Pick(String),
    Edit(String, Cell, Cell),
    Load(Cell, String),
    Store(String, Cell),
}
#[derive(Deserialize, Serialize, Debug, Clone)]
#[serde(deny_unknown_fields)]
struct Instruction {
    line: u32,
    op: Op,
}
#[derive(Deserialize, Serialize, Debug, Clone)]
#[serde(deny_unknown_fields)]
struct File {
    version: u32,
    hook: String,
    #[serde(default)]
    shadow: bool,
    code: Vec<Instruction>,
    #[serde(skip)]
    logit_map: Option<LogitMap>,
    #[serde(skip)]
    row_plan: Option<RowPlan>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    activation: Option<activation::Spec>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Bundle {
    version: u32,
    handlers: Vec<File>,
}

fn decode(bytes: &[u8]) -> Result<Vec<File>> {
    let value: Value = serde_json::from_slice(bytes)?;
    let mut handlers = if value["version"] == 2 {
        let bundle: Bundle = serde_json::from_value(value)?;
        ensure!(
            bundle.version == 2 && !bundle.handlers.is_empty(),
            "empty bundle"
        );
        bundle.handlers
    } else {
        vec![serde_json::from_value(value)?]
    };
    let mut hooks = std::collections::BTreeSet::new();
    ensure!(
        handlers.iter().map(|f| f.code.len()).sum::<usize>() <= MAX_OPS,
        "instruction budget exceeded"
    );
    let bundled = handlers.len() > 1;
    for file in &mut handlers {
        file.check()?;
        ensure!(hooks.insert(&file.hook), "duplicate hook");
        // A single handler has no channel to another hook. Bundles share a
        // request frame, so restrict the entire cross-hook information flow.
        if bundled {
            let writer = matches!(file.hook.as_str(), "request_start" | "round_end");
            let reader =
                writer || matches!(file.hook.as_str(), "select_verify_width" | "request_end");
            for ins in &file.code {
                match ins.op {
                    Op::Load(..) => ensure!(
                        reader,
                        "line {}: shared state is not visible here",
                        ins.line
                    ),
                    Op::Store(..) => ensure!(
                        writer,
                        "line {}: only admission and resolution may publish state",
                        ins.line
                    ),
                    _ => {}
                }
            }
        }
    }
    Ok(handlers)
}

#[derive(Clone, Copy, Debug, PartialEq)]
enum Ty {
    Scalar,
    Bool,
}
fn set_type(types: &mut [Option<Ty>; REGISTERS], r: Cell, t: Ty) -> Result<()> {
    *types
        .get_mut(r as usize)
        .context("register out of bounds")? = Some(t);
    Ok(())
}
fn valid_name(s: &str) -> bool {
    !s.is_empty()
        && s.len() <= 64
        && s.bytes()
            .all(|c| c.is_ascii_alphanumeric() || b"_-".contains(&c))
}
impl File {
    fn contract(&self) -> Value {
        let role = match self.hook.as_str() {
            "activation_summary" if self.activation.as_ref().is_some_and(|s| s.edit()) => "semantic_edit",
            "before_sample" | "before_route" | "transform_logit" => "semantic_edit",
            h if h.starts_with("select_") && !self.shadow => "schedule",
            _ => "observe",
        };
        let fields = self
            .code
            .iter()
            .filter_map(|i| match &i.op {
                Op::Field(_, field) => Some(field),
                _ => None,
            })
            .collect::<std::collections::BTreeSet<_>>();
        if let Some(plan) = &self.row_plan {
            let reads = if plan.event.is_some() { vec!["values", "row"] } else { vec!["values"] };
            return json!({"hook":self.hook,"role":role,"reads":reads,"shadow":false});
        }
        if self.logit_map.is_some() {
            return json!({"hook":self.hook,"role":role,"reads":["value"],"shadow":false});
        }
        json!({"hook":self.hook,"role":role,"reads":fields,"shadow":self.shadow})
    }

    fn check(&mut self) -> Result<()> {
        ensure!(self.activation.is_some() == (self.hook == "activation_summary"),
            "activation_summary requires an activation descriptor on that hook only");
        ensure!(self.activation.is_none() || !self.shadow, "activation descriptor cannot be shadowed");
        ensure!(self.version == 1, "unknown program version");
        let fields = schemas().get(&self.hook).context("unknown hook")?;
        let mut remembers = false;
        let mut triggers = false;
        let pure = matches!(self.hook.as_str(), "before_sample" | "before_route" | "transform_logit");
        ensure!(!pure || !self.shadow, "transform cannot run in shadow mode");
        let n = self.code.len();
        ensure!((1..=MAX_OPS).contains(&n), "instruction budget exceeded");
        if self.hook == "logits" {
            ensure!(!self.shadow, "logits cannot run in shadow mode");
            self.row_plan = Some(RowPlan::check(&self.code)?);
            return Ok(());
        }
        if self.hook == "transform_logit" {
            self.logit_map = Some(LogitMap::check(&self.code)?);
            return Ok(());
        }
        let mut states = vec![None; n + 1];
        states[0] = Some([None; REGISTERS]);
        for (pc, ins) in self.code.iter().enumerate() {
            let mut types = states[pc].context("unreachable instruction")?;
            let mut next = pc + 1;
            let mut other = None;
            let check = || -> Result<()> {
                let read = |r: Cell| {
                    types
                        .get(r as usize)
                        .copied()
                        .flatten()
                        .context("undefined register")
                };
                let scalar = |r| -> Result<()> {
                    ensure!(read(r)? == Ty::Scalar, "expected number");
                    Ok(())
                };
                if pure {
                    ensure!(
                        !matches!(
                            ins.op,
                            Op::Add(..)
                                | Op::Emit(..)
                                | Op::Load(..)
                                | Op::Store(..)
                                | Op::Histogram(..)
                        ),
                        "tentative rows require a pure transform"
                    );
                }
                match &ins.op {
                    Op::RowsState(..) | Op::Top2 | Op::Margin | Op::RowsCount(..)
                    | Op::RowsHistogram(..) | Op::RowsEvent(..) => bail!("row operation outside logits"),
                    Op::MulBits(_) | Op::ClampBits(..) => bail!("device operation outside transform_logit"),
                    Op::Edit(key, a, b) => {
                        ensure!(
                            (self.hook == "before_route" && matches!(key.as_str(), "bias" | "rank_scale"))
                                || self.hook == "before_sample"
                                    && matches!(
                                        key.as_str(),
                                        "mask"
                                            | "bias"
                                            | "temperature"
                                            | "top_p"
                                            | "top_k"
                                            | "min_p"
                                            | "square" | "fuse"
                                    ),
                            "unknown transform for hook"
                        );
                        if key == "fuse" {
                            ensure!(self.code[..pc].iter().all(|i| matches!(i.op, Op::Const(..))),
                                    "fuse must precede the sample policy");
                        }
                        scalar(*a)?;
                        scalar(*b)?;
                    }
                    Op::Field(dst, key) => {
                        ensure!(fields.contains(key), "{} has no field {key}", self.hook);
                        set_type(&mut types, *dst, Ty::Scalar)?;
                    }
                    Op::Const(dst, x) => {
                        ensure!(x.is_finite(), "nonfinite constant");
                        set_type(&mut types, *dst, Ty::Scalar)?;
                    }
                    Op::Binary(dst, op, a, b) => {
                        scalar(*a)?;
                        scalar(*b)?;
                        let t = match op.as_str() {
                            "+" | "-" | "*" => Ty::Scalar,
                            "==" | "!=" | "<" | ">" | "<=" | ">=" => Ty::Bool,
                            _ => bail!("unknown binary operator"),
                        };
                        set_type(&mut types, *dst, t)?;
                    }
                    Op::JumpFalse(c, to) => {
                        ensure!(read(*c)? == Ty::Bool, "condition must be boolean");
                        other = Some(*to);
                    }
                    Op::Jump(to) => next = *to,
                    Op::Pick(action) => {
                        let legal = match self.hook.as_str() {
                            "select_verify_width" => &["4", "8", "12", "16", "native"][..],
                            "select_batch" => &["plain", "spec", "native"][..],
                            "select_proposer" => &["plain", "dflash", "mtp", "burst", "native"][..],
                            _ => &[][..],
                        };
                        ensure!(legal.contains(&action.as_str()), "unknown action for hook");
                    }
                    Op::Trigger(reason) => {
                        ensure!(
                            self.hook == "round_end" && valid_name(reason),
                            "invalid capture trigger"
                        );
                        ensure!(!triggers, "only one trigger per round");
                        triggers = true;
                    }
                    Op::Emit(regs) | Op::Remember(regs) => {
                        if matches!(ins.op, Op::Remember(..)) {
                            ensure!(
                                self.hook == "round_end" && !regs.is_empty(),
                                "remember requires resolved round values"
                            );
                            ensure!(!remembers, "only one remember per round");
                            remembers = true;
                        }
                        ensure!(regs.len() <= REGISTERS, "event too large");
                        for r in regs {
                            scalar(*r)?
                        }
                    }
                    Op::Histogram(map, key, value) | Op::Add(map, key, value) => {
                        ensure!(valid_name(map), "bad counter name");
                        scalar(*key)?;
                        scalar(*value)?;
                    }
                    Op::Load(dst, key) => {
                        ensure!(valid_name(key), "bad state name");
                        set_type(&mut types, *dst, Ty::Scalar)?;
                    }
                    Op::Store(key, r) => {
                        ensure!(valid_name(key), "bad state name");
                        scalar(*r)?;
                    }
                }
                Ok(())
            };
            let mut check = check;
            check().with_context(|| format!("line {} instruction {pc}", ins.line))?;
            for target in Some(next).into_iter().chain(other) {
                ensure!(
                    target > pc && target <= n,
                    "invalid branch at instruction {pc}"
                );
                if let Some(old) = &mut states[target] {
                    for (slot, v) in old.iter_mut().zip(types) {
                        if *slot != v {
                            *slot = None;
                        }
                    }
                } else {
                    states[target] = Some(types)
                }
            }
        }
        Ok(())
    }
}

#[derive(Default)]
struct Stats {
    counts: BTreeMap<String, BTreeMap<u64, u64>>,
    buckets: usize,
    dropped: u64,
    saturated: bool,
    calls: u64,
    events: std::collections::VecDeque<Event>,
    sequence: u64,
    lost: u64,
    device_lost: u64,
    probe_complete: bool,
    execution_ns: u64,
    recorded: u64,
    overwritten: u64,
    captures: u64,
}
// Bound history to one drain page (at most 8 KiB of scalar payload).
const PAGE_ROWS: usize = 32;
impl Stats {
    fn publish(
        &mut self,
        request: u64,
        hook: &str,
        capture: Option<Capture>,
        values: impl FnOnce() -> Vec<f64>,
    ) {
        self.sequence = self.sequence.saturating_add(1);
        if self.events.len() >= MAX_BUCKETS {
            self.lost = self.lost.saturating_add(1);
        } else {
            self.events.push_back(Event {
                request,
                hook: hook.to_owned(),
                sequence: self.sequence,
                values: values(),
                capture,
            });
        }
    }
    fn add(&mut self, map: &str, key: f64, delta: f64) {
        let valid = |x: f64| x >= 0.0 && x.fract() == 0.0 && x <= ((1u64 << 53) - 1) as f64;
        if !valid(key) || !valid(delta) {
            self.dropped = self.dropped.saturating_add(1);
            return;
        }
        let key = key as u64;
        if let Some(cell) = self.counts.get_mut(map).and_then(|m| m.get_mut(&key)) {
            self.saturated |= cell.checked_add(delta as u64).is_none();
            *cell = cell.saturating_add(delta as u64);
        } else if self.buckets < MAX_BUCKETS {
            self.counts
                .entry(map.to_owned())
                .or_default()
                .insert(key, delta as u64);
            self.buckets += 1;
        } else {
            self.dropped = self.dropped.saturating_add(1)
        }
    }
}

// At most 32 numbers per event, 256 events per revision (64 KiB of values).
#[derive(Serialize)]
struct Capture {
    id: u64,
    reason: String,
    index: usize,
    length: usize,
}
#[derive(Serialize)]
struct Event {
    #[serde(skip_serializing_if = "Option::is_none")]
    capture: Option<Capture>,
    request: u64,
    hook: String,
    sequence: u64,
    values: Vec<f64>,
}

struct Program {
    revision: u64,
    activation: Option<activation::Plan>,
    handlers: Arc<[File]>,
    stats: Mutex<Stats>,
}
#[derive(Default, Clone)]
struct Frame {
    edits: Vec<(String, f64, f64)>,
    state: BTreeMap<String, f64>,
    history: std::collections::VecDeque<Vec<f64>>,
}
type Fields<'a> = &'a [(&'a str, f64)];
impl Program {
    fn handler(&self, hook: &str) -> Option<&File> {
        self.handlers.iter().find(|f| f.hook == hook)
    }
    fn describe(&self, name: &str) -> Value {
        let mut info = json!({"name":name,"revision":self.revision,
            "hooks":self.handlers.iter().map(|f| &f.hook).collect::<Vec<_>>(),
            "contract":{"version":1,"handlers":self.handlers.iter().map(File::contract).collect::<Vec<_>>()}});
        if let Some(plan) = &self.activation {
            info["activation"] = json!(plan.spec);
        }
        if let [f] = self.handlers.as_ref() {
            info["hook"] = json!(f.hook);
        }
        info
    }
    fn run<'a>(
        &self,
        file: &'a File,
        frame: &mut Frame,
        fields: Fields,
        request: u64,
    ) -> Option<&'a str> {
        if file.logit_map.is_some() || file.row_plan.is_some() {
            return None;
        }
        let started = std::time::Instant::now();
        let mut pick = None;
        let mut stats = self.stats.lock().unwrap();
        stats.calls = stats.calls.saturating_add(1);
        frame.edits.clear();
        let mut r = [0.0; REGISTERS];
        let mut pc = 0;
        while let Some(ins) = file.code.get(pc) {
            pc += 1;
            match &ins.op {
                Op::RowsState(..) | Op::Top2 | Op::Margin | Op::RowsCount(..)
                | Op::RowsHistogram(..) | Op::RowsEvent(..)
                | Op::MulBits(_) | Op::ClampBits(..) => unreachable!("verified device handler"),
                Op::Field(dst, key) => {
                    r[*dst as usize] = fields
                        .iter()
                        .find(|(k, _)| *k == key)
                        .expect("backend view lacks declared field")
                        .1
                }
                Op::Const(dst, x) => r[*dst as usize] = f64::from(*x),
                Op::Binary(dst, op, a, b) => {
                    let (x, y) = (r[*a as usize], r[*b as usize]);
                    r[*dst as usize] = match op.as_str() {
                        "+" => x + y,
                        "-" => x - y,
                        "*" => x * y,
                        "<" => f64::from(x < y),
                        "<=" => f64::from(x <= y),
                        ">" => f64::from(x > y),
                        ">=" => f64::from(x >= y),
                        "==" => f64::from(x == y),
                        "!=" => f64::from(x != y),
                        _ => unreachable!(),
                    }
                }
                Op::JumpFalse(c, to) => {
                    if r[*c as usize] == 0.0 {
                        pc = *to
                    }
                }
                Op::Jump(to) => pc = *to,
                Op::Pick(action) => {
                    pick = Some(action.as_str());
                    break;
                }
                Op::Edit(name, a, b) => {
                    frame
                        .edits
                        .push((name.clone(), r[*a as usize], r[*b as usize]))
                }
                Op::Emit(ids) => {
                    stats.publish(request, &file.hook, None, || {
                        ids.iter().map(|i| r[*i as usize]).collect()
                    });
                }
                Op::Remember(ids) => {
                    stats.recorded = stats.recorded.saturating_add(1);
                    if frame.history.len() == PAGE_ROWS {
                        frame.history.pop_front();
                        stats.overwritten = stats.overwritten.saturating_add(1);
                    }
                    frame
                        .history
                        .push_back(ids.iter().map(|i| r[*i as usize]).collect());
                }
                Op::Trigger(reason) => {
                    stats.captures = stats.captures.saturating_add(1);
                    let id = stats.captures;
                    let length = frame.history.len();
                    for (index, values) in frame.history.drain(..).enumerate() {
                        let capture = Capture {
                            id,
                            reason: reason.clone(),
                            index,
                            length,
                        };
                        stats.publish(request, &file.hook, Some(capture), || values);
                    }
                }
                Op::Histogram(map, k, v) => {
                    let label = format!("{}[{}]", map, r[*k as usize]);
                    stats.add(&label, r[*v as usize], 1.);
                }
                Op::Add(map, k, v) => stats.add(map, r[*k as usize], r[*v as usize]),
                Op::Load(dst, key) => r[*dst as usize] = *frame.state.get(key).unwrap_or(&0.0),
                Op::Store(key, src) => {
                    frame.state.insert(key.clone(), r[*src as usize]);
                }
            }
        }
        stats.execution_ns = stats
            .execution_ns
            .saturating_add(started.elapsed().as_nanos() as u64);
        pick
    }
}

#[derive(Default)]
pub struct Registry {
    activation_target: OnceLock<Arc<activation::Target>>,
    activation_policy: OnceLock<activation::Policy>,
    live: RwLock<BTreeMap<String, Arc<Program>>>,
    revision: AtomicU64,
}
static ACTIVE: OnceLock<Arc<Registry>> = OnceLock::new();
#[derive(Default, Clone)]
pub struct Session(Vec<(Arc<Program>, Arc<Mutex<Frame>>)>, u64, Option<application::Cursor>);
static REQUEST: AtomicU64 = AtomicU64::new(1);
thread_local! {static BOUND:std::cell::RefCell<Option<Session>>=const{std::cell::RefCell::new(None)};}
pub struct Request {
    session: Session,
    start: std::time::Instant,
    sent: usize,
    status: u32,
}
impl Request {
    pub fn queued(prompt: usize, limit: usize, temp: f32) -> Self {
        Self::bound(Session::begin(), prompt, limit, temp)
    }
    fn bound(mut session: Session, prompt: usize, limit: usize, temp: f32) -> Self {
        session.observe(
            "request_start",
            &[
                ("prompt", prompt as f64),
                ("limit", limit as f64),
                ("temperature", temp.into()),
            ],
        );
        Self {
            session,
            start: std::time::Instant::now(),
            sent: 0,
            status: 0,
        }
    }
    pub fn programs(&mut self) -> &mut Session {
        &mut self.session
    }
    pub fn revision(&self, hook: &str) -> Option<u64> {
        self.session.selector_revision(hook)
    }
    pub fn enter(&self) -> Binding {
        Binding(BOUND.with(|s| s.replace(Some(self.session.clone()))))
    }
    pub fn finish(&mut self, sent: usize, cancelled: bool, failed: bool) {
        if let Some(cursor) = &self.session.2 {
            cursor.finish(!cancelled && !failed);
        }
        self.sent = sent;
        self.status = if failed {
            3
        } else if cancelled {
            2
        } else {
            1
        };
    }
}
impl Drop for Request {
    fn drop(&mut self) {
        self.session.observe(
            "request_end",
            &[
                ("sent", self.sent as f64),
                ("outcome", self.status.into()),
                ("elapsed_us", self.start.elapsed().as_micros() as f64),
            ],
        );
    }
}
pub struct Binding(Option<Session>);
impl Drop for Binding {
    fn drop(&mut self) {
        BOUND.with(|s| s.replace(self.0.take()));
    }
}
impl Session {
    pub fn begin() -> Self {
        BOUND
            .with(|s| s.borrow().clone())
            .unwrap_or_else(|| ACTIVE.get().map_or_else(Self::default, |r| r.snapshot()))
    }
    /// The revision identifies a pinned request. Only operations identify GPU code.
    pub fn logit_map(&self) -> Option<(u64, &LogitMap)> {
        self.0.iter().find_map(|(p, _)| {
            Some((p.revision, p.handler("transform_logit")?.logit_map.as_ref()?))
        })
    }
    pub fn wants(&self, hook: &str) -> bool {
        self.0.iter().any(|(p, _)| p.handler(hook).is_some())
    }
    /// The CUDA producer and the width_decision observer must agree about
    /// whether the selector requested draft probabilities.
    pub fn needs_proposal_scores(&self) -> bool {
        self.reads("select_verify_width", &["confidence", "distinct", "groups", "p_min"])
    }
    pub fn reads(&self, hook: &str, keys: &[&str]) -> bool {
        self.0.iter().any(|(p, _)| {
            p.handler(hook).is_some_and(|file| {
                file.code
                    .iter()
                    .any(|i| matches!(&i.op,Op::Field(_,k) if keys.contains(&k.as_str())))
            })
        })
    }
    pub fn selector_revision(&self, hook: &str) -> Option<u64> {
        self.0
            .iter()
            .find(|(p, _)| p.handler(hook).is_some_and(|f| !f.shadow))
            .map(|(p, _)| p.revision)
    }
    /// Resolve immediately while the caller has exclusive access to the slot.
    pub fn select<'a>(
        &mut self,
        hook: &str,
        fields: Fields,
        native: &'a str,
        menu: &[&'a str],
    ) -> &'a str {
        let mut chosen = native;
        let mut active = None;
        for (p, f) in &self.0 {
            let Some(file) = p.handler(hook) else {
                continue;
            };
            let proposed = p
                .run(file, &mut f.lock().unwrap(), fields, self.1)
                .unwrap_or("native");
            let candidate = if proposed == "native" {
                Some(native)
            } else {
                menu.iter().copied().find(|a| *a == proposed)
            };
            let applied = if file.shadow {
                native
            } else {
                candidate.unwrap_or(native)
            };
            if !file.shadow {
                chosen = applied;
                active = Some((proposed, p.revision));
            }
            let reason = if candidate.is_none() {
                "ineligible"
            } else if file.shadow {
                "shadow"
            } else {
                "live"
            };
            let mut stats = p.stats.lock().unwrap();
            stats.add(&format!("{reason}:{native}/{proposed}/{applied}"), 0., 1.);
        }
        if hook == "select_verify_width" && self.wants("width_decision") {
            // A disabled feature is represented by zero in the selector view.
            // Observing the view must never request extra GPU feature work.
            let features = self.needs_proposal_scores();
            let (proposal, revision) = active.unwrap_or(("native", 0));
            let mut view = fields.to_vec();
            view.extend_from_slice(&[
                ("native", native.parse().unwrap()),
                (
                    "proposed",
                    if proposal == "native" {
                        0.
                    } else {
                        proposal.parse().unwrap()
                    },
                ),
                ("applied", chosen.parse().unwrap()),
                ("revision", revision as f64),
                ("features", f64::from(features)),
            ]);
            self.observe("width_decision", &view);
        }
        chosen
    }
    pub fn observe(&mut self, hook: &str, fields: Fields) {
        for (p, f) in &self.0 {
            if let Some(file) = p.handler(hook) {
                p.run(file, &mut f.lock().unwrap(), fields, self.1);
            }
        }
    }
}
/// Sparse score edits in source order. A mask is negative infinity.
#[derive(Debug)]
pub struct SamplePlan {
    /// Temperature, nucleus probability, relative floor, top-k.
    pub params: [f32; 4],
    pub edits: Vec<(u32, f32)>,
    pub square: bool,
}

/// Exact bit patterns make signed zero distinct in the resident code key.
/// Row-dependent transforms use the existing checked, packed plan ABI.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum SamplePolicy {
    Packed,
    Fixed {
        params: [Option<u32>; 4],
        edits: Vec<(u32, u32)>,
        square: bool,
    },
}

impl SamplePlan {
    pub fn check_params(params: [f32; 4]) -> Result<()> {
        let [temp, p, min, k] = params;
        ensure!(
            temp >= 0.
                && (temp == 0. || (1. / temp).is_finite())
                && (0.0..=1.).contains(&p)
                && (0.0..=1.).contains(&min)
                && k >= 0.
                && k < i32::MAX as f32,
            "invalid sampling parameters"
        );
        Ok(())
    }


    // Four parameters, rule and length, followed by at most one pair per instruction.
    pub const STRIDE: usize = 6 + 2 * MAX_OPS;
    pub fn pack(&self, row: &mut [f32]) {
        row[..4].copy_from_slice(&self.params);
        row[4] = u8::from(self.square) as f32;
        row[5] = self.edits.len() as f32;
        for (slot, (id, delta)) in row[6..].chunks_exact_mut(2).zip(&self.edits) {
            slot.copy_from_slice(&[*id as f32, *delta]);
        }
    }
}
impl Session {
    pub fn sample_policy(&mut self, vocab: usize) -> Result<Option<SamplePolicy>> {
        let Some(file) = self.0.iter().find_map(|(p, _)| p.handler("before_sample")) else {
            return Ok(None);
        };
        if !file.code.iter().any(|i| matches!(&i.op, Op::Edit(k,..) if k == "fuse")) {
            return Ok(None);
        }
        let mut writes = [false; 4];
        for ins in &file.code {
            match &ins.op {
                Op::Field(..) | Op::JumpFalse(..) | Op::Jump(..) => return Ok(Some(SamplePolicy::Packed)),
                Op::Edit(k, ..) => {
                    if let Some(slot) = ["temperature", "top_p", "min_p", "top_k"].iter().position(|s| s == k) {
                        writes[slot] = true;
                    }
                }
                _ => {}
            }
        }
        // No dynamic read or branch. Evaluate the verified binary64 operations
        // once with valid defaults and specialize just the written parameters.
        let plan = self.sample_plan(0, 0, [0., 1., 0., 0.], vocab)?;
        Ok(Some(SamplePolicy::Fixed {
            params: std::array::from_fn(|i| writes[i].then(|| plan.params[i].to_bits())),
            edits: plan.edits.into_iter().map(|(id, d)| (id, d.to_bits())).collect(),
            square: plan.square,
        }))
    }

    /// One affine rank per (layer, expert). Softmax weights retain the original score.
    /// Gains multiply in source order. Biases sum separately after attenuation.
    pub fn route_plan(&mut self, layers: usize, experts: usize) -> Result<Vec<[f32; 2]>> {
        let mut values = vec![[1f32, 0f32]; layers * experts];
        if let Some((p, f)) = self
            .0
            .iter_mut()
            .find(|(p, _)| p.handler("before_route").is_some())
        {
            let file = p.handler("before_route").unwrap();
            let mut f = f.lock().unwrap();
            for (layer, row) in values.chunks_mut(experts).enumerate() {
                p.run(
                    file,
                    &mut f,
                    &[("layer", layer as f64), ("experts", experts as f64)],
                    self.1,
                );
                for (op, id, delta) in &f.edits {
                    ensure!(
                        id.fract() == 0. && *id >= 0. && *id < experts as f64,
                        "invalid expert ID"
                    );
                    let [scale, bias] = &mut row[*id as usize];
                    if op == "rank_scale" {
                        ensure!((0.0..=1.0).contains(delta), "rank_scale must be between zero and one");
                        *scale *= *delta as f32;
                    } else {
                        *bias += *delta as f32;
                        ensure!(bias.is_finite() && bias.abs() <= f32::MAX / 2., "invalid routing bias");
                    }
                }
            }
        }
        Ok(values)
    }
    /// Reconstruct the prefix view for a tentative row. Never mutate committed history.
    pub fn sample_plan(
        &mut self,
        index: usize,
        previous: u32,
        params: [f32; 4],
        vocab: usize,
    ) -> Result<SamplePlan> {
        let mut plan = SamplePlan {
            params,
            edits: vec![],
            square: false,
        };
        let fields = [
            ("index", index as f64),
            ("previous_id", previous.into()),
            ("temperature", params[0].into()),
            ("top_p", params[1].into()),
            ("min_p", params[2].into()),
            ("top_k", params[3].into()),
        ];
        if let Some((p, f)) = self
            .0
            .iter_mut()
            .find(|(p, _)| p.handler("before_sample").is_some())
        {
            let file = p.handler("before_sample").unwrap();
            let mut f = f.lock().unwrap();
            p.run(file, &mut f, &fields, self.1);
            for (name, x, y) in &f.edits {
                let x = *x;
                let y = *y as f32;
                ensure!(
                    x.is_finite() && (x as f32).is_finite() && y.is_finite(),
                    "nonfinite edit"
                );
                match name.as_str() {
                    "mask" | "bias" => {
                        ensure!(
                            x.fract() == 0. && x >= 0. && x < vocab as f64 && x <= 16777216.,
                            "invalid token ID"
                        );
                        let delta = if name == "mask" { f32::NEG_INFINITY } else { y };
                        // A finite sum of all possible adjustments must fit in FP32.
                        ensure!(
                            name == "mask" || y.abs() <= f32::MAX / (2 * MAX_OPS) as f32,
                            "bias too large"
                        );
                        plan.edits.push((x as u32, delta));
                    }
                    "temperature" => plan.params[0] = x as f32,
                    "top_p" => plan.params[1] = x as f32,
                    "min_p" => plan.params[2] = x as f32,
                    "top_k" => {
                        ensure!(
                            x.fract() == 0. && x >= 0. && x <= i32::MAX as f64,
                            "invalid top_k"
                        );
                        plan.params[3] = x as f32;
                    }
                    "square" => plan.square = true,
                    "fuse" => {}
                    _ => unreachable!(),
                }
            }
        }
        SamplePlan::check_params(plan.params)?;
        if plan.edits.len() >= vocab {
            let masks: std::collections::BTreeSet<_> = plan
                .edits
                .iter()
                .filter(|e| e.1.is_infinite())
                .map(|e| e.0)
                .collect();
            ensure!(masks.len() < vocab, "empty allowed set");
        }
        Ok(plan)
    }
}

impl Registry {
    /// Record the actual target edits and policy revisions for the study manifest.
    pub fn study_programs() -> Value {
        ACTIVE.get().map_or_else(|| json!([]), |reg| reg.list())
    }

    pub fn install_for_study(bytes: &[u8]) -> Result<()> {
        let reg = Arc::new(Self::default());
        reg.attach("study", bytes, None)?;
        ACTIVE
            .set(reg)
            .map_err(|_| anyhow::anyhow!("registry already set"))
    }
    pub fn snapshot(&self) -> Session {
        Session(
            self.live
                .read()
                .unwrap()
                .values()
                .map(|p| (p.clone(), Arc::default()))
                .collect(),
            REQUEST.fetch_add(1, Ordering::Relaxed),
            None,
        )
    }
    fn compile(&self, artifact: &[u8]) -> Result<Program> {
        ensure!(artifact.len() <= MAX_BYTES, "artifact too large");
        let handlers = decode(artifact)?;
        let activation = handlers.iter().find_map(|file| file.activation.as_ref())
            .map(|spec| self.resolve_activation(spec)).transpose()?;
        Ok(Program {
            revision: self.revision.fetch_add(1, Ordering::Relaxed) + 1,
            handlers: handlers.into(),
            activation,
            stats: Mutex::default(),
        })
    }

    pub fn attach(&self, name: &str, artifact: &[u8], expected: Option<u64>) -> Result<u64> {
        ensure!(valid_name(name), "invalid attachment name");
        let mut live = self.live.write().unwrap();
        ensure!(
            live.get(name).map(|p| p.revision) == expected,
            "name or revision conflict"
        );
        ensure!(
            expected.is_some() || live.len() < MAX_PROGRAMS,
            "attachment budget exceeded"
        );
        let program = self.compile(artifact)?;
        ensure!(program.handler("logits").is_none(), "logits requires the inference catalog");
        ensure!(program.handler("transform_logit").is_none(), "transform_logit requires the inference catalog");
        for (other, active) in live.iter() {
            if other != name {
                program.compatible(active)?;
            }
        }
        let revision = program.revision;
        live.insert(name.into(), Arc::new(program));
        Ok(revision)
    }
    pub fn detach(&self, name: &str, expected: u64) -> Result<()> {
        let mut live = self.live.write().unwrap();
        ensure!(
            live.get(name).map(|p| p.revision) == Some(expected),
            "name or revision conflict"
        );
        live.remove(name);
        Ok(())
    }
    pub fn list(&self) -> Value {
        Value::Array(
            self.live
                .read()
                .unwrap()
                .iter()
                .map(|(name, p)| p.describe(name))
                .collect(),
        )
    }
    pub fn drain(&self, name: &str) -> Result<Value> {
        let p = self
            .live
            .read()
            .unwrap()
            .get(name)
            .context("unknown attachment")?
            .clone();
        let (events, lost) = {
            let mut s = p.stats.lock().unwrap();
            let n = s.events.len().min(PAGE_ROWS);
            (s.events.drain(..n).collect::<Vec<_>>(), s.lost)
        };
        Ok(json!({"name":name,"revision":p.revision,"lost":lost,"events":events}))
    }
    pub fn inspect(&self, name: &str) -> Result<Value> {
        let p = self
            .live
            .read()
            .unwrap()
            .get(name)
            .context("unknown attachment")?
            .clone();
        let s = p.stats.lock().unwrap();
        let mut info = p.describe(name);
        let mut counters = json!({"counts":s.counts,"queued":s.events.len(),"generated":s.sequence,"execution_ns":s.execution_ns,"recorded":s.recorded,"overwritten":s.overwritten,"captures":s.captures,"lost":s.lost,"calls":s.calls,"dropped":s.dropped,"saturated":s.saturated});
        info.as_object_mut()
            .unwrap()
            .append(counters.as_object_mut().unwrap());
        Ok(info)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn dropped_queued_request_and_cancelled_generation_close_once() {
        // Other unit tests queue profiles concurrently. Keep this observer private.
        let registry = Registry::default();
        registry.attach("done",br#"{"version":1,"hook":"request_end","code":[{"line":1,"op":{"field":[0,"outcome"]}},{"line":1,"op":{"emit":[0]}}]}"#,None).unwrap();
        drop(Request::bound(registry.snapshot(), 3, 1, 0.));
        {
            let mut req = Request::bound(registry.snapshot(), 3, 1, 0.);
            let _pin = req.enter();
            assert_eq!(Session::begin().1, req.session.1);
            req.finish(0, true, false);
        }
        let records = registry.drain("done").unwrap();
        let records = records["events"].as_array().unwrap();
        assert_eq!(records.len(), 2);
        assert_eq!(records[0]["values"][0], 0.);
        assert_eq!(records[1]["values"][0], 2.);
    }
}
