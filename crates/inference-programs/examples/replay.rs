//! Replay archived round views with the exact serving interpreter.
use inference_programs::Registry;
use serde_json::Value;
use std::io::{BufRead, stdin};

fn main() -> anyhow::Result<()> {
    let reg = Registry::default();
    reg.attach(
        "probe",
        &std::fs::read(std::env::args().nth(1).expect("artifact path"))?,
        None,
    )?;
    for line in stdin().lock().lines() {
        let line = line?;
        let Some(json) = line.strip_prefix("TRACE ") else {
            continue;
        };
        let record: Value = serde_json::from_str(json)?;
        let mut active = reg.snapshot();
        for r in record["rounds"].as_array().unwrap() {
            let view = r
                .as_object()
                .unwrap()
                .iter()
                .filter_map(|(k, v)| {
                    let name = if k == "delivered" {
                        "callback_count"
                    } else {
                        k
                    };
                    Some((name, v.as_f64().or_else(|| v.as_bool().map(f64::from))?))
                })
                .collect::<Vec<_>>();
            active.observe("round_end", &view);
        }
    }
    println!("{}", reg.inspect("probe")?);
    Ok(())
}
