//! GPU checks use exactly representable inputs so storage and dispatch comparisons are exact.
use super::*;
use crate::runtime::Event;
use inference_programs::application::{Profile, Vocabulary};

struct Fixture {
    ctx: Context,
    stream: Stream,
    kernels: Kernels,
}
impl Fixture {
    fn new() -> Result<Self> {
        let device = Device::get(0)?;
        let ctx = Context::primary(&device)?;
        let stream = Stream::new(&ctx, 0)?;
        let kernels = Kernels::load_auto(&ctx, device.sm()?)?;
        Ok(Self {
            ctx,
            stream,
            kernels,
        })
    }
    fn buffer<T: bytemuck::Pod>(&self, data: &[T]) -> Result<DeviceBuffer> {
        let b = DeviceBuffer::alloc(&self.ctx, size_of_val(data))?;
        b.write(0, bytemuck::cast_slice(data))?;
        Ok(b)
    }
    fn read(&self, b: &DeviceBuffer, words: usize) -> Result<Vec<u32>> {
        let mut out = vec![0; words];
        b.read(0, bytemuck::cast_slice_mut(&mut out))?;
        Ok(out)
    }
}

#[test]
#[ignore = "requires GB10"]
fn grammar_words() -> Result<()> {
    let f = Fixture::new()?;
    let tokens = [
        (0, "tr"),
        (1, "ue"),
        (31, "true"),
        (32, "false"),
        (33, "false"),
        (64, "e"),
        (63, "u"),
    ];
    let vocab = Vocabulary::new(tokens.iter().map(|&(id, s)| (id, s.as_bytes())));
    let mut work = usize::MAX;
    let p = Profile::compile(
        &vocab,
        &["true".into(), "false".into()],
        None,
        1,
        None,
        &mut work,
    )?;
    let mut count = 0;
    for limit in 1..=3 {
        let mut request = p.queue(1, limit, 0.)?;
        let cursor = request.programs().cursor().unwrap();
        let table = grammar::upload(&f.ctx, cursor, 65)?;
        let masks = HostMappedBuffer::alloc_zeroed(&f.ctx, 4 * 3 * 4)?;
        for &(a, _) in &tokens {
            for &(b, _) in &tokens {
                let previous = [999, a, b, 64];
                let mut host = [0u32; 12];
                let n = cursor.project(&previous, 65, &mut host)?;
                let gpu = grammar::project(
                    &f.kernels,
                    &f.stream,
                    cursor,
                    &table,
                    &previous,
                    masks.ptr(),
                    3,
                )?;
                f.stream.synchronize()?;
                assert_eq!(n, gpu);
                assert_eq!(bytemuck::cast_slice::<_, u32>(masks.host_slice()), host);
                count += 1;
            }
        }
    }
    println!("grammar exact live counts and bitsets {count}");
    // Real vocabulary stride, with one valid three-token continuation and
    // one dead row. The event measures the mask prepass on the GPU stream.
    let mut request = p.queue(1, 3, 0.)?;
    let cursor = request.programs().cursor().unwrap();
    let table = grammar::upload(&f.ctx, cursor, 248_320)?;
    let previous = [999, 0, 63, 64];
    let words = 248_320usize.div_ceil(32);
    let mut cpu = HostMappedBuffer::alloc_zeroed(&f.ctx, previous.len() * words * 4)?;
    let gpu = HostMappedBuffer::alloc_zeroed(&f.ctx, previous.len() * words * 4)?;
    let begin = Event::new_timed(&f.ctx)?;
    let end = Event::new_timed(&f.ctx)?;
    let mut host = vec![];
    let mut device = vec![];
    for i in 0..=31 {
        let start = std::time::Instant::now();
        let active = cursor.project(
            &previous,
            248_320,
            bytemuck::cast_slice_mut(cpu.host_slice_mut()),
        )?;
        let elapsed = start.elapsed().as_secs_f64() * 1e6;
        begin.record(&f.stream)?;
        let live = grammar::project(
            &f.kernels,
            &f.stream,
            cursor,
            &table,
            &previous,
            gpu.ptr(),
            words,
        )?;
        end.record(&f.stream)?;
        end.synchronize()?;
        assert_eq!((active, live), (3, 3));
        assert_eq!(cpu.host_slice(), gpu.host_slice());
        if i > 0 {
            host.push(elapsed);
            device.push(end.elapsed_ms(&begin)? * 1000.);
        }
    }
    host.sort_by(f64::total_cmp);
    device.sort_by(f32::total_cmp);
    println!(
        "grammar width 4 host_wall_us {} gpu_event_us {}",
        host[host.len() / 2],
        device[device.len() / 2]
    );
    Ok(())
}

#[test]
#[ignore = "requires GB10"]
fn activation_storage() -> Result<()> {
    let f = Fixture::new()?;
    let ids = f.buffer(&[2i32, 4])?;
    let vector = f.buffer(&[1f32, 1.])?;
    let records = f.buffer(&[0u64; 16])?;
    // Two rows of two values with two guard columns each.
    for (entry, op, fp32, expert) in [
        ("q4_activation", 0, 0, -1),
        ("q4_steer", 1, 0, -1),
        ("q4_zero", 2, 0, -1),
        ("q4_zero", 2, 1, 4),
        ("q4_zero", 2, 1, 3),
        ("q4_zero", 2, 1, -1),
    ] {
        let base = [1f32, 1., 9., 9.].repeat(2);
        let pack = |x: &[f32]| -> Vec<u8> {
            if fp32 == 1 {
                bytemuck::cast_slice(x).to_vec()
            } else {
                bytemuck::cast_slice(
                    &x.iter()
                        .map(|v| (v.to_bits() >> 16) as u16)
                        .collect::<Vec<_>>(),
                )
                .to_vec()
            }
        };
        let values = f.buffer(&pack(&base))?;
        records.zero()?;
        let mut args = Q4ActivationArgs {
            values: values.ptr(),
            ids: ids.ptr(),
            vector: vector.ptr(),
            records: records.ptr(),
            rows: 2,
            width: 2,
            stride: 4,
            expert,
            routes: 1,
            fp32,
            operation: op,
            scale: 1.,
        };
        unsafe {
            f.kernels.launch(
                entry,
                &LaunchConfig::new([1, 1, 1], [128, 1, 1], &f.stream),
                &mut args,
            )?;
        }
        f.stream.synchronize()?;
        let mut expected = base.clone();
        let mut selected = 0u64;
        for (row, id) in [2, 4].into_iter().enumerate() {
            if expert == -1 || id == expert {
                selected += 1;
                expected[row * 4..][..2].fill([1., 2., 0.][op as usize]);
            }
        }
        let mut data = vec![0u8; values.len()];
        values.read(0, &mut data)?;
        assert_eq!(data, pack(&expected));
        let mut got = [0u64; 16];
        records.read(0, bytemuck::cast_slice_mut(&mut got))?;
        for stage in 0..=usize::from(op != 0) {
            let x: f64 = if stage == 0 {
                1.
            } else if op == 1 {
                2.
            } else {
                0.
            };
            let n = 2 * selected;
            assert_eq!(
                &got[8 * stage..][..8],
                &[
                    2,
                    selected,
                    n,
                    if x == 0. { n } else { 0 },
                    0,
                    (n as f64 * x).to_bits(),
                    (n as f64 * x * x).to_bits(),
                    (if n > 0 { x } else { 0. }).to_bits()
                ]
            );
        }
    }
    println!("activation exact storage and summaries including untouched guards");
    Ok(())
}

#[test]
#[ignore = "requires GB10"]
fn ranking_shapes() -> Result<()> {
    let f = Fixture::new()?;
    // Real Qwen4 gate dimensions, exact dot products e/256.
    const H: usize = 2048;
    const E: usize = 256;
    let mut gate = vec![0u16; E * H];
    let mut scores = vec![0f32; E];
    for i in 0..E {
        scores[i] = i as f32 / E as f32;
        gate[i * H] = (scores[i].to_bits() >> 16) as u16;
    }
    let gate = f.buffer(&gate)?;
    let begin = Event::new_timed(&f.ctx)?;
    let end = Event::new_timed(&f.ctx)?;
    for n in [1usize, 64, 65] {
        let x = f.buffer(&vec![0x3f80u16; n * H])?;
        let logits = f.buffer(&scores.repeat(n))?;
        let ids = f.buffer(&vec![0i32; n * 8])?;
        let weights = f.buffer(&vec![0f32; n * 8])?;
        let scatter = f.buffer(&vec![0i32; n * 8])?;
        let offsets = f.buffer(&vec![0i32; E + 640])?;
        let q = f.buffer(&vec![0u8; n * H / 2])?;
        let scale = f.buffer(&vec![0u8; n * H / 16])?;
        let amax = f.buffer(&vec![0f32; n])?;
        let mut reference = None;
        for arm in ["native", "identity", "bias", "affine"] {
            let mut ranks = vec![[1f32, 0.]; E];
            if arm == "bias" || arm == "affine" {
                ranks[0][1] = 2.;
                ranks[E - 1] = if arm == "bias" {
                    [1., -scores[E - 1]]
                } else {
                    [0., 0.]
                };
            }
            let table = f.buffer(&ranks)?;
            let ptr = if arm == "native" { 0 } else { table.ptr() };
            let mut times = Vec::new();
            // Match the 31 measured intervals of the DC-024 sampler harness.
            for i in 0..=31 {
                begin.record(&f.stream)?;
                unsafe {
                    if n <= 64 {
                        let mut a = Ink2MoePrepFusedArgs {
                            x: x.ptr(),
                            gate_w: gate.ptr(),
                            bias: ptr,
                            logits_scratch: logits.ptr(),
                            out_ids: ids.ptr(),
                            out_weights: weights.ptr(),
                            dst2src: scatter.ptr(),
                            expert_offsets: offsets.ptr(),
                            x_q: q.ptr(),
                            x_scale: scale.ptr(),
                            x_amax: amax.ptr(),
                            tokens: n as i32,
                            hidden: H as i32,
                            n_experts: E as i32,
                            top_k: 8,
                            route_scale: 1.,
                            is_mxfp8: 8,
                        };
                        f.kernels.launch(
                            "ink2_moe_prep_fused",
                            &LaunchConfig::new([n as u32 + 64, 1, 1], [256, 1, 1], &f.stream),
                            &mut a,
                        )?;
                    } else {
                        let mut a = Ink2RouteArgs {
                            logits: logits.ptr(),
                            bias: ptr,
                            out_ids: ids.ptr(),
                            out_weights: weights.ptr(),
                            tokens: n as i32,
                            n_experts: E as i32,
                            top_k: 8,
                            logits_is_bf16: 2,
                            route_scale: 1.,
                            _pad: 0,
                        };
                        f.kernels.launch(
                            "ink2_route_topk8",
                            &LaunchConfig::new([n as u32, 1, 1], [256, 1, 1], &f.stream),
                            &mut a,
                        )?;
                        let mut b = Ink2MoeBuildOffsetsArgs {
                            ids: ids.ptr(),
                            dst2src: scatter.ptr(),
                            expert_offsets: offsets.ptr(),
                            total_pairs: n as i32 * 8,
                            n_experts: E as i32,
                        };
                        f.kernels.launch(
                            "ink2_moe_build_offsets",
                            &LaunchConfig::new([1, 1, 1], [256, 1, 1], &f.stream),
                            &mut b,
                        )?;
                    }
                }
                end.record(&f.stream)?;
                end.synchronize()?;
                if i > 0 {
                    times.push(end.elapsed_ms(&begin)? * 1000.);
                }
            }
            times.sort_by(f32::total_cmp);
            let got = f.read(&ids, n * 8)?;
            let weights = f.read(&weights, n * 8)?;
            let mut order = f.read(&scatter, n * 8)?;
            let off = f.read(&offsets, E + 1)?;
            let mut expected: Vec<_> = (248u32..=255).rev().collect();
            if arm == "bias" || arm == "affine" {
                expected[0] = 0;
                // ID zero ranks first, yet must receive less mass than expert 254.
                assert!(f32::from_bits(weights[0]) < f32::from_bits(weights[1]));
            }
            assert_eq!(got, expected.repeat(n));
            assert_eq!(off[E], n as u32 * 8);
            let mut all_pairs = order.clone();
            all_pairs.sort_unstable();
            assert_eq!(all_pairs, (0..n as u32 * 8).collect::<Vec<_>>());
            for e in 0..E {
                // Atomic scatter assigns a valid but unspecified order inside
                // each expert's slice. Compare the complete per-expert bijection.
                let slice = &mut order[off[e] as usize..off[e + 1] as usize];
                slice.sort_unstable();
                for &idx in slice.iter() {
                    assert_eq!(got[idx as usize], e as u32);
                }
            }
            let state = (got, weights, order, off);
            if arm == "native" || arm == "bias" {
                reference = Some(state);
            } else {
                assert_eq!(reference.as_ref(), Some(&state));
            }
            println!("rank rows {n} {arm} median_us {}", times[times.len() / 2]);
        }
    }
    Ok(())
}
