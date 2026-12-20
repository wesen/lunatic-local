use super::*;
use crate::{
    params::Ink2VocabRedArgs,
    runtime::{Device, DeviceBuffer, Graph},
};
use inference_programs::{
    SamplePlan,
    catalog::{Catalog, Selection},
};
use serde_json::Value;

fn from_compiler() -> Result<Vec<LogitMap>> {
    let doc: Value = serde_json::from_str(include_str!(
        "../../../inference-programs/tests/logits.json"
    ))?;
    let catalog = Catalog::new(Default::default(), 2);
    let mut maps = Vec::new();
    for def in doc["programs"].as_array().unwrap() {
        let members = serde_json::from_value(serde_json::json!([def]))?;
        let (mut request, _) = catalog.bind(Selection::Programs(members), 1, 1, 0.)?;
        maps.push(request.programs().logit_map().unwrap().1.clone());
    }
    Ok(maps)
}

#[test]
fn projection_size_and_source() -> Result<()> {
    assert_eq!(
        require_nvrtc(false).unwrap_err().to_string(),
        "transform_logit requires NVRTC"
    );
    assert!(LogitMapArgs::checked(0, 4, 1, 2).is_err());
    assert!(LogitMapArgs::checked(0, 4, 0, 1).is_err());
    assert!(LogitMapArgs::checked(0, 4, usize::MAX, 2).is_err());
    let maps = from_compiler()?;
    let src = emit(&maps[0])?;
    println!("{}", src.to_str()?);
    assert!(src.to_str()?.contains("__uint_as_float(0x3f000000u)"));
    assert_ne!(src, emit(&maps[1])?);
    Ok(())
}

#[test]
#[ignore = "requires a CUDA device and NVRTC"]
fn gb10_direct_capture_and_sampler() -> Result<()> {
    let device = Device::get(0)?;
    let ctx = Context::primary(&device)?;
    let stream = Stream::new(&ctx, 0)?;
    let kernels = Kernels::load_auto(&ctx, device.sm()?)?;
    let err = cubin(c"broken source", device.sm()?.cc_num()).unwrap_err();
    assert!(err.to_string().contains("map_logit.cu"), "{err}");
    let compiled = from_compiler()?
        .iter()
        .map(|map| LogitKernel::compile(&ctx, map))
        .collect::<Result<Vec<_>>>()?;
    let inputs = [
        -10.,
        -8.,
        -4.,
        -3.,
        -1.,
        -0.,
        0.,
        1.,
        3.,
        4.,
        8.,
        10.,
        f32::from_bits(1),
        -f32::MIN_POSITIVE,
        f32::MAX,
    ];
    let mut checked = 0;
    for rows in [1, 2, 4, 8, 12, 16] {
        for vocab in [255, 256, 257] {
            let n = rows * vocab;
            let scores = DeviceBuffer::alloc(&ctx, (n + 2) * 4)?;
            let mut args = LogitMapArgs::checked(scores.ptr() + 4, n * 4, rows, vocab)?;
            let mut before = vec![123f32; n + 2];
            for (i, x) in before[1..=n].iter_mut().enumerate() {
                *x = inputs[i % inputs.len()];
            }
            let mut graphs = Vec::new();
            for k in &compiled {
                let cap = Graph::begin_capture_relaxed(&stream)?;
                unsafe {
                    k.launch(&kernels, &stream, &mut args)?;
                }
                graphs.push(cap.end()?.instantiate(0)?);
            }
            for (id, scale) in [(0, 0.5f32), (1, 0.25), (0, 0.5)] {
                let mut expected = before.clone();
                for x in &mut expected[1..=n] {
                    *x = (*x * scale).clamp(-2., 2.);
                }
                for replay in [false, true] {
                    scores.write(0, bytemuck::cast_slice(&before))?;
                    if replay {
                        graphs[id].launch(&stream)?;
                    } else {
                        unsafe {
                            compiled[id].launch(&kernels, &stream, &mut args)?;
                        }
                    }
                    stream.synchronize()?;
                    let mut actual = vec![0u32; n + 2];
                    scores.read(0, bytemuck::cast_slice_mut(&mut actual))?;
                    assert_eq!(
                        actual,
                        bytemuck::cast_slice::<_, u32>(&expected),
                        "{rows}x{vocab}, map {id}, replay {replay}"
                    );
                    checked += n;
                }
            }
        }
    }
    println!("logit words matched {checked}, guards intact");
    sampler(&ctx, &kernels, &stream, &compiled[0])
}

// Compare a programmed draw against the same sampler with precomputed inputs.
// The four rows exercise a mask, grammar, empty support and a seeded draw.
fn sampler(ctx: &Context, kernels: &Kernels, stream: &Stream, kernel: &LogitKernel) -> Result<()> {
    let alloc = |data: &[u8]| -> Result<_> {
        let buf = DeviceBuffer::alloc(ctx, data.len())?;
        buf.write(0, data)?;
        Ok(buf)
    };
    let raw = [-6f32, 1., 3., 8.].repeat(4);
    let expected: Vec<_> = raw.iter().map(|x| (x * 0.5).clamp(-2., 2.)).collect();
    let scores = alloc(bytemuck::cast_slice(&raw))?;
    let mut args = LogitMapArgs::checked(scores.ptr(), scores.len(), 4, 4)?;
    let mut rows = vec![0f32; 4 * SamplePlan::STRIDE];
    for (i, row) in rows.chunks_exact_mut(SamplePlan::STRIDE).enumerate() {
        SamplePlan {
            params: [if i == 3 { 0.8 } else { 0. }, 1., 0., 0.],
            edits: vec![(0, 1.), (2, f32::NEG_INFINITY)],
            square: false,
        }
        .pack(row);
    }
    let plans = alloc(bytemuck::cast_slice(&rows))?;
    let header = [4u32, 0, 0, 0, 0, 15, 7, 4, 15];
    let mask = alloc(bytemuck::cast_slice(&header))?;
    let out = alloc(&[0u8; 16])?;
    let seeds = alloc(bytemuck::cast_slice(&[1u64, 2, 3, 4]))?;
    let mut sa = Ink2VocabRedArgs {
        logits: scores.ptr(),
        part_vals: plans.ptr(),
        part_idxs: mask.ptr(),
        out_tok: out.ptr(),
        rng_ptr: seeds.ptr(),
        rows: 4,
        vocab_size: 4,
        unpadded_vocab: 4,
        num_parts: SamplePlan::STRIDE as i32,
        ..Default::default()
    };
    let sample = |sa: &mut Ink2VocabRedArgs| unsafe {
        kernels.launch(
            "q4_program_sample",
            &LaunchConfig::new([4, 1, 1], [256, 1, 1], stream),
            sa,
        )
    };
    let mut baseline = None;
    for run in ["control", "direct", "graph"] {
        scores.write(
            0,
            bytemuck::cast_slice(if run == "control" { &expected } else { &raw }),
        )?;
        mask.write(0, bytemuck::cast_slice(&header))?;
        let cap = (run == "graph")
            .then(|| Graph::begin_capture_relaxed(stream))
            .transpose()?;
        if run != "control" {
            unsafe {
                kernel.launch(kernels, stream, &mut args)?;
            }
        }
        sample(&mut sa)?;
        let graph = cap.map(|c| c.end()?.instantiate(0)).transpose()?;
        if let Some(g) = &graph {
            g.launch(stream)?;
        }
        stream.synchronize()?;
        let mut ids = [0u32; 4];
        let mut errors = [0u32; 4];
        out.read(0, bytemuck::cast_slice_mut(&mut ids))?;
        mask.read(4, bytemuck::cast_slice_mut(&mut errors))?;
        assert_eq!(&ids[..2], &[3, 1]);
        assert_eq!(errors, [0, 0, 1, 0]);
        assert_eq!(ids, *baseline.get_or_insert(ids));
        println!("{run} ids={ids:?} errors={errors:?}");
    }
    Ok(())
}

/// Isolated GB10 measurements at the Qwen4 checkpoint's vocabulary size.
/// Run with --test-threads=1 and --nocapture on an otherwise idle device.
#[test]
#[ignore = "requires a CUDA device and NVRTC"]
fn gb10_map_intervals() -> Result<()> {
    use crate::runtime::Event;

    let device = Device::get(0)?;
    let ctx = Context::primary(&device)?;
    let stream = Stream::new(&ctx, 0)?;
    let kernels = Kernels::load_auto(&ctx, device.sm()?)?;
    let kernel = LogitKernel::compile(&ctx, &from_compiler()?[0])?;
    let begin = Event::new_timed(&ctx)?;
    let end = Event::new_timed(&ctx)?;
    let vocab = 248_320;
    for rows in [1, 4, 8, 12, 16] {
        let input = vec![3f32; rows * vocab];
        let buf = DeviceBuffer::alloc(&ctx, input.len() * 4)?;
        let mut a = LogitMapArgs::checked(buf.ptr(), buf.len(), rows, vocab)?;
        let cap = Graph::begin_capture_relaxed(&stream)?;
        unsafe {
            kernel.launch(&kernels, &stream, &mut a)?;
        }
        let exec = cap.end()?.instantiate(0)?;
        for graph in [false, true] {
            // One untimed warmup, then 31 values for an exact median and
            // non-overlapping lower/upper groups of 15 observations.
            let mut us = Vec::new();
            for i in 0..=31 {
                buf.write(0, bytemuck::cast_slice(&input))?;
                begin.record(&stream)?;
                if graph {
                    exec.launch(&stream)?;
                } else {
                    unsafe {
                        kernel.launch(&kernels, &stream, &mut a)?;
                    }
                }
                end.record(&stream)?;
                end.synchronize()?;
                if i != 0 {
                    us.push(end.elapsed_ms(&begin)? * 1000.);
                }
            }
            let mut first = [0f32];
            buf.read(0, bytemuck::cast_slice_mut(&mut first))?;
            assert_eq!(first, [1.5]);
            println!("rows={rows} vocab={vocab} graph={graph} us={us:?}");
        }
    }
    Ok(())
}
