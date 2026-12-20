//! Compare mode binding with an identical invocation resubmitting its artifact.
use inference_programs::catalog::{Catalog, Member, Selection};
use serde_json::json;
use std::{hint::black_box, time::Instant};

fn main() -> anyhow::Result<()> {
    let n = std::env::args()
        .nth(1)
        .expect("provide iteration count")
        .parse::<usize>()?;
    let names = ["narrow", "wide"];
    let actions = ["4", "8"];
    let definitions = actions.map(|a| {
        json!({"name":"control","artifact":{"version":1,
        "hook":"select_verify_width","code":[{"line":1,"op":{"pick":a}}]}})
    });
    let catalog = Catalog::new(Default::default(), names.len());
    for (name, def) in names.into_iter().zip(&definitions) {
        let info = catalog.register(serde_json::from_value(def.clone())?)?;
        catalog.publish(serde_json::from_value(
            json!({"name":name,"programs":[info["ref"]]}),
        )?)?;
    }
    for arm in [
        "fixed",
        "alternate",
        "inline",
        "inline",
        "alternate",
        "fixed",
    ] {
        let start = Instant::now();
        let mut wide = 0;
        for i in 0..n {
            let j = black_box(if arm == "fixed" { 0 } else { i % 2 });
            let selection = if arm == "inline" {
                Selection::Programs(vec![Member::Inline(serde_json::from_value(
                    definitions[j].clone(),
                )?)])
            } else {
                Selection::Mode(names[j].into())
            };
            let (mut req, out) = catalog.bind(selection, 1, 16, 0.)?;
            let chosen = req
                .programs()
                .select("select_verify_width", &[], "8", &actions);
            assert_eq!(chosen, actions[j]);
            wide += usize::from(chosen == "8");
            req.finish(1, false, false);
            drop(req);
            black_box(out);
        }
        println!(
            "{arm} n={n} wide={wide} ns/invocation={:.1}",
            start.elapsed().as_nanos() as f64 / n as f64
        );
    }
    Ok(())
}
