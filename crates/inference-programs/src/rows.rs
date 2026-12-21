//! The linear row pipeline has an implicit, read-only input. A terminal
//! counter and optional histogram consume the same widened margin.
use super::{Instruction, LogitMap, MAX_BUCKETS, Op, Session, valid_name};
use anyhow::{Context, Result, bail, ensure};

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct RowPlan {
    pub map: LogitMap,
    pub counter: String,
    pub histogram: Option<RowHistogram>,
    pub event: Option<RowEvent>,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct RowHistogram {
    pub name: String,
    /// Binary64 bit patterns in increasing numeric order.
    pub edges: Vec<u64>,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct RowEvent {
    pub channel: String,
    /// Exclusive upper bound, encoded as a binary64 bit pattern.
    pub threshold: u64,
}

fn bits([hi, lo]: [u32; 2]) -> Result<u64> {
    let word = u64::from(hi) << 32 | u64::from(lo);
    ensure!(
        f64::from_bits(word).is_finite(),
        "expected finite margin boundary"
    );
    Ok(word)
}

impl RowPlan {
    pub(super) fn check(code: &[Instruction]) -> Result<Self> {
        let [
            Instruction {
                op: Op::RowsState(counter, bins),
                ..
            },
            rest @ ..,
        ] = code
        else {
            bail!("logits requires a device state declaration");
        };
        ensure!(valid_name(counter), "invalid device counter name");
        let split = rest
            .iter()
            .position(|i| matches!(i.op, Op::Top2))
            .context("expected top2 on a row")?;
        let map = LogitMap::check(&rest[..split])?;
        let mut tail = rest[split + 1..].iter().map(|i| &i.op);
        ensure!(
            matches!(tail.next(), Some(Op::Margin)),
            "expected margin of top2"
        );
        ensure!(
            matches!(tail.next(), Some(Op::RowsCount(dest)) if dest == counter),
            "expected declared device counter destination"
        );
        let histogram = if let Some((name, words)) = bins {
            ensure!(
                valid_name(name) && name != counter,
                "invalid device histogram name"
            );
            // Include one count for rows and one for the upper open interval.
            ensure!(
                !words.is_empty() && words.len() + 2 <= MAX_BUCKETS,
                "device statistic budget exceeded"
            );
            let edges: Vec<_> = words.iter().copied().map(bits).collect::<Result<_>>()?;
            ensure!(
                edges
                    .windows(2)
                    .all(|p| f64::from_bits(p[0]) < f64::from_bits(p[1])),
                "expected strictly increasing boundaries"
            );
            ensure!(
                matches!(tail.next(), Some(Op::RowsHistogram(dest)) if dest == name),
                "expected declared device histogram destination"
            );
            Some(RowHistogram {
                name: name.clone(),
                edges,
            })
        } else {
            None
        };
        let event = match tail.next() {
            None => None,
            Some(Op::RowsEvent(channel, word)) if valid_name(channel) => Some(RowEvent {
                channel: channel.clone(),
                threshold: bits(*word)?,
            }),
            _ => bail!("expected optional logits event"),
        };
        ensure!(
            tail.next().is_none(),
            "unexpected operation after logits event"
        );
        Ok(Self {
            map,
            counter: counter.clone(),
            histogram,
            event,
        })
    }
}

impl Session {
    pub fn row_plan(&self) -> Option<(u64, &RowPlan)> {
        self.0
            .iter()
            .find_map(|(p, _)| Some((p.revision, p.handler("logits")?.row_plan.as_ref()?)))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{LogitOp, decode};
    use serde_json::{Value, json};

    #[test]
    fn compiler_row_shapes_and_effects() -> Result<()> {
        let doc: Value = serde_json::from_str(include_str!("../tests/rows.json"))?;
        for (i, factor) in [0.5_f32, 0.25].into_iter().enumerate() {
            let mut artifact = doc["programs"][i]["artifact"].clone();
            let files = decode(&serde_json::to_vec(&artifact)?)?;
            let plan = files[0].row_plan.as_ref().unwrap();
            assert_eq!(
                plan.map.operations(),
                &[LogitOp::Multiply(factor.to_bits())]
            );
            assert_eq!(plan.counter, "rows");
            assert!(plan.histogram.is_none() && plan.event.is_none());
            artifact["code"][4]["op"]["rows_count"] = json!("other");
            assert!(decode(&serde_json::to_vec(&artifact)?).is_err());
        }
        Ok(())
    }

    #[test]
    fn illegal_shapes_and_statistics() {
        let row = json!({"version":1,"hook":"logits","code":[
            {"line":1,"op":{"rows_state":["rows",["counts",[[1070596096,0],[1072693248,0]]]]}},
            {"line":2,"op":"top2"},{"line":3,"op":"margin"},
            {"line":4,"op":{"rows_count":"rows"}},
            {"line":5,"op":{"rows_histogram":"counts"}},
            {"line":6,"op":{"rows_event":["small",[1070596096,0]]}}
        ]});
        let good = |v: &Value| decode(&serde_json::to_vec(v).unwrap()).is_ok();
        assert!(good(&row));
        for (ptr, value) in [
            ("/hook", json!("round_end")),
            ("/code/1/op", json!({"field":[0,"row"]})),
            ("/code/2/op", json!({"mul_bits":1})),
            ("/code/4/op/rows_histogram", json!("rows")),
            ("/code/0/op/rows_state/1/0", json!("rows")),
            ("/code/0/op/rows_state/1/1/0", json!([1072693248, 0])),
            ("/code/0/op/rows_state/1/1/0", json!([2146435072u32, 0])),
            ("/code/5/op/rows_event/1", json!([2146959360u32, 0])),
            (
                "/code/0/op/rows_state/1/1",
                json!((0..255).map(|i| [0, i]).collect::<Vec<_>>()),
            ),
        ] {
            let mut bad = row.clone();
            *bad.pointer_mut(ptr).unwrap() = value;
            assert!(!good(&bad), "{ptr}");
        }
    }
}
