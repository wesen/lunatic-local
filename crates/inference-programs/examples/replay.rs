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
            let mut view = r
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
            if active.wants("select_verify_width") && !r["forced"].as_bool().unwrap_or(false) {
                anyhow::ensure!(
                    !active.reads("select_verify_width", &["confidence", "groups", "distinct"]),
                    "archived rows do not include confidence scores"
                );
                let pos = r["position"].as_u64().unwrap();
                let expected = r["requested"].to_string();
                let available = r["available"].as_u64().unwrap();
                let widths = ["4", "8", "12", "16"];
                view.push(("budget", 2048.0));
                let selected = active.select(
                    "select_verify_width",
                    &view,
                    &expected,
                    &widths[..(available / 4) as usize],
                );
                let width = selected.parse::<u64>()?;
                let actual = if pos < 2048 {
                    width.min(2048 - pos)
                } else {
                    width
                };
                anyhow::ensure!(
                    selected == expected && actual == r["width"] && (pos < 2048) == r["short_ctx"],
                    "plan mismatch at {pos}"
                );
            }
            active.observe("round_end", &view);
        }
    }
    println!("{}", reg.inspect("probe")?);
    Ok(())
}
