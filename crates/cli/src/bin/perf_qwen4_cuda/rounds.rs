//! DFlash qualification. Only synthetic, public prompts belong here.
use anyhow::{Result, ensure};
#[cfg(feature = "cuda")]
use cuda::{CudaSampleCfg, Qwen4Cuda, qwen4_runner::{Handoff, HandoffSnapshot, RoundStudy}};
use serde_json::json;

#[cfg(feature = "cuda")]
type Sampling<'a> = Option<(&'a CudaSampleCfg, u64)>;

#[cfg(feature = "cuda")]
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

#[cfg(feature = "cuda")]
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

/// A cold prompt cache per request, with warmed graphs and shortlist. DFlash
/// reset clears the attention rings but retains its dynamic vocabulary.
/// Include feature production and callback handling in elapsed time, serialize later.
#[cfg(feature = "cuda")]
pub fn panel(
    runner: &mut Qwen4Cuda,
    sampled: Option<(&CudaSampleCfg, u64)>,
    limit: usize,
    render: impl Fn(&str, &str) -> Result<Vec<u32>>,
    stop: impl Fn(u32) -> bool,
) -> Result<()> {
    use cuda::host::RoundPolicy::*;
    use std::time::Instant;
    ensure!(
        runner.sm() == cuda::runtime::Sm::Sm121a,
        "policy panel requires a Spark"
    );
    ensure!(
        limit > 1 && limit < runner.slot_ctx_cap(),
        "expected a decode budget fitting the slot"
    );
    let policies = [
        ("plain", Native),
        ("native", Native),
        ("compiled", Compiled),
        ("four", Fixed(4)),
        ("eight", Fixed(8)),
        ("twelve", Fixed(12)),
        ("sixteen", Fixed(16)),
        ("confidence", Confidence),
        ("distinct", Distinct),
        ("groups", Groups),
    ];
    let tasks = [
        (
            "code",
            "Implement a Python priority queue with stable tie breaking, cancellation by handle, and tests for every public method.",
        ),
        (
            "records",
            "Output only JSON Lines for 60 consecutive shipments. Use the pattern {\"warehouse\":\"Berlin\",\"priority\":2,\"status\":\"ready\",\"batch\":1} and increment batch by one.",
        ),
        (
            "prose",
            "Explain the annual variation in daylight at high latitudes. Include a detailed discussion of twilight and refraction.",
        ),
    ];
    let mut failures = 0;
    for (name, prompt) in tasks {
        let ids = render(prompt, "off")?;
        ensure!(
            ids.len() + limit + cuda::host::MAX_VERIFY_W + 2 < runner.slot_ctx_cap(),
            "increase --ctx"
        );
        let mut reference = None;
        // An untimed pass through every arm per prompt prevents the first
        // measured drafter from paying for novel shortlist entries alone.
        let mut native_widths = None;
        for (warm, reverse) in [(true, false), (false, false), (false, true)] {
            for j in 0..policies.len() {
                let (arm, policy) = policies[if reverse { policies.len() - 1 - j } else { j }];
                runner.reset()?;
                let mut study = RoundStudy {
                    policy,
                    ordinary: arm == "plain",
                    ..Default::default()
                };
                let mut tokens = Vec::with_capacity(limit);
                let mut times = Vec::with_capacity(limit);
                let start = Instant::now();
                let stats = runner.study_rounds(
                    &ids,
                    limit,
                    sampled,
                    &mut |t| {
                        tokens.push(t);
                        times.push(start.elapsed().as_nanos() as u64);
                        !stop(t)
                    },
                    &mut study,
                )?;
                let ns = start.elapsed().as_nanos() as u64;
                ensure!(
                    stats.cached_tokens == 0 && (study.ordinary || !study.rounds.is_empty()),
                    "inactive or cached trial"
                );
                let expected = reference.get_or_insert_with(|| tokens.clone());
                let equal = *expected == tokens;
                failures += usize::from(!equal);
                let delivered = tokens.len() - usize::from(tokens.last().is_some_and(|&t| stop(t)));
                let widths: Vec<_> = study.rounds.iter().map(|r| r.width).collect();
                let control_ns: u64 = study.rounds.iter().map(|r| r.control_ns).sum();
                if !warm && (arm == "native" || arm == "compiled") {
                    let baseline = native_widths.get_or_insert_with(|| widths.clone());
                    ensure!(
                        widths == *baseline,
                        "unstable baseline decisions for {name} / {arm}"
                    );
                }
                println!(
                    "TRIAL {}",
                    json!({"name":name,"warm":warm,"reverse":reverse,"arm":arm,"equal":equal,
                    "tokens":tokens,"delivered":delivered,"ns":ns,"at_ns":times,"widths":widths,"control_ns":control_ns,
                    "sampled":sampled.is_some(),"decode_ns":ns-times[0],"decode_tokens":delivered.saturating_sub(1)})
                );
            }
        }
    }
    ensure!(
        failures == 0,
        "{failures} trials disagreed with ordinary token IDs"
    );
    Ok(())
}

// A suffix with a missing final token is a difference even when all shared IDs match.
fn first_difference(a: &[u32], b: &[u32]) -> Option<usize> {
    a.iter()
        .zip(b)
        .position(|(x, y)| x != y)
        .or_else(|| (a.len() != b.len()).then_some(a.len().min(b.len())))
}

fn check_boundary(
    prompt: &[u32],
    visible: &[u32],
    position: usize,
    previous: [Option<u32>; 2],
    anchor: u32,
    emitted: usize,
) -> Result<()> {
    let (&next, retained) = visible
        .split_last()
        .ok_or_else(|| anyhow::anyhow!("missing anchor"))?;
    ensure!(
        position == prompt.len() + retained.len(),
        "wrong retained position"
    );
    ensure!(
        anchor == next && emitted == visible.len(),
        "wrong anchor or draw index"
    );
    let mut history = prompt.iter().chain(retained).rev().copied();
    ensure!(
        previous == [history.next(), history.next()],
        "wrong PLE history"
    );
    Ok(())
}

fn numerical_delta(a: &[f32], b: &[f32]) -> Result<serde_json::Value> {
    ensure!(a.len() == b.len(), "different state sizes");
    let mut max = 0f64;
    let mut sum = 0f64;
    let mut changed = 0usize;
    for (&x, &y) in a.iter().zip(b) {
        ensure!(x.is_finite() && y.is_finite(), "nonfinite handoff state");
        let diff = (f64::from(x) - f64::from(y)).abs();
        max = max.max(diff);
        sum += diff;
        changed += usize::from(diff != 0.);
    }
    Ok(json!({"elements":a.len(), "changed":changed, "max_abs":max,
        "mean_abs":sum / a.len().max(1) as f64}))
}

#[cfg(feature = "cuda")]
fn state_delta(a: &HandoffSnapshot, b: &HandoffSnapshot) -> Result<serde_json::Value> {
    ensure!(a.last_kv.len() == b.last_kv.len(), "KV row length changed");
    let changed = a
        .last_kv
        .iter()
        .zip(&b.last_kv)
        .filter(|(x, y)| x != y)
        .count();
    Ok(json!({
        "gdn_first_heads":numerical_delta(&a.first_heads, &b.first_heads)?,
        "convolution":numerical_delta(&a.convolution, &b.convolution)?,
        "ple":numerical_delta(&a.ple, &b.ple)?,
        "last_kv_bytes":a.last_kv.len(), "last_kv_changed_bytes":changed
    }))
}

#[cfg(feature = "cuda")]
pub fn qualify_handoff(
    runner: &mut Qwen4Cuda,
    ids: &[u32],
    sampled: (&CudaSampleCfg, u64),
    smoke: bool,
) -> Result<()> {
    // The proposal's §6.2 specifies eight ordinary steps after the handoff.
    const STEPS: usize = 8;
    const ORACLE: usize = 1 + cuda::host::MAX_VERIFY_W + STEPS;
    let budget = runner.cfg.indexer_budget;
    ensure!(budget > 3 && !ids.is_empty(), "invalid boundary prompt");
    let boundary: Vec<_> = ids.iter().copied().cycle().take(budget - 3).collect();
    let mut failures = 0;
    let mut live_cases = 0;
    let mut terminal_cases = 0;
    for sample in [None, Some(sampled)] {
        for prompt in [ids, &boundary[..]] {
            let at_boundary = prompt.len() == boundary.len();
            if smoke && (sample.is_some() || at_boundary) {
                continue;
            }
            ensure!(
                prompt.len() + ORACLE + 2 < runner.slot_ctx_cap(),
                "increase --ctx for handoff"
            );
            runner.reset()?;
            let mut plain = RoundStudy {
                ordinary: true,
                ..Default::default()
            };
            let (oracle, _) = generate(runner, prompt, ORACLE, sample, None, &mut plain)?;
            ensure!(oracle.len() == ORACLE, "truncated ordinary control");
            println!(
                "HANDOFF_INPUT {}",
                json!({"prompt":prompt,"ordinary":oracle,"sampled":sample.is_some(),
                "seed":sample.map(|(_, seed)|seed), "indexer_budget":budget})
            );
            for requested in [4, 8, 12, 16] {
                // At budget-3 the native planner clips all four requests to three rows.
                if (smoke || at_boundary) && requested != 4 {
                    continue;
                }
                let (width, _) = cuda::host::verify_span(prompt.len(), requested, budget);
                for produced in 1..=width {
                    let mut drafts = oracle[1..requested].to_vec();
                    if produced < width {
                        drafts[produced - 1] ^= 1;
                    }
                    let index = 1 + produced;
                    let max = index + STEPS;
                    let visible = &oracle[..index];
                    let mut study = RoundStudy {
                        first_drafts: drafts,
                        ..Default::default()
                    };
                    let mut trials = Vec::new();
                    runner.reset()?;
                    for entry in ["cold", "restored", "poison"] {
                        // Exercise a poisoned discarded KV row at the first possible rejection.
                        let poison = entry == "poison";
                        if poison && (produced != 1 || produced == width) {
                            continue;
                        }
                        study.handoff = Handoff::Live {
                            poison_discard: poison,
                        };
                        let (out, hit) = generate(runner, prompt, max, sample, None, &mut study)?;
                        let expected_hit = if entry == "cold" { 0 } else { prompt.len() };
                        ensure!(
                            hit == expected_hit && study.rounds.len() == 1,
                            "wrong handoff entry {entry}"
                        );
                        let r = &study.rounds[0];
                        ensure!(
                            r.forced
                                && r.width == width
                                && r.produced == produced
                                && r.retained_inputs == produced
                                && r.delivered == produced
                                && out.len() == max
                                && &out[..index] == visible,
                            "forced {entry} round disagreed with control at width={width} produced={produced}: {out:?}"
                        );
                        let state = study
                            .snapshot
                            .take()
                            .ok_or_else(|| anyhow::anyhow!("missing live snapshot"))?;
                        check_boundary(
                            prompt,
                            visible,
                            state.position,
                            state.previous,
                            state.anchor,
                            state.emitted,
                        )?;
                        ensure!(
                            r.anchor == state.anchor && r.next_position == state.position,
                            "trace disagrees with live state"
                        );
                        // A stale retained row must trip the same check used for the real run.
                        ensure!(
                            check_boundary(
                                prompt,
                                visible,
                                state.position + 1,
                                state.previous,
                                state.anchor,
                                state.emitted
                            )
                            .is_err(),
                            "extra retained row escaped detection"
                        );
                        trials.push((entry, out[index..].to_vec(), state, json!(r)));
                    }

                    // Reuse only the saved prompt. Never resume a partially delivered slot.
                    let mut reuse = RoundStudy::default();
                    for k in 0..=produced {
                        study.handoff = if k == 0 {
                            Handoff::CancelBeforeDelivery
                        } else {
                            Handoff::Normal
                        };
                        let (partial, hit) = generate(
                            runner,
                            prompt,
                            max,
                            sample,
                            (k > 0).then_some(k + 1),
                            &mut study,
                        )?;
                        ensure!(
                            hit == prompt.len()
                                && partial == visible[..k + 1]
                                && study.rounds.len() == 1
                                && study.rounds[0].delivered == k
                                && study.rounds[0].produced == produced,
                            "bad interruption at {k}/{produced}"
                        );
                        let (again, restored) =
                            generate(runner, prompt, STEPS, sample, None, &mut reuse)?;
                        ensure!(
                            restored == prompt.len() && again == oracle[..STEPS],
                            "slot reuse mismatch after {k}/{produced}: {again:?}"
                        );
                        terminal_cases += 1;
                    }

                    let mut history = prompt.to_vec();
                    history.extend_from_slice(&visible[..produced]);
                    let mut replay = |split_prompt| -> Result<_> {
                        let mut reference = RoundStudy {
                            handoff: Handoff::Fresh {
                                anchor: visible[produced],
                                emitted: index,
                                split_prompt,
                            },
                            ..Default::default()
                        };
                        let (suffix, hit) =
                            generate(runner, &history, max, sample, None, &mut reference)?;
                        ensure!(
                            hit == 0 && suffix.len() == STEPS && reference.rounds.is_empty(),
                            "fresh prefill did not yield eight ordinary steps"
                        );
                        let state = reference
                            .snapshot
                            .ok_or_else(|| anyhow::anyhow!("missing reference snapshot"))?;
                        check_boundary(
                            prompt,
                            visible,
                            state.position,
                            state.previous,
                            state.anchor,
                            state.emitted,
                        )?;
                        Ok((suffix, state))
                    };
                    let (fresh, baseline) = replay(false)?;
                    let (split, segmented) = replay(true)?;
                    let (_, cold, initial, round) = &trials[0];
                    println!(
                        "HANDOFF_CONTROL {}",
                        json!({"sampled":sample.is_some(), "trace":round,
                        "cold_vs_restored":state_delta(initial, &trials[1].2)?,
                        "cold_vs_split":state_delta(initial, &segmented)?,
                        "split_vs_fresh":state_delta(&segmented, &baseline)?,
                        "first_split_difference":first_difference(cold, &split), "split":split})
                    );
                    for (entry, live, state, trace) in trials {
                        let diff = first_difference(&live, &fresh);
                        let ordinary_diff = first_difference(&live, &oracle[index..max]);
                        let split_diff = first_difference(&live, &split);
                        failures += usize::from(
                            diff.is_some() || ordinary_diff.is_some() || split_diff.is_some(),
                        );
                        live_cases += 1;
                        let mut record = json!({"entry":entry, "sampled":sample.is_some(), "trace":trace,
                            "visible":visible, "previous":state.previous, "draw_index":index, "live":live,
                            "fresh":fresh, "first_fresh_difference":diff, "first_ordinary_difference":ordinary_diff,
                            "first_split_difference":split_diff, "corrupt_k_bytes_detected":state.corrupt_k_bytes_detected});
                        let delta = state_delta(&state, &baseline)?;
                        if let (Some(row), serde_json::Value::Object(fields)) =
                            (record.as_object_mut(), delta)
                        {
                            row.extend(fields);
                        }
                        println!("HANDOFF {record}");
                    }
                }
            }
        }
    }
    println!(
        "HANDOFF_SUMMARY {}",
        json!({"live_cases":live_cases,"terminal_cases":terminal_cases,
        "id_failures":failures, "smoke":smoke})
    );
    ensure!(failures == 0, "{failures} ordinary continuation mismatches");
    Ok(())
}

#[cfg(feature = "cuda")]
pub fn diagnose_batch(runner: &mut Qwen4Cuda, prompts: &[Vec<u32>; 2], limit: usize) -> Result<()> {
    ensure!(
        runner.num_slots() == 2 && runner.has_draft(),
        "set LUNATIC_SLOTS=2 and load DFlash2"
    );
    ensure!(
        limit > 1
            && prompts
                .iter()
                .all(|p| !p.is_empty() && limit < runner.slot_ctx_cap().saturating_sub(p.len())),
        "invalid fixed batch length"
    );
    let slots = [0usize, 1];
    let mut trials = Vec::new();
    // Repeat each arm to distinguish within-arm variation from a policy difference.
    // The generation below identifies the paired slot resets in this harness.
    for (run, spec) in [false, true, false, true].into_iter().enumerate() {
        let generation = run + 1;
        runner.reset()?;
        runner.reset_seq_slot(1)?;
        let mut anchors =
            runner.prefill_ragged_slots(&[(0, &prompts[0], None), (1, &prompts[1], None)])?;
        let mut pos = [prompts[0].len(), prompts[1].len()];
        let mut ids = [vec![anchors[0]], vec![anchors[1]]];
        let mut rows =
            slots.map(|s| vec![json!({"prefill":true,"generation":generation,"position":pos[s]})]);
        while ids.iter().any(|v| v.len() < limit) {
            ensure!(
                runner.can_batched_spec(&slots, &pos),
                "pair left speculation eligibility at {pos:?}"
            );
            let answers = if spec {
                runner.step_batched_spec_slots(&slots, &anchors, &pos)?
            } else {
                runner
                    .step_batched_slots(&slots, &anchors, &pos, &[None, None])?
                    .into_iter()
                    .map(|id| vec![id])
                    .collect()
            };
            for s in slots {
                let n = answers[s].len();
                let (width, after, ranks) = runner.study_batch_ranks(spec, s, n)?;
                ensure!(
                    after == pos[s] + n,
                    "slot {s} advanced to {after}, expected {}",
                    pos[s] + n
                );
                for (j, (&id, rank)) in answers[s].iter().zip(ranks).enumerate() {
                    if ids[s].len() < limit {
                        rows[s].push(
                            json!({"generation":generation, "slot":s, "position":pos[s]+j,
                            "input":anchors[s], "width":width,"row":j,"produced":n,"id":id,
                            "reprojected_top2":rank}),
                        );
                        ids[s].push(id);
                    }
                    // A shorter peer must never cause slot replacement. Continue
                    // the complete physical round, trimming only the saved IDs.
                    anchors[s] = id;
                }
                pos[s] = after;
            }
        }
        println!(
            "BATCH_IDS {}",
            json!({"generation":generation,"spec":spec,"slots":slots,
            "prompts":prompts,"tokens":ids,"end_positions":pos})
        );
        trials.push((ids, rows));
    }
    let mut different = 0;
    for (a, b) in [(0, 2), (1, 3), (0, 1), (2, 3)] {
        for s in slots {
            let (x, xr) = &trials[a];
            let (y, yr) = &trials[b];
            let i = first_difference(&x[s], &y[s]);
            different += usize::from(i.is_some());
            println!(
                "BATCH_COMPARE {}",
                json!({"generations":[a+1,b+1],"slot":s,
                "first_difference":i, "prefix":i.map(|j| &x[s][..j]),
                "left":i.map(|j| &xr[s][j]), "right":i.map(|j| &yr[s][j])})
            );
        }
    }
    println!(
        "BATCH_SUMMARY {}",
        json!({"different_pairs":different,"limit":limit})
    );
    ensure!(
        different == 0,
        "{different} fixed-membership comparisons disagreed"
    );
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn held_out_anchor_and_rejected_input() {
        let prompt = [10, 11];
        let visible = [12, 13, 14, 15];
        let expected = [Some(14), Some(13)];
        assert!(check_boundary(&prompt, &visible, 5, expected, 15, 4).is_ok());
        assert!(check_boundary(&prompt, &visible, 6, expected, 15, 4).is_err());
        assert!(check_boundary(&prompt, &visible, 5, [Some(15), Some(14)], 15, 4).is_err());
        assert!(check_boundary(&prompt, &visible, 5, expected, 14, 4).is_err());
        assert!(check_boundary(&prompt, &visible, 5, expected, 15, 0).is_err());
        // First mismatch retains only the initial anchor.
        assert!(check_boundary(&prompt, &visible[..2], 3, [Some(12), Some(11)], 13, 2).is_ok());
    }

    #[test]
    fn compare_per_logical_id_and_measure_state() {
        assert_eq!(first_difference(&[1, 2], &[1, 2]), None);
        assert_eq!(first_difference(&[1, 2], &[1, 3]), Some(1));
        assert_eq!(first_difference(&[1, 2], &[1]), Some(1));
        let delta = numerical_delta(&[1., 3.], &[1., 2.]).unwrap();
        assert_eq!(delta["changed"], 1);
        assert_eq!(delta["mean_abs"], 0.5);
        assert_eq!(delta["max_abs"], 1.);
        assert!(numerical_delta(&[f32::NAN], &[0.]).is_err());
        assert!(numerical_delta(&[0.], &[]).is_err());
    }
}
