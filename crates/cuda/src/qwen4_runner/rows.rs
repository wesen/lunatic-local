//! Row observers run only for a bound generation. They share resident code
//! with the sampled head but never select a different head on their own.
use super::*;
use crate::logit_jit::rows::{RowKernel, RowStorage};
use inference_programs::Session;

pub(super) struct DeviceKernels {
    pub map: Option<LogitKernel>,
    pub sampler: Option<crate::logit_jit::sampler::Sampler>,
    pub rows: Option<RowKernel>,
}

#[derive(Default)]
pub(super) struct RowHooks {
    storage: Option<RowStorage>,
    active: bool,
}

impl Qwen4Cuda {
    pub(super) fn bind_rows(&mut self, programs: &Session, reused: bool) -> Result<()> {
        self.row_hooks.active = false;
        let Some((revision, _)) = programs.row_plan() else {
            return Ok(());
        };
        if self.row_hooks.storage.is_none() {
            self.row_hooks.storage = Some(RowStorage::new(&self.ctx)?);
        }
        // Stable pointers survive all invocations. Only the state is reset,
        // and this happens before any capture or replay for the new request.
        self.row_hooks
            .storage
            .as_ref()
            .unwrap()
            .clear(&self.stream)?;
        let kernel = self.graphs.kernel().unwrap().rows.as_ref().unwrap();
        self.graphs.stats.row_probe = Some(LogitStats {
            revision,
            reused,
            cubin_bytes: kernel.bytes,
            compile_us: if reused { 0 } else { kernel.compile_us },
            load_us: if reused { 0 } else { kernel.load_us },
            ..Default::default()
        });
        self.row_hooks.active = true;
        Ok(())
    }

    pub(super) fn launch_rows(&self, scores: LogitMapArgs) -> Result<()> {
        if self.row_hooks.active {
            let kernel = self.graphs.kernel().unwrap().rows.as_ref().unwrap();
            let storage = self.row_hooks.storage.as_ref().unwrap();
            // Checked immediately before projection. No map or sampler has
            // touched the target scores. All allocations belong to the runner.
            unsafe {
                kernel.launch(&self.kernels, &self.stream, scores, storage)?;
            }
        }
        Ok(())
    }

    pub(super) fn completed_rows(&mut self, programs: &mut Session, rows: usize) -> Result<()> {
        if self.row_hooks.active {
            let storage = self.row_hooks.storage.as_ref().unwrap();
            let details = if programs.row_plan().unwrap().1.event.is_some() {
                storage.details(rows)?
            } else {
                Vec::new()
            };
            let stats = self.graphs.stats.row_probe.as_mut().unwrap();
            // The page has capacity for every row, including an all-tied
            // head. No truncation is possible for an admitted plan.
            programs.publish_probe(stats.heads as u64, &details, 0);
            stats.heads += 1;
            stats.rows += rows;
        }
        Ok(())
    }

    pub(super) fn finish_rows(&mut self, programs: &mut Session, success: bool) -> Result<()> {
        if !std::mem::take(&mut self.row_hooks.active) {
            return Ok(());
        }
        // Fence even an interrupted head before reusing its state or page.
        self.stream.synchronize()?;
        if success {
            let start = std::time::Instant::now();
            let storage = self.row_hooks.storage.as_ref().unwrap();
            let plan = programs.row_plan().unwrap().1;
            let bins = plan.histogram.as_ref().map_or(0, |h| h.edges.len() + 1);
            let totals = storage.totals(bins)?;
            let stats = self.graphs.stats.row_probe.as_mut().unwrap();
            stats.readback_us = start.elapsed().as_micros() as u64;
            ensure!(
                totals[0] == stats.rows as u64,
                "logits row count disagrees with completed heads"
            );
            programs.finish_probe(totals[0], &totals[2..], totals[1] != 0);
        }
        Ok(())
    }
}
