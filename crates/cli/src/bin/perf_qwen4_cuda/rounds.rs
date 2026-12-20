//! Single-slot DFlash qualification. Only synthetic, public prompts belong here.
use anyhow::{Result, ensure};
use cuda::{CudaSampleCfg, Qwen4Cuda, qwen4_runner::RoundStudy};
use serde_json::json;

type Sampling<'a> = Option<(&'a CudaSampleCfg, u64)>;

fn generate(
    runner: &mut Qwen4Cuda,
    ids: &[u32],
    max: usize,
    sample: Sampling<'_>,
    stop: Option<usize>,
    study: &mut RoundStudy,
) -> Result<(Vec<u32>, usize)> {
    let mut out = Vec::new();
    let stats = runner.study_rounds(
        ids,
        max,
        sample,
        &mut |t| {
            out.push(t);
            Some(out.len()) != stop
        },
        study,
    )?;
    Ok((out, stats.cached_tokens))
}

pub fn qualify(
    policy: cuda::host::RoundPolicy,
    runner: &mut Qwen4Cuda,
    ids: &[u32],
    sampled: (&CudaSampleCfg, u64),
) -> Result<()> {
    let budget = runner.cfg.indexer_budget;
    ensure!(
        budget > 3 && runner.slot_ctx_cap() > budget + cuda::host::MAX_VERIFY_W + 18,
        "increase --ctx to fit the indexer transition"
    );
    // Three rows before the transition exercise the uncaptured launch, then the long graph.
    let transition: Vec<_> = ids.iter().copied().cycle().take(budget - 3).collect();
    let mut checked = 0;
    for sample in [None, Some(sampled)] {
        for prompt in [ids, &transition[..]] {
            runner.reset()?;
            // Anchor, widest possible round, and one output from the next round.
            let mut plain = RoundStudy {
                ordinary: true,
                ..Default::default()
            };
            let (oracle, _) = generate(runner, prompt, 18, sample, None, &mut plain)?;
            ensure!(oracle.len() == 18, "ordinary replay truncated");
            runner.reset()?;
            let mut study = RoundStudy {
                policy,
                ..Default::default()
            };
            let (cold, hit) = generate(runner, prompt, 18, sample, None, &mut study)?;
            ensure!(
                hit == 0 && cold == oracle && !study.rounds.is_empty(),
                "cold parity at {}: {:?} vs {:?}",
                prompt.len(),
                cold,
                oracle
            );
            println!(
                "TRACE {}",
                json!({"sampled":sample.is_some(),"baseline":true,"rounds":study.rounds})
            );
            for width in [4, 8, 12, 16] {
                let (actual, _) = cuda::host::verify_span(prompt.len(), width, budget);
                // Stop inside a fully matching block, including its final bonus.
                // Then reject at every draft index and consume one following round.
                for mismatch in [false, true] {
                    let count = if mismatch { actual - 1 } else { actual };
                    for j in 1..=count {
                        study.first_drafts = oracle[1..width].to_vec();
                        if mismatch {
                            study.first_drafts[j - 1] ^= 1;
                        }
                        let limit = 1 + j + usize::from(mismatch);
                        let stop = (!mismatch).then_some(limit);
                        let (out, hit) = generate(
                            runner,
                            prompt,
                            if mismatch { limit } else { 18 },
                            sample,
                            stop,
                            &mut study,
                        )?;
                        let r = study
                            .rounds
                            .first()
                            .ok_or_else(|| anyhow::anyhow!("missing forced round"))?;
                        println!(
                            "TRACE {}",
                            json!({"sampled":sample.is_some(),"mismatch":mismatch,"j":j,
                            "cached":hit,"rounds":study.rounds})
                        );
                        ensure!(
                            out == oracle[..limit]
                                && hit == prompt.len()
                                && r.width == actual
                                && r.delivered == j
                                && r.produced == if mismatch { j } else { actual }
                                && r.anchor == oracle[r.produced],
                            "failed width={width} j={j} mismatch={mismatch} hit={hit} output={out:?} oracle={oracle:?}"
                        );
                        if mismatch {
                            ensure!(
                                study.rounds.len() == 2
                                    && study.rounds[1].position == r.next_position,
                                "missing continuation after rejection"
                            );
                        }
                        // Live speculative state is terminal. Re-enter through the saved
                        // prompt, exercising an unmodified proposal after the forced run.
                        study.first_drafts.clear();
                        let (again, restored) =
                            generate(runner, prompt, limit, sample, None, &mut study)?;
                        ensure!(
                            restored == prompt.len() && again == oracle[..limit],
                            "checkpoint replay mismatch"
                        );
                        checked += 1;
                    }
                }
            }
            // An appended request can reuse only the complete prompt chunks.
            let mut appended = prompt.to_vec();
            appended.extend_from_slice(&oracle[..2]);
            let (warm, hit) = generate(runner, &appended, 8, sample, None, &mut study)?;
            runner.reset()?;
            let (fresh, reset_hit) = generate(runner, &appended, 8, sample, None, &mut study)?;
            ensure!(
                hit == prompt.len() / runner.chunk * runner.chunk
                    && reset_hit == 0
                    && warm == fresh,
                "append/reset parity: hit={hit} reset={reset_hit}, {warm:?} vs {fresh:?}"
            );
            println!(
                "APPEND prompt={} cached={hit} sampled={}",
                prompt.len(),
                sample.is_some()
            );
        }
    }
    println!("QUALIFIED {checked} forced cases");
    Ok(())
}
