use inference_programs::Registry;
use serde_json::{Value, json};

fn artifact(hook: &str, ops: Value) -> Vec<u8> {
    let code = ops
        .as_array()
        .unwrap()
        .iter()
        .map(|op| json!({"line":1,"op":op}))
        .collect::<Vec<_>>();
    serde_json::to_vec(&json!({"version":1,"hook":hook,"code":code})).unwrap()
}

fn recorder() -> Vec<u8> {
    artifact(
        "round_end",
        json!([
          {"field":[0,"position"]},{"remember":[0]},
          {"field":[1,"produced"]},{"field":[2,"callback_count"]},
          {"binary":[3,">",1,2]},{"jump_false":[3,7]},{"trigger":"partial"}
        ]),
    )
}

fn round(session: &mut inference_programs::Session, pos: usize, cut: bool) {
    session.observe(
        "round_end",
        &[
            ("position", pos as f64),
            ("produced", 1.),
            ("callback_count", if cut { 0. } else { 1. }),
        ],
    );
}

#[test]
fn capture_survives_ring_wrap_and_exposes_partial_publication() {
    let r = Registry::default();
    r.attach("p", &recorder(), None).unwrap();
    let mut s = r.snapshot();
    for i in 0..35 {
        round(&mut s, i, i == 34)
    }
    assert_eq!(r.inspect("p").unwrap()["overwritten"], 3);
    let page = r.drain("p").unwrap();
    for i in 0..32 {
        let e = &page["events"][i];
        assert_eq!(
            e["capture"],
            json!({"id":1,"reason":"partial","index":i,"length":32})
        );
        assert_eq!(e["values"][0], (i + 3) as f64);
    }
    // Leave exactly one free slot before publishing the final two rows.
    for i in 0..255 {
        round(&mut s, i, true)
    }
    round(&mut s, 255, false);
    round(&mut s, 256, true);
    let stats = r.inspect("p").unwrap();
    assert_eq!(stats["generated"], 289);
    assert_eq!(stats["queued"], 256);
    assert_eq!(stats["lost"], 1);
    let mut last = Value::Null;
    for _ in 0..8 {
        last = r.drain("p").unwrap()
    }
    assert_eq!(last["events"][31]["capture"]["length"], 2);
    assert_eq!(last["events"][31]["capture"]["index"], 0);
    assert_eq!(last["lost"], 1);
}

#[test]
fn cancel_and_replace_discard_private_history() {
    let r = Registry::default();
    let rev = r.attach("p", &recorder(), None).unwrap();
    let mut old = r.snapshot();
    round(&mut old, 42, false);
    r.attach("p", &recorder(), Some(rev)).unwrap();
    round(&mut old, 43, true);
    round(&mut r.snapshot(), 44, false); // drop before firing
    assert_eq!(r.inspect("p").unwrap()["queued"], 0);
    round(&mut r.snapshot(), 45, true);
    let p = r.drain("p").unwrap();
    assert_eq!(p["events"].as_array().unwrap().len(), 1);
    assert_eq!(p["events"][0]["values"], json!([45.]));
    assert_eq!(p["events"][0]["capture"]["id"], 1);
}

#[test]
fn verify_before_publishing() {
    let r = Registry::default();
    for (hook, ops) in [
        ("round_end", json!([{"remember":[0]}])),
        ("draft_end", json!([{"const":[0,1]},{"remember":[0]}])),
        ("before_sample", json!([{"trigger":"x"}])),
        ("round_end", json!([{"trigger":"bad reason"}])),
        ("round_end", json!([{"trigger":"a"},{"trigger":"b"}])),
        (
            "round_end",
            json!([{"const":[0,1]},{"remember":[0]},{"remember":[0]}]),
        ),
    ] {
        assert!(r.attach("p", &artifact(hook, ops), None).is_err(), "{hook}")
    }
}
