//! Pure-host CUDA target architecture & Linux shared-memory helpers.

use std::path::Path;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Sm {
    Sm80,
    Sm86,
    Sm89,
    Sm100a,
    Sm103a,
    Sm120a,
    Sm121a,
    Other(u32),
}

impl Sm {
    pub fn from_cc(cc: (i32, i32)) -> Self {
        match cc {
            (8, 0) => Self::Sm80,
            (8, 6) => Self::Sm86,
            (8, 9) => Self::Sm89,
            (10, 0) => Self::Sm100a,
            (10, 3) => Self::Sm103a,
            (12, 0) => Self::Sm120a,
            (12, 1) => Self::Sm121a,
            (a, b) => Self::Other((a.max(0) * 10 + b.max(0)) as u32),
        }
    }

    pub fn cc_num(&self) -> u32 {
        match self {
            Self::Sm80 => 80,
            Self::Sm86 => 86,
            Self::Sm89 => 89,
            Self::Sm100a => 100,
            Self::Sm103a => 103,
            Self::Sm120a => 120,
            Self::Sm121a => 121,
            Self::Other(n) => *n,
        }
    }

    pub fn arch_name(&self) -> String {
        match self {
            Self::Sm80 => "sm_80".into(),
            Self::Sm86 => "sm_86".into(),
            Self::Sm89 => "sm_89".into(),
            Self::Sm100a => "sm_100a".into(),
            Self::Sm103a => "sm_103a".into(),
            Self::Sm120a => "sm_120a".into(),
            Self::Sm121a => "sm_121a".into(),
            Self::Other(n) => format!("sm_{n}"),
        }
    }

    pub fn has_cp_async(&self) -> bool {
        self.cc_num() >= 80
    }

    pub fn has_imma_s8(&self) -> bool {
        self.cc_num() >= 80
    }

    pub fn has_fp8_hw(&self) -> bool {
        self.cc_num() >= 89
    }

    pub fn has_pdl(&self) -> bool {
        self.cc_num() >= 90
    }

    pub fn has_clusters(&self) -> bool {
        self.cc_num() >= 90
    }

    pub fn has_nvfp4_hw(&self) -> bool {
        self.cc_num() >= 100
    }
}

/// Linux counts reclaimable file cache in `MemAvailable`.
pub fn available_host_memory() -> Option<usize> {
    let info = std::fs::read_to_string("/proc/meminfo").ok()?;
    let kb = info.lines().find_map(|line| line.strip_prefix("MemAvailable:"))?;
    kb.split_whitespace().next()?.parse::<usize>().ok()?.checked_mul(1024)
}

/// Returns true only when `cgroup_text` points into a cgroup v2 hierarchy rooted at `root`
/// where every `memory.max` along the path is `"max"` (or absent at the root).
pub fn parse_unbounded_cgroup_v2(cgroup_text: &str, root: &Path) -> bool {
    let Some(relative) = cgroup_text.lines().find_map(|line| line.strip_prefix("0::/")) else {
        return false;
    };
    if !root.join("cgroup.controllers").is_file() {
        return false;
    }
    let is_unbounded = |p: &Path| -> bool {
        let Ok(s) = std::fs::read_to_string(p) else { return false };
        s.trim() == "max"
    };
    let root_max = root.join("memory.max");
    if root_max.is_file() && !is_unbounded(&root_max) {
        return false;
    }
    let mut dir = root.to_path_buf();
    for component in Path::new(relative).components() {
        let std::path::Component::Normal(name) = component else { return false };
        dir.push(name);
        if !is_unbounded(&dir.join("memory.max")) {
            return false;
        }
    }
    true
}

fn parse_cgroup_dir_available(dir: &Path, root_optional: bool) -> Option<usize> {
    let max_path = dir.join("memory.max");
    if root_optional && !max_path.is_file() {
        return Some(usize::MAX);
    }
    let raw_max = std::fs::read_to_string(&max_path).ok()?;
    let trimmed = raw_max.trim();
    if trimmed == "max" {
        return Some(usize::MAX);
    }
    let limit = trimmed.parse::<usize>().ok()?;
    let current = std::fs::read_to_string(dir.join("memory.current"))
        .ok()?
        .trim()
        .parse::<usize>()
        .ok()?;
    let reclaimable = std::fs::read_to_string(dir.join("memory.stat"))
        .ok()
        .map(|stat| {
            let mut sum = 0usize;
            for line in stat.lines() {
                let mut parts = line.split_whitespace();
                if matches!(parts.next(), Some("inactive_file" | "slab_reclaimable")) {
                    if let Some(v) = parts.next().and_then(|s| s.parse::<usize>().ok()) {
                        sum = sum.saturating_add(v);
                    }
                }
            }
            sum
        })
        .unwrap_or(0)
        .min(current);
    Some(limit.saturating_sub(current - reclaimable))
}

/// Returns the tightest cgroup v2 memory headroom (`usize::MAX` if every ancestor is `"max"`),
/// counting `inactive_file + slab_reclaimable` inside numeric `memory.max` levels as reclaimable
/// and failing closed (`None`) if any numeric level lacks a readable `memory.current`.
pub fn cgroup_v2_available_memory(cgroup_text: &str, root: &Path) -> Option<usize> {
    let relative = cgroup_text.lines().find_map(|line| line.strip_prefix("0::/"))?;
    if !root.join("cgroup.controllers").is_file() {
        return None;
    }
    let mut avail = parse_cgroup_dir_available(root, true)?;
    let mut dir = root.to_path_buf();
    for component in Path::new(relative).components() {
        let std::path::Component::Normal(name) = component else { return None };
        dir.push(name);
        avail = avail.min(parse_cgroup_dir_available(&dir, false)?);
    }
    Some(avail)
}

pub fn integrated_available_memory(host_avail: usize, cgroup_text: &str, root: &Path) -> Option<usize> {
    Some(host_avail.min(cgroup_v2_available_memory(cgroup_text, root)?))
}

#[cfg_attr(not(feature = "cuda"), allow(dead_code))]
pub fn integrated_host_memory() -> Option<usize> {
    let host_avail = available_host_memory()?;
    let groups = std::fs::read_to_string("/proc/self/cgroup").ok()?;
    integrated_available_memory(host_avail, &groups, Path::new("/sys/fs/cgroup"))
}

pub fn should_upload_device_ple(
    available_bytes: usize,
    ple_bytes: usize,
    n_slots: usize,
    tp_size: usize,
    enabled_by_env: bool,
) -> bool {
    enabled_by_env
        && n_slots == 1
        && tp_size == 1
        && ple_bytes > 0
        && available_bytes >= ple_bytes.saturating_add(16usize << 30)
}

pub fn inkling_sample_seed(base_seed: u64, out_idx: usize) -> u64 {
    base_seed.wrapping_add((out_idx as u64).wrapping_add(1).wrapping_mul(0x9E37_79B9_7F4A_7C15))
}

pub fn max_burst_draft_tokens(emitted: usize, max_new: usize, pos: usize, ctx_cap: usize) -> usize {
    let tok_room = max_new.saturating_sub(emitted).saturating_sub(1);
    let ctx_room = ctx_cap.saturating_sub(pos.saturating_add(1));
    tok_room.min(ctx_room).min(3)
}

pub fn markov_row_norm(row: &[u8]) -> f32 {
    let mut ssq = 0.0_f32;
    for ch in row.chunks_exact(2) {
        let x = half::bf16::from_bits(u16::from_le_bytes([ch[0], ch[1]])).to_f32();
        ssq += x * x;
    }
    ssq.sqrt()
}

pub fn markov_top_ids(rows: &[u8], rank: usize, valid: usize, count: usize) -> Vec<u32> {
    let mut scores: Vec<_> = rows
        .chunks_exact(rank * 2)
        .take(valid)
        .enumerate()
        .map(|(id, row)| (markov_row_norm(row), id as u32))
        .collect();
    if scores.len() > count {
        scores.select_nth_unstable_by(count, |a, b| b.0.total_cmp(&a.0).then_with(|| a.1.cmp(&b.1)));
        scores.truncate(count);
    }
    let mut ids: Vec<_> = scores.into_iter().map(|(_, id)| id).collect();
    ids.sort_unstable();
    ids
}

/// Fills both the sorted static shortlist prefix and the initial weakest-first rolling dynamic ring.
pub fn finish_qwen_prior(mut ids: Vec<u32>, scored: &mut [(f32, u32)], static_len: usize, dyn_len: usize) -> Vec<u32> {
    let need = static_len - ids.len();
    let by_score = |a: &(f32, u32), b: &(f32, u32)| b.0.total_cmp(&a.0);
    scored.select_nth_unstable_by(need, by_score);
    ids.extend(scored[..need].iter().map(|&(_, id)| id));
    ids.sort_unstable();
    let tail = &mut scored[need..];
    tail.select_nth_unstable_by(dyn_len, by_score);
    tail[..dyn_len].sort_unstable_by(|a, b| a.0.total_cmp(&b.0));
    ids.extend(tail[..dyn_len].iter().map(|&(_, id)| id));
    ids
}

pub const MAX_VERIFY_W: usize = 32;
pub const MAX_BATCH_SLOTS: usize = 64;
pub const MAX_BATCH_VERIFY_W: usize = 16;
pub const HC_FOUR_WAY_ROWS: usize = 512;

pub fn verification_rows(slots: usize, has_draft: bool) -> usize {
    let batch = if has_draft { slots * MAX_BATCH_VERIFY_W } else { slots };
    batch.max(MAX_VERIFY_W).max(MAX_BATCH_SLOTS)
}

pub fn hc_split_limit(chunk: usize, verify_rows: usize, spark: bool) -> usize {
    if spark { 4 * chunk.max(verify_rows).min(HC_FOUR_WAY_ROWS) } else { chunk }
}

pub fn hc_down_splits(m: usize, partial_rows: usize) -> u32 {
    if m <= 16 || 4 * m > partial_rows {
        1
    } else if m <= HC_FOUR_WAY_ROWS {
        4
    } else {
        2
    }
}

#[cfg(any(feature = "cuda", test))]
mod generated;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum RoundPolicy {
    #[default]
    Native,
    Observe,
    Compiled,
    Fixed(usize),
    Confidence,
    Distinct,
    Groups,
}

impl RoundPolicy {
    pub fn needs_confidence(self) -> bool {
        matches!(self, Self::Confidence | Self::Distinct | Self::Groups)
    }
}

#[cfg(any(feature = "cuda", test))]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) struct DflashRound {
    pub requested: usize,
    pub width: usize,
    pub short_ctx: bool,
}

#[cfg(any(feature = "cuda", test))]
impl DflashRound {
    pub(crate) fn new(requested: usize, pos: usize, budget: usize) -> Self {
        let (width, short_ctx) = verify_span(pos, requested, budget);
        Self { requested, width, short_ctx }
    }

    /// The one-shot callback owns the runner until the last writer completes.
    /// Read the accepted length and device cursor from the same completion.
    pub(crate) fn resolve(
        self,
        position: usize,
        wait: impl FnOnce() -> anyhow::Result<(i32, [u32; MAX_VERIFY_W], i32)>,
    ) -> anyhow::Result<(usize, [u32; MAX_VERIFY_W], usize)> {
        let (raw, tokens, end) = wait()?;
        anyhow::ensure!(raw > 0 && raw as usize <= self.width && end >= 0
            && position.checked_add(raw as usize) == Some(end as usize),
            "invalid device progress");
        Ok((raw as usize, tokens, end as usize))
    }

    // Score the additional positions reachable at width eight. The route
    // predictors adjust the decision using only the current input token IDs.
    pub(crate) fn adaptive(policy: RoundPolicy, ready: usize, block: &[u32], probs: &[f32], pos: usize, budget: usize) -> Self {
        Self::new(generated::confidence_width(ready, Self::score(policy,block,probs)), pos, budget)
    }

    pub(crate) fn score(policy: RoundPolicy, block: &[u32], probs: &[f32]) -> f32 {
        let mut survival = 1.0;
        let mut extra = 0.0;
        for (i, &p) in probs.iter().enumerate() {
            survival *= p;
            if i >= 3 {
                extra += survival;
            }
        }
        let slope = match policy {
            RoundPolicy::Distinct => generated::DISTINCT,
            RoundPolicy::Groups => generated::GROUPS,
            _ => 0.0,
        };
        if slope != 0.0 {
            let repeats = (4..8).filter(|&i| block[..i].contains(&block[i])).count();
            let cost = 1.0 + slope * (repeats as f32 - generated::MEAN_REPEATS);
            extra /= cost;
        }
        extra
    }

    pub(crate) fn choose(policy: RoundPolicy, ready: usize, ema: f32, pos: usize, budget: usize) -> anyhow::Result<Self> {
        if let RoundPolicy::Fixed(max) = policy {
            anyhow::ensure!(matches!(max, 4 | 8 | 12 | 16), "unsupported fixed width");
            let w = [16, 12, 8, 4].into_iter().find(|w| *w <= max.min(ready)).unwrap();
            return Ok(Self::new(w, pos, budget));
        }
        if policy == RoundPolicy::Compiled {
            return Ok(generated::plan(ready, ema, pos, budget));
        }
        let w = if ready >= 16 {
            16
        } else if ready >= 12 {
            12
        } else if ema < 2.15 {
            4
        } else {
            8
        };
        let native = Self::new(w, pos, budget);
        if policy == RoundPolicy::Observe {
            let candidate = generated::plan(ready, ema, pos, budget);
            anyhow::ensure!(candidate == native, "policy disagreement at {pos}: {native:?} vs {candidate:?}");
        }
        Ok(native)
    }
}

pub fn verify_span(pos: usize, width: usize, budget: usize) -> (usize, bool) {
    if pos < budget {
        (width.min(budget - pos), true)
    } else {
        (width, false)
    }
}

pub fn propose_periodic_history(h: &[u32], block: &mut [u32; MAX_VERIFY_W], vocab: usize) -> bool {
    const WIDTH: usize = 16;
    const TAIL: usize = 2 * WIDTH;
    let n = h.len();
    if n < WIDTH * 3 {
        return false;
    }
    let tail = &h[n - TAIL..];
    let Some(period) = (WIDTH..=(n / 3).min(2048)).find(|&p| {
        let prev = &h[n - p - TAIL..n - p];
        tail.iter().zip(prev).filter(|(a, b)| a == b).count() >= 24
    }) else {
        return false;
    };
    for i in 1..WIDTH {
        let j = n + i - 1;
        let (a, b, c) = (h[j - period], h[j - 2 * period], h[j - 3 * period]);
        if i < 8 {
            if a == b && b == c {
                block[i] = a;
            }
        } else {
            let next = 2 * i64::from(a) - i64::from(b);
            block[i] = if a == c {
                b
            } else if i64::from(a) + i64::from(c) == 2 * i64::from(b) && (0..vocab as i64).contains(&next) {
                next as u32
            } else {
                a
            };
        }
    }
    true
}

#[derive(Default)]
pub struct PromptCacheKeys {
    pub boundary: Vec<u32>,
    pub end: Vec<u32>,
    pub scoring: bool,
    pub draft: bool,
    pub hit: usize,
}

impl PromptCacheKeys {
    pub fn invalidate(&mut self) {
        self.boundary.clear();
        self.end.clear();
        self.hit = 0;
    }

    /// Returns `Some((is_boundary, hit_len))` when a live prefix matches `ids`.
    pub fn lookup(&mut self, ids: &[u32], scoring: bool, draft: bool) -> Option<(bool, usize)> {
        if self.scoring != scoring || self.draft != draft {
            self.invalidate();
        }
        self.scoring = scoring;
        self.draft = draft;
        if !ids.starts_with(&self.boundary) {
            self.boundary.clear();
        }
        if self.end != ids {
            self.end.clear();
        }
        let use_boundary = self.end.is_empty();
        self.hit = if use_boundary { self.boundary.len() } else { self.end.len() };
        (self.hit != 0).then_some((use_boundary, self.hit))
    }
}

#[cfg(test)]
mod round_tests {
    use super::*;

    #[test]
    fn adaptive_uses_only_ready_rows_and_keeps_extensions() {
        for p in [RoundPolicy::Confidence, RoundPolicy::Distinct, RoundPolicy::Groups] {
            for (ready, prob, width) in [(8, 1.0, 8), (8, 0.0, 4), (12, 0.0, 12), (16, 0.0, 16)] {
                let plan = DflashRound::adaptive(p, ready, &[1; 8], &[prob; 7], 0, 32);
                assert_eq!(plan.width, width);
            }
        }
        for n in 8..=32 {
            let w = DflashRound::choose(RoundPolicy::Fixed(16), n, 0.0, 0, 32).unwrap().width;
            assert!(w <= n && [8, 12, 16].contains(&w));
        }
    }

    #[test]
    fn compiled_width_matches_source_and_native() {
        let vectors = include_str!("host/vectors.txt");
        assert_eq!(vectors.lines().count(), 363);
        for line in vectors.lines() {
            let mut v = line.split_whitespace();
            let ready = v.next().unwrap().parse::<usize>().unwrap().max(8);
            let ema = f32::from_bits(v.next().unwrap().parse().unwrap());
            let expected: usize = v.next().unwrap().parse().unwrap();
            let expected_confidence: usize = v.next().unwrap().parse().unwrap();
            assert_eq!(generated::confidence_width(ready, ema), expected_confidence);
            for pos in 0..=33 {
                let plan = DflashRound::choose(RoundPolicy::Observe, ready, ema, pos, 32).unwrap();
                assert_eq!(plan.requested, expected);
                assert!(plan.requested <= ready);
                assert_eq!(plan, DflashRound::choose(RoundPolicy::Compiled, ready, ema, pos, 32).unwrap());
                assert_eq!((plan.width, plan.short_ctx), verify_span(pos, expected, 32));
            }
        }
    }
}

#[test]
fn completion_tracks_writer_and_entry_position() {
    use std::{sync::mpsc::sync_channel, thread};
    let plan = DflashRound::new(8, 29, 32);
    assert_eq!(plan.width, 3);
    let (start, wait) = sync_channel(0);
    let (publish, done) = sync_channel(0);
    // Hold the simulated final writer until the consumer requests completion.
    let writer = thread::spawn(move || {
        wait.recv().unwrap();
        publish.send((2, [19; MAX_VERIFY_W], 31)).unwrap();
    });
    let (n, ids, end) = plan.resolve(29, move || {
        start.send(())?;
        Ok(done.recv()?)
    }).unwrap();
    writer.join().unwrap();
    assert_eq!((n, ids[n - 1], end), (2, 19, 31));
    for (n, end) in [(0, 29), (4, 33), (2, 32), (2, 12), (-1, 28)] {
        assert!(plan.resolve(29, || Ok((n, [0; MAX_VERIFY_W], end))).is_err());
    }
    assert!(plan.resolve(29, || anyhow::bail!("writer failed")).is_err());
}
