use inference_programs::Registry;
use serde_json::json;

fn program(ops: serde_json::Value) -> Vec<u8> {
    let code = ops
        .as_array()
        .unwrap()
        .iter()
        .map(|op| json!({"line":1,"op":op}))
        .collect::<Vec<_>>();
    serde_json::to_vec(&json!({"version":1,"hook":"round_end","code":code})).unwrap()
}
#[test]
fn untrusted_artifacts() {
    let registry = Registry::default();
    for ops in [
        json!([{"field":[0,"secret"]}]),
        json!([{"const":[32,0]}]),
        json!([{"jump":0}]),
        json!([{"jump":2}]),
        json!([{"add":["bad",0,1]}]),
        json!([{"const":[0,1]},{"jump_false":[0,2]}]),
        json!([{"const":[0,1]},{"binary":[1,">",0,0]},{"jump_false":[1,4]},{"const":[2,1]},{"add":["bad",2,0]}]),
        json!([{"unknown":true}]),
    ] {
        assert!(registry.attach("p", &program(ops), None).is_err());
    }
    assert!(registry.attach("p", &vec![0; 65537], None).is_err());
    assert_eq!(registry.list(), json!([]));
}
#[test]
fn replacement_is_request_scoped() {
    let reg = Registry::default();
    let op = program(json!([{"field":[0,"width"]},{"const":[1,1]},{"add":["n",0,1]}]));
    let rev = reg.attach("p", &op, None).unwrap();
    let mut earlier = reg.snapshot();
    let new = reg.attach("p", &op, Some(rev)).unwrap();
    earlier.observe("round_end", &[("width", 3.0)]);
    assert_eq!(reg.inspect("p").unwrap()["calls"], 0);
    reg.snapshot().observe("round_end", &[("width", 4.0)]);
    assert_eq!(reg.inspect("p").unwrap()["counts"], json!({"n":{"4":1}}));
    assert!(reg.detach("p", rev).is_err());
    reg.detach("p", new).unwrap();
    assert!(!reg.snapshot().wants("round_end"));
}
#[test]
fn bounded_cardinality() {
    let reg = Registry::default();
    reg.attach(
        "p",
        &program(json!([{"field":[0,"position"]},{"const":[1,1]},{"add":["n",0,1]}])),
        None,
    )
    .unwrap();
    let mut s = reg.snapshot();
    for i in 0..300 {
        s.observe("round_end", &[("position", i as f64)])
    }
    assert_eq!(reg.inspect("p").unwrap()["dropped"], 44);
}

#[test]
fn pressure_preserves_counts() {
    let r = Registry::default();
    r.attach(
        "s",
        &program(
            json!([{"field":[0,"width"]},{"const":[1,1]},{"histogram":["width",1,0]},{"emit":[0]}]),
        ),
        None,
    )
    .unwrap();
    let mut q = r.snapshot();
    for _ in 0..303 {
        q.observe("round_end", &[("width", 4.)]);
    }
    let v = r.inspect("s").unwrap();
    assert_eq!(v["counts"]["width[1]"]["4"], 303);
    assert_eq!(v["lost"], 47);
    let mut seen = 0;
    loop {
        let page = r.drain("s").unwrap();
        let rows = page["events"].as_array().unwrap();
        if rows.is_empty() {
            break;
        }
        for row in rows {
            seen += 1;
            assert_eq!(row["sequence"], seen);
        }
    }
    assert_eq!(seen, 256);
}

#[test]
fn menu_and_shadow() {
    for (hook, choice, native) in [
        ("select_verify_width", "16", "4"),
        ("select_proposer", "burst", "mtp"),
        ("select_batch", "spec", "plain"),
    ] {
        for shadow in [true, false] {
            let reg = Registry::default();
            let code = json!({"version":1,"hook":hook,"shadow":shadow,"code":[{"line":1,"op":{"pick":choice}}]});
            let bytes = serde_json::to_vec(&code).unwrap();
            reg.attach("policy", &bytes, None).unwrap();
            let mut s = reg.snapshot();
            assert_eq!(s.select(hook, &[], native, &[native]), native);
            assert_eq!(
                s.select(hook, &[], native, &[native, choice]),
                if shadow { native } else { choice }
            );
            assert_eq!(reg.attach("second", &bytes, None).is_ok(), shadow);
        }
    }
}

#[test]
fn sampling_recomputes_hypothetical_prefixes() {
    let reg = Registry::default();
    let attach = |ops| {
        let mut body: serde_json::Value = serde_json::from_slice(&program(ops)).unwrap();
        body["hook"] = json!("before_sample");
        reg.attach("target", &serde_json::to_vec(&body).unwrap(), None)
    };
    assert!(attach(json!([{"const":[0,1]},{"store":["state",0]}])).is_err());
    assert!(attach(json!([{"const":[0,1]},{"emit":[0]}])).is_err());
    attach(json!([{"field":[0,"previous_id"]},{"edit":["mask",0,0]}])).unwrap();
    let mut s = reg.snapshot();
    let cfg = [1., 1., 0., 2.];
    for prev in [0, 1, 0] {
        let plan = s.sample_plan(1, prev, cfg, 2).unwrap();
        assert_eq!(plan.edits, [(prev, f32::NEG_INFINITY)]);
        let mut row = [0.; inference_programs::SamplePlan::STRIDE];
        plan.pack(&mut row);
        assert_eq!(row[5..8], [1., prev as f32, f32::NEG_INFINITY]);
    }
    assert!(s.sample_plan(1, 2, cfg, 2).is_err());
    assert!(s.sample_plan(1, 0, cfg, 1).is_err());
}

#[test]
fn routing_revisions_and_capabilities() {
    let reg = Registry::default();
    let route = |action: &str, id: u32| {
        let mut body: serde_json::Value = serde_json::from_slice(&program(json!([
            {"const":[0,id]},{"field":[1,"layer"]},{"edit":[action,0,1]}
        ])))
        .unwrap();
        body["hook"] = json!("before_route");
        serde_json::to_vec(&body).unwrap()
    };
    assert!(reg.attach("route", &route("mask", 0), None).is_err());
    let rev = reg.attach("route", &route("bias", 0), None).unwrap();
    let mut pinned = reg.snapshot();
    assert!(reg.attach("other", &route("bias", 1), None).is_err());
    let next = reg.attach("route", &route("bias", 1), Some(rev)).unwrap();
    assert_eq!(
        pinned.route_plan(2, 2).unwrap(),
        [[1., 0.], [1., 0.], [1., 1.], [1., 0.]]
    );
    assert_eq!(
        reg.snapshot().route_plan(2, 2).unwrap(),
        [[1., 0.], [1., 0.], [1., 0.], [1., 1.]]
    );
    let rev = reg
        .attach("route", &route("rank_scale", 1), Some(next))
        .unwrap();
    assert_eq!(
        reg.snapshot().route_plan(2, 2).unwrap(),
        [[1., 0.], [0., 0.], [1., 0.], [1., 0.]]
    );
    assert!(reg.snapshot().route_plan(3, 2).is_err());
    reg.attach("route", &route("bias", 2), Some(rev)).unwrap();
    assert!(reg.snapshot().route_plan(2, 2).is_err());
}

#[test]
fn fused_sampling_preserves_order_and_rejects_bad_ids() {
    use inference_programs::SamplePolicy;
    fn attach(ops: serde_json::Value) -> anyhow::Result<inference_programs::Session> {
        let mut body: serde_json::Value = serde_json::from_slice(&program(ops))?;
        body["hook"] = json!("before_sample");
        let reg = Registry::default();
        reg.attach("target", &serde_json::to_vec(&body)?, None)?;
        Ok(reg.snapshot())
    }
    let mut s = attach(json!([
        {"const":[0,0]}, {"edit":["fuse",0,0]}, {"const":[1,1.25]},
        {"edit":["bias",0,1]}, {"edit":["mask",0,0]}, {"edit":["bias",0,1]},
        {"edit":["temperature",1,0]}, {"edit":["square",0,0]}
    ]))
    .unwrap();
    let bits = 1.25f32.to_bits();
    assert_eq!(
        s.sample_policy(2).unwrap(),
        Some(SamplePolicy::Fixed {
            params: [Some(bits), None, None, None],
            edits: vec![(0, bits), (0, f32::NEG_INFINITY.to_bits()), (0, bits)],
            square: true,
        })
    );
    assert!(s.sample_policy(1).is_err());
    let mut dynamic = attach(json!([
        {"const":[0,0]}, {"edit":["fuse",0,0]}, {"field":[1,"previous_id"]}, {"edit":["mask",1,0]}
    ]))
    .unwrap();
    assert_eq!(
        dynamic.sample_policy(2).unwrap(),
        Some(SamplePolicy::Packed)
    );
    assert!(dynamic.sample_plan(0, 2, [1., 1., 0., 0.], 2).is_err());
    assert!(
        attach(json!([{"const":[0,0]}, {"edit":["mask",0,0]}, {"edit":["fuse",0,0]}])).is_err()
    );
}
