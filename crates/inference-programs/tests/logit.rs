use inference_programs::{
    LogitOp, Registry,
    catalog::{Catalog, Definition, Member, Publication, Selection},
};
use serde_json::{Value, json};

fn fixture() -> Value {
    serde_json::from_str(include_str!("logits.json")).unwrap()
}
fn definition(v: &Value) -> Definition {
    serde_json::from_value(v.clone()).unwrap()
}
fn publish(c: &Catalog, names: &[&str]) -> anyhow::Result<Value> {
    let mode: Publication = serde_json::from_value(json!({"name":"active","programs":names}))?;
    c.publish(mode)
}

#[test]
fn pinned_map_survives_replacement_and_removal() {
    let doc = fixture();
    let programs = &doc["programs"];
    let c = Catalog::new(Default::default(), 2);
    let a = c.register(definition(&programs[0])).unwrap();
    let b = c.register(definition(&programs[1])).unwrap();
    assert_eq!(a["contract"]["handlers"][0]["reads"], json!(["value"]));
    assert_eq!(a["contract"]["handlers"][0]["role"], "semantic_edit");
    assert!(publish(&c, &["BoundScores", "BoundScores__2"]).is_err());
    let pin = publish(&c, &["BoundScores"]).unwrap();
    let bind = || {
        c.bind(Selection::Mode("active".into()), 1, 1, 0.)
            .unwrap()
            .0
    };
    let queued = bind();
    publish(&c, &["BoundScores__2"]).unwrap();
    c.remove(true, pin["ref"].as_str().unwrap()).unwrap();
    c.remove(false, a["ref"].as_str().unwrap()).unwrap();
    for (mut req, factor, info) in [(queued, 0.5f32, a), (bind(), 0.25f32, b)] {
        let (rev, map) = req.programs().logit_map().unwrap();
        assert_eq!(info["revision"], rev);
        assert_eq!(
            map.operations(),
            &[
                LogitOp::Multiply(factor.to_bits()),
                LogitOp::Clamp((-2f32).to_bits(), 2f32.to_bits())
            ]
        );
    }
}

#[test]
fn device_ops_cannot_escape_their_handler() {
    let original = fixture()["programs"][0].clone();
    let c = Catalog::new(Default::default(), 1);
    let inline = |v: &Value| Member::Inline(definition(v));
    let bind = |v| c.bind(Selection::Programs(v), 1, 1, 0.);
    assert!(bind(vec![inline(&original), inline(&fixture()["programs"][1])]).is_err());
    assert!(
        Registry::default()
            .attach(
                "raw",
                &serde_json::to_vec(&original["artifact"]).unwrap(),
                None
            )
            .is_err()
    );
    for op in [
        json!({"mul_bits":f32::NAN.to_bits()}),
        json!({"mul_bits":f32::INFINITY.to_bits()}),
        json!({"mul_bits":(-1.01f32).to_bits()}),
        json!({"clamp_bits":[1,0]}),
        json!({"clamp_bits":[0,f32::INFINITY.to_bits()]}),
        json!({"edit":["mask",0,1]}),
        json!({"const":[0,1]}),
        json!({"jump":1}),
        json!({"emit":[]}),
        json!({"cuda":"input"}),
    ] {
        let mut bad = original.clone();
        bad["artifact"]["code"][0]["op"] = op;
        assert!(bind(vec![inline(&bad)]).is_err(), "{bad}");
    }
    for (field, value) in [
        ("shadow", json!(true)),
        ("hook", json!("round_end")),
        ("code", json!([])),
        (
            "code",
            json!(vec![original["artifact"]["code"][0].clone(); 257]),
        ),
    ] {
        let mut bad = original.clone();
        bad["artifact"][field] = value;
        assert!(bind(vec![inline(&bad)]).is_err(), "{field}");
    }
    let mut bundle = original.clone();
    bundle["artifact"] = json!({"version":2,"handlers":[original["artifact"],
        {"version":1,"hook":"round_end","code":[{"line":1,"op":{"emit":[]}}]}]});
    let (mut req, _) = bind(vec![inline(&bundle)]).unwrap();
    assert!(req.programs().logit_map().is_some());
    req.programs().observe("transform_logit", &[]);
}
