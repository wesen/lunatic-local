//! Only the process owner can enable model edits. Programs select immutable
//! data by name. A request retains the resolved target and vector on replace.
use super::{ACTIVE, MAX_BYTES, Registry, Session, valid_name};
use anyhow::{Context, Result, ensure};
use serde::{Deserialize, Serialize};
use std::sync::Arc;

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Spec {
    pub model: String,
    pub layer: usize,
    pub operation: Operation,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case", deny_unknown_fields)]
pub enum Operation {
    Probe(Site),
    Steer { vector: String, scale: f32 },
    ZeroHead(usize),
    ZeroExpert(usize),
    ZeroLayerUpdates,
}

#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Site {
    MlpInput,
    ProjectedBlock,
    QsaHead(usize),
    Expert(usize),
}

impl Spec {
    pub fn edit(&self) -> bool {
        !matches!(self.operation, Operation::Probe(_))
    }
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Policy {
    pub model: String,
    pub allow_ablation: bool,
    pub steering: Option<Vector>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Vector {
    pub id: String,
    pub layer: usize,
    pub values: Vec<f32>,
    pub scales: Vec<f32>,
}

pub struct Target {
    pub model: String,
    pub qsa: Vec<bool>,
    pub heads: usize,
    pub experts: usize,
    pub hidden: usize,
}

#[derive(Clone)]
pub struct Plan {
    pub target: Arc<Target>,
    pub spec: Spec,
    pub vector: Option<Arc<[f32]>>,
}

impl Policy {
    fn validate(&self, target: &Target) -> Result<()> {
        ensure!(
            self.model == target.model,
            "activation policy model mismatch"
        );
        if let Some(v) = &self.steering {
            ensure!(
                valid_name(&v.id) && v.layer < target.qsa.len(),
                "invalid steering vector identity"
            );
            ensure!(
                v.values.len() == target.hidden,
                "steering vector length must equal hidden width"
            );
            ensure!(
                !v.scales.is_empty()
                    && v.scales.iter().all(|s| s.is_finite()
                        && v.values
                            .iter()
                            .all(|x| x.is_finite() && (x * s).is_finite())),
                "nonfinite or missing steering scale or vector"
            );
        }
        Ok(())
    }
}

/// Local startup file only. Use the same input budget as an operator artifact.
#[cfg(unix)]
pub fn install_policy(path: &std::path::Path) -> Result<()> {
    use std::{
        io::Read,
        os::unix::fs::{MetadataExt, OpenOptionsExt},
    };
    let file = std::fs::OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK)
        .open(path)?;
    let meta = file.metadata()?;
    ensure!(
        meta.is_file() && meta.uid() == unsafe { libc::geteuid() } && meta.mode() & 0o022 == 0,
        "activation policy must be a regular file owned by this user without group or other write access"
    );
    let mut bytes = Vec::new();
    file.take((MAX_BYTES + 1) as u64).read_to_end(&mut bytes)?;
    ensure!(
        bytes.len() <= MAX_BYTES,
        "activation policy exceeds artifact budget"
    );
    ACTIVE
        .get()
        .context("--activation-policy requires --program-socket")?
        .set_activation_policy(serde_json::from_slice(&bytes)?)
}

/// The first supported runner opened for this registry owns the target.
/// Other runners cannot use the registration even for the same model path.
pub fn register_target(target: Target) -> Result<Option<Arc<Target>>> {
    let Some(reg) = ACTIVE.get() else {
        return Ok(None);
    };
    if let Some(policy) = reg.activation_policy.get() {
        policy.validate(&target)?;
    }
    let target = Arc::new(target);
    Ok(reg
        .activation_target
        .set(target.clone())
        .is_ok()
        .then_some(target))
}

impl Registry {
    pub fn activation_study() -> Result<Arc<Self>> {
        let reg = Arc::new(Self::default());
        ACTIVE
            .set(reg.clone())
            .map_err(|_| anyhow::anyhow!("registry already installed"))?;
        Ok(reg)
    }

    pub fn set_activation_policy(&self, policy: Policy) -> Result<()> {
        if let Some(target) = self.activation_target.get() {
            policy.validate(target)?;
        }
        self.activation_policy
            .set(policy)
            .map_err(|_| anyhow::anyhow!("activation policy already installed"))
    }

    pub fn activation_target(&self) -> Result<&Target> {
        self.activation_target
            .get()
            .map(Arc::as_ref)
            .context("activation requires single-slot Qwen4 CUDA")
    }

    pub(super) fn resolve_activation(&self, spec: &Spec) -> Result<Plan> {
        use Operation::*;
        let target = self
            .activation_target
            .get()
            .context("activation requires single-slot Qwen4 CUDA")?;
        ensure!(target.model == spec.model, "activation model mismatch");
        let qsa = *target
            .qsa
            .get(spec.layer)
            .context("activation layer out of range")?;
        match spec.operation {
            Probe(Site::QsaHead(h)) | ZeroHead(h) => {
                ensure!(qsa, "QSA head requires a QSA layer");
                ensure!(h < target.heads, "activation head out of range");
            }
            Probe(Site::Expert(e)) | ZeroExpert(e) => {
                ensure!(e < target.experts, "activation expert out of range")
            }
            _ => {}
        }
        let mut plan = Plan {
            target: target.clone(),
            spec: spec.clone(),
            vector: None,
        };
        if spec.edit() {
            let policy = self
                .activation_policy
                .get()
                .context("activation edits disabled")?;
            if let Steer { vector, scale } = &spec.operation {
                let v = policy.steering.as_ref().context("steering disabled")?;
                ensure!(
                    v.id == *vector && v.layer == spec.layer && v.scales.contains(scale),
                    "steering vector, layer or scale not authorized"
                );
                plan.vector = Some(Arc::from(v.values.as_slice()));
            } else {
                ensure!(policy.allow_ablation, "activation ablation disabled");
            }
        }
        Ok(plan)
    }
}

impl Session {
    pub fn activation(&self) -> Option<(u64, &Plan)> {
        self.0
            .iter()
            .find_map(|(p, _)| p.activation.as_ref().map(|plan| (p.revision, plan)))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    fn registry() -> Registry {
        let r = Registry::default();
        assert!(
            r.activation_target
                .set(Arc::new(Target {
                    model: "model".into(),
                    qsa: vec![false, true],
                    heads: 2,
                    experts: 8,
                    hidden: 2
                }))
                .is_ok()
        );
        r
    }
    fn file(layer: usize, op: serde_json::Value) -> Vec<u8> {
        serde_json::to_vec(&json!({"version":1,"hook":"activation_summary",
            "activation":{"model":"model","layer":layer,"operation":op},
            "code":[{"line":1,"op":{"field":[0,"selected"]}},{"line":2,"op":{"emit":[0]}}]}))
        .unwrap()
    }
    fn policy(values: Vec<f32>) -> Policy {
        Policy {
            model: "model".into(),
            allow_ablation: true,
            steering: Some(Vector {
                id: "v".into(),
                layer: 0,
                scales: vec![0., 1.],
                values,
            }),
        }
    }
    #[test]
    fn admission_binds_permissions_shape_and_queued_revision() {
        let r = registry();
        let probe = file(0, json!({"probe":"mlp_input"}));
        let steer = file(0, json!({"steer":{"vector":"v","scale":1.}}));
        assert!(r.attach("p", &steer, None).is_err());
        assert!(
            r.attach("p", &file(0, json!({"probe":{"qsa_head":0}})), None)
                .is_err()
        );
        assert!(
            r.attach("p", &file(1, json!({"probe":{"qsa_head":2}})), None)
                .is_err()
        );
        assert!(
            r.attach("p", &file(1, json!({"probe":{"expert":8}})), None)
                .is_err()
        );
        assert!(r.set_activation_policy(policy(vec![1.])).is_err());
        assert!(r.set_activation_policy(policy(vec![1., f32::NAN])).is_err());
        let mut wrong = policy(vec![1., 0.]);
        wrong.model = "other".into();
        assert!(r.set_activation_policy(wrong).is_err());
        let v = r.attach("p", &probe, None).unwrap();
        let old = r.snapshot();
        assert!(r.attach("q", &probe, None).is_err());
        r.set_activation_policy(policy(vec![1., 0.])).unwrap();
        assert!(
            r.attach(
                "p",
                &file(0, json!({"steer":{"vector":"v","scale":2.}})),
                Some(v)
            )
            .is_err()
        );
        let v2 = r.attach("p", &steer, Some(v)).unwrap();
        let pinned = r.snapshot();
        r.detach("p", v2).unwrap();
        assert_eq!(old.activation().unwrap().0, v);
        assert!(!old.activation().unwrap().1.spec.edit());
        assert!(pinned.activation().unwrap().1.spec.edit());
        assert_eq!(
            pinned.activation().unwrap().1.vector.as_deref(),
            Some(&[1., 0.][..])
        );
        assert!(r.snapshot().activation().is_none());
    }
}
