//! CUDA benchmark & bit-exact parity harness for Qwen4 (`Qwen4-35B-A3B`).
//!
//! Usage:
//!   ./target/release/perf_qwen4_cuda --model /path/to/Qwen4-35B-A3B-NVFP4 [--draft /path/to/Qwen4-35B-A3B-Dflash2]
//!       [--iters 128] [--ctx 32768] [--chunk 1024] [--no-draft] [--bf16] [--kv-bf16]
//!       [--sampled] [--print-ids] [--pp 4096] [--verify-parity | --verify-sampled] [--niah 65536]
//!       [--qualify-handoff [--handoff-smoke] | --diagnose-batch (LUNATIC_SLOTS=2)]
//!       [--study-policies [--panel-greedy] | --study-gaps [--gap-prompts prompts.json]]
//!       [--study-activations --iters 8]

#[cfg(feature = "cuda")]
#[path = "perf_qwen4_cuda/activations.rs"]
mod activations;

#[cfg(any(feature = "cuda", test))]
#[path = "perf_qwen4_cuda/rounds.rs"]
mod rounds;
#[cfg(feature = "cuda")]
#[path = "perf_qwen4_cuda/gaps.rs"]
mod gaps;

use anyhow::Result;
#[cfg(feature = "cuda")]
use std::path::Path;

fn main() -> Result<()> {
    #[cfg(not(feature = "cuda"))]
    {
        anyhow::bail!("perf_qwen4 requires `--features cuda` (e.g. CUDA_SM=sm_120a cargo build --release --no-default-features --features cuda --bin perf_qwen4)");
    }

    #[cfg(feature = "cuda")]
    {
        let args: Vec<String> = std::env::args().skip(1).collect();
        let flag_str = |name: &str| -> Option<String> {
            args.iter().position(|a| a == name).and_then(|i| args.get(i + 1)).cloned()
        };
        let flag_usize = |name: &str, def: usize| -> usize {
            flag_str(name).and_then(|v| v.parse().ok()).unwrap_or(def)
        };
        let has = |name: &str| args.iter().any(|a| a == name);

        let model_str = flag_str("--model").ok_or_else(|| anyhow::anyhow!("--model <dir> required"))?;
        let draft_str = flag_str("--draft");
        let iters = flag_usize("--iters", 128);
        let ctx = flag_usize("--ctx", 32768);
        let tp_size = flag_usize("--tp", 1).max(1);
        let devices_spec = flag_str("--devices");
        let def_chunk = cuda::runtime::default_prefill_chunk(
            tp_size,
            cuda::runtime::min_device_total_vram_bytes(tp_size, devices_spec.as_deref()),
        );
        let chunk = flag_usize("--chunk", def_chunk);
        let pp_len = flag_usize("--pp", 0);
        let niah_len = flag_usize("--niah", 0);
        let no_draft = has("--no-draft");
        let bf16 = has("--bf16");
        let kv_bf16 = has("--kv-bf16");
        let verify_sampled = has("--verify-sampled");
        let verify_parity = has("--verify-parity") || verify_sampled;

        let model_dir = Path::new(&model_str);
        let draft_path = draft_str.as_deref().map(Path::new);
        let tok = tokenizer::Tokenizer::from_hf_dir(model_dir)?;

        let mut opts = cuda::CudaOpts::fast(!no_draft);
        if bf16 {
            opts.disable_fp8_weights();
        }
        if kv_bf16 {
            opts.kv_fp8 = false;
        }

        enum Runner {
            Tp1(Box<cuda::Qwen4Cuda>),
            Tp2(Box<cuda::engine::Tp2Qwen4Hf>),
        }
        impl Runner {
            fn open(dir: &Path, draft: Option<&Path>, ctx: usize, chunk: usize, opts: cuda::CudaOpts, tp: usize, devs: Option<&str>) -> Result<Self> {
                if tp > 1 {
                    anyhow::ensure!(tp == 2, "perf_qwen4_cuda supports --tp 1 or --tp 2");
                    Ok(Self::Tp2(Box::new(cuda::engine::Tp2Qwen4Hf::open(dir, draft, ctx, chunk, opts, devs)?)))
                } else {
                    Ok(Self::Tp1(Box::new(cuda::Qwen4Cuda::open(dir, draft, ctx, chunk, opts)?)))
                }
            }
            fn summary(&self) -> String {
                match self {
                    Self::Tp1(r) => format!("TP=1 ({}, {:?}) | chunk={} dflash2={} dev_ple={} kv_fp8={} | VRAM={:.2} GiB",
                        r.device_name(), r.sm(), r.chunk, r.has_draft(), r.has_device_ple(), r.kv_fp8(), r.vram_used_bytes() as f64 / (1u64 << 30) as f64),
                    Self::Tp2(r) => {
                        let [v0, v1] = r.vram_used_bytes_per_rank().unwrap_or([0, 0]);
                        format!("TP=2 ({} + {}, {:?}) | dflash2={} kv_fp8={} | max_rank_VRAM={:.2} GiB",
                            r.device_names()[0], r.device_names()[1], r.transport_mode(), r.has_draft(), r.kv_fp8(), v0.max(v1) as f64 / (1u64 << 30) as f64)
                    }
                }
            }
            fn slot_ctx_cap(&self) -> usize {
                match self { Self::Tp1(r) => r.slot_ctx_cap(), Self::Tp2(r) => r.slot_ctx_cap() }
            }
            fn reset(&mut self) -> Result<()> {
                match self { Self::Tp1(r) => r.reset(), Self::Tp2(r) => r.reset() }
            }
            fn generate_stream(&mut self, ids: &[u32], max_new: usize, sample: Option<(&cuda::CudaSampleCfg, u64)>, on_tok: &mut dyn FnMut(u32) -> bool) -> Result<cuda::CudaSpecStats> {
                match self {
                    Self::Tp1(r) => r.generate_stream(ids, max_new, sample, on_tok),
                    Self::Tp2(r) => r.generate_stream(ids, max_new, sample, on_tok),
                }
            }
        }

        let t0 = std::time::Instant::now();
        let activation_study = has("--study-activations")
            .then(inference_programs::Registry::activation_study).transpose()?;
        if let Some(file)=flag_str("--program") {
            inference_programs::Registry::install_for_study(&std::fs::read(file)?)?;
        }
        let mut runner = Runner::open(model_dir, draft_path, ctx, chunk, opts, tp_size, devices_spec.as_deref())?;
        let load_s = t0.elapsed().as_secs_f64();
        println!(
            "Qwen4Cuda loaded in {:.2}s | ctx={} | {}",
            load_s,
            runner.slot_ctx_cap(),
            runner.summary(),
        );

        let render = |user: &str, effort: &str| -> Result<Vec<u32>> {
            let msgs = vec![serve::qwen4_chat::Qwen4Message {
                role: "user".into(),
                content: vec![serve::qwen4_chat::Qwen4ContentPart::Text(user.into())],
                ..Default::default()
            }];
            let (ids, _) = serve::qwen4_chat::render_qwen4_tokens(&tok, &msgs, None, None, Some(effort))?;
            Ok(ids)
        };

        let cfg = cuda::CudaSampleCfg { temp: 0.6, top_k: 20, top_p: 0.95, min_p: 0.0 };
        let sampled = (&cfg, 7632647173703958409u64);
        if let Some(reg) = activation_study {
            let Runner::Tp1(r) = &mut runner else { anyhow::bail!("activation study requires --tp 1") };
            let prompt = render("Explain stable priority queues. Include a Python implementation, cancellation by handle, insertion order, deletion of stale entries, and a short unit test for equal priorities. State the time and memory costs of every operation.", "off")?;
            return activations::run(r, &reg, &prompt, flag_usize("--iters", 8));
        }
        if has("--diagnose-batch") || has("--qualify-handoff") {
            println!("REFERENCE {}", serde_json::json!({
                "version":1, "state_version":1, "model":model_str, "draft":draft_str,
                "backend":"qwen4_cuda", "kv":if has("--kv-bf16") {"bf16"} else {"fp8"},
                "ctx":ctx, "chunk":chunk,
                "programs":inference_programs::Registry::study_programs(), "stop":"fixed count or forced callback", "sampling":{
                    "temperature":cfg.temp,"top_k":cfg.top_k,"top_p":cfg.top_p,"min_p":cfg.min_p,
                    "seed":sampled.1,"draw_index":"absolute emitted count"
                },
                "completion":"synchronize owning stream, consume once, discard terminal",
                "claim":"compare exact token IDs, report physical differences"
            }));
        }
        if has("--diagnose-batch") {
            let Runner::Tp1(r) = &mut runner else { anyhow::bail!("batch diagnostic requires --tp 1") };
            anyhow::ensure!(!has("--program"), "batch diagnostic pins both actions directly");
            let prompts = [render("List typical tree algorithms.", "none")?,
                render("List potential indexing algorithms.", "none")?];
            return rounds::diagnose_batch(r, &prompts, flag_usize("--iters", 64));
        }
        if has("--study-gaps") {
            let Runner::Tp1(r) = &mut runner else { anyhow::bail!("gap study requires --tp 1") };
            return gaps::run(r, iters, flag_str("--gap-prompts").as_deref(), render);
        }
        if has("--study-policies") {
            let Runner::Tp1(r) = &mut runner else { anyhow::bail!("policy study requires --tp 1") };
            return rounds::panel(r, (!has("--panel-greedy")).then_some(sampled), iters, render, |id| id == tok.eos() || tok.extra_stops().contains(&id));
        }
        if has("--qualify-rounds") || has("--qualify-handoff") {
            let Runner::Tp1(r) = &mut runner else { anyhow::bail!("qualification requires --tp 1") };
            let ids = render("Write a Python function that returns the squares of the first ten positive integers.", "off")?;
            if has("--qualify-handoff") {
                return rounds::qualify_handoff(r, &ids, sampled, has("--handoff-smoke"));
            }
            use cuda::host::RoundPolicy;
            let policy = match flag_str("--round-policy").as_deref().unwrap_or("native") {
                "native" => RoundPolicy::Native,
                "observe" => RoundPolicy::Observe,
                "compiled" => RoundPolicy::Compiled,
                "confidence" => RoundPolicy::Confidence,
                "distinct" => RoundPolicy::Distinct,
                "groups" => RoundPolicy::Groups,
                _ => anyhow::bail!("unknown --round-policy"),

            };
            println!("POLICY {policy:?}");
            return rounds::qualify(policy, r, &ids, sampled);
        }
        if verify_parity {
            let sample = verify_sampled.then_some(sampled);
            let mut rounds = 0;
            let prompts = [
                ("math", "What is 17 * 19? Reply with just the number.", "off"),
                ("code", "Write a clean Python LRU cache class with get and put in O(1).", "off"),
                ("prose", "Explain why the sky is blue in two short paragraphs.", "off"),
            ];
            let mut spec_outputs = Vec::new();
            for (name, p, eff) in &prompts {
                let ids = render(p, eff)?;
                runner.reset()?;
                let mut out = Vec::new();
                let st = runner.generate_stream(&ids, 64, sample, &mut |t| {
                    if t == tok.eos() || tok.extra_stops().contains(&t) {
                        return false;
                    }
                    out.push(t);
                    true
                })?;
                rounds += st.rounds;
                println!(
                    "[spec]  {name:<6}: {} tok, {:.1} tok/s (acc={}/{}, {:.2} tok/rnd)",
                    out.len(),
                    out.len() as f64 / st.verify_secs.max(1e-6),
                    st.accepted,
                    st.drafted,
                    if st.rounds > 0 { (st.accepted + st.rounds) as f64 / st.rounds as f64 } else { 1.0 }
                );
                spec_outputs.push(out);
            }
            drop(runner);

            let mut plain_opts = opts;
            plain_opts.load_mtp = false;
            let mut plain = Runner::open(model_dir, None, ctx, chunk, plain_opts, tp_size, devices_spec.as_deref())?;
            let mut exact = 0usize;
            for ((name, p, eff), spec_toks) in prompts.iter().zip(&spec_outputs) {
                let ids = render(p, eff)?;
                plain.reset()?;
                let mut out = Vec::new();
                let st = plain.generate_stream(&ids, 64, sample, &mut |t| {
                    if t == tok.eos() || tok.extra_stops().contains(&t) {
                        return false;
                    }
                    out.push(t);
                    true
                })?;
                let matched = out == *spec_toks;
                if matched {
                    exact += 1;
                }
                println!(
                    "[plain] {name:<6}: {} tok, {:.1} tok/s | parity={}",
                    out.len(),
                    out.len() as f64 / st.verify_secs.max(1e-6),
                    if matched { "EXACT" } else { "MISMATCH" }
                );
                if !matched {
                    println!("  spec : {:?}", tok.decode(spec_toks).unwrap_or_default());
                    println!("  plain: {:?}", tok.decode(&out).unwrap_or_default());
                }
            }
            println!("Parity summary: {exact}/{} exact", prompts.len());
            anyhow::ensure!(rounds > 0, "no DFlash2 rounds ran during verification");
            anyhow::ensure!(exact == prompts.len(), "DFlash2 token parity mismatch");
            return Ok(());
        }

        if pp_len > 0 {
            let base = tok.encode("Telemetry log entry: Subsystem thermal nominal at 41.2C, coolant pressure 2.4 bar, bus voltage 12.08V, CRC parity verified.\n")?;
            let mut ids = Vec::with_capacity(pp_len);
            while ids.len() < pp_len {
                let take = (pp_len - ids.len()).min(base.len());
                ids.extend_from_slice(&base[..take]);
            }
            runner.reset()?;
            let st = runner.generate_stream(&ids, 1, None, &mut |_| false)?;
            let dt = st.prefill_secs.max(1e-6);
            println!("pp{pp_len}: {:.2}s -> {:.1} tok/s", dt, pp_len as f64 / dt);
            return Ok(());
        }

        if niah_len > 0 {
            let hay = tok.encode("Telemetry log entry: Subsystem thermal nominal at 41.2C, coolant pressure 2.4 bar, bus voltage 12.08V, CRC parity verified.\n")?;
            let needle = tok.encode("\n[CALIBRATION NOTE] The secret passcode for Station Vega is 739184. Remember 739184.\n")?;
            let mut ids = tok.tokenize_segment("<|im_start|>system\nReasoning effort is set to off.<|im_end|>\n<|im_start|>user\n", true)?;
            let suffix = tok.tokenize_segment("\nQuestion: What is the secret passcode for Station Vega? Reply with just the 6-digit number.<|im_end|>\n<|im_start|>assistant\n<think></think>", true)?;
            let budget = niah_len.saturating_sub(ids.len() + needle.len() + suffix.len());
            let before = budget / 4;
            while ids.len() < before {
                let take = (before - ids.len()).min(hay.len());
                ids.extend_from_slice(&hay[..take]);
            }
            ids.extend_from_slice(&needle);
            while ids.len() + suffix.len() < niah_len {
                let take = (niah_len - suffix.len() - ids.len()).min(hay.len());
                ids.extend_from_slice(&hay[..take]);
            }
            ids.extend_from_slice(&suffix);
            runner.reset()?;
            let mut out = Vec::new();
            let st = runner.generate_stream(&ids, 32, None, &mut |t| {
                if t == tok.eos() || tok.extra_stops().contains(&t) {
                    return false;
                }
                out.push(t);
                true
            })?;
            let txt = tok.decode(&out)?;
            let pass = txt.contains("739184");
            println!(
                "NIAH {}: prefill={:.1} tok/s ({:.2}s), decode={:.1} tok/s, PASS={} | out={:?}",
                ids.len(),
                ids.len() as f64 / st.prefill_secs.max(1e-6),
                st.prefill_secs,
                out.len() as f64 / st.verify_secs.max(1e-6),
                pass,
                txt.trim()
            );
            anyhow::ensure!(pass, "NIAH failed");
            return Ok(());
        }

        // Standard decode benchmark across 3 representative workloads (code, structured JSON, prose)
        let workloads = [
            ("code", "Write a complete, well-structured Python LRU cache class with get, put, and 5 unit tests.", "off"),
            ("struct", "Generate a JSON array of 15 customer records with id, name, email, tier, and balance fields.", "off"),
            ("prose", "Write a thoughtful essay about how local AI inference changes personal computing.", "off"),
        ];
        let sample = has("--sampled").then_some(sampled);
        // Warmup CUDA graphs
        {
            let warm_ids = render("Count 1 to 10.", "off")?;
            runner.reset()?;
            let _ = runner.generate_stream(&warm_ids, 24, sample, &mut |_| true)?;
        }
        for (name, prompt, eff) in &workloads {
            let ids = render(prompt, eff)?;
            runner.reset()?;
            let mut out = Vec::new();
            let st = runner.generate_stream(&ids, iters, sample, &mut |t| {
                if t == tok.eos() || tok.extra_stops().contains(&t) {
                    return false;
                }
                out.push(t);
                true
            })?;
            let tps = out.len().saturating_sub(1) as f64 / st.verify_secs.max(1e-6);
            let mean_len = if st.rounds > 0 {
                (st.accepted + st.rounds) as f64 / st.rounds as f64
            } else {
                1.0
            };
            println!(
                "{name:<8} | n={:>3} | ttft={:>6.1} ms | decode={:>7.1} tok/s | acc={:>3}/{:<3} ({:.1}%, {:.2} tok/rnd)",
                out.len(),
                st.prefill_secs * 1e3,
                tps,
                st.accepted,
                st.drafted,
                if st.drafted > 0 { 100.0 * st.accepted as f64 / st.drafted as f64 } else { 0.0 },
                mean_len
            );
            if has("--print-ids") {
                println!("ids {name} rounds={} seconds={:.9} {out:?}", st.rounds, st.verify_secs);
            }
            let preview = tok.decode(&out[..out.len().min(32)]).unwrap_or_default();
            println!("  preview: {:?}", preview);
        }
        Ok(())
    }
}
