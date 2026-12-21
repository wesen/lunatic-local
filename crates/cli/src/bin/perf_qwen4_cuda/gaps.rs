//! Repeat identical decisions with and without ordered CUDA markers.
use anyhow::{Result, ensure};
use cuda::{Qwen4Cuda, host::RoundPolicy, qwen4_runner::RoundStudy};
use serde_json::json;
use std::time::Instant;

pub fn run(
    runner: &mut Qwen4Cuda,
    limit: usize,
    prompt_file: Option<&str>,
    render: impl Fn(&str, &str) -> Result<Vec<u32>>,
) -> Result<()> {
    ensure!(
        limit > 2 && limit < runner.slot_ctx_cap(),
        "gap study needs a decode interval within one slot"
    );
    let controls = [
        (
            "code",
            "Write a Python function for a stable priority queue and provide tests.",
            RoundPolicy::Native,
        ),
        (
            "records",
            "Write consecutive JSON records for shipments from Berlin numbered from one through one hundred.",
            RoundPolicy::Compiled,
        ),
        (
            "prose",
            "Explain the seasonal variation in the length of daylight and the duration of twilight.",
            RoundPolicy::Confidence,
        ),
    ];
    // A paired panel uses the same rendered first turn at both widths.
    // Give each schedule its own cold pass, prime and marker controls.
    let prompts: Vec<(String, String)>;
    let cases = if let Some(path) = prompt_file {
        prompts = serde_json::from_slice(&std::fs::read(path)?)?;
        ensure!(!prompts.is_empty(), "empty gap panel");
        prompts
            .iter()
            .flat_map(|(name, text)| {
                [RoundPolicy::Native, RoundPolicy::Fixed(4)]
                    .map(|policy| (name.as_str(), text.as_str(), policy))
            })
            .collect()
    } else {
        controls.to_vec()
    };
    let mut generation = 0;
    let mut markers = Some(runner.round_timeline(limit)?);
    for (name, text, policy) in cases {
        let prompt = render(text, "none")?;
        ensure!(
            prompt.len() + limit + cuda::host::MAX_VERIFY_W + 2 < runner.slot_ctx_cap(),
            "gap workload exceeds slot"
        );
        runner.reset()?;

        // One cold pass captures the actual shape set. Reverse the order of
        // the marker pair to expose drift. Cancel at the first callback of the
        // first verified block (the preceding output is the prefill draw).
        for (phase, timed, cancel) in [
            ("cold", true, false),
            ("prime", true, false),
            ("forward", false, false),
            ("forward", true, false),
            ("reverse", true, false),
            ("reverse", false, false),
            ("cancel", true, true),
        ] {
            generation += 1;
            let mut study = RoundStudy {
                policy,
                rounds: Vec::with_capacity(limit),
                ..Default::default()
            };
            if timed {
                study.timeline = markers.take();
            }
            let mut tokens = Vec::with_capacity(limit);
            let mut at = Vec::with_capacity(limit);
            let t = Instant::now();
            let stats = runner.study_rounds(
                &prompt,
                limit,
                None,
                &mut |id| {
                    tokens.push(id);
                    at.push(t.elapsed().as_nanos() as u64);
                    !cancel || tokens.len() < 2
                },
                &mut study,
            )?;
            let ns = t.elapsed().as_nanos() as u64;
            ensure!(
                !study.rounds.is_empty()
                    && stats.cached_tokens == if phase == "cold" { 0 } else { prompt.len() },
                "bad timing entry"
            );
            let widths: Vec<_> = study.rounds.iter().map(|r| r.width).collect();
            // Compare all IDs and effective widths in the reducer. Keep failures
            // visible, including the transition from cold to primed shortlist.
            ensure!(
                if cancel {
                    tokens.len() == 2 && widths.len() == 1
                } else {
                    tokens.len() == limit
                },
                "bad delivery"
            );
            let timing = study.timeline.as_mut().map(|m| m.read()).transpose()?;
            ensure!(
                timing.is_none_or(|v| v.len() == widths.len()),
                "marker count mismatch"
            );
            println!(
                "GAPS {}",
                json!({"version":1,"generation":generation,"case":name,"phase":phase,
                "policy":format!("{policy:?}"),"features":policy.needs_confidence(),"head":"greedy",
                "prompt":prompt,"cached":stats.cached_tokens,"tokens":tokens,"at_ns":at,"ns":ns,
                "decode_ns":ns-at[0],"verify_s":stats.verify_secs,"rounds":study.rounds,"timing":timing})
            );
            if timed {
                markers = study.timeline.take();
            }
        }
    }
    Ok(())
}
