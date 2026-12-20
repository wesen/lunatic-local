//! Compile against the checkout's sample.rs and Cargo-built half library.
#[allow(dead_code)]
#[path = "../../../../../../crates/model/src/sample.rs"]
mod sample;

fn main() {
    let cfg = sample::SampleCfg {
        temp: 1.0, top_k: 2, top_p: 1.0, min_p: 0.5,
    };
    let logits = [0.0, -1.0];
    let (ids, p) = sample::target_distribution(&logits, &cfg);
    assert_eq!(ids, [0]);
    assert_eq!(p, [1.0]);
    let mut ordinary = sample::Rng::new(42);
    let mut verify = ordinary.clone();
    let mut excluded = 0;
    // Same number of draws as the proposal's section 5.2 reproducer.
    for _ in 0..100_000 {
        assert_eq!(sample::sample(&logits, &cfg, &mut ordinary), 0);
        let (_, id) = sample::accept_or_resample_f32(&logits, 1, &cfg, &mut verify);
        excluded += usize::from(id == 1);
    }
    println!("ids={ids:?} p={p:?} excluded={excluded}");
}
