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

#[cfg(unix)]
pub mod control;

pub const SCHEMA: &str = include_str!("../schema.json");
fn schemas() -> &'static BTreeMap<String, Vec<String>> {
    static MAP: OnceLock<BTreeMap<String, Vec<String>>> = OnceLock::new();
    MAP.get_or_init(|| serde_json::from_str(SCHEMA).unwrap())
}

// Resource budget per revision. Flat instruction stream with forward jumps.
pub const MAX_BYTES: usize = 65536;
const MAX_OPS: usize = 256;
const MAX_PROGRAMS: usize = 16;
const MAX_BUCKETS: usize = 256;
const REGISTERS: usize = 32;
type Cell = u8;
#[derive(Deserialize, Serialize, Debug, Clone)]
#[serde(rename_all = "snake_case")]
enum Op {
    Field(Cell, String),
    Const(Cell, f32),
    Binary(Cell, String, Cell, Cell),
    JumpFalse(Cell, usize),
    Jump(usize),
    Add(String, Cell, Cell),
    Histogram(String, Cell, Cell),
    Emit(Vec<Cell>),
    Pick(String),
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
    fn check(&self) -> Result<()> {
        ensure!(self.version == 1, "unknown program version");
        let fields = schemas().get(&self.hook).context("unknown hook")?;
        let n = self.code.len();
        ensure!((1..=MAX_OPS).contains(&n), "instruction budget exceeded");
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
                match &ins.op {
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
                    Op::Emit(regs) => {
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
}
impl Stats {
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
struct Event {
    request: u64,
    sequence: u64,
    values: Vec<f64>,
}

struct Program {
    revision: u64,
    file: File,
    stats: Mutex<Stats>,
}
#[derive(Default, Clone)]
struct Frame {
    state: BTreeMap<String, f64>,
}
type Fields<'a> = &'a [(&'a str, f64)];
impl Program {
    fn run(&self, frame: &mut Frame, fields: Fields, request: u64) -> Option<&str> {
        let mut stats = self.stats.lock().unwrap();
        stats.calls = stats.calls.saturating_add(1);
        let mut r = [0.0; REGISTERS];
        let mut pc = 0;
        while let Some(ins) = self.file.code.get(pc) {
            pc += 1;
            match &ins.op {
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
                Op::Pick(action) => return Some(action),
                Op::Emit(ids) => {
                    stats.sequence = stats.sequence.saturating_add(1);
                    let sequence = stats.sequence;
                    if stats.events.len() >= MAX_BUCKETS {
                        stats.lost = stats.lost.saturating_add(1)
                    } else {
                        stats.events.push_back(Event {
                            request,
                            sequence,
                            values: ids.iter().map(|i| r[*i as usize]).collect(),
                        })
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
        None
    }
}

#[derive(Default)]
pub struct Registry {
    live: RwLock<BTreeMap<String, Arc<Program>>>,
    revision: AtomicU64,
}
static ACTIVE: OnceLock<Arc<Registry>> = OnceLock::new();
#[derive(Default, Clone)]
pub struct Session(Vec<(Arc<Program>, Frame)>, u64);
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
        let mut session = Session::begin();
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
    pub fn wants(&self, hook: &str) -> bool {
        self.0.iter().any(|(p, _)| p.file.hook == hook)
    }
    pub fn reads(&self, hook: &str, keys: &[&str]) -> bool {
        self.0.iter().any(|(p, _)| {
            p.file.hook == hook
                && p.file
                    .code
                    .iter()
                    .any(|i| matches!(&i.op,Op::Field(_,k) if keys.contains(&k.as_str())))
        })
    }
    pub fn selector_revision(&self, hook: &str) -> Option<u64> {
        self.0
            .iter()
            .find(|(p, _)| p.file.hook == hook && !p.file.shadow)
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
        for (p, f) in &mut self.0 {
            if p.file.hook != hook {
                continue;
            }
            let proposed = p.run(f, fields, self.1).unwrap_or("native");
            let candidate = if proposed == "native" {
                Some(native)
            } else {
                menu.iter().copied().find(|a| *a == proposed)
            };
            let applied = if p.file.shadow {
                native
            } else {
                candidate.unwrap_or(native)
            };
            if !p.file.shadow {
                chosen = applied;
            }
            let reason = if candidate.is_none() {
                "ineligible"
            } else if p.file.shadow {
                "shadow"
            } else {
                "live"
            };
            let mut stats = p.stats.lock().unwrap();
            stats.add(&format!("{reason}:{native}/{proposed}/{applied}"), 0., 1.);
        }
        chosen
    }
    pub fn observe(&mut self, hook: &str, fields: Fields) {
        for (p, f) in &mut self.0 {
            if p.file.hook == hook {
                p.run(f, fields, self.1);
            }
        }
    }
}
impl Registry {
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
                .map(|p| (p.clone(), Frame::default()))
                .collect(),
            REQUEST.fetch_add(1, Ordering::Relaxed),
        )
    }
    pub fn attach(&self, name: &str, artifact: &[u8], expected: Option<u64>) -> Result<u64> {
        ensure!(valid_name(name), "invalid attachment name");
        ensure!(artifact.len() <= MAX_BYTES, "artifact too large");
        let file: File = serde_json::from_slice(artifact)?;
        file.check()?;
        let mut live = self.live.write().unwrap();
        ensure!(
            live.get(name).map(|p| p.revision) == expected,
            "name or revision conflict"
        );
        ensure!(
            expected.is_some() || live.len() < MAX_PROGRAMS,
            "attachment budget exceeded"
        );
        if file.hook.starts_with("select_") && !file.shadow {
            ensure!(
                !live
                    .iter()
                    .any(|(n, p)| n != name && p.file.hook == file.hook && !p.file.shadow),
                "selector already attached"
            );
        }
        let rev = self.revision.fetch_add(1, Ordering::Relaxed) + 1;
        live.insert(
            name.into(),
            Arc::new(Program {
                revision: rev,
                file,
                stats: Mutex::default(),
            }),
        );
        Ok(rev)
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
                .map(|(name, p)| json!({"name":name,"revision":p.revision,"hook":p.file.hook}))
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
            let n = s.events.len().min(REGISTERS);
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
        Ok(
            json!({"name":name,"revision":p.revision,"hook":p.file.hook,"counts":s.counts,"queued":s.events.len(),"lost":s.lost,"calls":s.calls,"dropped":s.dropped,"saturated":s.saturated}),
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn dropped_queued_request_and_cancelled_generation_close_once() {
        let registry = Arc::new(Registry::default());
        assert!(ACTIVE.set(registry.clone()).is_ok());
        registry.attach("done",br#"{"version":1,"hook":"request_end","code":[{"line":1,"op":{"field":[0,"outcome"]}},{"line":1,"op":{"emit":[0]}}]}"#,None).unwrap();
        drop(Request::queued(3, 1, 0.));
        {
            let mut req = Request::queued(3, 1, 0.);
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
