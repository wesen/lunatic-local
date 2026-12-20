//! Negative control for expert cost. Compare the endpoints of Qwen35Cuda::verify_batch
//! at a fixed prefix, using the same serially generated greedy input on every pass.
//! cargo run --release -p cuda --features cuda --example dense_verify -- model.gguf questions.jsonl schedule.json

#[cfg(not(feature = "cuda"))]
fn main() {
    eprintln!("dense_verify requires --features cuda");
}

#[cfg(feature = "cuda")]
fn main() -> anyhow::Result<()> {
    use anyhow::{ensure, Context};
    use cuda::{
        qwen35::{Qwen35Cuda, Qwen35CudaConfig},
        runtime::{self, Device},
    };
    use serde_json::{json, Value};
    use std::{fs, path::PathBuf, time::Instant};
    let mut args = std::env::args_os().skip(1);
    let model = PathBuf::from(args.next().context("expected model.gguf")?);
    let questions = fs::read_to_string(args.next().context("expected questions.jsonl")?)?
        .lines()
        .map(serde_json::from_str::<Value>)
        .collect::<Result<Vec<_>, _>>()?;
    let schedule: Value =
        serde_json::from_slice(&fs::read(args.next().context("expected schedule.json")?)?)?;
    let g = gguf::Gguf::open(&model)?;
    ensure!(
        Qwen35CudaConfig::from_gguf(&g)?.routed.is_none(),
        "need a dense target"
    );
    let sc = sidecar::Sidecar::open(&model.with_extension("qsc"))?;
    let tokenizer = tokenizer::Tokenizer::from_gguf(&g)?;
    runtime::init()?;
    // Match the DC-011 serving context and prefill chunk.
    let mut runner = Qwen35Cuda::open_on_device(Device::get(0)?, &g, &sc, 4096, 512, false)?;
    for family in schedule["families"]
        .as_array()
        .context("missing families")?
    {
        let id = &family["test"];
        let question = questions
            .iter()
            .find(|q| q["question_id"] == *id)
            .context("missing test question")?;
        let prompt = tokenizer.encode(
            question["turns"][0]
                .as_str()
                .context("missing first turn")?,
        )?;
        runner.reset()?;
        let mut ids = vec![runner.prefill(&prompt, false)?];
        for row in 0..4 {
            ids.push(runner.step_m1(ids[row], prompt.len() + row)?);
        }
        // Prime both graph slots, capture both, then measure both orders.
        for (phase, widths) in [
            ("warm", [2, 4]),
            ("capture", [4, 2]),
            ("forward", [2, 4]),
            ("reverse", [4, 2]),
        ] {
            for width in widths {
                runner.reset()?;
                ensure!(
                    runner.prefill(&prompt, false)? == ids[0],
                    "unstable first token"
                );
                let start = Instant::now();
                let actual = runner.verify_batch(&ids[..width], prompt.len())?;
                let ns = start.elapsed().as_nanos();
                println!(
                    "{}",
                    json!({"id":id,"position":prompt.len(),"phase":phase,"width":width,
                    "ns":ns,"serial":ids,"actual":actual,"equal":actual == ids[1..=width]})
                );
            }
        }
    }
    Ok(())
}
