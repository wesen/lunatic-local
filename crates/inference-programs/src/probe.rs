//! Host side of the logits observer. Only the invocation's instance owns
//! mutable statistics. A page of detail is independent of the final totals.
use super::*;

impl Program {
    pub(super) fn probe(&self) -> Option<&RowPlan> {
        self.handler("logits")?.row_plan.as_ref()
    }
}

impl Stats {
    // Reserve every device destination before request_start. Host updates
    // with dynamic keys may use only the remaining statistic budget.
    pub(super) fn reserve_probe(&mut self, plan: &RowPlan) {
        self.add(&plan.counter, 0., 0.);
        if let Some(hist) = &plan.histogram {
            for i in 0..=hist.edges.len() {
                self.add(&hist.name, i as f64, 0.);
            }
        }
    }
}

impl Session {
    pub fn publish_probe(&mut self, head: u64, details: &[(u32, f64)], lost: u64) {
        let Some((program, _)) = self.0.iter().find(|(p, _)| p.probe().is_some()) else {
            return;
        };
        let mut stats = program.stats.lock().unwrap();
        stats.calls = stats.calls.saturating_add(1);
        stats.device_lost = stats.device_lost.saturating_add(lost);
        for &(row, gap) in details {
            stats.publish(self.1, "logits", None, || {
                vec![head as f64, row.into(), gap]
            });
        }
    }

    pub fn finish_probe(&mut self, rows: u64, bins: &[u64], saturated: bool) {
        let Some((program, plan)) = self.0.iter().find_map(|(p, _)| Some((p, p.probe()?))) else {
            return;
        };
        let mut stats = program.stats.lock().unwrap();
        stats.saturated |= saturated;
        // Store counters as integers, bypassing the host interpreter's f64
        // input conversion. Slots already exist and cannot have host writers.
        stats.counts.get_mut(&plan.counter).unwrap().insert(0, rows);
        stats.probe_complete = if let Some(hist) = &plan.histogram {
            let values = stats.counts.get_mut(&hist.name).unwrap();
            for (slot, count) in values.values_mut().zip(bins) {
                *slot = *count;
            }
            bins.len() == hist.edges.len() + 1
                && bins.iter().try_fold(0u64, |n, v| n.checked_add(*v)) == Some(rows)
        } else {
            bins.is_empty()
        } && !saturated;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::catalog::{Catalog, Member, Selection};

    fn definition() -> Value {
        json!({"name":"Margins","artifact":{"version":1,"hook":"logits","code":[
            {"line":1,"op":{"rows_state":["rows",["gap",[[1070596096,0],[1072693248,0]]]]}},
            {"line":2,"op":"top2"},{"line":2,"op":"margin"},
            {"line":3,"op":{"rows_count":"rows"}},
            {"line":4,"op":{"rows_histogram":"gap"}},
            {"line":5,"op":{"rows_event":["closeChoice",[1070596096,0]]}}
        ]},"events":{"logits":{"channel":"closeChoice","fields":["head","row","gap"]}},
        "results":["rows","gap"],"result_types":{"rows":"counter","gap":"map"}})
    }

    fn register(catalog: &Catalog, value: Value) -> Result<Value> {
        catalog.register(serde_json::from_value(value)?)
    }

    fn host_bundle() -> Value {
        let mut def = definition();
        def["artifact"] = json!({"version":2,"handlers":[def["artifact"],
        {"version":1,"hook":"delivery_id","code":[
            {"line":6,"op":{"field":[0,"index"]}},
            {"line":6,"op":{"const":[1,1]}},
            {"line":6,"op":{"add":["other",0,1]}}
        ]}]});
        def
    }

    #[test]
    fn reject_mismatched_channels_destinations_and_multiple_probes() {
        let c = Catalog::new(Arc::default(), 16);
        for (path, replacement) in [
            ("/events", json!({})),
            ("/events/logits/fields", json!(["row", "gap"])),
            ("/events/logits/channel", json!("lookalike")),
            ("/result_types/gap", json!("histogram")),
            ("/results", json!(["rows"])),
            (
                "/artifact/code/0/op/rows_state/1/1/1",
                json!([1070596096, 0]),
            ),
        ] {
            let mut def = definition();
            *def.pointer_mut(path).unwrap() = replacement;
            assert!(register(&c, def).is_err(), "{path}");
        }
        let mut def = host_bundle();
        def["artifact"]["handlers"][1]["code"][2]["op"]["add"][0] = json!("gap");
        assert!(register(&c, def)
            .unwrap_err()
            .to_string()
            .contains("host write"));
        register(&c, definition()).unwrap();
        let mut def = definition();
        def["name"] = json!("Other");
        register(&c, def).unwrap();
        let mode = json!({"name":"Many","programs":["Margins","Other"]});
        assert!(c.publish(serde_json::from_value(mode).unwrap()).is_err());
    }

    #[test]
    fn publication_pins_descriptor_detail_and_final_counts_to_each_call() {
        let c = Catalog::new(Arc::default(), 16);
        let descriptor = register(&c, definition()).unwrap()["probe"].clone();
        assert_eq!(descriptor["edges"], json!([0.25, 1.]));
        let mode = json!({"name":"Scores","programs":["Margins"]});
        c.publish(serde_json::from_value(mode).unwrap()).unwrap();
        let bind = || c.bind(Selection::Mode("Scores".into()), 1, 1, 0.).unwrap();
        let (mut a, out) = bind();
        assert_ne!(register(&c, definition()).unwrap()["probe"], descriptor);
        let (_b, other) = bind();
        assert_eq!(out.probes(), [descriptor.clone()]);
        let edges = a
            .programs()
            .row_plan()
            .unwrap()
            .1
            .histogram
            .as_ref()
            .unwrap()
            .edges
            .clone();
        let mut bins = [0; 3];
        for gap in [0., 0.25, 1., 2.] {
            bins[edges.partition_point(|v| f64::from_bits(*v) <= gap)] += 1;
        }
        a.programs().publish_probe(1, &[(0, 0.)], 0);
        a.programs().publish_probe(2, &[], 0);
        a.programs().finish_probe(4, &bins, false);
        let events: Vec<_> = out.drain().collect();
        assert_eq!(events.len(), 1);
        assert_eq!(events[0]["value"], json!({"head":1., "row":0., "gap":0.}));
        assert_eq!(events[0]["revision"], descriptor["revision"]);
        assert_eq!(events[0]["channel"], "closeChoice");
        assert!(out.drain().next().is_none());
        let result = &out.results()[0];
        assert_eq!(result["value"], json!({"rows":4,"gap":{"0":1,"1":1,"2":2}}));
        assert_eq!(result["probe"], descriptor);
        assert_eq!(result["probe_complete"], true);
        assert_eq!(other.results()[0]["probe_complete"], false);
        assert_eq!(other.results()[0]["value"]["rows"], 0);
        assert!(other.drain().next().is_none());
    }

    #[test]
    fn host_and_device_losses_leave_reserved_bins_and_queue_order_intact() {
        let c = Catalog::new(Arc::default(), 16);
        let def = serde_json::from_value(host_bundle()).unwrap();
        let selection = Selection::Programs(vec![Member::Inline(def)]);
        let (mut req, out) = c.bind(selection, 1, 1, 0.).unwrap();
        let session = req.programs();
        for i in 0..MAX_BUCKETS {
            session.observe("delivery_id", &[("index", i as f64)]);
            session.publish_probe(i as u64, &[(0, 0.)], 0);
        }
        session.publish_probe(MAX_BUCKETS as u64, &[(0, 0.)], 2);
        let count = MAX_BUCKETS as u64 + 3;
        session.finish_probe(count, &[count, 0, 0], false);
        assert_eq!(out.drain().count(), MAX_BUCKETS);
        let result = &out.results()[0];
        assert_eq!(result["lost"], 1);
        assert_eq!(result["device_lost"], 2);
        assert_eq!(result["dropped"], 4); // Row counter and three reserved bins.
        assert_eq!(result["probe_complete"], true);
        assert_eq!(result["value"]["gap"]["0"], count);
    }

    #[test]
    fn incomplete_or_saturated_histograms_cannot_report_success() {
        let c = Catalog::new(Arc::default(), 16);
        for (bins, saturated) in [
            (&[0u64, 1][..], false),
            (&[0, 0, 0], false),
            (&[1, 0, 0], true),
        ] {
            let def = serde_json::from_value(definition()).unwrap();
            let selection = Selection::Programs(vec![Member::Inline(def)]);
            let (mut req, out) = c.bind(selection, 1, 1, 0.).unwrap();
            req.programs().finish_probe(1, bins, saturated);
            assert_eq!(out.results()[0]["probe_complete"], false);
            assert_eq!(out.results()[0]["saturated"], saturated);
        }
    }
}
