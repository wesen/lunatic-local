//! Compare feedback.ts with the same resolved-history rule in host Rust.
//! Input is the DC-001 qualification log. No GPU or model needed.
use anyhow::{Result, ensure};
use inference_programs::Registry;
use serde_json::Value;
use std::{
    collections::BTreeMap,
    io::{BufRead, stdin},
    time::Instant,
};

fn main() -> Result<()> {
    let bytes = std::fs::read(std::env::args().nth(1).expect("feedback.json"))?;
    let mut requests = vec![];
    for row in stdin().lock().lines() {
        let line = row?;
        let Some(trace) = line.strip_prefix("TRACE ") else {
            continue;
        };
        let trace: Value = serde_json::from_str(trace)?;
        let mut rounds = vec![];
        for r in trace["rounds"].as_array().unwrap() {
            if r["forced"] == true {
                continue;
            }
            rounds.push((
                r["requested"].to_string(),
                r["matched"].as_u64().unwrap(),
                r["width"].as_u64().unwrap(),
                r["elapsed_us"].as_u64().unwrap(),
            ));
        }
        if !rounds.is_empty() {
            requests.push(rounds);
        }
    }
    let count = requests.iter().map(Vec::len).sum::<usize>();
    ensure!(count > 0, "empty replay");
    for vm in [false, true] {
        let reg = Registry::default();
        reg.attach("p", &bytes, None)?;
        let mut choices = vec![];
        let mut histogram = BTreeMap::new();
        let start = Instant::now();
        for rounds in &requests {
            let mut last = None;
            let mut session = vm.then(|| reg.snapshot());
            for (native, matched, width, elapsed) in rounds {
                let selected = if let Some(s) = session.as_mut() {
                    let choice =
                        s.select("select_verify_width", &[], native, &["4", "8", "12", "16"]);
                    s.observe(
                        "round_end",
                        &[
                            ("matched", *matched as f64),
                            ("width", *width as f64),
                            ("elapsed_us", *elapsed as f64),
                        ],
                    );
                    choice
                } else {
                    *histogram.entry((*width, *elapsed)).or_insert(0u64) += 1;
                    if last == Some(0) { "4" } else { native }
                };
                choices.push(selected);
                last = Some(*matched);
            }
        }
        let ns = start.elapsed().as_nanos() / count as u128;
        let mut i = 0;
        for rounds in &requests {
            for (j, row) in rounds.iter().enumerate() {
                let expected = if j > 0 && rounds[j - 1].1 == 0 {
                    "4"
                } else {
                    &row.0
                };
                ensure!(choices[i] == expected, "wrong choice at {i}");
                i += 1;
            }
        }
        let stats = reg.inspect("p")?;
        let dropped = stats["dropped"].as_u64().unwrap();
        if vm {
            let mut recorded = 0;
            let mut reference = BTreeMap::new();
            for (_, _, width, us) in requests.iter().flatten() {
                *reference.entry((width, us)).or_insert(0u64) += 1;
            }
            for ((w, t), n) in reference {
                if let Some(value) =
                    stats["counts"][format!("latency[{w}]")][t.to_string()].as_u64()
                {
                    ensure!(value == n, "wrong latency bucket");
                    recorded += value;
                }
            }
            ensure!(recorded + dropped == count as u64, "missing latency values");
        } else {
            ensure!(
                histogram.values().sum::<u64>() == count as u64,
                "bad histogram"
            );
        }
        println!(
            "vm={vm} requests={} verified={count} four={} ns_per_pair={ns} dropped={dropped}",
            requests.len(),
            choices.iter().filter(|&&a| a == "4").count()
        );
    }
    Ok(())
}
