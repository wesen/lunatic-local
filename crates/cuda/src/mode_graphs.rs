//! The active forward pass and its most recent alternative. Executables refer
//! to buffers owned for the lifetime of one Qwen4 runner. No prompt state,
//! session, handler or program revision is retained here.
use anyhow::Result;
use inference_programs::activation::{Operation, Spec};
use inference_programs::{LogitMap, RowPlan, SamplePolicy};
use serde::Serialize;
use std::collections::HashMap;

#[derive(Clone, Copy, Debug, Hash, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub(crate) enum VerifyHead {
    Greedy,
    Sample,
    Program,
}

#[derive(Clone, Copy, Debug, Hash, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub(crate) enum Variant {
    Decode(bool),
    Verify(usize, bool, VerifyHead, bool),
}

#[derive(Clone, Default, Debug, Serialize)]
pub(crate) struct LogitStats {
    pub revision: u64,
    pub reused: bool,
    pub compile_us: u64,
    pub load_us: u64,
    // Whole verification graph, including model work. Upload ends at its fence.
    pub capture_instantiate_us: u64,
    pub upload_sync_us: u64,
    pub cubin_bytes: usize,
    pub heads: usize,
    pub rows: usize,
    pub readback_us: u64,
}

#[derive(Clone, Default, Debug, Serialize)]
pub struct ModeStats {
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(crate) logit_map: Option<LogitStats>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(crate) row_probe: Option<LogitStats>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(crate) sample_policy: Option<LogitStats>,
    pub requests: u64,
    pub switches: u64,
    pub captures: u64,
    pub replays: u64,
    pub direct: u64,
    pub evictions: u64,
    pub retired_graphs: u64,
    pub resident_configs: usize,
    pub resident_graphs: usize,
    pub free_bytes: usize,
    pub total_bytes: usize,
    pub cached_tokens: usize,
    // Request-local, bounded by the two decode and 48 verification shapes.
    // Operators can count exact recaptures offline, without retaining a history
    // of every configuration ever submitted to this server.
    captured_variants: Vec<Variant>,
}

#[derive(PartialEq)]
struct Configuration {
    // The caller fixes the context and compiler for the lifetime of the runner.
    map: Option<LogitMap>,
    rows: Option<RowPlan>,
    sampler: Option<SamplePolicy>,
    // Stable table pointer vs null, dispatch reduction, per-launch footprint.
    routes: (bool, bool, bool),
    activation: Option<Spec>,
    // The scale is passed by value. Float equality conflates +0.0 and -0.0.
    scale_bits: Option<u32>,
}

struct Entry<T, F> {
    key: Configuration,
    graphs: HashMap<Variant, T>,
    // Fields drop in declaration order. Retire all graphs before their function.
    kernel: Option<F>,
}

pub(crate) struct ModeGraphs<T, F> {
    selected: Option<Entry<T, F>>,
    previous: Option<Entry<T, F>>,
    pub stats: ModeStats,
    pub activation_resets: usize,
}

impl<T, F> ModeGraphs<T, F> {
    pub fn new() -> Self {
        Self {
            selected: None,
            previous: None,
            stats: ModeStats::default(),
            activation_resets: 0,
        }
    }

    /// Bind after route and activation selection, before graph capture. A hit
    /// returns true. A miss prepares the module without disturbing either entry.
    pub fn select(
        &mut self,
        routes: (bool, bool, bool),
        activation: Option<&Spec>,
        map: Option<&LogitMap>,
        rows: Option<&RowPlan>,
        sampler: Option<&SamplePolicy>,
        compile: impl FnOnce() -> Result<F>,
    ) -> Result<bool> {
        let key = Configuration {
            map: map.cloned(),
            rows: rows.cloned(),
            sampler: sampler.cloned(),
            routes,
            activation: activation.cloned(),
            scale_bits: activation.and_then(|spec| match &spec.operation {
                Operation::Steer { scale, .. } => Some(scale.to_bits()),
                _ => None,
            }),
        };
        self.stats.logit_map = None;
        self.stats.row_probe = None;
        self.stats.sample_policy = None;
        self.stats.requests += 1;
        self.stats.captured_variants.clear();
        if self.selected.as_ref().is_some_and(|e| e.key == key) {
            return Ok(true);
        }
        if self.previous.as_ref().is_some_and(|e| e.key == key) {
            self.stats.switches += 1;
            std::mem::swap(&mut self.selected, &mut self.previous);
            return Ok(true);
        }
        let kernel = (map.is_some() || rows.is_some() || sampler.is_some())
            .then(compile)
            .transpose()?;
        self.stats.switches += u64::from(self.selected.is_some());
        if let Some(retired) = self.previous.take() {
            self.stats.evictions += 1;
            self.stats.retired_graphs += retired.graphs.len() as u64;
            self.stats.resident_graphs -= retired.graphs.len();
            if retired.key.activation.is_some() && !retired.graphs.is_empty() {
                self.activation_resets += 1;
            }
        }
        self.previous = self.selected.replace(Entry {
            key,
            graphs: HashMap::new(),
            kernel,
        });
        self.stats.resident_configs = 1 + usize::from(self.previous.is_some());
        Ok(false)
    }

    pub fn kernel(&self) -> Option<&F> {
        self.selected.as_ref()?.kernel.as_ref()
    }

    pub fn sampler(&self) -> Option<&SamplePolicy> {
        self.selected.as_ref()?.key.sampler.as_ref()
    }

    pub fn completed_head(&mut self, rows: usize) {
        for stats in [&mut self.stats.logit_map, &mut self.stats.sample_policy].into_iter().flatten() {
            stats.heads += 1;
            stats.rows += rows;
        }
    }

    pub fn get(&self, variant: Variant) -> Option<&T> {
        self.selected.as_ref()?.graphs.get(&variant)
    }

    pub fn captured(&mut self, variant: Variant, executable: T) {
        let active = self
            .selected
            .as_mut()
            .expect("graph capture before binding");
        let replaced = active.graphs.insert(variant, executable);
        debug_assert!(replaced.is_none());
        self.stats.captures += 1;
        self.stats.resident_graphs += 1;
        self.stats.captured_variants.push(variant);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use inference_programs::activation::Site;

    const A: (bool, bool, bool) = (false, false, false);
    const B: (bool, bool, bool) = (false, true, false);
    const BIAS: (bool, bool, bool) = (true, false, false);
    const V: Variant = Variant::Verify(4, true, VerifyHead::Greedy, false);

    #[test]
    fn sample_code_distinguishes_operand_bits_and_packed_rows() -> Result<()> {
        let mut cache = ModeGraphs::<usize, usize>::new();
        let fixed = |value: f32| SamplePolicy::Fixed {
            params: [None; 4],
            edits: vec![(0, value.to_bits())],
            square: false,
        };
        let policies = [fixed(0.), fixed(-0.), fixed(0.), SamplePolicy::Packed, fixed(0.)];
        for (i, p) in policies.iter().enumerate() {
            let hit = cache.select(A, None, None, None, Some(p), || Ok(i))?;
            assert_eq!(hit, matches!(i, 2 | 4));
            assert_eq!(cache.kernel(), Some(&[0, 1, 0, 3, 0][i]));
            assert_eq!(cache.sampler(), Some(p));
        }
        Ok(())
    }

    #[test]
    fn alternation_reuses_both_shapes_and_retires_the_least_recent() {
        let mut cache = ModeGraphs::new();
        let mut ids = Vec::new();
        for (idx, config) in [A, B, A, BIAS, BIAS, BIAS, B].into_iter().enumerate() {
            cache.select(config, None, None, None, None, || Ok(())).unwrap();
            assert!(cache.stats.captured_variants.is_empty());
            if cache.get(V).is_none() {
                cache.captured(V, idx);
            }
            ids.push(*cache.get(V).unwrap());
        }
        assert_eq!(ids, [0, 1, 0, 3, 3, 3, 6]);
        let s = &cache.stats;
        assert_eq!((s.requests, s.switches, s.captures), (7, 4, 4));
        assert_eq!((s.evictions, s.retired_graphs), (2, 2));
        assert_eq!((s.resident_configs, s.resident_graphs), (2, 2));
        assert_eq!(
            serde_json::to_value(s).unwrap()["captured_variants"],
            serde_json::json!([{"verify":[4, true, "greedy", false]}])
        );
    }

    #[test]
    fn all_launch_variants_are_distinct_and_bounded() {
        let mut cache = ModeGraphs::new();
        for route in [A, B, (false, true, true)] {
            cache.select(route, None, None, None, None, || Ok(())).unwrap();
            for short in [true, false] {
                cache.captured(Variant::Decode(short), route);
                for width in [4, 8, 12, 16] {
                    for head in [VerifyHead::Greedy, VerifyHead::Sample, VerifyHead::Program] {
                        for scores in [true, false] {
                            let variant = Variant::Verify(width, short, head, scores);
                            assert!(cache.get(variant).is_none());
                            cache.captured(variant, route);
                        }
                    }
                }
            }
        }
        assert_eq!(cache.stats.resident_graphs, 100);
        assert_eq!(cache.stats.retired_graphs, 50);
        cache.select(B, None, None, None, None, || Ok(())).unwrap();
        assert_eq!(cache.get(V), Some(&B));
        cache.select(A, None, None, None, None, || Ok(())).unwrap();
        assert!(cache.get(V).is_none());
        assert_eq!(cache.stats.resident_graphs, 50);
    }

    #[test]
    fn activation_aliases_share_but_captured_values_and_sites_do_not() {
        let mut cache = ModeGraphs::new();
        let probe = |i| Operation::Probe(Site::QsaHead(i));
        let steer = |scale| Operation::Steer {
            vector: "v".into(),
            scale,
        };
        let descriptors = [
            (0, probe(0)),
            (0, probe(1)),
            (1, probe(1)),
            (1, Operation::ZeroHead(1)),
            (1, Operation::ZeroExpert(1)),
            (1, steer(1.0)),
            (1, steer(0.0)),
            (1, steer(-0.0)),
        ];
        let distinct = descriptors.len();
        for (i, (layer, operation)) in descriptors.into_iter().enumerate() {
            let spec = Spec {
                model: "runner".into(),
                layer,
                operation,
            };
            cache.select(A, Some(&spec), None, None, None, || Ok(())).unwrap();
            assert!(cache.get(V).is_none());
            cache.captured(V, i);
            cache.select(A, None, None, None, None, || Ok(())).unwrap();
            assert!(cache.get(V).is_none());
            cache
                .select(A, Some(&spec.clone()), None, None, None, || Ok(()))
                .unwrap();
            assert_eq!(cache.get(V), Some(&i));
        }
        // The last probe and the disabled configuration occupy both entries.
        assert_eq!(cache.activation_resets, distinct - 1);
    }

    #[test]
    fn logit_identity_reuse_and_retirement() -> Result<()> {
        use inference_programs::catalog::{Catalog, Selection};
        use std::{cell::RefCell, rc::Rc};
        struct Marker(u32, Rc<RefCell<Vec<u32>>>);
        impl Drop for Marker {
            fn drop(&mut self) {
                self.1.borrow_mut().push(self.0);
            }
        }
        let log = Rc::new(RefCell::new(Vec::new()));
        let catalog = Catalog::new(Default::default(), 1);
        let mut cache = ModeGraphs::<Marker, Marker>::new();
        let mut compiles = 0;
        let variant = Variant::Verify(4, true, VerifyHead::Program, false);
        // Distinct source lines and revisions. Identical operations must hit.
        for (line, (id, hit)) in [(1, false), (2, false), (1, true), (3, false), (2, false)]
            .into_iter()
            .enumerate()
        {
            let members = serde_json::from_value(serde_json::json!([{
                "name":"Map","artifact":{"version":1,"hook":"transform_logit",
                    "code":[{"line":line+1,"op":{"mul_bits":(id as f32 / 4.).to_bits()}}]}
            }]))?;
            let (mut req, _) = catalog.bind(Selection::Programs(members), 1, 1, 0.)?;
            let (_, map) = req.programs().logit_map().unwrap();
            // A and B are resident. A failed attempt at C must not retire B.
            if id == 3 {
                let err = cache
                    .select(A, None, Some(map), None, None, || anyhow::bail!("compile failed"))
                    .unwrap_err();
                assert_eq!(err.to_string(), "compile failed");
                assert_eq!(cache.stats.evictions, 0);
                assert!(log.borrow().is_empty());
                assert_eq!(cache.get(variant).unwrap().0, 11);
            }
            let reused = cache.select(A, None, Some(map), None, None, || {
                compiles += 1;
                Ok(Marker(id, log.clone()))
            })?;
            assert_eq!(reused, hit);
            assert_eq!(cache.kernel().unwrap().0, id);
            assert_eq!(cache.get(variant).is_some(), hit);
            if !hit {
                cache.captured(variant, Marker(id + 10, log.clone()));
            }
            assert_eq!(cache.get(variant).unwrap().0, id + 10);
        }
        assert_eq!(compiles, 4);
        assert_eq!(*log.borrow(), [12, 2, 11, 1]);
        cache.stats.logit_map = Some(LogitStats::default());
        cache.completed_head(4);
        assert_eq!(cache.stats.logit_map.as_ref().unwrap().rows, 4);
        cache.select(A, None, None, None, None, || unreachable!())?;
        assert!(cache.kernel().is_none() && cache.stats.logit_map.is_none());
        Ok(())
    }

    #[test]
    fn row_configuration_includes_effects_and_ignores_revision() -> Result<()> {
        use inference_programs::{
            RowEvent, RowHistogram,
            catalog::{Catalog, Selection},
        };
        let doc: serde_json::Value =
            serde_json::from_str(include_str!("../../inference-programs/tests/rows.json"))?;
        let catalog = Catalog::new(Default::default(), 2);
        let mut cache = ModeGraphs::<u64, u64>::new();
        for (revision, (index, hit)) in [(0, false), (1, false), (0, true)].into_iter().enumerate()
        {
            let members = serde_json::from_value(serde_json::json!([doc["programs"][index]]))?;
            let (mut req, _) = catalog.bind(Selection::Programs(members), 1, 1, 0.)?;
            let (_, plan) = req.programs().row_plan().unwrap();
            let revision = revision as u64;
            assert_eq!(
                cache.select(A, None, None, Some(plan), None, || Ok(revision))?,
                hit
            );
            if hit {
                assert_eq!(cache.get(V), Some(&0));
                let mut changed = plan.clone();
                changed.histogram = Some(RowHistogram {
                    name: "gap".into(),
                    edges: vec![1f64.to_bits()],
                });
                assert!(!cache.select(A, None, None, Some(&changed), None, || Ok(revision))?);
                changed.event = Some(RowEvent {
                    channel: "small".into(),
                    threshold: 1f64.to_bits(),
                });
                assert!(!cache.select(A, None, None, Some(&changed), None, || Ok(revision))?);
                assert!(cache.get(V).is_none());
            } else {
                cache.captured(V, revision);
            }
        }
        Ok(())
    }
}
