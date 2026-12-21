use super::*;
use crate::{
    logit_jit::LogitKernel,
    runtime::{Device, Event, Graph},
};
use inference_programs::{
    LogitOp, RowEvent, RowHistogram,
    catalog::{Catalog, Selection},
};
use serde_json::{Value, json};

// Parse the real specializations through admission. Removing the pure stage
// gives an identity row with the same state layout for staged comparisons.
fn plans() -> Result<Vec<RowPlan>> {
    let doc: Value = serde_json::from_str(include_str!(
        "../../../../inference-programs/tests/rows.json"
    ))?;
    let catalog = Catalog::new(Default::default(), 2);
    let mut defs = doc["programs"].as_array().unwrap().clone();
    let mut raw = defs[0].clone();
    raw["artifact"]["code"].as_array_mut().unwrap().remove(1);
    defs.push(raw);
    let mut plans = Vec::new();
    for def in defs {
        let members = serde_json::from_value(json!([def]))?;
        let (mut request, _) = catalog.bind(Selection::Programs(members), 1, 1, 0.)?;
        plans.push(request.programs().row_plan().unwrap().1.clone());
    }
    Ok(plans)
}

#[test]
fn generated_constants_and_effects() -> Result<()> {
    let mut p = plans()?.remove(0);
    let plain = emit(&p)?;
    assert!(plain.to_str()?.contains("0x3f000000u"));
    assert!(!plain.to_str()?.contains("edges["));
    p.histogram = Some(RowHistogram {
        name: "data_is_not_source".into(),
        edges: vec![0.25f64.to_bits(), 1f64.to_bits()],
    });
    p.event = Some(RowEvent {
        channel: "data_is_not_source".into(),
        threshold: 0.25f64.to_bits(),
    });
    let src = emit(&p)?;
    assert!(src.to_str()?.contains("0x3fd0000000000000ULL"));
    assert!(!src.to_str()?.contains("data_is_not_source"));
    Ok(())
}

fn expected(row: &[f32], plan: &RowPlan) -> (u32, u32, f64) {
    let mut sorted: Vec<_> = row
        .iter()
        .copied()
        .enumerate()
        .map(|(i, mut x)| {
            for op in plan.map.operations() {
                x = match *op {
                    LogitOp::Multiply(bits) => x * f32::from_bits(bits),
                    LogitOp::Clamp(lo, hi) => x.clamp(f32::from_bits(lo), f32::from_bits(hi)),
                };
            }
            (i as u32, x)
        })
        .collect();
    sorted.sort_unstable_by(|a, b| b.1.partial_cmp(&a.1).unwrap().then(a.0.cmp(&b.0)));
    let [(i, a), (j, b)] = [sorted[0], sorted[1]];
    (i, j, f64::from(a) - f64::from(b))
}

#[test]
#[ignore = "requires CUDA and NVRTC"]
fn gb10_order_guards_and_resets() -> Result<()> {
    let device = Device::get(0)?;
    let ctx = Context::primary(&device)?;
    let stream = Stream::new(&ctx, 0)?;
    let kernels = Kernels::load_auto(&ctx, device.sm()?)?;
    let storage = RowStorage::new(&ctx)?;
    let mut plans = plans()?;
    for p in &mut plans {
        p.histogram = Some(RowHistogram {
            name: "h".into(),
            edges: vec![0.25f64.to_bits(), 1f64.to_bits()],
        });
        p.event = Some(RowEvent {
            channel: "detail".into(),
            threshold: 0.25f64.to_bits(),
        });
    }
    let compiled = plans
        .iter()
        .map(|p| RowKernel::compile(&ctx, p))
        .collect::<Result<Vec<_>>>()?;
    let mut checked = 0;
    let mut words = 0;
    for rows in [1, 4, 8, 12, 16, MAX_VERIFY_W] {
        for vocab in [2, 255, 256, 257, 248_320] {
            let n = rows * vocab;
            let buf = DeviceBuffer::alloc(&ctx, (n + 2) * size_of::<f32>())?;
            let args = LogitMapArgs::checked(buf.ptr() + 4, n * 4, rows, vocab)?;
            let mut graphs = Vec::new();
            for k in &compiled {
                let cap = Graph::begin_capture_relaxed(&stream)?;
                unsafe {
                    k.launch(&kernels, &stream, args, &storage)?;
                }
                graphs.push(cap.end()?.instantiate(0)?);
            }
            for id in [0, 1, 0, 2] {
                storage.clear(&stream)?;
                let mut totals = [0u64; 5];
                // Empty detail immediately after a completely full page, then
                // a mixed batch. Only the invocation reset clears counters.
                for (pass, replay) in [false, true, true].into_iter().enumerate() {
                    let mut guarded = vec![93f32; n + 2];
                    for (j, row) in guarded[1..=n].chunks_exact_mut(vocab).enumerate() {
                        row.fill(-f32::MAX);
                        match (pass, j) {
                            (0, _) => row.fill(-1.),
                            (1, _) => row[vocab - 1] = f32::MAX,
                            (_, 0) => {
                                row[0] = -0.;
                                row[1] = 0.;
                            }
                            (_, 1) => {
                                row[0] = 0.;
                                row[vocab - 1] = 0.25;
                            }
                            (_, 2) => {
                                row[0] = 0.;
                                row[vocab - 1] = 1.;
                            }
                            (_, 3) => {
                                row[0] = 0.;
                                row[vocab - 1] = f32::from_bits(1);
                            }
                            _ => {
                                for (i, x) in row.iter_mut().enumerate() {
                                    *x = ((i + j) % 7) as f32 - 3.;
                                }
                            }
                        }
                    }
                    buf.write(0, bytemuck::cast_slice(&guarded))?;
                    storage.summaries.write(0, &[0xa5; MAX_VERIFY_W * 16])?;
                    if replay {
                        graphs[id].launch(&stream)?;
                    } else {
                        unsafe {
                            compiled[id].launch(&kernels, &stream, args, &storage)?;
                        }
                    }
                    stream.synchronize()?;
                    let mut after = vec![0u32; n + 2];
                    buf.read(0, bytemuck::cast_slice_mut(&mut after))?;
                    ensure!(
                        bytemuck::cast_slice::<_, u32>(&guarded) == after,
                        "score or guard changed"
                    );
                    words += n + 2;
                    let mut slots = [[0u64; 2]; MAX_VERIFY_W];
                    storage
                        .summaries
                        .read(0, bytemuck::cast_slice_mut(&mut slots))?;
                    assert!(
                        bytemuck::cast_slice::<_, u8>(&slots[rows..])
                            .iter()
                            .all(|&b| b == 0xa5)
                    );
                    let mut details = vec![];
                    for (j, row) in guarded[1..=n].chunks_exact(vocab).enumerate() {
                        let (first, second, gap) = expected(row, &plans[id]);
                        assert_eq!(
                            slots[j],
                            [gap.to_bits(), u64::from(first) | (u64::from(second) << 32)],
                            "rows={rows} vocab={vocab} row={j} plan={id} pass={pass}"
                        );
                        totals[0] += 1;
                        totals[if gap < 0.25 {
                            2
                        } else if gap < 1. {
                            3
                        } else {
                            4
                        }] += 1;
                        if gap < 0.25 {
                            details.push((j as u32, gap));
                        }
                        checked += 1;
                    }
                    assert_eq!(storage.details(rows)?, details);
                    assert_eq!(storage.totals(3)?, totals);
                }
            }
        }
    }
    println!("row summaries matched={checked} score and guard words matched={words}");
    Ok(())
}

#[test]
#[ignore = "requires CUDA and NVRTC"]
fn gb10_fused_and_materialized_intervals() -> Result<()> {
    let device = Device::get(0)?;
    let ctx = Context::primary(&device)?;
    let stream = Stream::new(&ctx, 0)?;
    let kernels = Kernels::load_auto(&ctx, device.sm()?)?;
    let plans = plans()?;
    let map = LogitKernel::compile(&ctx, &plans[0].map)?;
    let fused = RowKernel::compile(&ctx, &plans[0])?;
    let raw = RowKernel::compile(&ctx, &plans[2])?;
    let begin = Event::new_timed(&ctx)?;
    let end = Event::new_timed(&ctx)?;
    let storage = RowStorage::new(&ctx)?;
    let vocab = 248_320;
    for rows in [1, 4, 8, 12, 16, MAX_VERIFY_W] {
        let input: Vec<f32> = (0..rows * vocab).map(|i| (i % vocab) as f32).collect();
        let buf = DeviceBuffer::alloc(&ctx, input.len() * 4)?;
        let args = LogitMapArgs::checked(buf.ptr(), buf.len(), rows, vocab)?;
        let run = |staged: bool| -> Result<()> {
            // Private scratch is refreshed outside the measured interval.
            // The separate map may overwrite it. Both arms must produce
            // identical summaries and counts.
            let mut a = args;
            unsafe {
                if staged {
                    map.launch(&kernels, &stream, &mut a)?;
                }
                let k = if staged { &raw } else { &fused };
                k.launch(&kernels, &stream, a, &storage)
            }
        };
        let mut graphs = vec![];
        for staged in [false, true] {
            let cap = Graph::begin_capture_relaxed(&stream)?;
            run(staged)?;
            graphs.push(cap.end()?.instantiate(0)?);
        }
        for replay in [false, true] {
            storage.clear(&stream)?;
            let mut data = [Vec::new(), Vec::new()];
            // Same sample count as DC-024 for the exact median, with one
            // excluded warm-up per arm. Alternate the arm order in each pair.
            for i in 0..=31 {
                for staged in [i % 2 == 0, i % 2 != 0] {
                    buf.write(0, bytemuck::cast_slice(&input))?;
                    begin.record(&stream)?;
                    if replay {
                        graphs[staged as usize].launch(&stream)?;
                    } else {
                        run(staged)?;
                    }
                    end.record(&stream)?;
                    end.synchronize()?;
                    if i != 0 {
                        data[staged as usize].push(end.elapsed_ms(&begin)? * 1000.);
                    }
                    let mut slots = vec![[0u64; 2]; rows];
                    storage
                        .summaries
                        .read(0, bytemuck::cast_slice_mut(&mut slots))?;
                    for slot in slots {
                        assert_eq!(
                            slot,
                            [
                                0.5f64.to_bits(),
                                (vocab - 1) as u64 | (((vocab - 2) as u64) << 32)
                            ]
                        );
                    }
                }
            }
            assert_eq!(storage.totals(0)?, [(rows * 2 * 32) as u64, 0]);
            println!(
                "intervals {}",
                json!({"rows":rows,"vocab":vocab,"replay":replay,
                "fused_us":data[0],"staged_us":data[1]})
            );
        }
    }
    Ok(())
}

// Useful on a build host with NVRTC and no free device. Exercise both the
// minimal descriptor and the maximum number of comparisons accepted by the
// bucket budget on the target SM 12.1.
#[test]
#[ignore = "requires NVRTC with SM 12.1 code generation"]
fn gb10_compile_without_device() -> Result<()> {
    let mut plan = plans()?.remove(0);
    for edges in [0, MAX_BUCKETS - 2] {
        if edges != 0 {
            plan.histogram = Some(RowHistogram {
                name: "gap".into(),
                edges: (0..edges).map(|x| (x as f64).to_bits()).collect(),
            });
            plan.event = Some(RowEvent {
                channel: "ties".into(),
                threshold: f64::MAX.to_bits(),
            });
        }
        let image = crate::logit_jit::cubin(&emit(&plan)?, 121)?;
        println!("edges={edges} image_bytes={}", image.len());
    }
    Ok(())
}

#[test]
#[ignore = "requires CUDA and NVRTC"]
fn gb10_last_counter_saturation_and_reset() -> Result<()> {
    let device = Device::get(0)?;
    let ctx = Context::primary(&device)?;
    let stream = Stream::new(&ctx, 0)?;
    let kernels = Kernels::load_auto(&ctx, device.sm()?)?;
    let mut plan = plans()?.pop().unwrap();
    let edges = MAX_BUCKETS - 2;
    plan.histogram = Some(RowHistogram {
        name: "gap".into(),
        edges: (1..=edges).map(|x| (x as f64).to_bits()).collect(),
    });
    let kernel = RowKernel::compile(&ctx, &plan)?;
    let storage = RowStorage::new(&ctx)?;
    let input = [0f32, edges as f32].repeat(MAX_VERIFY_W + 1);
    let scores = DeviceBuffer::alloc(&ctx, input.len() * size_of::<f32>())?;
    scores.write(0, bytemuck::cast_slice(&input))?;
    let launch = |rows, vocab| -> Result<()> {
        let args = LogitMapArgs::checked(scores.ptr(), scores.len(), rows, vocab)?;
        unsafe {
            kernel.launch(&kernels, &stream, args, &storage)?;
        }
        stream.synchronize()
    };
    assert!(launch(1, 1).is_err());
    assert!(launch(MAX_VERIFY_W + 1, 2).is_err());
    let mut expected = vec![0u64; MAX_BUCKETS + 1];
    // A margin equal to the final edge increments the last physical slot.
    // Preload the limit so one row exercises actual saturating updates.
    expected[0] = u64::MAX;
    expected[MAX_BUCKETS] = u64::MAX;
    storage.state.write(0, bytemuck::cast_slice(&expected))?;
    launch(1, 2)?;
    expected[1] = 1;
    assert_eq!(storage.totals(edges + 1)?, expected);
    storage.clear(&stream)?;
    launch(MAX_VERIFY_W, 2)?;
    expected[0] = MAX_VERIFY_W as u64;
    expected[1] = 0;
    expected[MAX_BUCKETS] = MAX_VERIFY_W as u64;
    assert_eq!(storage.totals(edges + 1)?, expected);
    Ok(())
}
