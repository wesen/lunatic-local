//! One GPU, native model. Compile as an integration test in a disposable checkout.
use anyhow::Result;
use cuda::InklingCuda;
use std::path::Path;

fn next(runner: &mut InklingCuda, last: u32, n: usize) -> Result<Vec<u32>> {
    let mut token = last;
    let mut out = vec![];
    for _ in 0..n {
        token = runner.step_m1(token, runner.pos())?;
        out.push(token);
    }
    Ok(out)
}

#[test]
fn verify_consumed_prefix_and_continue() -> Result<()> {
    let model = Path::new("/home/manuel/data/inkling/models/Inkling-2-Mini");
    let mut runner = InklingCuda::open(model, 32768, 4096, true)?;
    assert!(runner.has_mtp());
    let mut problems = 0;
    // Cross 256, the local attention window, a draft context window and a chunk boundary.
    // A final prefix exceeds two chunks. Use the public harness's repeating prefill sequence.
    for len in [45,248,1019,2041,4093,8193] {
        let ids: Vec<u32> = (0..len).map(|i| 371 + (i%100) as u32).collect();
        runner.reset()?;
        let anchor = runner.prefill(&ids, false)?;
        // 24 = three full width-eight commits or eight partial commits of length three.
        let mut truth = vec![anchor];
        truth.extend(next(&mut runner,anchor,24)?);
        // Four subsequent steps exercise all taps of the native length-four convolutions.
        let after = next(&mut runner,truth[24],4)?;
        println!("len={len} plain={truth:?} continuation={after:?}");
        for corruption in [Some(0),Some(3),Some(1),None] {
            runner.reset()?;
            let (actual, stats) = if let Some(every) = corruption {
                runner.generate_scripted_bs8_for_test(&ids, truth.len(), &truth, every)?
            } else {
                runner.generate_stream(&ids,truth.len(),None,&mut |_| true)?
            };
            let position = runner.pos();
            let more = next(&mut runner,*actual.last().unwrap(),4)?;
            let pass = position == len + truth.len()-1 && actual==truth && more==after;
            println!("len={len} corruption={corruption:?} pass={pass} pos={position} rounds={} accept={}/{} actual={actual:?} continuation={more:?}",stats.rounds,stats.accepted,stats.drafted);
            problems += usize::from(!pass);
        }
    }
    assert_eq!(problems,0);
    Ok(())
}
