//! Matched activation study on public synthetic inputs. All output IDs count,
//! including an EOS ID. Keep summary serialization outside the timed region.
use anyhow::{Context, Result, ensure};
use cuda::{Qwen4Cuda, qwen4_runner::RoundStudy};
use inference_programs::{
    Registry,
    activation::{Operation, Policy, Site, Spec, Vector},
};
use serde_json::{Value, json};
use std::time::Instant;

const NAME: &str = "activation";
const FIELDS: [&str; 13] = [
    "phase",
    "site",
    "stage",
    "rows",
    "selected",
    "finite",
    "zeros",
    "nonfinite",
    "sum",
    "squares",
    "maximum",
    "layer",
    "revision",
];

fn program(spec: &Spec) -> Result<Vec<u8>> {
    let mut code: Vec<Value> = FIELDS
        .iter()
        .enumerate()
        .map(|(i, k)| json!({"line":1,"op":{"field":[i,k]}}))
        .collect();
    code.push(json!({"line":2,"op":{"emit":(0..FIELDS.len()).collect::<Vec<_>>()}}));
    Ok(serde_json::to_vec(
        &json!({"version":1,"hook":"activation_summary","activation":spec,"code":code}),
    )?)
}

fn records(reg: &Registry, active: bool) -> Result<Vec<Value>> {
    let mut result = Vec::new();
    if active {
        let page = reg.drain(NAME)?;
        ensure!(page["lost"] == 0, "activation summary lost");
        for event in page["events"].as_array().context("missing events")? {
            let row = event["values"].as_array().context("missing values")?;
            ensure!(row.len() == FIELDS.len(), "wrong activation record length");
            let obj = FIELDS
                .iter()
                .zip(row)
                .map(|(k, v)| (k.to_string(), v.clone()))
                .collect();
            let record = Value::Object(obj);
            ensure!(
                record["nonfinite"].as_f64() == Some(0.),
                "nonfinite activation {record}"
            );
            result.push(record);
        }
        ensure!(!result.is_empty(), "activation probe did not run");
    }
    Ok(result)
}

fn generate(
    r: &mut Qwen4Cuda,
    ids: &[u32],
    limit: usize,
    ordinary: bool,
) -> Result<(Vec<u32>, usize, u128, Vec<usize>)> {
    let mut study = RoundStudy {
        ordinary,
        ..Default::default()
    };
    let mut output = Vec::with_capacity(limit);
    let start = Instant::now();
    let stats = r.study_rounds(
        ids,
        limit,
        None,
        &mut |id| {
            output.push(id);
            true
        },
        &mut study,
    )?;
    let ns = start.elapsed().as_nanos();
    ensure!(
        output.len() == limit && ordinary == study.rounds.is_empty(),
        "inactive study path"
    );
    Ok((
        output,
        stats.cached_tokens,
        ns,
        study.rounds.iter().map(|round| round.width).collect(),
    ))
}

pub fn run(r: &mut Qwen4Cuda, reg: &Registry, prompt: &[u32], limit: usize) -> Result<()> {
    use Operation::*;
    let target = reg.activation_target()?;
    let head_layer = target.qsa.iter().position(|&q| q).context("no QSA layer")?;
    ensure!(
        limit > 1
            && limit
                < r.slot_ctx_cap()
                    .saturating_sub(prompt.len() + cuda::host::MAX_VERIFY_W + 2),
        "increase --ctx or reduce --iters"
    );
    // Alternating unit coordinates give the vector unit RMS at every width.
    reg.set_activation_policy(Policy {
        model: target.model.clone(),
        allow_ablation: true,
        steering: Some(Vector {
            id: "alternating".into(),
            layer: 0,
            values: (0..target.hidden)
                .map(|i| if i % 2 == 0 { 1. } else { -1. })
                .collect(),
            scales: vec![0., 1.],
        }),
    })?;
    println!(
        "ACTIVATION_INPUT {}",
        json!({"model":target.model,"prompt":prompt,"limit":limit,
        "head_layer":head_layer, "sites":["mlp_input","projected_block","qsa_head","expert","shared"],
        "phases":["prefill","decode","verify"],"stages":["before","after"]})
    );
    let steer = |scale| Steer {
        vector: "alternating".into(),
        scale,
    };
    let arms = [
        ("disabled", 0, None),
        ("read", 0, Some(Probe(Site::MlpInput))),
        ("zero", 0, Some(steer(0.))),
        ("steer", 0, Some(steer(1.))),
        ("head", head_layer, Some(ZeroHead(0))),
        ("expert", 0, Some(ZeroExpert(0))),
        ("layer", 0, Some(ZeroLayerUpdates)),
        ("restored", 0, None),
    ];
    let mut revision = None;
    let mut scores: Option<Vec<f32>> = None;
    let mut baseline: [Option<Vec<u32>>; 2] = [None, None];
    let mut failures = 0usize;
    for reverse in [false, true] {
        for i in 0..arms.len() {
            let k = if reverse && (3..=6).contains(&i) {
                9 - i
            } else {
                i
            };
            let (arm, layer, op) = &arms[k];
            let active = op.is_some();
            let control = matches!(*arm, "disabled" | "read" | "zero" | "restored");
            if let Some(operation) = op {
                let spec = Spec {
                    model: target.model.clone(),
                    layer: *layer,
                    operation: operation.clone(),
                };
                revision = Some(reg.attach(NAME, &program(&spec)?, revision)?);
            } else if let Some(old) = revision.take() {
                reg.detach(NAME, old)?;
            }
            // No reset here. Verify identity transitions on the previous DFlash checkpoint.
            let (_, transition_hit, _, _) = generate(r, prompt, limit, false)?;
            let _ = records(reg, active)?;
            if matches!(*arm, "read") {
                ensure!(
                    transition_hit == prompt.len(),
                    "observer invalidated the unedited checkpoint"
                );
            } else if *arm != "disabled" {
                ensure!(transition_hit == 0, "stale checkpoint on {arm}");
            }
            let logits = r.study_activation_logits(prompt)?;
            let diagnostics = records(reg, active)?;
            let initial = scores.get_or_insert_with(|| logits.clone());
            ensure!(logits.iter().all(|x| x.is_finite()), "invalid target score");
            let delta = initial
                .iter()
                .zip(&logits)
                .map(|(x, y)| (x - y).abs())
                .fold(0f32, f32::max);
            failures += usize::from(control && delta != 0.);
            println!(
                "ACTIVATION_SCORE {}",
                json!({"arm":arm,"reverse":reverse,"revision":revision,
                "transition_hit":transition_hit,"max_logit_delta":delta,"records":diagnostics})
            );
            for ordinary in [true, false] {
                r.reset()?;
                let mut cold = None;
                for warm in [false, true] {
                    let (ids, hit, ns, widths) = generate(r, prompt, limit, ordinary)?;
                    let events = records(reg, active)?;
                    ensure!(
                        hit == if warm { prompt.len() } else { 0 },
                        "unexpected prefix hit on {arm}"
                    );
                    let expected =
                        baseline[usize::from(ordinary)].get_or_insert_with(|| ids.clone());
                    let first = ids.iter().zip(expected.iter()).position(|(a, b)| a != b);
                    if warm {
                        ensure!(cold.as_ref() == Some(&ids), "warm token mismatch on {arm}");
                    } else {
                        cold = Some(ids.clone());
                    }
                    failures += usize::from(control && first.is_some());
                    println!(
                        "ACTIVATION_RUN {}",
                        json!({"arm":arm, "reverse":reverse,"revision":revision,
                        "ordinary":ordinary,"warm":warm,"cached":hit,"ids":ids,"first_changed":first,
                        "elapsed_ns":ns,"tokens_per_second":1e9*limit as f64/ns as f64,
                        "transfer_bytes":if active {r.activation_transfer_bytes()}else{0},
                        "graph_resets":r.activation_graph_resets(),"widths":widths,"records":events})
                    );
                }
            }
        }
    }
    ensure!(failures == 0, "{failures} activation controls disagreed");
    Ok(())
}
