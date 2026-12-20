#![cfg(unix)]
//! Real control socket and request snapshots, with a synthetic model registration.
//! Each integration test binary owns its own process-global registry.
use anyhow::Result;
use inference_programs::{Request, Session, activation, control};
use serde_json::json;
use std::{fs, os::unix::fs::PermissionsExt};

#[test]
fn activation_policy_is_local_and_queued_requests_keep_their_capability() -> Result<()> {
    let private = tempfile::tempdir()?;
    let socket = private.path().join("operator.sock");
    fs::set_permissions(private.path(), fs::Permissions::from_mode(0o755))?;
    assert!(control::serve(&socket).is_err());
    fs::set_permissions(private.path(), fs::Permissions::from_mode(0o700))?;
    let _server = control::serve(&socket)?;
    let model = "/synthetic/model";
    let _target = activation::register_target(activation::Target {
        model: model.into(),
        qsa: vec![false],
        heads: 2,
        hidden: 2,
        experts: 8,
    })?
    .unwrap();
    let artifact = private.path().join("test.json");
    let send = |action: &str, operation: serde_json::Value| {
        fs::write(
            &artifact,
            json!({"version":1,"hook":"activation_summary",
                "activation":{"model":model,"layer":0,"operation":operation},
                "code":[{"line":1,"op":{"field":[0,"rows"]}},{"line":2,"op":{"emit":[0]}}]
            })
            .to_string(),
        )?;
        control::cli(
            &socket,
            &[
                action.into(),
                "probe".into(),
                artifact.to_string_lossy().into(),
            ],
        )
    };
    let steer = json!({"steer":{"vector":"approved","scale":1.}});
    send("attach", json!({"probe":"mlp_input"}))?;
    let queued = Request::queued(3, 2, 0.);
    let previous = queued.revision("activation_summary");
    assert!(
        send("replace", steer.clone())
            .unwrap_err()
            .to_string()
            .contains("activation edits disabled")
    );
    let policy = private.path().join("local-policy.json");
    fs::write(
        &policy,
        json!({"model":model,"allow_ablation":false,
        "steering":{"id":"approved","layer":0,"values":[1.,-1.],"scales":[1.]}})
        .to_string(),
    )?;
    fs::set_permissions(&policy, fs::Permissions::from_mode(0o660))?;
    assert!(activation::install_policy(&policy).is_err());
    fs::set_permissions(&policy, fs::Permissions::from_mode(0o600))?;
    let alias = private.path().join("policy-link");
    std::os::unix::fs::symlink(&policy, &alias)?;
    assert!(activation::install_policy(&alias).is_err());
    assert!(activation::install_policy(private.path()).is_err());
    activation::install_policy(&policy)?;
    assert!(send("replace", json!("zero_layer_updates")).is_err());
    assert!(send("replace", json!({"steer":{"vector":"approved","scale":2.}})).is_err());
    assert!(send("replace", json!({"steer":{"vector":"other","scale":1.}})).is_err());
    assert!(
        send(
            "replace",
            json!({"steer":{"vector":"approved","scale":1.,"values":[4.,1.]}})
        )
        .is_err()
    );
    send("replace", steer)?;
    let edited = Session::begin();
    assert!(edited.activation().unwrap().1.spec.edit());
    {
        let _pin = queued.enter();
        let old = Session::begin();
        assert_eq!(old.selector_revision("activation_summary"), previous);
        assert!(!old.activation().unwrap().1.spec.edit());
    }
    control::cli(&socket, &["detach".into(), "probe".into()])?;
    assert!(Session::begin().activation().is_none());
    assert!(edited.activation().unwrap().1.spec.edit());
    Ok(())
}
