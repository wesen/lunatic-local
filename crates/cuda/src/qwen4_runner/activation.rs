//! Ordered activation summaries for one pinned program on one target device.
use super::*;
use inference_programs::{
    Session,
    activation::{Operation, Plan, Site, Target},
};

#[derive(Clone, Copy)]
pub(super) enum Phase {
    Prefill,
    Decode,
    Verify,
}

#[derive(Clone, Copy, PartialEq)]
pub(super) enum Point {
    Input,
    Projected,
    Head,
    Routed,
    Shared,
}

const SITES: usize = 5;
const STAGES: usize = 2;
const WORDS: usize = 8;
const RECORD: usize = WORDS * size_of::<u64>();
const BYTES: usize = 3 * SITES * STAGES * RECORD;

#[derive(Default)]
pub(super) struct Hooks {
    target: Option<Arc<Target>>,
    active: Option<(u64, Plan)>,
    graph_revision: Option<u64>,
    pub prefix_revision: Option<u64>,
    buffers: Option<(DeviceBuffer, HostMappedBuffer)>,
    vector: Option<DeviceBuffer>,
    graph_resets: usize,
}

impl Hooks {
    pub fn new(target: Option<Arc<Target>>) -> Self {
        Self { target, ..Default::default() }
    }

    pub fn edit_revision(&self) -> Option<u64> {
        self.active
            .as_ref()
            .filter(|(_, plan)| plan.spec.edit())
            .map(|(r, _)| *r)
    }
}

impl Qwen4Cuda {
    pub fn activation_graph_resets(&self) -> usize {
        self.activations.graph_resets
    }
    pub fn activation_transfer_bytes(&self) -> usize {
        BYTES
    }

    pub(super) fn bind_activations(&mut self, programs: &Session) -> Result<()> {
        let hooks = &mut self.activations;
        let binding = programs.activation();
        if let Some((_, plan)) = binding {
            ensure!(
                hooks
                    .target
                    .as_ref()
                    .is_some_and(|t| Arc::ptr_eq(t, &plan.target)),
                "activation belongs to a different loaded target"
            );
            if hooks.buffers.is_none() {
                hooks.buffers = Some((
                    DeviceBuffer::alloc(&self.ctx, BYTES)?,
                    HostMappedBuffer::alloc_zeroed(&self.ctx, BYTES)?,
                ));
            }
            if let Some(vector) = &plan.vector {
                let bytes = bytemuck::cast_slice(vector.as_ref());
                if hooks.vector.is_none() {
                    hooks.vector = Some(DeviceBuffer::alloc(&self.ctx, bytes.len())?);
                }
                hooks.vector.as_ref().unwrap().write(0, bytes)?;
            }
            crate::runtime::memset_zero_async(
                hooks.buffers.as_ref().unwrap().0.ptr(),
                BYTES,
                &self.stream,
            )?;
        }
        let revision = binding.map(|(r, _)| r);
        if hooks.graph_revision != revision {
            self.graph_m1_short = None;
            self.graph_m1_long = None;
            self.graph_df2.clear();
            hooks.graph_revision = revision;
            hooks.graph_resets += 1;
        }
        hooks.active = binding.map(|(revision, plan)| (revision, plan.clone()));
        Ok(())
    }

    #[inline]
    pub(super) fn activation_site(
        &self,
        layer: usize,
        phase: Phase,
        site: Point,
        rows: usize,
    ) -> Result<()> {
        let Some((_, plan)) = &self.activations.active else {
            return Ok(());
        };
        if plan.spec.layer != layer {
            return Ok(());
        }
        let (operation, index, scale) = match (&plan.spec.operation, site) {
            (Operation::Probe(Site::MlpInput), Point::Input)
            | (Operation::Probe(Site::ProjectedBlock), Point::Projected) => (0, None, 0.),
            (Operation::Probe(Site::QsaHead(i)), Point::Head)
            | (Operation::Probe(Site::Expert(i)), Point::Routed) => (0, Some(*i), 0.),
            (Operation::Steer { scale, .. }, Point::Input) => (1, None, *scale),
            (Operation::ZeroHead(i), Point::Head) | (Operation::ZeroExpert(i), Point::Routed) => {
                (2, Some(*i), 0.)
            }
            (Operation::ZeroLayerUpdates, Point::Projected | Point::Routed | Point::Shared) => {
                (2, None, 0.)
            }
            _ => return Ok(()),
        };
        let s = &self.scratch;
        let h = self.cfg.hidden_size;
        let (values, width, stride) = match site {
            Point::Input => (s.mixed_bf16.ptr(), h, h),
            Point::Projected => (s.blk_out.ptr(), h, h),
            Point::Head => (
                s.qsa_attn_out.ptr() + (index.unwrap() * self.cfg.head_dim * 2) as u64,
                self.cfg.head_dim,
                self.cfg.qsa_q_dim(),
            ),
            Point::Routed => (s.moe_partials.ptr(), h, h),
            Point::Shared => (s.shexp_out.ptr(), h, h),
        };
        let routed = site == Point::Routed;
        let offset = (phase as usize * SITES + site as usize) * STAGES * RECORD;
        let mut args = Q4ActivationArgs {
            values,
            ids: if routed { s.moe_ids.ptr() } else { 0 },
            vector: self
                .activations
                .vector
                .as_ref()
                .map_or(0, DeviceBuffer::ptr),
            records: self.activations.buffers.as_ref().unwrap().0.ptr() + offset as u64,
            rows: rows.try_into()?,
            width: width.try_into()?,
            stride: stride.try_into()?,
            expert: if routed {
                index.map(i32::try_from).transpose()?.unwrap_or(-1)
            } else {
                -1
            },
            routes: if routed { 8 } else { 1 },
            fp32: i32::from(routed),
            operation,
            scale,
        };
        // Match the fixed 128-entry reduction in qwen4_activation.cu.
        let cfg = LaunchConfig::new([1, 1, 1], [128, 1, 1], &self.stream);
        unsafe { self.kernels.launch("q4_activation", &cfg, &mut args) }
    }

    pub(super) fn finish_activations(
        &mut self,
        programs: &mut Session,
        success: bool,
    ) -> Result<()> {
        let Some((revision, plan)) = self.activations.active.take() else {
            return Ok(());
        };
        let (gpu, host) = self.activations.buffers.as_ref().unwrap();
        let transfer = if success {
            unsafe {
                crate::runtime::copy_dtoh_raw_async(host.host_ptr(), gpu.ptr(), BYTES, &self.stream)
            }
        } else {
            Ok(())
        };
        self.stream.synchronize()?;
        transfer?;
        if !success {
            return Ok(());
        }
        let words: &[u64] = bytemuck::cast_slice(host.host_slice());
        for (i, v) in words.chunks_exact(WORDS).enumerate() {
            if v[0] == 0 {
                continue;
            }
            let site = i / STAGES % SITES;
            let width = if site == Point::Head as usize {
                self.cfg.head_dim
            } else {
                self.cfg.hidden_size
            };
            ensure!(
                v[2] + v[4] == v[1] * width as u64 && v[3] <= v[2],
                "activation measurement count mismatch"
            );
            programs.observe(
                "activation_summary",
                &[
                    ("layer", plan.spec.layer as f64),
                    ("revision", revision as f64),
                    ("phase", (i / STAGES / SITES) as f64),
                    ("site", site as f64),
                    ("stage", (i % STAGES) as f64),
                    ("rows", v[0] as f64),
                    ("selected", v[1] as f64),
                    ("finite", v[2] as f64),
                    ("zeros", v[3] as f64),
                    ("nonfinite", v[4] as f64),
                    ("sum", f64::from_bits(v[5])),
                    ("squares", f64::from_bits(v[6])),
                    ("maximum", f64::from_bits(v[7])),
                ],
            );
        }
        Ok(())
    }

    /// Untimed, common-prefix comparison. Public scoring remains unmodified.
    pub fn study_activation_logits(&mut self, prompt: &[u32]) -> Result<Vec<f32>> {
        self.reset()?;
        let mut programs = Session::begin();
        self.bind_activations(&programs)?;
        let logits = self.eval_logits(prompt);
        self.finish_activations(&mut programs, logits.is_ok())?;
        logits
    }
}
