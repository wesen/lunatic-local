//! The active forward pass and its most recent alternative. Executables refer
//! to buffers owned for the lifetime of one Qwen4 runner. No prompt state,
//! session, handler or program revision is retained here.
use inference_programs::activation::{Operation, Spec};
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
pub struct ModeStats {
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
    // Stable table pointer vs null, dispatch reduction, per-launch footprint.
    routes: (bool, bool, bool),
    activation: Option<Spec>,
    // The scale is passed by value. Float equality conflates +0.0 and -0.0.
    scale_bits: Option<u32>,
}

struct Entry<T> {
    key: Configuration,
    graphs: HashMap<Variant, T>,
}

pub(crate) struct ModeGraphs<T> {
    selected: Option<Entry<T>>,
    previous: Option<Entry<T>>,
    pub stats: ModeStats,
    pub activation_resets: usize,
}

impl<T> ModeGraphs<T> {
    pub fn new() -> Self {
        Self {
            selected: None,
            previous: None,
            stats: ModeStats::default(),
            activation_resets: 0,
        }
    }

    /// Call once after both route and activation bindings succeed.
    pub fn select(&mut self, routes: (bool, bool, bool), activation: Option<&Spec>) {
        let key = Configuration {
            routes,
            activation: activation.cloned(),
            scale_bits: activation.and_then(|spec| match &spec.operation {
                Operation::Steer { scale, .. } => Some(scale.to_bits()),
                _ => None,
            }),
        };
        self.stats.requests += 1;
        self.stats.captured_variants.clear();
        if self.selected.as_ref().is_some_and(|e| e.key == key) {
            return;
        }
        if self.selected.is_some() {
            self.stats.switches += 1;
        }
        if self.previous.as_ref().is_some_and(|e| e.key == key) {
            std::mem::swap(&mut self.selected, &mut self.previous);
            return;
        }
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
        });
        self.stats.resident_configs = 1 + usize::from(self.previous.is_some());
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
    fn alternation_reuses_both_shapes_and_retires_the_least_recent() {
        let mut cache = ModeGraphs::new();
        let mut ids = Vec::new();
        for (idx, config) in [A, B, A, BIAS, BIAS, BIAS, B].into_iter().enumerate() {
            cache.select(config, None);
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
            cache.select(route, None);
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
        cache.select(B, None);
        assert_eq!(cache.get(V), Some(&B));
        cache.select(A, None);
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
            cache.select(A, Some(&spec));
            assert!(cache.get(V).is_none());
            cache.captured(V, i);
            cache.select(A, None);
            assert!(cache.get(V).is_none());
            cache.select(A, Some(&spec.clone()));
            assert_eq!(cache.get(V), Some(&i));
        }
        // The last probe and the disabled configuration occupy both entries.
        assert_eq!(cache.activation_resets, distinct - 1);
    }
}
