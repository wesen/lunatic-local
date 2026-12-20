//! Optional same-stream timing. All event allocation precedes generation.
//! Read markers only after the existing verification fence has completed.
use super::Qwen4Cuda;
use crate::runtime::{Event, Stream};
use anyhow::{Result, ensure};
use std::time::Instant;

#[derive(Default, serde::Serialize)]
pub struct Interval {
    pub dispatch: &'static str,
    pub prepare_ns: u64,
    pub submit_ns: u64,
    pub submitted_ns: u64,
    pub synchronized_ns: u64,
    pub callbacks_ns: u64,
    pub resolved_ns: u64,
    pub before_gpu_us: f64,
    pub gpu_us: f64,
}

pub struct Timeline {
    ready: Event,
    markers: Vec<(Event, Event)>,
    origin: Instant,
    rows: Vec<Interval>,
}

impl Qwen4Cuda {
    pub fn round_timeline(&self, capacity: usize) -> Result<Timeline> {
        ensure!(capacity <= self.slot_ctx_cap(), "timeline exceeds slot");
        let event = || Event::new_timed(&self.ctx);
        let mut markers = Vec::with_capacity(capacity);
        for _ in 0..capacity {
            markers.push((event()?, event()?));
        }
        Ok(Timeline {
            ready: event()?,
            markers,
            origin: Instant::now(),
            rows: Vec::with_capacity(capacity),
        })
    }
}

impl Timeline {
    pub(super) fn begin(&mut self, stream: &Stream) -> Result<()> {
        self.rows.clear();
        self.origin = Instant::now();
        self.ready.record(stream)
    }
    fn now(&self) -> u64 {
        self.origin.elapsed().as_nanos() as u64
    }
    pub(super) fn prepare(&mut self) -> Result<()> {
        ensure!(
            self.rows.len() < self.markers.len(),
            "timeline capacity exceeded"
        );
        self.rows.push(Interval {
            prepare_ns: self.now(),
            ..Default::default()
        });
        Ok(())
    }
    pub(super) fn dispatch(&mut self, stream: &Stream, mode: &'static str) -> Result<()> {
        self.markers[self.rows.len() - 1].0.record(stream)?;
        let at = self.now();
        let row = self.rows.last_mut().unwrap();
        row.submit_ns = at;
        row.dispatch = mode;
        Ok(())
    }
    pub(super) fn submitted(&mut self, stream: &Stream) -> Result<()> {
        self.markers[self.rows.len() - 1].1.record(stream)?;
        self.rows.last_mut().unwrap().submitted_ns = self.now();
        Ok(())
    }
    pub(super) fn synced(&mut self) {
        self.rows.last_mut().unwrap().synchronized_ns = self.now();
    }
    pub(super) fn callbacks(&mut self) {
        self.rows.last_mut().unwrap().callbacks_ns = self.now();
    }
    pub(super) fn resolved(&mut self) {
        self.rows.last_mut().unwrap().resolved_ns = self.now();
    }

    pub fn read(&mut self) -> Result<&[Interval]> {
        let mut previous = &self.ready;
        for (row, (start, end)) in self.rows.iter_mut().zip(&self.markers) {
            row.before_gpu_us = f64::from(start.elapsed_ms(previous)?) * 1000.;
            row.gpu_us = f64::from(end.elapsed_ms(start)?) * 1000.;
            previous = end;
        }
        Ok(&self.rows)
    }
}
