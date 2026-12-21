//! Resident definitions share their instruction arrays. Only per-invocation
//! instances have mutable counters, event queues and interpreter frames.
use super::*;
use std::collections::BTreeSet;

#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Definition {
    name: String,
    artifact: Value,
    #[serde(default)]
    events: BTreeMap<String, Channel>,
    #[serde(default)]
    results: Vec<String>,
    #[serde(default)]
    result_types: BTreeMap<String, Kind>,
}
#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Channel {
    channel: String,
    fields: Vec<String>,
}
#[derive(Deserialize, Serialize, Clone, Copy, PartialEq)]
#[serde(rename_all = "snake_case")]
enum Kind {
    Counter,
    Map,
    Histogram,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Publication {
    name: String,
    programs: Vec<String>,
}

#[derive(Deserialize)]
#[serde(untagged)]
pub enum Member {
    Reference(String),
    Inline(Definition),
}
pub enum Selection {
    Mode(String),
    Programs(Vec<Member>),
}

struct Resident {
    name: String,
    program: Program,
    events: BTreeMap<String, Channel>,
    exports: BTreeMap<String, Kind>,
}
struct Mode {
    name: String,
    revision: u64,
    programs: Vec<Arc<Resident>>,
}
#[derive(Default)]
struct Tables {
    programs: BTreeMap<u64, Arc<Resident>>,
    modes: BTreeMap<u64, Mode>,
}

pub struct Catalog {
    registry: Arc<Registry>,
    tables: RwLock<Tables>,
    capacity: usize,
}

impl Program {
    pub(super) fn compatible(&self, other: &Program) -> Result<()> {
        ensure!(
            self.probe().is_none() || other.probe().is_none(),
            "only one logits probe per mode"
        );
        for f in self.handlers.iter().filter(|f| !f.shadow) {
            if f.hook.starts_with("select_")
                || matches!(
                    f.hook.as_str(),
                    "before_sample" | "before_route" | "activation_summary" | "transform_logit"
                )
            {
                ensure!(
                    !other.handler(&f.hook).is_some_and(|h| !h.shadow),
                    "selector already attached"
                );
            }
        }
        Ok(())
    }
    fn instance(&self) -> Arc<Self> {
        let mut stats = Stats::default();
        if let Some(plan) = self.probe() {
            stats.reserve_probe(plan);
        }
        Arc::new(Self {
            handlers: self.handlers.clone(),
            activation: self.activation.clone(),
            revision: self.revision,
            stats: Mutex::new(stats),
        })
    }
}

fn unique(names: &[String]) -> bool {
    names.iter().all(|s| valid_name(s))
        && names.iter().collect::<BTreeSet<_>>().len() == names.len()
}

impl Resident {
    fn probe_descriptor(&self) -> Option<Value> {
        let plan = self.program.probe()?;
        let map = plan.map.operations().iter().map(|op| match op {
            LogitOp::Multiply(x) => json!({"multiply":f32::from_bits(*x)}),
            LogitOp::Clamp(a, b) => json!({"clamp":[f32::from_bits(*a),f32::from_bits(*b)]}),
        }).collect::<Vec<_>>();
        Some(json!({
            "program":self.name, "revision":self.program.revision,
            "site":"target_projection", "units":"score", "map":map,
            "counter":plan.counter, "histogram":plan.histogram.as_ref().map(|h| &h.name),
            "edges":plan.histogram.iter().flat_map(|h| h.edges.iter())
                .map(|b| f64::from_bits(*b)).collect::<Vec<_>>(),
            "channel":plan.event.as_ref().map(|e| &e.channel),
            "threshold":plan.event.as_ref().map(|e| f64::from_bits(e.threshold)),
        }))
    }

    fn compile(reg: &Registry, def: Definition) -> Result<Arc<Self>> {
        ensure!(
            valid_name(&def.name) && unique(&def.results),
            "invalid program or result names"
        );
        ensure!(
            serde_json::to_vec(&def)?.len() <= MAX_BYTES * 2,
            "definition exceeds control budget"
        );
        let program = reg.compile(&serde_json::to_vec(&def.artifact)?)?;
        let mut device = BTreeMap::new();
        if let Some(plan) = program.probe() {
            device.insert(&plan.counter, Kind::Counter);
            if let Some(hist) = &plan.histogram {
                device.insert(&hist.name, Kind::Map);
            }
            ensure!(
                device.iter().all(|(key, kind)| def.result_types.get(*key) == Some(kind)),
                "missing or mistyped logits result"
            );
            ensure!(
                match (&plan.event, def.events.get("logits")) {
                    (Some(event), Some(ch)) => ch.channel == event.channel
                        && ch.fields == ["head", "row", "gap"],
                    (None, None) => true,
                    _ => false,
                },
                "logits channel must match the probe with fields head, row, gap"
            );
            for ins in program.handlers.iter().flat_map(|file| &file.code) {
                if let Op::Add(key, ..) | Op::Histogram(key, ..) = &ins.op {
                    ensure!(!device.contains_key(key), "host write to logits result {key}");
                }
            }
        }
        for (hook, ch) in &def.events {
            ensure!(
                valid_name(&ch.channel) && unique(&ch.fields),
                "invalid event names"
            );
            let handler = program.handler(hook).context("missing event hook")?;
            if handler.row_plan.is_some() {
                continue;
            }
            let mut found = false;
            for i in &handler.code {
                if let Op::Emit(ids) = &i.op {
                    ensure!(
                        ids.len() == ch.fields.len(),
                        "event fields do not match emit"
                    );
                    found = true;
                }
            }
            ensure!(found, "event hook has no emit");
        }
        let mut exports = def.result_types;
        ensure!(
            exports.keys().all(|key| def.results.contains(key)),
            "undeclared result type"
        );
        for key in def.results {
            let mut found = device.contains_key(&key);
            for file in program.handlers.iter() {
                for (pc, ins) in file.code.iter().enumerate() {
                    let kind = match &ins.op {
                        Op::Histogram(k, ..) if k == &key => Kind::Histogram,
                        Op::Add(k, r, _) if k == &key => {
                            if exports.get(&key) == Some(&Kind::Counter) {
                                // The compiler materializes the zero key in the same basic block.
                                // Registers may be reused for other values outside that block.
                                let writer = file.code[..pc]
                                    .iter()
                                    .rposition(|i| match i.op {
                                        Op::Field(d, _)
                                        | Op::Binary(d, ..)
                                        | Op::Load(d, _)
                                        | Op::Const(d, _) => d == *r,
                                        _ => false,
                                    })
                                    .context("counter requires a zero key")?;
                                ensure!(matches!(file.code[writer].op, Op::Const(_, v) if v == 0.) &&
                                    !file.code[..writer].iter().any(|i|matches!(i.op, Op::Jump(to)|Op::JumpFalse(_,to) if writer < to && to <= pc)),
                                    "counter key must be constant zero");
                                Kind::Counter
                            } else {
                                Kind::Map
                            }
                        }
                        _ => continue,
                    };
                    ensure!(
                        *exports.entry(key.clone()).or_insert(kind) == kind,
                        "inconsistent result type"
                    );
                    found = true;
                }
            }
            ensure!(found, "missing aggregate {key}");
        }
        Ok(Arc::new(Self {
            name: def.name,
            program,
            events: def.events,
            exports,
        }))
    }
    fn reference(&self) -> String {
        format!("{}@{}", self.name, self.program.revision)
    }
    fn describe(&self) -> Value {
        let mut v = self.program.describe(&self.name);
        v["ref"] = json!(self.reference());
        v["events"] = json!(self.events);
        v["result_types"] = json!(self.exports);
        if let Some(probe) = self.probe_descriptor() {
            v["probe"] = probe;
        }
        v
    }
}

fn check_composition(programs: &[Arc<Resident>]) -> Result<()> {
    ensure!(programs.len() <= MAX_PROGRAMS, "attachment budget exceeded");
    for (i, p) in programs.iter().enumerate() {
        for prev in &programs[..i] {
            ensure!(prev.name != p.name, "duplicate program name");
            p.program.compatible(&prev.program)?;
        }
    }
    Ok(())
}
impl Mode {
    fn describe(&self) -> Value {
        json!({"name":self.name, "revision":self.revision, "ref":format!("{}@{}",self.name,self.revision),
            "programs":self.programs.iter().map(|p|p.reference()).collect::<Vec<_>>()})
    }
}

fn split(reference: &str) -> Result<(&str, Option<u64>)> {
    let (name, rev) = match reference.split_once('@') {
        Some((name, rev)) => (name, Some(rev.parse()?)),
        None => (reference, None),
    };
    ensure!(valid_name(name), "invalid reference");
    Ok((name, rev))
}
impl Tables {
    fn resolve(&self, reference: &str) -> Result<Arc<Resident>> {
        let (name, rev) = split(reference)?;
        self.programs
            .values()
            .rev()
            .find(|p| p.name == name && rev.is_none_or(|r| p.program.revision == r))
            .cloned()
            .context("unknown program")
    }
    fn mode(&self, reference: &str) -> Result<&Mode> {
        let (name, rev) = split(reference)?;
        self.modes
            .values()
            .rev()
            .find(|p| p.name == name && rev.is_none_or(|r| p.revision == r))
            .context("unknown mode")
    }
}

impl Catalog {
    pub fn new(registry: Arc<Registry>, capacity: usize) -> Self {
        Self {
            registry,
            tables: RwLock::default(),
            capacity,
        }
    }
    /// Called after optional socket startup and before model registration.
    pub fn active(capacity: usize) -> Self {
        Self::new(ACTIVE.get_or_init(Default::default).clone(), capacity)
    }
    pub fn register(&self, definition: Definition) -> Result<Value> {
        let mut t = self.tables.write().unwrap();
        ensure!(t.programs.len() < self.capacity, "program capacity reached");
        let p = Resident::compile(&self.registry, definition)?;
        let info = p.describe();
        t.programs.insert(p.program.revision, p);
        Ok(info)
    }
    pub fn publish(&self, publication: Publication) -> Result<Value> {
        ensure!(valid_name(&publication.name), "invalid mode name");
        ensure!(
            publication.programs.len() <= MAX_PROGRAMS,
            "attachment budget exceeded"
        );
        let mut t = self.tables.write().unwrap();
        ensure!(t.modes.len() < self.capacity, "mode capacity reached");
        let programs = publication
            .programs
            .iter()
            .map(|s| t.resolve(s))
            .collect::<Result<Vec<_>>>()?;
        check_composition(&programs)?;
        let revision = self.registry.revision.fetch_add(1, Ordering::Relaxed) + 1;
        let mode = Mode {
            name: publication.name,
            revision,
            programs,
        };
        let info = mode.describe();
        t.modes.insert(revision, mode);
        Ok(info)
    }
    pub fn programs(&self) -> Vec<Value> {
        self.tables
            .read()
            .unwrap()
            .programs
            .values()
            .map(|p| p.describe())
            .collect()
    }
    pub fn modes(&self) -> Vec<Value> {
        self.tables
            .read()
            .unwrap()
            .modes
            .values()
            .map(Mode::describe)
            .collect()
    }
    pub fn remove(&self, mode: bool, reference: &str) -> Result<()> {
        let mut t = self.tables.write().unwrap();
        let id = split(reference)?.1.context("exact revision required")?;
        if mode {
            t.mode(reference)?;
            t.modes.remove(&id);
        } else {
            t.resolve(reference)?;
            ensure!(
                !t.modes
                    .values()
                    .any(|m| m.programs.iter().any(|p| p.program.revision == id)),
                "program is pinned by a mode"
            );
            t.programs.remove(&id);
        }
        Ok(())
    }

    pub fn bind(
        &self,
        selection: Selection,
        prompt: usize,
        limit: usize,
        temperature: f32,
    ) -> Result<(Request, Output)> {
        let t = self.tables.read().unwrap();
        let (mode, programs) = match selection {
            Selection::Mode(name) => {
                let m = t.mode(&name)?;
                (m.describe(), m.programs.clone())
            }
            Selection::Programs(members) => {
                ensure!(members.len() <= MAX_PROGRAMS, "attachment budget exceeded");
                let programs = members
                    .into_iter()
                    .map(|member| match member {
                        Member::Reference(r) => t.resolve(&r),
                        Member::Inline(def) => Resident::compile(&self.registry, def),
                    })
                    .collect::<Result<Vec<_>>>()?;
                check_composition(&programs)?;
                (Value::Null, programs)
            }
        };
        drop(t);
        let mut session = self.registry.snapshot();
        ensure!(
            session.0.len() + programs.len() <= MAX_PROGRAMS,
            "attachment budget exceeded"
        );
        let mut instances = Vec::new();
        for p in programs {
            for (other, _) in &session.0 {
                p.program.compatible(other)?;
            }
            let instance = p.program.instance();
            session.0.push((instance.clone(), Arc::default()));
            instances.push((p, instance));
        }
        let id = session.1.to_string();
        Ok((
            Request::bound(session, prompt, limit, temperature),
            Output {
                id,
                mode,
                instances,
            },
        ))
    }
}

pub struct Output {
    pub id: String,
    pub mode: Value,
    instances: Vec<(Arc<Resident>, Arc<Program>)>,
}
impl Output {
    pub fn probes(&self) -> Vec<Value> {
        self.instances.iter().filter_map(|(p, _)| p.probe_descriptor()).collect()
    }
    pub fn references(&self) -> Vec<String> {
        self.instances.iter().map(|(p, _)| p.reference()).collect()
    }
    pub fn drain(&self) -> impl Iterator<Item = Value> + '_ {
        self.instances.iter().flat_map(|(p, instance)| {
            let events = std::mem::take(&mut instance.stats.lock().unwrap().events);
            events.into_iter().map(move |event| {
                let schema = p
                    .events
                    .get(&event.hook)
                    .filter(|_| event.capture.is_none());
                let value = match schema {
                    Some(ch) => Value::Object(
                        ch.fields
                            .iter()
                            .cloned()
                            .zip(event.values.iter().map(|x| json!(x)))
                            .collect(),
                    ),
                    None => json!(event.values),
                };
                json!({"type":"program.event","program":p.name,"revision":instance.revision,
                    "hook":event.hook,"channel":schema.map_or(&event.hook,|s|&s.channel),
                    "value":value,"capture":event.capture,"sequence":event.sequence})
            })
        })
    }
    pub fn results(&self) -> Vec<Value> {
        self.instances.iter().map(|(p,instance)| {
            let s = instance.stats.lock().unwrap();
            let mut result = json!({});
            for (name,kind) in &p.exports {
                result[name] = match kind {
                    Kind::Map => s.counts.get(name).map_or_else(||json!({}), |v|json!(v)),
                    Kind::Counter => json!(s.counts.get(name).and_then(|m|m.get(&0)).copied().unwrap_or(0)),
                    Kind::Histogram => {
                        let mut groups=json!({});
                        let prefix = format!("{name}[");
                        for (k,v) in &s.counts {
                            if let Some(key) = k.strip_prefix(&prefix).and_then(|k|k.strip_suffix(']')) {
                                groups[key]=json!(v);
                            }
                        }
                        groups
                    }
                }
            }
            if p.exports.is_empty() { result=json!(s.counts); }
            let mut record = json!({"type":"program.result","program":p.name,"revision":instance.revision,"value":result,
                "calls":s.calls,"lost":s.lost,"dropped":s.dropped,"saturated":s.saturated,"overwritten":s.overwritten});
            if let Some(probe) = p.probe_descriptor() {
                record["probe"] = probe;
                record["device_lost"] = json!(s.device_lost);
                record["probe_complete"] = json!(s.probe_complete);
            }
            record
        }).collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn metric() -> Definition {
        serde_json::from_value(json!({"name":"stats","artifact":{"version":2,"handlers":[
         {"version":1,"hook":"delivery_id","code":[
            {"line":1,"op":{"field":[0,"index"]}},
            {"line":1,"op":{"const":[1,1]}},
            {"line":1,"op":{"const":[2,0]}},
            {"line":1,"op":{"add":["count",2,1]}},
            {"line":1,"op":{"histogram":["by",1,0]}},
            {"line":1,"op":{"emit":[0]}}]},
         {"version":1,"hook":"request_end","code":[
            {"line":1,"op":{"field":[0,"sent"]}},
            {"line":1,"op":{"const":[1,0]}},
            {"line":1,"op":{"add":["sent",1,0]}}]}
        ]},"events":{"delivery_id":{"channel":"token","fields":["ordinal"]}},
        "results":["count","by","sent"],"result_types":{"count":"counter","by":"histogram","sent":"counter"}})).unwrap()
    }
    fn width(action: &str) -> Definition {
        serde_json::from_value(
            json!({"name":"width","artifact":{"version":1,"hook":"select_verify_width",
            "code":[{"line":1,"op":{"pick":action}}]}}),
        )
        .unwrap()
    }
    fn mode(names: &[&str]) -> Publication {
        Publication {
            name: "code".into(),
            programs: names.iter().map(|s| s.to_string()).collect(),
        }
    }
    fn bind(c: &Catalog, name: &str) -> (Request, Output) {
        c.bind(Selection::Mode(name.into()), 1, MAX_BUCKETS + 1, 0.)
            .unwrap()
    }
    fn choose(request: &mut Request) -> String {
        request
            .programs()
            .select("select_verify_width", &[], "8", &["4", "8"])
            .to_string()
    }
    #[test]
    fn version_pin_survives_removal_and_operator_conflicts_are_checked_at_admission() {
        let c = Catalog::new(Default::default(), 2);
        let first = c.register(width("4")).unwrap();
        let m = c.publish(mode(&["width"])).unwrap();
        let (mut old, out) = bind(&c, "code");
        c.register(width("8")).unwrap();
        assert_eq!(choose(&mut bind(&c, "code").0), "4");
        c.publish(mode(&["width"])).unwrap();
        assert_eq!(choose(&mut bind(&c, "code").0), "8");
        let pin = m["ref"].as_str().unwrap();
        let (mut pinned, out2) = bind(&c, pin);
        assert!(Arc::ptr_eq(
            &out.instances[0].1.handlers,
            &out2.instances[0].1.handlers
        ));
        let program = first["ref"].as_str().unwrap();
        assert!(c.remove(false, program).is_err());
        c.remove(true, pin).unwrap();
        c.remove(false, program).unwrap();
        assert_eq!(choose(&mut old), "4");
        assert_eq!(choose(&mut pinned), "4");
        c.registry
            .attach(
                "operator",
                &serde_json::to_vec(&width("4").artifact).unwrap(),
                None,
            )
            .unwrap();
        assert!(c.bind(Selection::Mode("code".into()), 1, 1, 0.).is_err());
    }
    fn deliver(c: &Catalog, n: usize) -> Output {
        let (mut req, out) = bind(c, "code");
        let _binding = req.enter();
        let mut s = Session::begin();
        for i in 0..n {
            s.observe("delivery_id", &[("index", i as f64)]);
        }
        req.finish(n, false, false);
        out
    }
    #[test]
    fn private_outputs_are_independent_and_account_for_overflow() {
        let c = Catalog::new(Default::default(), 1);
        c.register(metric()).unwrap();
        c.publish(mode(&["stats"])).unwrap();
        assert!(c.register(metric()).is_err());
        let (a, b) = std::thread::scope(|scope| {
            let a = scope.spawn(|| deliver(&c, MAX_BUCKETS + 1));
            let b = scope.spawn(|| deliver(&c, 2));
            (a.join().unwrap(), b.join().unwrap())
        });
        assert_ne!(a.id, b.id);
        assert_eq!(a.drain().count(), MAX_BUCKETS);
        assert_eq!(a.drain().count(), 0);
        let r = &a.results()[0];
        assert_eq!(r["lost"], 1);
        assert_eq!(r["value"]["count"], MAX_BUCKETS + 1);
        assert_eq!(r["dropped"], 3);
        let mut events = b.drain();
        assert_eq!(events.next().unwrap()["channel"], "token");
        assert_eq!(events.next().unwrap()["value"]["ordinal"], 1.0);
        assert_eq!(
            b.results()[0]["value"],
            json!({"count":2,"sent":2,"by":{"1":{"0":1,"1":1}}})
        );
        assert_eq!(deliver(&c, 0).results()[0]["value"]["by"], json!({}));
    }
    #[test]
    fn inline_is_ephemeral_and_validates_metadata() {
        let c = Catalog::new(Default::default(), 2);
        let mut bad = metric();
        bad.events.get_mut("delivery_id").unwrap().fields.clear();
        assert!(c.register(bad).is_err());
        let mut bad = metric();
        bad.artifact["handlers"][0]["code"][2]["op"]["const"][1] = json!(2);
        assert!(c.register(bad).is_err());
        assert!(c.register(width("2")).is_err());
        let (mut req, _) = c
            .bind(
                Selection::Programs(vec![Member::Inline(width("4"))]),
                1,
                1,
                0.,
            )
            .unwrap();
        assert_eq!(choose(&mut req), "4");
        assert!(c.programs().is_empty());
        c.register(width("4")).unwrap();
        assert!(c.publish(mode(&["width", "width"])).is_err());
        let mut second = width("8");
        second.name = "other".into();
        c.register(second).unwrap();
        assert!(c.publish(mode(&["width", "other"])).is_err());
    }
}
