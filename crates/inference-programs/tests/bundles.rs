use inference_programs::Registry;
use serde_json::{Value, json};

fn handler(hook: &str, ops: Value) -> Value {
    let code = ops
        .as_array()
        .unwrap()
        .iter()
        .map(|op| json!({"line":7,"op":op}))
        .collect::<Vec<_>>();
    json!({"version":1,"hook":hook,"code":code})
}

fn bundle(handlers: Vec<Value>) -> Vec<u8> {
    serde_json::to_vec(&json!({"version":2,"handlers":handlers})).unwrap()
}

fn selector() -> Value {
    handler(
        "select_verify_width",
        json!([{"load":[0,"seen"]},{"const":[1,0]},{"binary":[2,">",0,1]},{"jump_false":[2,5]},{"pick":"4"}]),
    )
}
fn publisher() -> Value {
    handler("round_end", json!([{"const":[0,1]},{"store":["seen",0]}]))
}
#[test]
fn bound_history_and_atomic_replacement() {
    let reg = Registry::default();
    let done = handler("request_end", json!([{"load":[0,"seen"]},{"emit":[0]}]));
    let bytes = bundle(vec![publisher(), selector(), done]);
    let rev = reg.attach("p", &bytes, None).unwrap();
    let mut a = reg.snapshot();
    let mut b = reg.snapshot();
    let choose = |s: &mut inference_programs::Session| {
        s.select("select_verify_width", &[], "8", &["4", "8"])
    };
    assert_eq!(choose(&mut a), "8");
    a.clone().observe("verify_end", &[]); // private suffix
    assert_eq!(choose(&mut a), "8");
    a.clone().observe("round_end", &[]);
    assert_eq!(choose(&mut a), "4");
    assert_eq!(choose(&mut b), "8");
    a.observe("request_end", &[]);
    b.observe("request_end", &[]);
    let page = reg.drain("p").unwrap();
    assert_eq!(page["events"][0]["values"], json!([1.]));
    assert_eq!(page["events"][1]["values"], json!([0.]));
    assert_ne!(page["events"][1]["request"], page["events"][0]["request"]);
    assert!(reg.attach("q", &bytes, None).is_err());
    assert!(
        reg.attach("p", &bundle(vec![publisher(), publisher()]), Some(rev))
            .is_err()
    );
    assert_eq!(reg.list()[0]["revision"], rev);
    let next = reg.attach("p", &bytes, Some(rev)).unwrap();
    assert_eq!(a.selector_revision("select_verify_width"), Some(rev));
    assert_eq!(choose(&mut a), "4");
    assert_eq!(choose(&mut reg.snapshot()), "8");
    reg.detach("p", next).unwrap();
    assert_eq!(choose(&mut a), "4");
}

#[test]
fn untrusted_flows_and_total_budget() {
    let r = Registry::default();
    for hook in [
        "verify_end",
        "draft_end",
        "sample_end",
        "select_verify_width",
        "select_batch",
        "before_sample",
    ] {
        let mut h = publisher();
        h["hook"] = json!(hook);
        let bytes = bundle(vec![
            h,
            handler("request_end", json!([{"load":[0,"seen"]}])),
        ]);
        assert!(r.attach("bad", &bytes, None).is_err(), "{hook}");
    }
    let code = json!(vec![json!({"const":[0,0]}); 129]);
    let bytes = bundle(vec![
        handler("round_end", code.clone()),
        handler("request_start", code),
    ]);
    assert!(r.attach("bad", &bytes, None).is_err());
    assert!(r.attach("bad", &bundle(vec![]), None).is_err());
}

#[test]
fn completion_after_cancel_and_slot_reuse() {
    use inference_programs::{Request, Session};
    let bytes = bundle(vec![publisher(), selector()]);
    Registry::install_for_study(&bytes).unwrap();
    let pick = || Session::begin().select("select_verify_width", &[], "8", &["4", "8"]);
    let mut a = Request::queued(1, 4, 0.);
    {
        let _bound = a.enter();
        Session::begin().observe("round_end", &[]);
        assert_eq!(pick(), "4");
    }
    a.finish(1, true, false);
    drop(a);
    let b = Request::queued(1, 4, 0.);
    let _bound = b.enter();
    assert_eq!(pick(), "8");
}

#[test]
fn reference_contract_identifies_edited_targets() {
    let r = Registry::default();
    let policy = handler(
        "before_sample",
        json!([{"field":[0,"temperature"]},{"const":[1,0]},{"edit":["temperature",0,1]}]),
    );
    let bytes = bundle(vec![publisher(), selector(), policy]);
    r.attach("p", &bytes, None).unwrap();
    let record = &r.list()[0]["contract"];
    assert_eq!(record["version"], 1);
    let handlers = &record["handlers"];
    assert_eq!(handlers[0]["role"], "observe");
    assert_eq!(handlers[1]["role"], "schedule");
    assert_eq!(handlers[2]["role"], "semantic_edit");
    assert_eq!(handlers[2]["reads"], json!(["temperature"]));
}

#[test]
fn observe_width_without_computing_features_or_overriding_the_menu() {
    let registry = Registry::default();
    let trace = handler(
        "width_decision",
        json!([{"field":[0,"native"]},{"field":[1,"proposed"]},
        {"field":[2,"applied"]},{"field":[3,"revision"]},{"field":[4,"features"]},{"emit":[0,1,2,3,4]}]),
    );
    registry
        .attach("trace", &serde_json::to_vec(&trace).unwrap(), None)
        .unwrap();
    let decide = |s: &mut inference_programs::Session| {
        s.select("select_verify_width", &[], "8", &["4", "8"])
    };
    assert_eq!(decide(&mut registry.snapshot()), "8");
    let policy = handler("select_verify_width", json!([{"pick":"16"}]));
    let rev = registry
        .attach("policy", &serde_json::to_vec(&policy).unwrap(), None)
        .unwrap();
    assert_eq!(decide(&mut registry.snapshot()), "8");
    let events = registry.drain("trace").unwrap();
    assert_eq!(events["events"][0]["values"], json!([8., 0., 8., 0., 0.]));
    assert_eq!(
        events["events"][1]["values"],
        json!([8., 16., 8., rev as f64, 0.])
    );
    assert!(registry.inspect("trace").unwrap()["execution_ns"].is_number());
}

#[test]
fn minimum_confidence_enables_scores_only_for_a_selector() {
    let reg = Registry::default();
    let observer = handler(
        "width_decision",
        json!([{"field":[0,"features"]},{"emit":[0]}]),
    );
    reg.attach("trace", &serde_json::to_vec(&observer).unwrap(), None)
        .unwrap();
    let mut idle = reg.snapshot();
    assert!(!idle.needs_proposal_scores());
    idle.select("select_verify_width", &[("p_min", 0.)], "4", &["4"]);
    let policy = handler(
        "select_verify_width",
        json!([{"field":[0,"p_min"]},{"pick":"4"}]),
    );
    reg.attach("policy", &serde_json::to_vec(&policy).unwrap(), None)
        .unwrap();
    let mut active = reg.snapshot();
    assert!(active.needs_proposal_scores());
    active.select("select_verify_width", &[("p_min", 0.5)], "4", &["4"]);
    let page = reg.drain("trace").unwrap();
    assert_eq!(page["events"][0]["values"], json!([0.]));
    assert_eq!(page["events"][1]["values"], json!([1.]));
}
