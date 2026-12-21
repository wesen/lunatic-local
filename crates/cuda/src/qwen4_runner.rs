//! Native `sm_120a` Blackwell CUDA runner for Qwen4 (`Qwen4-35B-A3B`) with:
//!   - Single-slot (`ctx` up to 1M with FP8 KV + QSA Lightning k-pool Indexer)
//!   - 1-sync CUDA-Graphed `w = 8` DFlash 2 speculative decode (`verify(8) -> accept -> commit_all -> draft`)
//!   - CUDA-Graphed `m = 1` plain decode (`--no-draft` or stochastic sampling)
//!   - Multi-slot continuous batching (`--slots 2..64`) with on-GPU nucleus sampling

mod activation;
mod grammar;
#[cfg(test)]
mod policy_tests;
mod rows;
use rows::{DeviceKernels, RowHooks};
use crate::logit_jit::rows::RowKernel;
use crate::logit_jit::sampler::Sampler;
use activation::{Phase, Point};
use crate::logit_jit::LogitKernel;
use crate::mode_graphs::{LogitStats, ModeGraphs, ModeStats, Variant, VerifyHead};
use crate::params::*;
use crate::qwen4_config::{DFlash2Config, Qwen4HfConfig};
use crate::qwen4_dflash2::Qwen4DFlash2;
use crate::qwen4_weights::{Qwen4LayerWeights, Qwen4MixerWeights, Qwen4Weights};
use crate::runner::{align256, env_flag, CudaOpts, CudaSampleCfg, CudaSpecStats};
use crate::runtime::{
    Context, Device, DeviceBuffer, Graph, GraphExec, HostMappedBuffer, Kernels, LaunchConfig, Sm, Stream,
};
use crate::tp::{Tp2Comm, TpRankEndpoints, TP2_DEFAULT_SYNCS_PER_STEP};
use crate::weights::DevExperts;
use anyhow::{bail, ensure, Result};
use crate::host::{
    hc_down_splits, hc_split_limit, propose_periodic_history, verification_rows, DflashRound, RoundPolicy,
    PromptCacheKeys, MAX_BATCH_SLOTS, MAX_BATCH_VERIFY_W, MAX_VERIFY_W,
};
use std::path::Path;
use std::sync::Arc;

const SAMPLE_STEP: u64 = 0x9E37_79B9_7F4A_7C15;
const BATCH_BUCKETS: [usize; 6] = [2, 4, 8, 16, 32, 64];

fn sample_seed(seed: u64, position: usize) -> u64 {
    seed.wrapping_add(SAMPLE_STEP.wrapping_mul(position as u64))
}

fn sampling_row(cfg: &CudaSampleCfg) -> [f32; 4] {
    [cfg.temp, cfg.top_p, cfg.min_p, cfg.top_k as f32]
}

/// 64 KiB O(1) 2-way associative multi-order (`4`-gram + `3`-gram) suffix table for lossless
/// `w <= 16` speculative continuation on structured JSON, code, unit tests, and edits.
#[derive(Clone)]
struct SuffixHashTable {
    buckets: Vec<[(u64, u32); 2]>, // (hash_key, next_pos_in_hist)
    hist: Vec<u32>,
}

impl SuffixHashTable {
    const MASK: usize = 4095; // 4096 buckets * 2 ways * 16B = 128 KiB (L2-resident)

    fn new() -> Self {
        Self {
            buckets: vec![[(0, 0); 2]; Self::MASK + 1],
            hist: Vec::with_capacity(8192),
        }
    }

    fn clear(&mut self) {
        self.hist.clear();
        for b in &mut self.buckets {
            *b = [(0, 0); 2];
        }
    }

    #[inline]
    fn hash4(a: u32, b: u32, c: u32, d: u32) -> u64 {
        let mut h = (a as u64).wrapping_mul(0x9E37_79B9_7F4A_7C15);
        h ^= (b as u64).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        h = h.rotate_left(27).wrapping_add(c as u64);
        h ^= (d as u64).wrapping_mul(0x94D0_49BB_1331_11EB);
        (h ^ (h >> 31)) | 1
    }

    #[inline]
    fn hash3(a: u32, b: u32, c: u32) -> u64 {
        let mut h = (a as u64).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        h ^= (b as u64).wrapping_mul(0x94D0_49BB_1331_11EB);
        h = h.rotate_left(23).wrapping_add(c as u64);
        (h ^ (h >> 29)) | 1
    }

    #[inline]
    fn insert(&mut self, key: u64, next_pos: u32) {
        let bi = (key as usize) & Self::MASK;
        let b = &mut self.buckets[bi];
        if b[0].0 == key {
            b[0].1 = next_pos;
        } else {
            b[1] = b[0];
            b[0] = (key, next_pos);
        }
    }

    fn push_tokens(&mut self, toks: &[u32]) {
        for &t in toks {
            let n = self.hist.len();
            self.hist.push(t);
            if n >= 3 {
                let k3 = Self::hash3(self.hist[n - 3], self.hist[n - 2], self.hist[n - 1]);
                self.insert(k3, n as u32);
            }
            if n >= 4 {
                let k4 = Self::hash4(self.hist[n - 4], self.hist[n - 3], self.hist[n - 2], self.hist[n - 1]);
                self.insert(k4, n as u32);
            }
        }
    }

    fn propose_periodic(&self, block: &mut [u32; MAX_VERIFY_W], vocab: usize) -> bool {
        propose_periodic_history(&self.hist, block, vocab)
    }

    /// Try extending `block[0..8]` to 12 or 16 entries within `MAX_VERIFY_W` using an exact 4-gram (or 3-gram) match.
    /// Returns the total extended width (`8`, `12`, or `16`).
    fn try_extend(&self, block: &mut [u32; MAX_VERIFY_W], cur_len: usize) -> usize {
        if cur_len < 4 || self.hist.len() < 8 {
            return cur_len;
        }
        let mut out_len = cur_len;
        // Prefer 4-gram match at the tail of DFlash2's 8-token block
        let k4 = Self::hash4(block[cur_len - 4], block[cur_len - 3], block[cur_len - 2], block[cur_len - 1]);
        let bi4 = (k4 as usize) & Self::MASK;
        let mut matched_pos: Option<usize> = None;
        for &(key, pos) in &self.buckets[bi4] {
            let p = pos as usize;
            if key == k4
                && p >= 4
                && p + 4 <= self.hist.len()
                && self.hist[p - 4] == block[cur_len - 4]
                && self.hist[p - 3] == block[cur_len - 3]
                && self.hist[p - 2] == block[cur_len - 2]
                && self.hist[p - 1] == block[cur_len - 1]
            {
                matched_pos = Some(p);
                break;
            }
        }
        if matched_pos.is_none() {
            let k3 = Self::hash3(block[cur_len - 3], block[cur_len - 2], block[cur_len - 1]);
            let bi3 = (k3 as usize) & Self::MASK;
            for &(key, pos) in &self.buckets[bi3] {
                let p = pos as usize;
                if key == k3
                    && p >= 3
                    && p + 4 <= self.hist.len()
                    && self.hist[p - 3] == block[cur_len - 3]
                    && self.hist[p - 2] == block[cur_len - 2]
                    && self.hist[p - 1] == block[cur_len - 1]
                {
                    matched_pos = Some(p);
                    break;
                }
            }
        }
        if let Some(p) = matched_pos {
            let avail = (self.hist.len() - p).min(MAX_VERIFY_W - cur_len);
            if avail >= 8 {
                for j in 0..8 {
                    block[cur_len + j] = self.hist[p + j];
                }
                out_len = cur_len + 8;
            } else if avail >= 4 {
                for j in 0..4 {
                    block[cur_len + j] = self.hist[p + j];
                }
                out_len = cur_len + 4;
            }
        }
        out_len
    }
}

struct QsaSlotBufs {
    k_cache: DeviceBuffer,
    v_cache: DeviceBuffer,
    kv_scales: DeviceBuffer,
    idx_k_tail: DeviceBuffer,
    idx_k_pool_and_sc: DeviceBuffer, // [max_pools * idx_hd (u8) | max_pools * 2 (f16)]
}

struct GdnSlotBufs {
    ssm_state: DeviceBuffer,
    conv_state: DeviceBuffer,
}

#[derive(Default)]
struct PromptCheckpoint {
    previous: [Option<u32>; 2],
    state: Option<DeviceBuffer>,
}

#[derive(Default)]
struct PromptCache {
    keys: PromptCacheKeys,
    boundary: PromptCheckpoint,
    end: PromptCheckpoint,
}

impl PromptCache {
    fn invalidate(&mut self) {
        self.keys.invalidate();
    }

    fn lookup(&mut self, ids: &[u32], scoring: bool, draft: bool) -> Option<(&PromptCheckpoint, usize)> {
        let (is_boundary, hit) = self.keys.lookup(ids, scoring, draft)?;
        let saved = if is_boundary { &self.boundary } else { &self.end };
        Some((saved, hit))
    }
}

struct SeqSlot {
    ple_hist: DeviceBuffer,
    d_ple_prev: DeviceBuffer,
    gdn: Vec<GdnSlotBufs>,
    qsa: Vec<QsaSlotBufs>,
    ple_prev: [Option<u32>; 2],
    pos: usize,
    suffix: SuffixHashTable,
}

struct Qwen4Scratch {
    tok_ids: DeviceBuffer,         // i32 [max_m]
    res_hc: DeviceBuffer,          // bf16 [max_m, hc * H]
    xn_hc: DeviceBuffer,           // bf16 [max_m, hc * H]
    hc_lo_inj: DeviceBuffer,       // f32 [max_m, lr + hc]
    hc_lo_bf16: DeviceBuffer,      // bf16 [max_m, lr]
    hc_gate_bf16: DeviceBuffer,    // bf16 [max_m, hc * H] (used for prefill M > 16)
    hc_inject: DeviceBuffer,       // f32 [max_m, hc]
    mixed_bf16: DeviceBuffer,      // bf16 [max_m, H]
    blk_out: DeviceBuffer,         // bf16 [max_m, H]
    // PLE
    ple_emb_host: HostMappedBuffer,// bf16 [max_m, ple_embed_dim] (pinned host staging)
    ple_emb_dev: DeviceBuffer,     // bf16 [max_m, ple_embed_dim] (fast VRAM copy: 2us vs 2.3ms PCIe!)
    ple_kv_out: DeviceBuffer,      // bf16 [max_m, (hc + 1) * H]
    ple_gated: DeviceBuffer,       // bf16 [max_m, hc * H]
    ple_normed: DeviceBuffer,      // bf16 [max_m, hc * H]
    // GDN
    gdn_qkvz: DeviceBuffer,        // bf16 [max_m, conv_dim + val_dim + 2 * n_v_heads]
    gdn_q: DeviceBuffer,           // f32 [max_m, key_dim]
    gdn_k: DeviceBuffer,           // f32 [max_m, key_dim]
    gdn_v: DeviceBuffer,           // f32 [max_m, val_dim]
    gdn_beta: DeviceBuffer,        // f32 [max_m, n_v_heads]
    gdn_decay: DeviceBuffer,       // f32 [max_m, n_v_heads]
    gdn_attn_raw: DeviceBuffer,    // f32 [max_m, val_dim]
    gdn_gated: DeviceBuffer,       // bf16 [max_m, val_dim]
    gdn_wy_w: DeviceBuffer,        // bf16 [max_m, val_dim]
    gdn_wy_u: DeviceBuffer,        // bf16 [max_m, val_dim]
    gdn_wy_ksc: DeviceBuffer,      // bf16 [max_m, val_dim]
    gdn_wy_qk: DeviceBuffer,       // bf16 [n_v_heads, max_m/32, 1024]
    gdn_wy_g: DeviceBuffer,        // f32 [n_v_heads, max_m]
    // GDN speculative taps (`[n_gdn, MAX_VERIFY_W, ...]`)
    gdn_tap_k: DeviceBuffer,
    gdn_tap_v: DeviceBuffer,
    gdn_tap_beta: DeviceBuffer,
    gdn_tap_decay: DeviceBuffer,
    gdn_tap_qkv: DeviceBuffer,
    gdn_ssm_ptrs: DeviceBuffer,    // u64 [n_gdn] (slot 0)
    gdn_conv_ptrs: DeviceBuffer,   // u64 [n_gdn] (slot 0)
    // QSA
    qsa_pack: DeviceBuffer,        // bf16 [max_m, qsa_pack_cols]
    qsa_q: DeviceBuffer,           // bf16 [max_m, nh * hd]
    qsa_gate: DeviceBuffer,        // bf16 [max_m, nh * hd]
    qsa_idx_q: DeviceBuffer,       // bf16 [max_m, idx_nh * idx_hd]
    qsa_attn_out: DeviceBuffer,    // bf16 [max_m, nh * hd]
    qsa_pool_scores: DeviceBuffer, // f32 [max_m_qsa, max_pools]
    qsa_sel_indices: DeviceBuffer, // i32 [max_m_qsa, top_k + kpool]
    qsa_sel_counts: DeviceBuffer,  // i32 [max_m]
    qsa_split_lse: DeviceBuffer,   // f32 [max_m_qsa, nh, max_splits, 2]
    qsa_split_acc: DeviceBuffer,   // f32 [max_m_qsa, nh, max_splits, hd]
    // MoE + Shared Expert
    moe_logits: DeviceBuffer,      // f32 [max_m, n_experts]
    moe_ids: DeviceBuffer,         // i32 [max_m * top_k]
    moe_weights: DeviceBuffer,     // f32 [max_m * top_k]
    moe_dst2src: DeviceBuffer,     // i32 [max_m * top_k]
    moe_offsets: DeviceBuffer,     // i32 [n_experts + 640]
    moe_xq: DeviceBuffer,          // u8 [max_m, H / 2]
    moe_xs: DeviceBuffer,          // u8 [max_m, H / 16]
    moe_xamax: DeviceBuffer,       // f32 [max_m]
    moe_mid_bf16: DeviceBuffer,    // bf16 [max_m * top_k, inter]
    moe_mid_q: DeviceBuffer,       // u8 [max_m * top_k, inter / 2]
    moe_mid_s: DeviceBuffer,       // u8 [max_m * top_k, inter / 16]
    moe_mid_amax: DeviceBuffer,    // f32 [max_m * top_k]
    moe_partials: DeviceBuffer,    // f32 [max_m * top_k, H]
    shexp_w13: DeviceBuffer,       // bf16 [max_m, 2 * inter_sh]
    shexp_mid: DeviceBuffer,       // bf16 [max_m, inter_sh]
    shexp_out: DeviceBuffer,       // bf16 [max_m, H]
    // Prefill MXFP8 GEMM activation scratch
    mxfp8_xq: DeviceBuffer,        // u8 [max_m, max_k]
    mxfp8_xs: DeviceBuffer,        // u8 [max_m, max_k / 32]
    // LM head + sampling
    argmax_scratch: DeviceBuffer,  // vals + idxs for `launch_greedy_argmax`
    out_toks: DeviceBuffer,        // i32 [MAX_BATCH_SLOTS]
    logits_f32: DeviceBuffer,      // f32 [MAX_BATCH_SLOTS, vocab] (only for stochastic sampling!)
    sample_temps: DeviceBuffer,    // f32 [MAX_BATCH_SLOTS * 4]
    sample_seeds: DeviceBuffer,    // u64 [MAX_BATCH_SLOTS]
    // DFlash2 taps + graphed round state
    df2_taps: DeviceBuffer,        // bf16 [max_m, 5 * H]
    d_pos: DeviceBuffer,           // i32 [1]
    d_anchor: DeviceBuffer,        // i32 [1]
    d_accepted: DeviceBuffer,      // i32 [1]
    verify_toks_host: HostMappedBuffer, // i32 [256] ([anchor, d1..d7] x up to 32 slots, or 1 x w<=32)
    round_out_host: HostMappedBuffer,   // i32 [512] (single-slot [64] or batched [32 x 16])
    // Multi-slot batched step buffers
    b_slot_ids: DeviceBuffer,      // i32 [MAX_BATCH_SLOTS]
    b_slot_pos: DeviceBuffer,      // i32 [MAX_BATCH_SLOTS]
    b_table_ple: DeviceBuffer,     // u64 [max_slots]
    b_table_gdn_s: DeviceBuffer,   // u64 [n_gdn * max_slots]
    b_table_gdn_c: DeviceBuffer,   // u64 [n_gdn * max_slots]
    b_table_qsa: DeviceBuffer,     // u64 [n_qsa * max_slots * 5]
    b_out_ple: DeviceBuffer,       // u64 [MAX_BATCH_SLOTS]
    b_out_gdn_s: DeviceBuffer,     // u64 [n_gdn * MAX_BATCH_SLOTS]
    b_out_gdn_c: DeviceBuffer,     // u64 [n_gdn * MAX_BATCH_SLOTS]
    b_out_qsa: DeviceBuffer,       // u64 [n_qsa * MAX_BATCH_SLOTS * 5]
    max_pools: usize,
    qsa_scores_rows: usize,
    logits_cap: usize,
}

#[derive(Default)]
struct RouteHooks {
    // Flags are (ranking bias, dispatch counts).
    active: (bool,bool),
    label_launch: bool,
    footprint: Option<HostMappedBuffer>,
    loaded: Option<u64>,
    prefix_revision: Option<u64>,
    rank: Option<DeviceBuffer>,
    totals: Option<(DeviceBuffer, HostMappedBuffer)>,
}

pub struct Qwen4Cuda {
    // Drop executables before the runner-owned buffers bound into them.
    graphs: ModeGraphs<GraphExec, DeviceKernels>,
    row_hooks: RowHooks,
    routes: RouteHooks,
    activations: activation::Hooks,
    pub full_cfg: Qwen4HfConfig,
    pub cfg: Qwen4HfConfig,
    pub opts: CudaOpts,
    pub ctx_cap: usize,
    pub chunk: usize,
    hc_split_limit: usize,
    pub n_slots: usize,
    pub slot_ctx_cap: usize,
    device_name: String,
    sm: Sm,
    ctx: Context,
    stream: Stream,
    kernels: Kernels,
    weights: Qwen4Weights,
    dflash2: Option<Qwen4DFlash2>,
    slots: Vec<SeqSlot>,
    prefix: PromptCache,
    scratch: Qwen4Scratch,
    tp_ep: Option<TpRankEndpoints>,
    persistent_grid: u32,
    // Captured proposal kernels bind either a null or a stable output pointer.
    sample_plans: Option<HostMappedBuffer>,
    grammar_table: Option<DeviceBuffer>,
    draft_confidence: Option<HostMappedBuffer>,
    graph_batch_short: [Option<GraphExec>; 6], // B in [2, 4, 8, 16, 32, 64]
    graph_batch_spec: std::collections::HashMap<(usize, usize, bool), GraphExec>, // (B, W, short_ctx)
    graph_batch_df2: std::collections::HashMap<usize, GraphExec>, // B in {8, 16, 32, 64}
    suffix: SuffixHashTable,
    cur_batch_spec_w: usize,
    max_m: usize,     // row capacity of every `max_m`-sized scratch buffer
    vram_used: usize,
}

#[path="round_timing.rs"]
pub mod timing;

/// Opt-in observations for perf_qwen4_cuda. Callbacks count model tokens,
/// including a stop token when the sink declines further output.
#[derive(Debug, serde::Serialize)]
pub struct RoundTrace {
    pub position: usize,
    pub remaining: usize,
    pub ema: f32,
    pub available: usize,
    pub requested: usize,
    pub width: usize,
    pub short_ctx: bool,
    pub graph: bool,
    pub forced: bool,
    pub matched: usize,
    pub produced: usize,
    pub delivered: usize,
    pub retained_inputs: usize,
    pub anchor: u32,
    pub next_position: usize,
    pub control_ns: u64,
    pub elapsed_us: u64,
}

/// Only the qualification harness supplies a first block of known draft IDs.
/// The target still evaluates it, including any deliberate mismatch.
#[derive(Default)]
pub struct RoundStudy {
    pub policy: RoundPolicy,
    pub ordinary: bool,
    pub first_drafts: Vec<u32>,
    pub rounds: Vec<RoundTrace>,
    pub handoff: Handoff,
    pub snapshot: Option<HandoffSnapshot>,
    pub timeline: Option<timing::Timeline>,
}

/// Study-only entry and exit points around the real single-row loop.
#[derive(Default, Clone, Copy)]
pub enum Handoff {
    #[default]
    Normal,
    CancelBeforeDelivery,
    Live { poison_discard: bool },
    Fresh { anchor: u32, emitted: usize, split_prompt: bool },
}

/// Numerical probes are evidence about the boundary, never a restorable slot.
pub struct HandoffSnapshot {
    pub position: usize,
    pub previous: [Option<u32>; 2],
    pub anchor: u32,
    pub emitted: usize,
    pub first_heads: Vec<f32>,
    pub convolution: Vec<f32>,
    pub ple: Vec<f32>,
    pub last_kv: Vec<u8>,
    pub corrupt_k_bytes_detected: usize,
}

impl Qwen4Cuda {
    pub fn open(
        dir: &Path,
        draft_path: Option<&Path>,
        ctx_len: usize,
        chunk: usize,
        opts: CudaOpts,
    ) -> Result<Self> {
        Self::open_with_device(dir, draft_path, ctx_len, chunk, opts, None)
    }

    pub fn open_with_device(
        dir: &Path,
        draft_path: Option<&Path>,
        ctx_len: usize,
        chunk: usize,
        opts: CudaOpts,
        devices_spec: Option<&str>,
    ) -> Result<Self> {
        let full_cfg = Qwen4HfConfig::load(dir)?;
        let dev = if let Some(spec) = devices_spec.filter(|s| !s.trim().is_empty()) {
            let first = spec
                .split(',')
                .next()
                .and_then(|s| s.trim().parse::<usize>().ok())
                .ok_or_else(|| anyhow::anyhow!("invalid --devices spec {spec:?}"))?;
            Device::get(first)?
        } else {
            Device::get(0)?
        };
        let sm = Sm::from_cc(dev.compute_capability()?);
        let ctx = Context::primary(&dev)?;
        let stream = Stream::new(&ctx, 0)?;
        let kernels = Kernels::load_auto(&ctx, sm)?;
        let weights = Qwen4Weights::load(
            &ctx,
            &stream,
            &kernels,
            dir,
            &full_cfg,
            opts.fp8_dense_in,
            opts.fp8_unembed,
        )?;
        Self::finish_open(
            dir,
            draft_path,
            dev,
            sm,
            ctx,
            stream,
            kernels,
            full_cfg.clone(),
            full_cfg,
            weights,
            ctx_len,
            chunk,
            opts,
            None,
        )
    }

    /// Open a 2-GPU PCIe `TP=2` pair of native HF `Qwen4` (`NVFP4` / `FP8` / `BF16` + optional `DFlash2`) runners!
    pub fn open_tp2(
        dir: &Path,
        draft_path: Option<&Path>,
        devices: [Device; 2],
        ctx_len: usize,
        chunk: usize,
        opts: CudaOpts,
    ) -> Result<(Self, Self, Arc<Tp2Comm>)> {
        let full_cfg = Qwen4HfConfig::load(dir)?;
        let local_cfg = full_cfg.sharded(2)?;
        let sm0 = Sm::from_cc(devices[0].compute_capability()?);
        let sm1 = Sm::from_cc(devices[1].compute_capability()?);
        let ctx0 = Context::primary(&devices[0])?;
        let ctx1 = Context::primary(&devices[1])?;
        let (_, total0) = ctx0.mem_info().unwrap_or((0, 0));
        let (_, total1) = ctx1.mem_info().unwrap_or((0, 0));
        let s0 = Stream::new(&ctx0, 0)?;
        let s1 = Stream::new(&ctx1, 0)?;
        let k0 = Kernels::load_auto(&ctx0, sm0)?;
        let k1 = Kernels::load_auto(&ctx1, sm1)?;

        let min_vram = total0.min(total1);
        let max_ch = if min_vram > 0 && min_vram < 20 * (1usize << 30) { 1024 } else { 2048 };
        let eff_chunk = chunk.clamp(64, max_ch);
        let max_rows = eff_chunk.max(MAX_BATCH_SLOTS);
        let syncs_per_step = (2 * full_cfg.num_hidden_layers + 16) as i32;
        let comm = Arc::new(Tp2Comm::open_auto(
            &ctx0,
            &ctx1,
            &k0,
            &k1,
            max_rows,
            full_cfg.hidden_size,
            syncs_per_step.max(TP2_DEFAULT_SYNCS_PER_STEP),
        )?);

        let w0 = Qwen4Weights::load_sharded(
            &ctx0,
            &s0,
            &k0,
            dir,
            &full_cfg,
            &local_cfg,
            opts.fp8_dense_in,
            opts.fp8_unembed,
            0,
            2,
            None,
        )?;
        let w1 = Qwen4Weights::load_sharded(
            &ctx1,
            &s1,
            &k1,
            dir,
            &full_cfg,
            &local_cfg,
            opts.fp8_dense_in,
            opts.fp8_unembed,
            1,
            2,
            Some(&w0.embed_w),
        )?;

        let r0 = Self::finish_open(
            dir,
            draft_path,
            devices[0],
            sm0,
            ctx0,
            s0,
            k0,
            full_cfg.clone(),
            local_cfg.clone(),
            w0,
            ctx_len,
            eff_chunk,
            opts,
            Some(comm.endpoints[0].clone()),
        )?;
        let r1 = Self::finish_open(
            dir,
            draft_path,
            devices[1],
            sm1,
            ctx1,
            s1,
            k1,
            full_cfg,
            local_cfg,
            w1,
            ctx_len,
            eff_chunk,
            opts,
            Some(comm.endpoints[1].clone()),
        )?;
        Ok((r0, r1, comm))
    }

    pub fn open_tp2_simulated_on_single_gpu(
        dir: &Path,
        draft_path: Option<&Path>,
        dev: Device,
        ctx_len: usize,
        chunk: usize,
        opts: CudaOpts,
    ) -> Result<(Self, Self, Arc<Tp2Comm>)> {
        Self::open_tp2(dir, draft_path, [dev, dev], ctx_len, chunk, opts)
    }

    #[allow(clippy::too_many_arguments)]
    fn finish_open(
        dir: &Path,
        draft_path: Option<&Path>,
        dev: Device,
        sm: Sm,
        ctx: Context,
        stream: Stream,
        kernels: Kernels,
        full_cfg: Qwen4HfConfig,
        cfg: Qwen4HfConfig,
        mut weights: Qwen4Weights,
        ctx_len: usize,
        chunk: usize,
        opts: CudaOpts,
        tp_ep: Option<TpRankEndpoints>,
    ) -> Result<Self> {
        ctx.bind()?;
        let device_name = dev.name()?;
        let (free_before, total_vram) = ctx.mem_info()?;

        let n_slots = std::env::var("LUNATIC_SLOTS")
            .ok()
            .and_then(|s| s.parse::<usize>().ok())
            .unwrap_or(1)
            .clamp(1, MAX_BATCH_SLOTS);
        let vram_ch_cap = if total_vram > 0 && total_vram < 20 * (1usize << 30) {
            1024
        } else if n_slots > 16 {
            2048
        } else {
            4096
        };
        let eff_chunk = chunk.clamp(64, vram_ch_cap);

        // Auto-load DFlash2 if enabled and found (bundled `dflash2/` or `--draft` or sibling `Qwen4-35B-A3B-Dflash2`)
        let dflash2 = if opts.load_mtp {
            if let Some(df_dir) = DFlash2Config::resolve_dir(dir, draft_path) {
                let st_main = crate::safetensors::Safetensors::open_dir(dir)?;
                let emb_name = if st_main.has("model.language_model.embed_tokens.weight") {
                    "model.language_model.embed_tokens.weight"
                } else {
                    "model.embed_tokens.weight"
                };
                let emb_bytes = st_main.get(emb_name, crate::safetensors::Dtype::Bf16, &[full_cfg.vocab_size, full_cfg.hidden_size])?;
                Some(Qwen4DFlash2::load_ex(
                    &ctx,
                    &stream,
                    &kernels,
                    dir,
                    &df_dir,
                    DFlash2Config::load(&df_dir)?,
                    emb_bytes,
                    &weights.lm_head,
                    full_cfg.vocab_size,
                    eff_chunk.max(verification_rows(n_slots, true)),
                    n_slots,
                    opts.fp8_mtp,
                    None,
                    tp_ep.is_some(),
                )?)
            } else {
                None
            }
        } else {
            None
        };

        // Compute per-slot context capacity that safely fits remaining VRAM
        let free_after_w = ctx.memory_for_slots()?;
        let n_gdn = cfg.num_gdn_layers();
        let n_qsa = cfg.num_qsa_layers();
        let state_is_bf16 = n_slots > 1 || env_flag("Q4_SSM_BF16");
        let kv_fp8 = opts.kv_fp8;
        let gdn_state_bytes_per_slot = n_gdn
            * (cfg.linear_num_value_heads * cfg.linear_value_head_dim * cfg.linear_value_head_dim * if state_is_bf16 { 2 } else { 4 }
                + (cfg.linear_conv_kernel_dim - 1) * cfg.gdn_conv_dim() * 2);
        let ple_hist_bytes_per_slot = cfg.ple_hist_len() * cfg.hc_dim() * 2;
        let kv_bytes_per_tok = n_qsa
            * (2 * cfg.qsa_kv_dim() * if kv_fp8 { 1 } else { 2 }
                + if kv_fp8 { 2 * cfg.num_key_value_heads * 2 } else { 0 }
                + cfg.indexer_head_dim / cfg.indexer_compress_ratio
                + 2);

        // Reserve ~1.4 GiB for scratch + driver headroom
        let scratch_reserve = 1_500_000_000usize;
        let avail_for_slots = free_after_w.saturating_sub(scratch_reserve);
        let tail_cap = eff_chunk.max(MAX_VERIFY_W) + cfg.indexer_compress_ratio - 1;
        let tail_bytes = tail_cap * cfg.indexer_head_dim * std::mem::size_of::<f32>();
        let fixed_per_slot = gdn_state_bytes_per_slot + ple_hist_bytes_per_slot + n_qsa * tail_bytes;
        let max_ctx_fit = if avail_for_slots > n_slots * fixed_per_slot {
            ((avail_for_slots - n_slots * fixed_per_slot) / (n_slots * kv_bytes_per_tok.max(1))) & !63
        } else {
            2048
        };
        let slot_ctx_cap = ctx_len.min(max_ctx_fit.max(1024)).min(cfg.max_position_embeddings);
        let max_pools = slot_ctx_cap.div_ceil(cfg.indexer_compress_ratio).max(64);

        let mut slots = Vec::with_capacity(n_slots);
        for _ in 0..n_slots {
            let ple_hist = DeviceBuffer::alloc(&ctx, ple_hist_bytes_per_slot.max(16))?;
            ple_hist.zero()?;
            let d_ple_prev = DeviceBuffer::alloc(&ctx, 32)?;
            d_ple_prev.write(0, bytemuck::cast_slice(&[-1i32; 8]))?;
            let mut gdn = Vec::with_capacity(n_gdn);
            for _ in 0..n_gdn {
                let ssm_b = DeviceBuffer::alloc(
                    &ctx,
                    cfg.linear_num_value_heads * cfg.linear_value_head_dim * cfg.linear_value_head_dim * if state_is_bf16 { 2 } else { 4 },
                )?;
                let conv_b = DeviceBuffer::alloc(&ctx, (cfg.linear_conv_kernel_dim - 1) * cfg.gdn_conv_dim() * 2)?;
                ssm_b.zero()?;
                conv_b.zero()?;
                gdn.push(GdnSlotBufs { ssm_state: ssm_b, conv_state: conv_b });
            }
            let mut qsa = Vec::with_capacity(n_qsa);
            for _ in 0..n_qsa {
                let kv_elem = if kv_fp8 { 1 } else { 2 };
                let k_cache = DeviceBuffer::alloc(&ctx, slot_ctx_cap * cfg.qsa_kv_dim() * kv_elem)?;
                let v_cache = DeviceBuffer::alloc(&ctx, slot_ctx_cap * cfg.qsa_kv_dim() * kv_elem)?;
                let kv_scales = DeviceBuffer::alloc(&ctx, if kv_fp8 { slot_ctx_cap * 2 * cfg.num_key_value_heads * 2 } else { 16 })?;
                let idx_k_tail = DeviceBuffer::alloc(&ctx, tail_bytes)?;
                let idx_k_pool_and_sc = DeviceBuffer::alloc(&ctx, max_pools * cfg.indexer_head_dim + max_pools * 2 + 64)?;
                idx_k_tail.zero()?;
                qsa.push(QsaSlotBufs {
                    k_cache,
                    v_cache,
                    kv_scales,
                    idx_k_tail,
                    idx_k_pool_and_sc,
                });
            }
            slots.push(SeqSlot {
                ple_hist,
                d_ple_prev,
                gdn,
                qsa,
                ple_prev: [None, None],
                pos: 0,
                suffix: SuffixHashTable::new(),
            });
        }

        if let Some(ple) = weights.ple_table.as_mut() {
            let avail_after_slots = ctx.memory_for_slots().unwrap_or(0);
            let tp_w = if tp_ep.is_some() { 2 } else { 1 };
            let upload_ok = crate::host::should_upload_device_ple(
                avail_after_slots,
                ple.total_bytes(),
                n_slots,
                tp_w,
                env_flag("LUNATIC_DEVICE_PLE") && !env_flag("LUNATIC_NO_DEVICE_PLE"),
            );
            if upload_ok {
                if let Ok(Some(dev_ple)) = ple.try_upload_device(&ctx) {
                    weights.device_ple = Some(dev_ple);
                } else {
                    ple.spawn_background_warm();
                }
            } else {
                ple.spawn_background_warm();
            }
        }

        // Build slot pointer tables on device
        let mut h_ple = Vec::with_capacity(n_slots);
        let mut h_gdn_s = Vec::with_capacity(n_gdn * n_slots);
        let mut h_gdn_c = Vec::with_capacity(n_gdn * n_slots);
        let mut h_qsa = Vec::with_capacity(n_qsa * n_slots * 5);
        for s in &slots {
            h_ple.push(s.ple_hist.ptr());
        }
        for l in 0..n_gdn {
            for s in &slots {
                h_gdn_s.push(s.gdn[l].ssm_state.ptr());
                h_gdn_c.push(s.gdn[l].conv_state.ptr());
            }
        }
        for l in 0..n_qsa {
            for s in &slots {
                h_qsa.push(s.qsa[l].k_cache.ptr());
                h_qsa.push(s.qsa[l].v_cache.ptr());
                h_qsa.push(s.qsa[l].kv_scales.ptr());
                h_qsa.push(s.qsa[l].idx_k_tail.ptr());
                h_qsa.push(s.qsa[l].idx_k_pool_and_sc.ptr());
            }
        }
        let s0_gdn_s: Vec<u64> = (0..n_gdn).map(|l| slots[0].gdn[l].ssm_state.ptr()).collect();
        let s0_gdn_c: Vec<u64> = (0..n_gdn).map(|l| slots[0].gdn[l].conv_state.ptr()).collect();

        let max_spec_m = verification_rows(n_slots, dflash2.is_some());
        let max_m = eff_chunk.max(max_spec_m);
        let spark_batch = sm == Sm::Sm121a && tp_ep.is_none() && n_slots > 1;
        let hc_split_limit = hc_split_limit(eff_chunk, max_spec_m, spark_batch);
        let hc_partial_rows = max_m.max(16 * 8).max(MAX_VERIFY_W * 2).max(hc_split_limit);
        let logits_cap = max_spec_m.min(256);
        let h = cfg.hidden_size;
        let hc = cfg.hc_count;
        let hc_dim = cfg.hc_dim();
        let lr = cfg.hc_lowrank;
        let cd = cfg.gdn_conv_dim();
        let vd = cfg.gdn_val_dim();
        let kd = cfg.gdn_key_dim();
        let nv = cfg.linear_num_value_heads;
        let qsa_pack_cols = cfg.qsa_q_dim() * 2 + 2 * cfg.qsa_kv_dim() + (cfg.indexer_n_heads + 1) * cfg.indexer_head_dim;
        let top_k = cfg.num_experts_per_tok;
        let inter = cfg.moe_intermediate_size;
        let inter_sh = cfg.shared_expert_intermediate_size;
        let max_splits = 16usize;
        let qsa_scores_rows = MAX_BATCH_SLOTS.max(256); // sub-batch QSA indexer/attn in tiles of 256 during prefill!
        let split_rows = MAX_BATCH_SLOTS.max(64); // split-K buffers only used when m < 128 (num_splits > 1)

        let num_vocab_tiles = weights.local_vocab.div_ceil(16);
        let argmax_vals_b = align256((max_spec_m * num_vocab_tiles).max(2048) * 4);
        let argmax_idxs_b = align256((max_spec_m * num_vocab_tiles).max(2048) * 4);

        let scratch = Qwen4Scratch {
            tok_ids: DeviceBuffer::alloc(&ctx, max_m * 4)?,
            res_hc: DeviceBuffer::alloc(&ctx, max_m * hc_dim * 2)?,
            xn_hc: DeviceBuffer::alloc(&ctx, max_m * hc_dim * 2)?,
            hc_lo_inj: DeviceBuffer::alloc(&ctx, hc_partial_rows * (lr + hc) * 4)?,
            hc_lo_bf16: DeviceBuffer::alloc(&ctx, max_m * lr * 2)?,
            hc_gate_bf16: DeviceBuffer::alloc(&ctx, max_m * hc_dim * 2)?,
            hc_inject: DeviceBuffer::alloc(&ctx, max_m * hc * 4)?,
            mixed_bf16: DeviceBuffer::alloc(&ctx, max_m * h * 2)?,
            blk_out: DeviceBuffer::alloc(&ctx, max_m * h * 2)?,
            ple_emb_host: HostMappedBuffer::alloc_zeroed(&ctx, max_m * cfg.ple_embed_dim.max(16) * 2)?,
            ple_emb_dev: DeviceBuffer::alloc(&ctx, max_m * cfg.ple_embed_dim.max(16) * 2)?,
            ple_kv_out: DeviceBuffer::alloc(&ctx, max_m * (hc + 1) * h * 2)?,
            ple_gated: DeviceBuffer::alloc(&ctx, max_m * hc_dim * 2)?,
            ple_normed: DeviceBuffer::alloc(&ctx, max_m * hc_dim * 2)?,
            gdn_qkvz: DeviceBuffer::alloc(&ctx, max_m * (cd + vd + 2 * nv) * 2)?,
            gdn_q: DeviceBuffer::alloc(&ctx, max_m * kd * 4)?,
            gdn_k: DeviceBuffer::alloc(&ctx, max_m * kd * 4)?,
            gdn_v: DeviceBuffer::alloc(&ctx, max_m * vd * 4)?,
            gdn_beta: DeviceBuffer::alloc(&ctx, max_m * nv * 4)?,
            gdn_decay: DeviceBuffer::alloc(&ctx, max_m * nv * 4)?,
            gdn_attn_raw: DeviceBuffer::alloc(&ctx, max_m * vd * 4)?,
            gdn_gated: DeviceBuffer::alloc(&ctx, max_m * vd * 2)?,
            gdn_wy_w: DeviceBuffer::alloc(&ctx, max_m * vd * 2)?,
            gdn_wy_u: DeviceBuffer::alloc(&ctx, max_m * vd * 2)?,
            gdn_wy_ksc: DeviceBuffer::alloc(&ctx, max_m * vd * 2)?,
            gdn_wy_qk: DeviceBuffer::alloc(&ctx, nv * max_m.div_ceil(32) * 1024 * 2)?,
            gdn_wy_g: DeviceBuffer::alloc(&ctx, nv * max_m * 4)?,
            gdn_tap_k: DeviceBuffer::alloc(&ctx, n_gdn * max_spec_m * kd * 4)?,
            gdn_tap_v: DeviceBuffer::alloc(&ctx, n_gdn * max_spec_m * vd * 4)?,
            gdn_tap_beta: DeviceBuffer::alloc(&ctx, n_gdn * max_spec_m * nv * 4)?,
            gdn_tap_decay: DeviceBuffer::alloc(&ctx, n_gdn * max_spec_m * nv * 4)?,
            gdn_tap_qkv: DeviceBuffer::alloc(&ctx, n_gdn * max_spec_m * (cd + vd + 2 * nv) * 2)?,
            gdn_ssm_ptrs: crate::weights::upload_bytes(&ctx, bytemuck::cast_slice(&s0_gdn_s))?,
            gdn_conv_ptrs: crate::weights::upload_bytes(&ctx, bytemuck::cast_slice(&s0_gdn_c))?,
            qsa_pack: DeviceBuffer::alloc(&ctx, max_m * qsa_pack_cols * 2)?,
            qsa_q: DeviceBuffer::alloc(&ctx, max_m * cfg.qsa_q_dim() * 2)?,
            qsa_gate: DeviceBuffer::alloc(&ctx, max_m * cfg.qsa_q_dim() * 2)?,
            qsa_idx_q: DeviceBuffer::alloc(&ctx, max_m * cfg.indexer_n_heads * cfg.indexer_head_dim * 2)?,
            qsa_attn_out: DeviceBuffer::alloc(&ctx, max_m * cfg.qsa_q_dim() * 2)?,
            qsa_pool_scores: DeviceBuffer::alloc(&ctx, qsa_scores_rows * max_pools * 4)?,
            qsa_sel_indices: DeviceBuffer::alloc(&ctx, qsa_scores_rows * (cfg.indexer_budget + cfg.indexer_compress_ratio) * 4)?,
            qsa_sel_counts: DeviceBuffer::alloc(&ctx, max_m * 4)?,
            qsa_split_lse: DeviceBuffer::alloc(&ctx, split_rows * cfg.num_attention_heads * max_splits * 2 * 4)?,
            qsa_split_acc: DeviceBuffer::alloc(&ctx, split_rows * cfg.num_attention_heads * max_splits * cfg.head_dim * 4)?,
            moe_logits: DeviceBuffer::alloc(&ctx, max_m * cfg.num_experts * 4)?,
            moe_ids: DeviceBuffer::alloc(&ctx, max_m * top_k * 4)?,
            moe_weights: DeviceBuffer::alloc(&ctx, max_m * top_k * 4)?,
            moe_dst2src: DeviceBuffer::alloc(&ctx, max_m * top_k * 4)?,
            moe_offsets: {
                let b = DeviceBuffer::alloc(&ctx, (cfg.num_experts + 640) * 4)?;
                b.zero()?;
                b
            },
            moe_xq: DeviceBuffer::alloc(&ctx, max_m * (h / 2))?,
            moe_xs: DeviceBuffer::alloc(&ctx, max_m * (h / 16))?,
            moe_xamax: DeviceBuffer::alloc(&ctx, max_m * 4)?,
            moe_mid_bf16: DeviceBuffer::alloc(&ctx, max_m * top_k * inter * 2)?,
            moe_mid_q: DeviceBuffer::alloc(&ctx, max_m * top_k * (inter / 2))?,
            moe_mid_s: DeviceBuffer::alloc(&ctx, max_m * top_k * (inter / 16))?,
            moe_mid_amax: DeviceBuffer::alloc(&ctx, max_m * top_k * 4)?,
            moe_partials: DeviceBuffer::alloc(&ctx, max_m * top_k * h * 4)?,
            shexp_w13: DeviceBuffer::alloc(&ctx, max_m * 2 * inter_sh * 2)?,
            shexp_mid: DeviceBuffer::alloc(&ctx, max_m * inter_sh * 2)?,
            shexp_out: DeviceBuffer::alloc(&ctx, max_m * h * 2)?,
            mxfp8_xq: DeviceBuffer::alloc(&ctx, max_m * hc_dim.max(5 * h).max(cfg.qsa_q_dim()).max(vd))?,
            mxfp8_xs: DeviceBuffer::alloc(&ctx, max_m * (hc_dim.max(5 * h).max(cfg.qsa_q_dim()).max(vd) / 32))?,
            argmax_scratch: DeviceBuffer::alloc(&ctx, argmax_vals_b + argmax_idxs_b)?,
            out_toks: DeviceBuffer::alloc(&ctx, max_spec_m * 4)?,
            logits_f32: DeviceBuffer::alloc(&ctx, logits_cap * weights.local_vocab * 4)?,
            sample_temps: DeviceBuffer::alloc(&ctx, MAX_BATCH_SLOTS * 4 * 4)?,
            sample_seeds: DeviceBuffer::alloc(&ctx, MAX_BATCH_SLOTS * 8)?,
            df2_taps: DeviceBuffer::alloc(&ctx, max_m * 5 * h * 2)?,
            d_pos: DeviceBuffer::alloc(&ctx, MAX_BATCH_SLOTS * 4)?,
            d_anchor: DeviceBuffer::alloc(&ctx, MAX_BATCH_SLOTS * 4)?,
            d_accepted: DeviceBuffer::alloc(&ctx, MAX_BATCH_SLOTS * 4)?,
            verify_toks_host: HostMappedBuffer::alloc_zeroed(&ctx, max_spec_m * 4)?,
            round_out_host: HostMappedBuffer::alloc_zeroed(&ctx, (MAX_BATCH_SLOTS * 64).max(64) * 4)?,
            b_slot_ids: DeviceBuffer::alloc(&ctx, MAX_BATCH_SLOTS * 4)?,
            b_slot_pos: DeviceBuffer::alloc(&ctx, max_spec_m * 4)?,
            b_table_ple: crate::weights::upload_bytes(&ctx, bytemuck::cast_slice(&h_ple))?,
            b_table_gdn_s: crate::weights::upload_bytes(&ctx, bytemuck::cast_slice(&h_gdn_s))?,
            b_table_gdn_c: crate::weights::upload_bytes(&ctx, bytemuck::cast_slice(&h_gdn_c))?,
            b_table_qsa: crate::weights::upload_bytes(&ctx, bytemuck::cast_slice(&h_qsa))?,
            b_out_ple: DeviceBuffer::alloc(&ctx, MAX_BATCH_SLOTS * 8)?,
            b_out_gdn_s: DeviceBuffer::alloc(&ctx, n_gdn * MAX_BATCH_SLOTS * 8)?,
            b_out_gdn_c: DeviceBuffer::alloc(&ctx, n_gdn * MAX_BATCH_SLOTS * 8)?,
            b_out_qsa: DeviceBuffer::alloc(&ctx, n_qsa * max_spec_m * 5 * 8)?,
            max_pools,
            qsa_scores_rows,
            logits_cap,
        };

        let persistent_grid = kernels.persistent_cta_grid("ink2_nvfp4_mlp_persistent", 128, 2).unwrap_or(kernels.sm_count);
        let (free_end, _) = ctx.mem_info()?;
        let vram_used = total_vram.saturating_sub(free_end);
        let _ = free_before;

        let target = if n_slots == 1 && tp_ep.is_none() && cfg.num_experts_per_tok == 8 {
            inference_programs::activation::register_target(inference_programs::activation::Target {
                model: dir.canonicalize()?.to_string_lossy().into_owned(),
                qsa: weights.layers.iter().map(|l| matches!(l.mixer, Qwen4MixerWeights::Qsa(_))).collect(),
                hidden: cfg.hidden_size, experts: cfg.num_experts, heads: cfg.num_attention_heads,
            })?
        } else { None };
        Ok(Self {
            full_cfg,
            cfg,
            opts,
            ctx_cap: slot_ctx_cap,
            chunk: eff_chunk,
            hc_split_limit,
            n_slots,
            slot_ctx_cap,
            device_name,
            sm,
            ctx,
            stream,
            kernels,
            weights,
            dflash2,
            slots,
            prefix: PromptCache::default(),
            scratch,
            tp_ep,
            persistent_grid,
            graphs: ModeGraphs::new(),
            row_hooks: RowHooks::default(),
            routes: RouteHooks::default(),
            activations: activation::Hooks::new(target),
            sample_plans: None,
            grammar_table: None,
            draft_confidence: None,
            graph_batch_short: [None, None, None, None, None, None],
            graph_batch_spec: std::collections::HashMap::new(),
            graph_batch_df2: std::collections::HashMap::new(),
            suffix: SuffixHashTable::new(),
            cur_batch_spec_w: 8,
            max_m,
            vram_used,
        })
    }

    pub fn device_name(&self) -> &str { &self.device_name }
    pub fn sm(&self) -> Sm { self.sm }
    pub fn has_draft(&self) -> bool { self.dflash2.is_some() }
    pub fn kv_fp8(&self) -> bool { self.opts.kv_fp8 }
    pub fn num_slots(&self) -> usize { self.n_slots }
    pub fn slot_ctx_cap(&self) -> usize { self.slot_ctx_cap }
    pub fn vram_used_bytes(&self) -> usize { self.vram_used }

    /// Operator snapshot requested by the worker before admitting the next job.
    /// Query memory only here, never inside the timed decoding loop.
    pub fn mode_stats(&self) -> Result<ModeStats> {
        let (free_bytes, total_bytes) = self.ctx.mem_info()?;
        let mut stats = self.graphs.stats.clone();
        stats.cached_tokens = self.last_prefix_hit();
        stats.free_bytes = free_bytes;
        stats.total_bytes = total_bytes;
        Ok(stats)
    }

    pub fn reset(&mut self) -> Result<()> {
        self.ctx.bind()?;
        self.reset_seq_slot(0)?;
        self.suffix.clear();
        if let Some(df2) = &mut self.dflash2 {
            df2.reset(&self.stream)?;
        }
        self.stream.synchronize()
    }

    pub fn reset_seq_slot(&mut self, slot: usize) -> Result<()> {
        self.ctx.bind()?;
        ensure!(slot < self.n_slots, "slot {slot} >= n_slots {}", self.n_slots);
        if slot == 0 {
            self.prefix.invalidate();
        }
        let s = &mut self.slots[slot];
        s.ple_hist.zero_async(&self.stream)?;
        for g in &s.gdn {
            g.ssm_state.zero_async(&self.stream)?;
            g.conv_state.zero_async(&self.stream)?;
        }
        for q in &s.qsa {
            q.idx_k_tail.zero_async(&self.stream)?;
        }
        s.d_ple_prev.write_async(0, bytemuck::cast_slice(&[-1i32; 8]), &self.stream)?;
        s.ple_prev = [None, None];
        s.pos = 0;
        s.suffix.clear();
        Ok(())
    }

    pub fn has_device_ple(&self) -> bool {
        self.weights.device_ple.is_some()
    }

    pub fn seed_prediction(&mut self, toks: &[u32]) {
        if !toks.is_empty() {
            self.suffix.push_tokens(toks);
            if !self.slots.is_empty() {
                self.slots[0].suffix.push_tokens(toks);
            }
        }
    }

    fn make_dev_ple_args(&self, slot: usize, tok_ids_ptr: u64, m: usize, d_accepted: u64) -> Option<Q4PleDevGatherArgs> {
        let dp = self.weights.device_ple.as_ref()?;
        Some(Q4PleDevGatherArgs {
            multipliers: dp.multipliers,
            shard_ptrs: dp.d_shard_ptrs.ptr(),
            prefix_rows: dp.d_prefix_rows.ptr(),
            tok_ids: tok_ids_ptr,
            d_prev: self.slots[slot].d_ple_prev.ptr(),
            fp8_lut: dp.fp8_lut.as_ref().map_or(0, DeviceBuffer::ptr),
            out_bf16: self.scratch.ple_emb_dev.ptr(),
            d_accepted,
            head_offsets: dp.head_offsets,
            head_vocab_sizes: dp.head_vocab_sizes,
            m: m as i32,
            n_shards: dp.n_shards as i32,
            ngram_size: dp.ngram_size as i32,
            heads_per_ngram: dp.heads_per_ngram as i32,
            n_heads: dp.n_heads as i32,
            head_dim: dp.head_dim as i32,
            eos_token_id: dp.eos_token_id,
            is_fp8: i32::from(dp.is_fp8),
        })
    }

    fn fill_ple_host_seq(&mut self, slot: usize, toks: &[u32], advance_prev: bool) {
        if self.weights.device_ple.is_some() {
            if advance_prev {
                let mut prev = self.slots[slot].ple_prev;
                for &tok in toks {
                    prev = [Some(tok), prev[0]];
                }
                self.slots[slot].ple_prev = prev;
            }
            return;
        }
        let Some(ple) = &self.weights.ple_table else {
            return;
        };
        let mut prev = self.slots[slot].ple_prev;
        let dst_bytes = self.scratch.ple_emb_host.host_slice_mut();
        let dst_u16: &mut [u16] = bytemuck::cast_slice_mut(dst_bytes);
        let ed = self.cfg.ple_embed_dim;
        for (i, &tok) in toks.iter().enumerate() {
            ple.gather_token_bf16(tok, &prev, &mut dst_u16[i * ed..(i + 1) * ed]);
            prev = [Some(tok), prev[0]];
        }
        if advance_prev {
            self.slots[slot].ple_prev = prev;
        }
    }

    fn fill_ple_host_batched(&mut self, slot_ids: &[usize], toks: &[u32]) {
        let Some(ple) = &self.weights.ple_table else {
            return;
        };
        let dst_bytes = self.scratch.ple_emb_host.host_slice_mut();
        let dst_u16: &mut [u16] = bytemuck::cast_slice_mut(dst_bytes);
        let ed = self.cfg.ple_embed_dim;
        for (b, (&sl, &tok)) in slot_ids.iter().zip(toks.iter()).enumerate() {
            let prev = self.slots[sl].ple_prev;
            ple.gather_token_bf16(tok, &prev, &mut dst_u16[b * ed..(b + 1) * ed]);
            self.slots[sl].ple_prev = [Some(tok), prev[0]];
        }
    }

    /// Launch Hyper-Connection mix (`hc_down_inject -> silu_split -> hc_up_mix_fused` or prefill GEMM).
    #[allow(clippy::too_many_arguments)]
    fn launch_hc_mix(
        &self,
        hc_w: &crate::qwen4_weights::Qwen4HcWeights,
        m: usize,
        verify_rows: bool,
        down_splits: u32,
        tap_col_off: Option<usize>,
        mxfp8_sc: Option<(u64, u64)>,
    ) -> Result<()> {
        let h = self.cfg.hidden_size;
        let hc = self.cfg.hc_count;
        let hc_dim = self.cfg.hc_dim();
        let lr = self.cfg.hc_lowrank;
        let down_rows = if hc_w.has_inject { lr + hc } else { lr };
        let use_pdl = !env_flag("INK_NO_PDL");

        let rowwise = (m == 1 || verify_rows) && !env_flag("Q4_NO_HC_DOWN_M1");
        let split_enabled = hc_dim == 8192 && !env_flag("Q4_NO_HC_DOWN_SK");
        let split_small = m <= 16 && self.kernels.sm_count >= 128;
        let down_fp8 = hc_w.down_inject.fp8_ptrs().filter(|_| split_enabled && (rowwise || split_small));
        let split_k = if let Some((wd_codes, wd_scales)) = down_fp8 {
            let mut da = Q4HcMixArgs {
                xn_bf16: self.scratch.xn_hc.ptr(),
                w_down_codes: wd_codes,
                w_down_scales: wd_scales,
                part_buf: self.scratch.hc_lo_inj.ptr(),
                m: m as i32,
                hidden: h as i32,
                hc: hc as i32,
                lr: lr as i32,
                has_inject: i32::from(hc_w.has_inject),
                ..Default::default()
            };
            let tiled = rowwise && self.sm == Sm::Sm121a && matches!(m, 8 | 16) && matches!(down_rows, 256 | 260);
            let (kernel, grid) = if tiled {
                ("q4_hc_down_4x2_fp8", [(down_rows as u32).div_ceil(8), 2, (m / 4) as u32])
            } else if rowwise {
                ("q4_hc_down_m1_fp8", [(down_rows as u32).div_ceil(4), 2, m as u32])
            } else {
                ("q4_hc_down_splitk_fp8", [(down_rows as u32).div_ceil(16), 8, 1])
            };
            let mut lcfg_d = LaunchConfig::new(grid, [128, 1, 1], &self.stream);
            lcfg_d.pdl = use_pdl;
            unsafe { self.kernels.launch(kernel, &lcfg_d, &mut da)? };
            grid[1] as i32
        } else if down_splits > 1 && split_enabled {
            if hc_w.down_inject.as_ref().gemm_f32_splitk_ex(
                &self.kernels,
                &self.stream,
                self.scratch.xn_hc.ptr(),
                self.scratch.hc_lo_inj.ptr(),
                m,
                down_rows,
                hc_dim,
                down_splits,
                mxfp8_sc,
            )? {
                down_splits as i32
            } else {
                hc_w.down_inject.as_ref().gemm_f32_ex(
                    &self.kernels,
                    &self.stream,
                    self.scratch.xn_hc.ptr(),
                    self.scratch.hc_lo_inj.ptr(),
                    m,
                    down_rows,
                    hc_dim,
                    mxfp8_sc,
                )?;
                1
            }
        } else {
            hc_w.down_inject.as_ref().gemm_f32_ex(
                &self.kernels,
                &self.stream,
                self.scratch.xn_hc.ptr(),
                self.scratch.hc_lo_inj.ptr(),
                m,
                down_rows,
                hc_dim,
                mxfp8_sc,
            )?;
            1
        };

        // 2. `lo_bf16 = silu(lo / hc)`, `inject = inj / hc`
        let mut sa = Q4HcMixArgs {
            part_buf: self.scratch.hc_lo_inj.ptr(),
            lo_bf16: self.scratch.hc_lo_bf16.ptr(),
            inject_out: if hc_w.has_inject { self.scratch.hc_inject.ptr() } else { 0 },
            m: m as i32,
            hidden: h as i32,
            hc: hc as i32,
            lr: lr as i32,
            has_inject: i32::from(hc_w.has_inject),
            is_mxfp8: split_k,
            ..Default::default()
        };
        let mut lcfg_s = LaunchConfig::new([m as u32, 1, 1], [256, 1, 1], &self.stream);
        lcfg_s.pdl = use_pdl;
        unsafe { self.kernels.launch("q4_hc_silu_split", &lcfg_s, &mut sa)? };

        let (tap_out, tap_stride, tap_off) = match tap_col_off {
            Some(off) => (self.scratch.df2_taps.ptr(), (5 * h) as i32, off as i32),
            None => (0, 0, 0),
        };

        // 3. `mixed = mean_c(xn_hc[c] * sigmoid(W_up @ lo_bf16))`
        // Fused hardware FP8->F16 Tensor-Core `q4_hc_up_mix_tc` for `1 <= m <= 16` (100% row-invariant bit-exact,
        // eliminates 81 `[M, 8192]` DRAM round-trips and 81 `q4_hc_gate_mix` launches per step!).
        if m <= 16 && lr == 256 && hc == 4 {
            if let Some((wu_codes, wu_scales)) = hc_w.up.fp8_ptrs() {
                let mut ua = Q4HcMixArgs {
                    xn_bf16: self.scratch.xn_hc.ptr(),
                    w_up_codes: wu_codes,
                    w_up_scales: wu_scales,
                    lo_bf16: self.scratch.hc_lo_bf16.ptr(),
                    mixed_out: self.scratch.mixed_bf16.ptr(),
                    tap_out,
                    m: m as i32,
                    hidden: h as i32,
                    hc: hc as i32,
                    lr: lr as i32,
                    is_mxfp8: 0,
                    tap_stride,
                    tap_col_off: tap_off,
                    ..Default::default()
                };
                let mut lcfg_u = LaunchConfig::new([(h as u32).div_ceil(16), 1, 1], [128, 1, 1], &self.stream);
                lcfg_u.pdl = use_pdl;
                return unsafe { self.kernels.launch("q4_hc_up_mix_tc", &lcfg_u, &mut ua) };
            }
        }
        {
            hc_w.up.as_ref().gemm_bf16_ex(
                &self.kernels,
                &self.stream,
                self.scratch.hc_lo_bf16.ptr(),
                self.scratch.hc_gate_bf16.ptr(),
                m,
                hc_dim,
                lr,
                mxfp8_sc,
            )?;
            let mut ga = Q4HcMixArgs {
                xn_bf16: self.scratch.xn_hc.ptr(),
                gate_f32: self.scratch.hc_gate_bf16.ptr(),
                mixed_out: self.scratch.mixed_bf16.ptr(),
                tap_out,
                m: m as i32,
                hidden: h as i32,
                hc: hc as i32,
                lr: lr as i32,
                tap_stride,
                tap_col_off: tap_off,
                ..Default::default()
            };
            let mut lcfg_g = LaunchConfig::new([(h as u32).div_ceil(256), m as u32, 1], [256, 1, 1], &self.stream);
            lcfg_g.pdl = use_pdl;
            unsafe { self.kernels.launch("q4_hc_gate_mix", &lcfg_g, &mut ga)? };
        }
        Ok(())
    }

    /// Launch MoE (256 experts, top-8 softmax) + Shared Expert for `m` tokens (`mixed_bf16 -> blk_out`).
    fn launch_moe_and_shexp(
        &self,
        layer: usize,
        lw: &Qwen4LayerWeights,
        m: usize,
        mxfp8_sc: Option<(u64, u64)>,
    ) -> Result<()> {
        let h = self.cfg.hidden_size;
        let e = self.cfg.num_experts;
        let top_k = self.cfg.num_experts_per_tok;
        let inter = self.cfg.moe_intermediate_size;
        let inter_sh = self.cfg.shared_expert_intermediate_size;
        let use_pdl = !env_flag("INK_NO_PDL");

        // 1. Shared Expert (`w13 -> swiglu_gated -> down`)
        lw.shexp_w13.as_ref().gemm_bf16_ex(
            &self.kernels,
            &self.stream,
            self.scratch.mixed_bf16.ptr(),
            self.scratch.shexp_w13.ptr(),
            m,
            2 * inter_sh,
            h,
            mxfp8_sc,
        )?;
        let mut sh_a = Q4ShexpArgs {
            w13_out: self.scratch.shexp_w13.ptr(),
            gate_inp_w: lw.shexp_gate_inp.ptr(),
            x_in: self.scratch.mixed_bf16.ptr(),
            mid_out: self.scratch.shexp_mid.ptr(),
            m: m as i32,
            hidden: h as i32,
            inter: inter_sh as i32,
            top_k: top_k as i32,
            ..Default::default()
        };
        let mut lcfg_sh = LaunchConfig::new([m as u32, 1, 1], [256, 1, 1], &self.stream);
        lcfg_sh.pdl = use_pdl;
        unsafe { self.kernels.launch("q4_shexp_swiglu_gated", &lcfg_sh, &mut sh_a)? };
        lw.shexp_down.as_ref().gemm_bf16_ex(
            &self.kernels,
            &self.stream,
            self.scratch.shexp_mid.ptr(),
            self.scratch.shexp_out.ptr(),
            m,
            h,
            inter_sh,
            mxfp8_sc,
        )?;

        // 2. Routed MoE (`ink2_moe_prep_fused` for `m <= 64`, or `launch_bf16_linear_f32` + `route_topk8` + `build_offsets` + `quant_x` for prefill)
        let DevExperts::Nvfp4 {
            w13,
            w13_scale,
            w13_amax,
            w13_denom,
            w2,
            w2_scale,
            w2_amax,
            w2_denom,
            repacked,
        } = &lw.experts
        else {
            bail!("Qwen4Cuda requires NVFP4 experts");
        };

        let bias = if self.routes.active.0 {
            self.routes.rank.as_ref().unwrap().ptr() + (layer * e * size_of::<[f32; 2]>()) as u64
        } else { 0 };
        let use_m8 = m <= 64 && *repacked && !env_flag("Q4_NO_MOE_M8");
        if m <= 64 {
            let mut pf = Ink2MoePrepFusedArgs {
                x: self.scratch.mixed_bf16.ptr(),
                gate_w: lw.gate_w.ptr(),
                bias,
                logits_scratch: self.scratch.moe_logits.ptr(),
                out_ids: self.scratch.moe_ids.ptr(),
                out_weights: self.scratch.moe_weights.ptr(),
                dst2src: self.scratch.moe_dst2src.ptr(),
                expert_offsets: self.scratch.moe_offsets.ptr(),
                x_q: self.scratch.moe_xq.ptr(),
                x_scale: self.scratch.moe_xs.ptr(),
                x_amax: self.scratch.moe_xamax.ptr(),
                tokens: m as i32,
                hidden: h as i32,
                n_experts: e as i32,
                top_k: top_k as i32,
                route_scale: 1.0,
                is_mxfp8: (if use_m8 { 4 } else { 0 }) | 8, // bit 2 = want_bdesc, bit 3 = softmax_route!
            };
            let rtr_ctas = if e == 256 && h == 2048 {
                64u32 // split2_q4_rtr: 64 CTAs saturating Blackwell SMs (-0.47ms/round!)
            } else {
                (e as u32).div_ceil(8)
            };
            let mut lcfg_pf = LaunchConfig::new([m as u32 + rtr_ctas, 1, 1], [256, 1, 1], &self.stream);
            lcfg_pf.pdl = use_pdl;
            unsafe { self.kernels.launch("ink2_moe_prep_fused", &lcfg_pf, &mut pf)? };
        } else {
            crate::weights::launch_bf16_linear_f32(
                &self.kernels,
                &self.stream,
                self.scratch.mixed_bf16.ptr(),
                lw.gate_w.ptr(),
                self.scratch.moe_logits.ptr(),
                m,
                e,
                h,
            )?;
            let mut ra = Ink2RouteArgs {
                logits: self.scratch.moe_logits.ptr(),
                bias,
                out_ids: self.scratch.moe_ids.ptr(),
                out_weights: self.scratch.moe_weights.ptr(),
                tokens: m as i32,
                n_experts: e as i32,
                top_k: top_k as i32,
                logits_is_bf16: 2, // softmax routing!
                route_scale: 1.0,
                _pad: 0,
            };
            unsafe { self.kernels.launch("ink2_route_topk8", &LaunchConfig::new([m as u32, 1, 1], [256, 1, 1], &self.stream), &mut ra)? };
            let mut ba = Ink2MoeBuildOffsetsArgs {
                ids: self.scratch.moe_ids.ptr(),
                dst2src: self.scratch.moe_dst2src.ptr(),
                expert_offsets: self.scratch.moe_offsets.ptr(),
                total_pairs: (m * top_k) as i32,
                n_experts: e as i32,
            };
            unsafe { self.kernels.launch("ink2_moe_build_offsets", &LaunchConfig::new([1, 1, 1], [256, 1, 1], &self.stream), &mut ba)? };
            let mut qa = Ink2MoeNvfp4Args {
                x: self.scratch.mixed_bf16.ptr(),
                x_q: self.scratch.moe_xq.ptr(),
                x_scale: self.scratch.moe_xs.ptr(),
                x_amax: self.scratch.moe_xamax.ptr(),
                tokens: m as i32,
                hidden: h as i32,
                ..Default::default()
            };
            unsafe { self.kernels.launch("ink2_nvfp4_quant_x", &LaunchConfig::new([m as u32, 1, 1], [256, 1, 1], &self.stream), &mut qa)? };
        }

        if self.routes.active.1 {
            let mut probe = Q4RouteCountArgs {
                ids: self.scratch.moe_ids.ptr(),
                weights: self.scratch.moe_weights.ptr(),
                offsets: self.scratch.moe_offsets.ptr(),
                dst2src: self.scratch.moe_dst2src.ptr(),
                totals: self.routes.totals.as_ref().unwrap().0.ptr()
                    + (layer * (2*e+3) * size_of::<u64>()) as u64,
                footprint: if self.routes.label_launch {
                    self.routes.footprint.as_ref().unwrap().ptr() + (layer * 6 * size_of::<u32>()) as u64
                } else { 0 },
                rows: m as i32,
                experts: e as i32,
                packed_one: i32::from(use_m8 && m==1),
                split: i32::from(m>64),
            };
            let cfg = LaunchConfig::new([1,1,1], [256,1,1], &self.stream);
            unsafe { self.kernels.launch("q4_route_count", &cfg, &mut probe)?; }
        }

        // 3. NVFP4 MoE W13 + SwiGLU + quant_mid + W2 (`_pad = repacked | 4` enables Qwen4 dual-amax + post-W2 router weight!)
        let mut ma = Ink2MoeNvfp4Args {
            x: self.scratch.mixed_bf16.ptr(),
            ids: self.scratch.moe_ids.ptr(),
            weights: self.scratch.moe_weights.ptr(),
            dst2src: self.scratch.moe_dst2src.ptr(),
            expert_offsets: self.scratch.moe_offsets.ptr(),
            w13: w13.ptr(),
            w13_scale: w13_scale.ptr(),
            w13_amax: w13_amax.ptr(),
            w13_denom: w13_denom.ptr(),
            w2: w2.ptr(),
            w2_scale: w2_scale.ptr(),
            w2_amax: w2_amax.ptr(),
            w2_denom: w2_denom.ptr(),
            x_q: self.scratch.moe_xq.ptr(),
            x_scale: self.scratch.moe_xs.ptr(),
            x_amax: self.scratch.moe_xamax.ptr(),
            mid_bf16: self.scratch.moe_mid_bf16.ptr(),
            mid_q: self.scratch.moe_mid_q.ptr(),
            mid_scale: self.scratch.moe_mid_s.ptr(),
            mid_amax: self.scratch.moe_mid_amax.ptr(),
            partials: self.scratch.moe_partials.ptr(),
            out: self.scratch.blk_out.ptr(),
            tokens: m as i32,
            hidden: h as i32,
            inter: inter as i32,
            n_experts: e as i32,
            top_k: top_k as i32,
            gate_cap: 0.0,
            up_cap: 0.0,
            _pad: i32::from(*repacked) | 4, // bit 2 = qwen4_moe!
        };

        let split_m64 = use_m8 && m == 1;
        ma._pad = i32::from(*repacked) | 4 | if split_m64 { 8 } else { 0 }; // bit 2 = qwen4_moe, bit 3 = 64 rows/CTA on m=1

        if use_m8 {
            let max_batches = (m * top_k).min(512) as u32;
            let tile_rows = if split_m64 { 64 } else { 128 };
            let groups_w13 = (2 * inter).div_ceil(tile_rows) as u32;
            let mut lcfg_w13 = LaunchConfig::new([max_batches, groups_w13, 1], [128, 1, 1], &self.stream);
            lcfg_w13.pdl = use_pdl;
            unsafe { self.kernels.launch("ink2_nvfp4_w13_m8", &lcfg_w13, &mut ma)? };

            let mut lcfg_qm = LaunchConfig::new([(m * top_k) as u32, 1, 1], [128, 1, 1], &self.stream);
            lcfg_qm.pdl = use_pdl;
            unsafe { self.kernels.launch("ink2_nvfp4_quant_mid", &lcfg_qm, &mut ma)? };

            let groups_w2 = h.div_ceil(tile_rows) as u32;
            let mut lcfg_w2 = LaunchConfig::new([max_batches, groups_w2, 1], [128, 1, 1], &self.stream);
            lcfg_w2.pdl = use_pdl;
            unsafe { self.kernels.launch("ink2_nvfp4_w2_m8", &lcfg_w2, &mut ma)? };
        } else {
            let grid_pool = self.persistent_grid.max(self.kernels.sm_count);
            let mut lcfg_w13 = LaunchConfig::new([grid_pool, 1, 1], [128, 1, 1], &self.stream);
            lcfg_w13.pdl = use_pdl;
            unsafe { self.kernels.launch("ink2_nvfp4_w13_swiglu", &lcfg_w13, &mut ma)? };

            let mut lcfg_qm = LaunchConfig::new([(m * top_k) as u32, 1, 1], [128, 1, 1], &self.stream);
            lcfg_qm.pdl = use_pdl;
            unsafe { self.kernels.launch("ink2_nvfp4_quant_mid", &lcfg_qm, &mut ma)? };

            unsafe { self.kernels.launch("ink2_nvfp4_w2", &lcfg_w13, &mut ma)? };
        }
        Ok(())
    }

    /// Core 40-layer forward pass (`tok_ids_ptr [m]` -> `mixed_bf16 [m, H]` ready for LM head).
    /// - `batched == false`: single-slot `slot` (`m = 1`, `m = 8` verify, or `m = prefill chunk`).
    ///   If `d_pos != 0`, uses device `*d_pos` (CUDA-Graph safe!).
    ///   If `spec_verify`, leaves GDN/PLE state untouched and records GDN taps for `q4_gdn_commit_all`!
    /// - `batched == true`: multi-slot batched decode (`m = B` independent slots of 1 token each).
    #[allow(clippy::too_many_arguments)]
    fn forward_body(
        &self,
        phase: Phase,
        slot: usize,
        tok_ids_ptr: u64,
        m: usize,
        start_pos: usize,
        d_pos: u64,
        spec_verify: bool,
        batched: bool,
        capture_df2_taps: bool,
        force_dense_qsa: bool,
    ) -> Result<()> {
        let h = self.cfg.hidden_size;
        let hc = self.cfg.hc_count;
        let hc_dim = self.cfg.hc_dim();
        ensure!(
            m <= self.max_m,
            "Qwen4 forward_body m={m} exceeds max_m={} (chunk={})",
            self.max_m,
            self.chunk
        );
        let use_pdl = !env_flag("INK_NO_PDL");
        let mxfp8_sc = if m > 16 {
            Some((self.scratch.mxfp8_xq.ptr(), self.scratch.mxfp8_xs.ptr()))
        } else {
            None
        };
        let state_is_bf16 = self.n_slots > 1 || env_flag("Q4_SSM_BF16");
        let hc_splits = hc_down_splits(m, self.hc_split_limit);

        if let Some(ep) = &self.tp_ep {
            ep.launch_begin_step(&self.kernels, &self.stream)?;
        }

        // 1. Token embedding + 4-stream HC init
        let mut ea = Q4EmbedHcArgs {
            tokens: tok_ids_ptr,
            embed_w: self.weights.embed_w.ptr(),
            res_hc: self.scratch.res_hc.ptr(),
            m: m as i32,
            hidden: h as i32,
            hc: hc as i32,
            _pad: 0,
        };
        let mut lcfg_e = LaunchConfig::new([m as u32, 1, 1], [256, 1, 1], &self.stream);
        lcfg_e.pdl = use_pdl;
        unsafe { self.kernels.launch("q4_embed_hc", &lcfg_e, &mut ea)? };

        let df2_taps = self.dflash2.as_ref().map(|d| d.cfg.target_layer_ids.as_slice());

        let mut gdn_idx = 0usize;
        let mut qsa_idx = 0usize;

        for (l, lw) in self.weights.layers.iter().enumerate() {
            // Optional PLE at Layer 1 (before attn_hc!)
            if let Some(ple_w) = &lw.ple {
                if !batched && self.weights.device_ple.is_some() {
                    let mut dga = self.make_dev_ple_args(slot, tok_ids_ptr, m, 0).unwrap();
                    let mut lcfg_dg = LaunchConfig::new([m as u32, 1, 1], [256, 1, 1], &self.stream);
                    lcfg_dg.pdl = use_pdl;
                    unsafe { self.kernels.launch("q4_ple_ngram_gather_dev", &lcfg_dg, &mut dga)? };
                    if !spec_verify {
                        let mut lcfg_ap = LaunchConfig::new([1, 1, 1], [1, 1, 1], &self.stream);
                        lcfg_ap.pdl = use_pdl;
                        unsafe { self.kernels.launch("q4_ple_advance_prev", &lcfg_ap, &mut dga)? };
                    }
                } else {
                    // Fast 1-shot async UVA copy `ple_emb_host -> ple_emb_dev` (`2us` vs `2.32ms` repeated PCIe reads!)
                    crate::runtime::copy_uva_async(
                        self.scratch.ple_emb_dev.ptr(),
                        self.scratch.ple_emb_host.ptr(),
                        m * self.cfg.ple_embed_dim * 2,
                        &self.stream,
                    )?;
                }
                // Project `ple_emb_dev [m, ple_embed_dim]` -> `ple_kv_out [m, (hc+1)*H]`
                ple_w.kv_proj.as_ref().gemm_bf16_ex(
                    &self.kernels,
                    &self.stream,
                    self.scratch.ple_emb_dev.ptr(),
                    self.scratch.ple_kv_out.ptr(),
                    m,
                    (hc + 1) * h,
                    self.cfg.ple_embed_dim,
                    mxfp8_sc,
                )?;
                let mut pa = Q4PleArgs {
                    res_hc: self.scratch.res_hc.ptr(),
                    ple_kv: self.scratch.ple_kv_out.ptr(),
                    norm_key: ple_w.norm_key.ptr(),
                    norm_query: ple_w.norm_query.ptr(),
                    norm_conv: ple_w.norm_conv.ptr(),
                    conv1d_w: ple_w.conv1d.ptr(),
                    conv_hist: if batched { 0 } else { self.slots[slot].ple_hist.ptr() },
                    gated_buf: self.scratch.ple_gated.ptr(),
                    normed_buf: self.scratch.ple_normed.ptr(),
                    d_accepted: 0,
                    slot_hist_ptrs: if batched { self.scratch.b_out_ple.ptr() } else { 0 },
                    m: m as i32,
                    hidden: h as i32,
                    hc: hc as i32,
                    kern: self.cfg.ple_conv_kernel_size as i32,
                    dil: self.cfg.ngram_size as i32,
                    accepted: if batched && spec_verify { self.cur_batch_spec_w as i32 } else { 0 },
                    update_hist: i32::from(!spec_verify),
                    eps: self.cfg.rms_norm_eps,
                };
                let mut lcfg_pg = LaunchConfig::new([hc as u32, m as u32, 1], [256, 1, 1], &self.stream);
                lcfg_pg.pdl = use_pdl;
                unsafe { self.kernels.launch("q4_ple_gate_norm", &lcfg_pg, &mut pa)? };

                let mut lcfg_pc = LaunchConfig::new([(hc_dim as u32).div_ceil(256), 1, 1], [256, 1, 1], &self.stream);
                lcfg_pc.pdl = use_pdl;
                unsafe { self.kernels.launch("q4_ple_conv_add", &lcfg_pc, &mut pa)? };
            }

            // Attn HC norm (for l == 0 or PLE layer; for l > 0 non-PLE, fused with previous layer's MLP combine!)
            if l == 0 || lw.ple.is_some() {
                let mut na = Q4HcNormArgs {
                    res_hc: self.scratch.res_hc.ptr(),
                    blk_out: 0,
                    shexp_out: 0,
                    inject: 0,
                    w_norm: lw.attn_hc.norm.ptr(),
                    xn_out: self.scratch.xn_hc.ptr(),
                    m: m as i32,
                    hidden: h as i32,
                    hc: hc as i32,
                    eps: self.cfg.rms_norm_eps,
                };
                let mut lcfg_n = LaunchConfig::new([hc as u32, m as u32, 1], [256, 1, 1], &self.stream);
                lcfg_n.pdl = use_pdl;
                unsafe { self.kernels.launch("q4_hc_combine_norm", &lcfg_n, &mut na)? };
            }

            // DFlash2 taps: layer `tid + 1`'s `attn_hc` mixed output (e.g. `l in [20, 24, 28, 32, 36]`)!
            let tap_col_off = if capture_df2_taps && l > 0 {
                df2_taps.and_then(|ids| ids.iter().position(|&tid| tid + 1 == l)).map(|ti| ti * h)
            } else {
                None
            };
            self.launch_hc_mix(&lw.attn_hc, m, spec_verify && !batched, hc_splits, tap_col_off, mxfp8_sc)?;

            // Token Mixer: GDN or QSA
            match &lw.mixer {
                Qwen4MixerWeights::Gdn(gw) => {
                    let cd = self.cfg.gdn_conv_dim();
                    let vd = self.cfg.gdn_val_dim();
                    let kd = self.cfg.gdn_key_dim();
                    let nv = self.cfg.linear_num_value_heads;
                    let nk = self.cfg.linear_num_key_heads;
                    let ds = self.cfg.linear_value_head_dim;

                    let seq_w = if batched && spec_verify { self.cur_batch_spec_w } else if batched { 1usize } else { m };
                    let batch_b = if batched { m / seq_w } else { 1usize };
                    let tap_layer_stride = if batched { m } else { MAX_VERIFY_W };
                    let qkvz_stride = cd + vd + 2 * nv;
                    let qkvz_dst = if spec_verify {
                        self.scratch.gdn_tap_qkv.ptr() + (gdn_idx * tap_layer_stride * qkvz_stride * 2) as u64
                    } else {
                        self.scratch.gdn_qkvz.ptr()
                    };
                    gw.qkvz_ba.as_ref().gemm_bf16_ex(&self.kernels, &self.stream, self.scratch.mixed_bf16.ptr(), qkvz_dst, m, qkvz_stride, h, mxfp8_sc)?;

                    let (k_dst, v_dst, b_dst, d_dst) = if spec_verify {
                        (
                            self.scratch.gdn_tap_k.ptr() + (gdn_idx * tap_layer_stride * kd * 4) as u64,
                            self.scratch.gdn_tap_v.ptr() + (gdn_idx * tap_layer_stride * vd * 4) as u64,
                            self.scratch.gdn_tap_beta.ptr() + (gdn_idx * tap_layer_stride * nv * 4) as u64,
                            self.scratch.gdn_tap_decay.ptr() + (gdn_idx * tap_layer_stride * nv * 4) as u64,
                        )
                    } else {
                        (
                            self.scratch.gdn_k.ptr(),
                            self.scratch.gdn_v.ptr(),
                            self.scratch.gdn_beta.ptr(),
                            self.scratch.gdn_decay.ptr(),
                        )
                    };

                    let mut gp = Q4GdnPrepArgs {
                        qkvz: qkvz_dst,
                        ba: 0, // packed at offset `cd + vd` inside `qkvz`!
                        conv1d_w: gw.conv1d.ptr(),
                        dt_bias: gw.dt_bias.ptr(),
                        ssm_a: gw.ssm_a.ptr(),
                        conv_state: if batched { 0 } else { self.slots[slot].gdn[gdn_idx].conv_state.ptr() },
                        slot_conv_ptrs: if batched {
                            self.scratch.b_out_gdn_c.ptr() + (gdn_idx * batch_b * 8) as u64
                        } else {
                            0
                        },
                        q_out: self.scratch.gdn_q.ptr(),
                        k_out: k_dst,
                        v_out: v_dst,
                        beta_out: b_dst,
                        decay_out: d_dst,
                        m: m as i32,
                        n_k_heads: nk as i32,
                        n_v_heads: nv as i32,
                        d_state: ds as i32,
                        kern: self.cfg.linear_conv_kernel_dim as i32,
                        update_conv: i32::from(!spec_verify),
                        eps: self.cfg.rms_norm_eps,
                        _pad: if batched && spec_verify { seq_w as i32 } else { 0 },
                    };
                    if !batched && m > 16 {
                        let mut lcfg_gp = LaunchConfig::new([(2 * nk + nv + 1) as u32, (m as u32).div_ceil(16), 1], [128, 1, 1], &self.stream);
                        lcfg_gp.pdl = use_pdl;
                        unsafe { self.kernels.launch("q4_gdn_prep_prefill", &lcfg_gp, &mut gp)? };
                        if !spec_verify {
                            let mut lcfg_ct = LaunchConfig::new([(cd as u32).div_ceil(256), 1, 1], [256, 1, 1], &self.stream);
                            lcfg_ct.pdl = use_pdl;
                            unsafe { self.kernels.launch("q4_gdn_conv_tail", &lcfg_ct, &mut gp)? };
                        }
                    } else {
                        let mut lcfg_gp = LaunchConfig::new([(2 * nk + nv + 1) as u32, if batched { batch_b as u32 } else { 1 }, 1], [128, 1, 1], &self.stream);
                        lcfg_gp.pdl = use_pdl;
                        unsafe { self.kernels.launch("q4_gdn_prep", &lcfg_gp, &mut gp)? };
                    }

                    let mut gd = Q4GdnDeltaArgs {
                        q_in: self.scratch.gdn_q.ptr(),
                        k_in: k_dst,
                        v_in: v_dst,
                        beta_in: b_dst,
                        decay_in: d_dst,
                        qkvz: qkvz_dst,
                        ssm_norm: gw.ssm_norm.ptr(),
                        ssm_state: if batched { 0 } else { self.slots[slot].gdn[gdn_idx].ssm_state.ptr() },
                        slot_ssm_ptrs: if batched {
                            self.scratch.b_out_gdn_s.ptr() + (gdn_idx * batch_b * 8) as u64
                        } else {
                            0
                        },
                        attn_raw: self.scratch.gdn_attn_raw.ptr(),
                        gated_out: self.scratch.gdn_gated.ptr(),
                        seq_tokens: seq_w as i32,
                        batch_b: batch_b as i32,
                        n_k_heads: nk as i32,
                        n_v_heads: nv as i32,
                        d_state: ds as i32,
                        state_is_bf16: i32::from(state_is_bf16),
                        update_state: i32::from(!spec_verify),
                        sigmoid_gate: i32::from(self.cfg.gdn_sigmoid_gate),
                        eps: self.cfg.rms_norm_eps,
                        _pad: (2 * nv) as i32,
                    };
                    if !batched && m >= 32 && !env_flag("Q4_NO_GDN_CHUNK32") {
                        let n_chunks = m.div_ceil(32) as u32;
                        let mut wy_p = Q4GdnDeltaArgs {
                            q_in: self.scratch.gdn_q.ptr(),
                            k_in: k_dst,
                            v_in: v_dst,
                            beta_in: b_dst,
                            decay_in: d_dst,
                            qkvz: self.scratch.gdn_wy_ksc.ptr(),
                            ssm_norm: 0,
                            ssm_state: self.scratch.gdn_wy_w.ptr(),
                            slot_ssm_ptrs: self.scratch.gdn_wy_qk.ptr(),
                            attn_raw: self.scratch.gdn_wy_g.ptr(),
                            gated_out: self.scratch.gdn_wy_u.ptr(),
                            seq_tokens: m as i32,
                            batch_b: 1,
                            n_k_heads: nk as i32,
                            n_v_heads: nv as i32,
                            d_state: ds as i32,
                            state_is_bf16: i32::from(state_is_bf16),
                            update_state: i32::from(!spec_verify),
                            sigmoid_gate: i32::from(self.cfg.gdn_sigmoid_gate),
                            eps: self.cfg.rms_norm_eps,
                            _pad: (2 * nv) as i32,
                        };
                        let mut lcfg_wyp = LaunchConfig::new([nv as u32, n_chunks, 1], [256, 1, 1], &self.stream);
                        lcfg_wyp.pdl = use_pdl;
                        unsafe { self.kernels.launch("q4_gdn_wy_prep_chunk32", &lcfg_wyp, &mut wy_p)? };

                        let mut wy_r = gd;
                        wy_r.k_in = self.scratch.gdn_wy_w.ptr();
                        wy_r.v_in = self.scratch.gdn_wy_u.ptr();
                        wy_r.beta_in = self.scratch.gdn_wy_g.ptr();
                        wy_r.decay_in = self.scratch.gdn_wy_qk.ptr();
                        wy_r.qkvz = self.scratch.gdn_wy_ksc.ptr();
                        let mut lcfg_gd = LaunchConfig::new([nv as u32, 8, 1], [64, 1, 1], &self.stream);
                        lcfg_gd.pdl = use_pdl;
                        unsafe { self.kernels.launch("q4_gdn_prefill_chunk32", &lcfg_gd, &mut wy_r)? };

                        let mut lcfg_ng = LaunchConfig::new([nv as u32, m as u32, 1], [128, 1, 1], &self.stream);
                        lcfg_ng.pdl = use_pdl;
                        unsafe { self.kernels.launch("q4_gdn_norm_gate", &lcfg_ng, &mut gd)? };
                    } else if seq_w >= 4 {
                        let mut lcfg_gd = LaunchConfig::new([nv as u32, batch_b as u32, 1], [512, 1, 1], &self.stream);
                        lcfg_gd.pdl = use_pdl;
                        unsafe { self.kernels.launch("q4_gdn_deltarule_fast", &lcfg_gd, &mut gd)? };
                        let mut lcfg_ng = LaunchConfig::new([nv as u32, m as u32, 1], [128, 1, 1], &self.stream);
                        lcfg_ng.pdl = use_pdl;
                        unsafe { self.kernels.launch("q4_gdn_norm_gate", &lcfg_ng, &mut gd)? };
                    } else {
                        let mut lcfg_gd = LaunchConfig::new([nv as u32, if batched { m as u32 } else { 1 }, 1], [512, 1, 1], &self.stream);
                        lcfg_gd.pdl = use_pdl;
                        unsafe { self.kernels.launch("q4_gdn_deltarule", &lcfg_gd, &mut gd)? };
                    }

                    gw.out_proj.as_ref().gemm_bf16_ex(
                        &self.kernels,
                        &self.stream,
                        self.scratch.gdn_gated.ptr(),
                        self.scratch.blk_out.ptr(),
                        m,
                        h,
                        vd,
                        mxfp8_sc,
                    )?;
                    gdn_idx += 1;
                }
                Qwen4MixerWeights::Qsa(qw) => {
                    let nh = self.cfg.num_attention_heads;
                    let nkv = self.cfg.num_key_value_heads;
                    let hd = self.cfg.head_dim;
                    let inh = self.cfg.indexer_n_heads;
                    let ihd = self.cfg.indexer_head_dim;
                    let kp = self.cfg.indexer_compress_ratio;
                    let qsa_pack_cols = nh * 2 * hd + 2 * nkv * hd + (inh + 1) * ihd;

                    qw.qkv_idx.as_ref().gemm_bf16_ex(
                        &self.kernels,
                        &self.stream,
                        self.scratch.mixed_bf16.ptr(),
                        self.scratch.qsa_pack.ptr(),
                        m,
                        qsa_pack_cols,
                        h,
                        mxfp8_sc,
                    )?;

                    let qs = &self.slots[slot].qsa[qsa_idx];
                    let pool_ptr = qs.idx_k_pool_and_sc.ptr();
                    let pscale_ptr = pool_ptr + (self.scratch.max_pools * ihd) as u64;
                    let tail_cap = qs.idx_k_tail.len() / (ihd * std::mem::size_of::<f32>());

                    let mut qp = Q4QsaPrepArgs {
                        qkv_idx: self.scratch.qsa_pack.ptr(),
                        q_norm: qw.q_norm.ptr(),
                        k_norm: qw.k_norm.ptr(),
                        idx_q_norm: qw.idx_q_norm.ptr(),
                        idx_k_norm: qw.idx_k_norm.ptr(),
                        k_cache: qs.k_cache.ptr(),
                        v_cache: qs.v_cache.ptr(),
                        kv_scales: qs.kv_scales.ptr(),
                        idx_k_tail: qs.idx_k_tail.ptr(),
                        idx_k_pool: pool_ptr,
                        idx_k_pscale: pscale_ptr,
                        q_out: self.scratch.qsa_q.ptr(),
                        gate_out: self.scratch.qsa_gate.ptr(),
                        idx_q_out: self.scratch.qsa_idx_q.ptr(),
                        d_pos: if batched { self.scratch.b_slot_pos.ptr() } else { d_pos },
                        slot_kv_base: if batched {
                            self.scratch.b_out_qsa.ptr() + (qsa_idx * m * 5 * 8) as u64
                        } else {
                            0
                        },
                        m: m as i32,
                        start_pos: start_pos as i32,
                        nh: nh as i32,
                        nkv: nkv as i32,
                        hd: hd as i32,
                        idx_nh: inh as i32,
                        idx_hd: ihd as i32,
                        rotary_dim: self.cfg.rotary_dim as i32,
                        kpool: kp as i32,
                        tail_cap: tail_cap as i32,
                        kv_fp8: i32::from(self.opts.kv_fp8),
                        batched: i32::from(batched),
                        rope_theta: self.cfg.rope_theta,
                        eps: self.cfg.rms_norm_eps,
                    };
                    let mut lcfg_qp = LaunchConfig::new([(nh + nkv + inh + 1) as u32, m as u32, 1], [256, 1, 1], &self.stream);
                    lcfg_qp.pdl = use_pdl;
                    unsafe { self.kernels.launch("q4_qsa_prep_append", &lcfg_qp, &mut qp)? };

                    let mut lcfg_pu = LaunchConfig::new([m as u32, 1, 1], [128, 1, 1], &self.stream);
                    lcfg_pu.pdl = use_pdl;
                    unsafe { self.kernels.launch("q4_qsa_pool_update", &lcfg_pu, &mut qp)? };

                    // Fast Tensor-Core FlashAttention-2 prefill for dense causal prefix (`pos < indexer_budget`)!
                    let dense_m = if !batched && d_pos == 0 && hd == 256 && start_pos < self.cfg.indexer_budget {
                        let avail = (self.cfg.indexer_budget - start_pos).min(m);
                        if avail > 16 { avail } else { 0 }
                    } else {
                        0
                    };
                    if dense_m > 0 {
                        let mut fa = Q4QsaAttendArgs {
                            q_in: self.scratch.qsa_q.ptr(),
                            gate_in: self.scratch.qsa_gate.ptr(),
                            idx_q_in: 0,
                            k_cache: qs.k_cache.ptr(),
                            v_cache: qs.v_cache.ptr(),
                            kv_scales: qs.kv_scales.ptr(),
                            idx_k_pool: 0,
                            idx_k_pscale: 0,
                            pool_scores: 0,
                            sel_indices: 0,
                            sel_counts: 0,
                            split_lse: 0,
                            split_acc: 0,
                            d_pos: 0,
                            slot_kv_base: 0,
                            out_bf16: self.scratch.qsa_attn_out.ptr(),
                            m: dense_m as i32,
                            start_pos: start_pos as i32,
                            nh: nh as i32,
                            nkv: nkv as i32,
                            hd: hd as i32,
                            idx_nh: inh as i32,
                            idx_hd: ihd as i32,
                            kpool: kp as i32,
                            top_pools: (self.cfg.indexer_budget / kp) as i32,
                            scores_stride: 0,
                            sel_stride: 0,
                            num_splits: 1,
                            kv_fp8: i32::from(self.opts.kv_fp8),
                            batched: 0,
                        };
                        let mut lcfg_fa = LaunchConfig::new([nh as u32, (dense_m as u32).div_ceil(64), 1], [128, 1, 1], &self.stream);
                        lcfg_fa.pdl = use_pdl;
                        unsafe { self.kernels.launch("q4_qsa_prefill_fa2", &lcfg_fa, &mut fa)? };
                    }
                    if dense_m < m {
                    // Sub-batch QSA indexer + attention in tiles of `qsa_scores_rows` (`256`) so prefill VRAM stays tiny!
                    let top_pools = self.cfg.indexer_budget / kp;
                    let sel_stride = self.cfg.indexer_budget + kp;
                    let max_pools_vis = if force_dense_qsa {
                        0
                    } else if d_pos != 0 || batched {
                        self.scratch.max_pools
                    } else {
                        ((start_pos + m) / kp).min(self.scratch.max_pools)
                    };
                    let rem_m = m - dense_m;
                    let max_decode_splits = if self.kernels.sm_count >= 128 { 8 } else { 4 };
                    let num_splits = if rem_m <= 16 {
                        if force_dense_qsa { 4 } else { max_decode_splits }
                    } else if rem_m < 128 && !force_dense_qsa {
                        4
                    } else {
                        1 // >= 128 tokens -> 512 CTAs, direct out_bf16 epilogue, zero splitk_reduce!
                    };

                    for sub0 in (dense_m..m).step_by(self.scratch.qsa_scores_rows) {
                        let sub_m = (m - sub0).min(self.scratch.qsa_scores_rows);
                        let mut qa = Q4QsaAttendArgs {
                            q_in: self.scratch.qsa_q.ptr() + (sub0 * nh * hd * 2) as u64,
                            gate_in: self.scratch.qsa_gate.ptr() + (sub0 * nh * hd * 2) as u64,
                            idx_q_in: self.scratch.qsa_idx_q.ptr() + (sub0 * inh * ihd * 2) as u64,
                            k_cache: qs.k_cache.ptr(),
                            v_cache: qs.v_cache.ptr(),
                            kv_scales: qs.kv_scales.ptr(),
                            idx_k_pool: pool_ptr,
                            idx_k_pscale: pscale_ptr,
                            pool_scores: self.scratch.qsa_pool_scores.ptr(),
                            sel_indices: self.scratch.qsa_sel_indices.ptr(),
                            sel_counts: self.scratch.qsa_sel_counts.ptr() + (sub0 * 4) as u64,
                            split_lse: self.scratch.qsa_split_lse.ptr(),
                            split_acc: self.scratch.qsa_split_acc.ptr(),
                            d_pos: if batched {
                                self.scratch.b_slot_pos.ptr() + (sub0 * 4) as u64
                            } else {
                                d_pos
                            },
                            slot_kv_base: if batched {
                                self.scratch.b_out_qsa.ptr() + ((qsa_idx * m + sub0) * 5 * 8) as u64
                            } else {
                                0
                            },
                            out_bf16: self.scratch.qsa_attn_out.ptr() + (sub0 * nh * hd * 2) as u64,
                            m: sub_m as i32,
                            start_pos: (start_pos + sub0) as i32,
                            nh: nh as i32,
                            nkv: nkv as i32,
                            hd: hd as i32,
                            idx_nh: inh as i32,
                            idx_hd: ihd as i32,
                            kpool: kp as i32,
                            top_pools: top_pools as i32,
                            scores_stride: self.scratch.max_pools as i32,
                            sel_stride: sel_stride as i32,
                            num_splits: num_splits as i32,
                            kv_fp8: i32::from(self.opts.kv_fp8),
                            batched: i32::from(batched),
                        };

                        if !force_dense_qsa && (max_pools_vis > top_pools || d_pos != 0 || batched) {
                            let grid_p = (max_pools_vis.max(1) as u32).div_ceil(8);
                            let small = self.sm == Sm::Sm121a && !batched && self.tp_ep.is_none() && sub_m <= 16
                                && (inh, ihd, kp, self.cfg.indexer_budget) == (4, 128, 4, 2048);
                            let (score, select, grid_p) = if small {
                                let cap = (self.kernels.sm_count * 6).div_ceil(sub_m as u32);
                                ("q4_qsa_indexer_score_decode", "q4_qsa_indexer_topk_decode", grid_p.min(cap))
                            } else {
                                ("q4_qsa_indexer_score", "q4_qsa_indexer_topk", grid_p)
                            };
                            let mut lcfg_sc = LaunchConfig::new([grid_p, sub_m as u32, 1], [256, 1, 1], &self.stream);
                            lcfg_sc.pdl = use_pdl;
                            unsafe { self.kernels.launch(score, &lcfg_sc, &mut qa)? };

                            let mut lcfg_tk = LaunchConfig::new([sub_m as u32, 1, 1], [256, 1, 1], &self.stream);
                            lcfg_tk.pdl = use_pdl;
                            unsafe { self.kernels.launch(select, &lcfg_tk, &mut qa)? };
                        } else {
                            // Dense causal fast path (`sel_counts = NULL` inside kernel!)
                            qa.sel_counts = 0;
                        }

                        if self.opts.kv_fp8 && hd == 256 && nh / nkv == 8 && !env_flag("Q4_NO_QSA_TC") {
                            let mut lcfg_at = LaunchConfig::new([(nkv * num_splits) as u32, sub_m as u32, 1], [128, 1, 1], &self.stream);
                            lcfg_at.pdl = use_pdl;
                            unsafe { self.kernels.launch("q4_qsa_attend_tc_splitk", &lcfg_at, &mut qa)? };
                        } else {
                            let mut lcfg_at = LaunchConfig::new([(nkv * num_splits) as u32, sub_m as u32, 1], [256, 1, 1], &self.stream);
                            lcfg_at.pdl = use_pdl;
                            unsafe { self.kernels.launch("q4_qsa_attend_splitk", &lcfg_at, &mut qa)? };
                        }

                        if num_splits > 1 {
                            let mut lcfg_rd = LaunchConfig::new([nh as u32, sub_m as u32, 1], [256, 1, 1], &self.stream);
                            lcfg_rd.pdl = use_pdl;
                            unsafe { self.kernels.launch("q4_qsa_splitk_reduce", &lcfg_rd, &mut qa)? };
                        }
                    }
                    }

                    self.activation_site(l, phase, Point::Head, m)?;
                    qw.o_proj.as_ref().gemm_bf16_ex(
                        &self.kernels,
                        &self.stream,
                        self.scratch.qsa_attn_out.ptr(),
                        self.scratch.blk_out.ptr(),
                        m,
                        h,
                        nh * hd,
                        mxfp8_sc,
                    )?;
                    qsa_idx += 1;
                }
            }

            if let Some(ep) = &self.tp_ep {
                ep.launch_allreduce_bf16(
                    &self.kernels,
                    &self.stream,
                    (2 * l) as i32,
                    self.scratch.blk_out.ptr(),
                    0,
                    0,
                    self.scratch.blk_out.ptr(),
                    0,
                    0,
                    0,
                    m,
                    h,
                    0.0,
                )?;
            }

            self.activation_site(l, phase, Point::Projected, m)?;
            // Fused Attn Combine + MLP HC Norm!
            let mut mna = Q4HcNormArgs {
                res_hc: self.scratch.res_hc.ptr(),
                blk_out: self.scratch.blk_out.ptr(),
                shexp_out: 0,
                inject: self.scratch.hc_inject.ptr(),
                w_norm: lw.mlp_hc.norm.ptr(),
                xn_out: self.scratch.xn_hc.ptr(),
                m: m as i32,
                hidden: h as i32,
                hc: hc as i32,
                eps: self.cfg.rms_norm_eps,
            };
            let mut lcfg_mn = LaunchConfig::new([hc as u32, m as u32, 1], [256, 1, 1], &self.stream);
            lcfg_mn.pdl = use_pdl;
            unsafe { self.kernels.launch("q4_hc_combine_norm", &lcfg_mn, &mut mna)? };

            self.launch_hc_mix(&lw.mlp_hc, m, spec_verify && !batched, hc_splits, None, mxfp8_sc)?;
            self.activation_site(l, phase, Point::Input, m)?;
            self.launch_moe_and_shexp(l, lw, m, mxfp8_sc)?;
            self.activation_site(l, phase, Point::Routed, m)?;
            self.activation_site(l, phase, Point::Shared, m)?;

            // Fused MoE Partials + Shared Expert + MLP Combine + next layer's Attn HC Norm (or final `head_hc.norm`)!
            let next_norm_ptr = if l + 1 < self.weights.layers.len() {
                if self.weights.layers[l + 1].ple.is_some() {
                    0 // PLE runs before next layer's attn_hc.norm!
                } else {
                    self.weights.layers[l + 1].attn_hc.norm.ptr()
                }
            } else {
                self.weights.head_hc.norm.ptr()
            };
            if let Some(ep) = &self.tp_ep {
                let mut sm = Q4ShexpArgs {
                    moe_partials: self.scratch.moe_partials.ptr(),
                    shexp_out: self.scratch.shexp_out.ptr(),
                    ffn_out: self.scratch.blk_out.ptr(),
                    m: m as i32,
                    hidden: h as i32,
                    top_k: self.cfg.num_experts_per_tok as i32,
                    ..Default::default()
                };
                let mut lcfg_sm = LaunchConfig::new([(h as u32).div_ceil(256), m as u32, 1], [256, 1, 1], &self.stream);
                lcfg_sm.pdl = use_pdl;
                unsafe { self.kernels.launch("q4_moe_shexp_merge", &lcfg_sm, &mut sm)? };

                ep.launch_allreduce_bf16(
                    &self.kernels,
                    &self.stream,
                    (2 * l + 1) as i32,
                    self.scratch.blk_out.ptr(),
                    0,
                    0,
                    self.scratch.blk_out.ptr(),
                    0,
                    0,
                    0,
                    m,
                    h,
                    0.0,
                )?;
                let mut fna = Q4HcNormArgs {
                    res_hc: self.scratch.res_hc.ptr(),
                    blk_out: self.scratch.blk_out.ptr(),
                    shexp_out: 0,
                    inject: self.scratch.hc_inject.ptr(),
                    w_norm: next_norm_ptr,
                    xn_out: if next_norm_ptr != 0 { self.scratch.xn_hc.ptr() } else { 0 },
                    m: m as i32,
                    hidden: h as i32,
                    hc: hc as i32,
                    eps: self.cfg.rms_norm_eps,
                };
                unsafe { self.kernels.launch("q4_hc_combine_norm", &lcfg_mn, &mut fna)? };
            } else {
                let mut fna = Q4HcNormArgs {
                    res_hc: self.scratch.res_hc.ptr(),
                    blk_out: self.scratch.moe_partials.ptr(),
                    shexp_out: self.scratch.shexp_out.ptr(),
                    inject: self.scratch.hc_inject.ptr(),
                    w_norm: next_norm_ptr,
                    xn_out: if next_norm_ptr != 0 { self.scratch.xn_hc.ptr() } else { 0 },
                    m: m as i32,
                    hidden: h as i32,
                    hc: hc as i32,
                    eps: self.cfg.rms_norm_eps,
                };
                unsafe { self.kernels.launch("q4_moe_hc_combine_norm", &lcfg_mn, &mut fna)? };
            }
        }

        // Final HC head mixer (`has_inject = false`) -> `mixed_bf16 [m, H]`
        self.launch_hc_mix(&self.weights.head_hc, m, spec_verify && !batched, hc_splits, None, mxfp8_sc)?;
        Ok(())
    }

    fn launch_lm_head_greedy(&self, x_ptr: u64, m: usize, out_tok_ptr: u64) -> Result<()> {
        if let Some(ep) = &self.tp_ep {
            let h = self.full_cfg.hidden_size;
            let lv = self.weights.local_vocab;
            let v_off = self.weights.vocab_off;
            let v_full = self.full_cfg.vocab_size;
            let step_rows = self.scratch.logits_cap;
            let base_sync = (2 * self.weights.layers.len()) as i32;
            let mxfp8_sc = if m > 16 {
                Some((self.scratch.mxfp8_xq.ptr(), self.scratch.mxfp8_xs.ptr()))
            } else {
                None
            };
            for (ti, row0) in (0..m).step_by(step_rows).enumerate() {
                let sub_m = (m - row0).min(step_rows);
                self.weights.lm_head.as_ref().gemm_f32_ex(
                    &self.kernels,
                    &self.stream,
                    x_ptr + (row0 * h * 2) as u64,
                    self.scratch.logits_f32.ptr(),
                    sub_m,
                    lv,
                    h,
                    mxfp8_sc,
                )?;
                ep.launch_vocab_argmax(
                    &self.kernels,
                    &self.stream,
                    base_sync + ti as i32,
                    self.scratch.logits_f32.ptr(),
                    0,
                    out_tok_ptr + (row0 * 4) as u64,
                    sub_m,
                    lv,
                    v_off,
                    v_full,
                    0.0,
                )?;
            }
            return Ok(());
        }
        let spec_margin: f32 = std::env::var("INK_SPEC_MARGIN")
            .ok()
            .and_then(|s| s.parse::<f32>().ok())
            .unwrap_or(0.0)
            .max(0.0);
        if m > 16 && spec_margin <= 0.0 {
            let mxfp8_sc = Some((self.scratch.mxfp8_xq.ptr(), self.scratch.mxfp8_xs.ptr()));
            let h = self.full_cfg.hidden_size;
            let step_rows = self.scratch.logits_cap;
            for row0 in (0..m).step_by(step_rows) {
                let sub_m = (m - row0).min(step_rows);
                self.weights.lm_head.as_ref().gemm_f32_ex(
                    &self.kernels,
                    &self.stream,
                    x_ptr + (row0 * h * 2) as u64,
                    self.scratch.logits_f32.ptr(),
                    sub_m,
                    self.weights.local_vocab,
                    h,
                    mxfp8_sc,
                )?;
                let mut sa = Ink2VocabRedArgs {
                    logits: self.scratch.logits_f32.ptr(),
                    draft_logits: 0,
                    anchor_tok: 0,
                    part_vals: 0,
                    part_idxs: 0,
                    out_tok: out_tok_ptr + (row0 * 4) as u64,
                    temp_ptr: 0,
                    rng_ptr: 0,
                    rows: sub_m as i32,
                    vocab_size: self.weights.local_vocab as i32,
                    unpadded_vocab: self.weights.local_vocab as i32,
                    num_parts: 0,
                };
                unsafe {
                    self.kernels.launch(
                        "ink2_sample_rows_f32",
                        &LaunchConfig::new([sub_m as u32, 1, 1], [256, 1, 1], &self.stream),
                        &mut sa,
                    )?;
                }
            }
            return Ok(());
        }
        if spec_margin > 0.0 && m > 1 {
            // `launch_greedy_argmax_with_margin` contracts on `m <= 16`: its `mode == 3` rows-GEMM
            // caps token rows at 16 (32 on the `fast_256` path) and the BF16 fallback returns
            // without writing any row once `M > 16`. Rows are independent, so chunk by 16 rows and
            // rebase the row-linear pointers. The kernel reads each row's draft token at
            // `draft_toks[row + 1]` only while `row + 1 < rows`, so the last row of every chunk
            // (never the last row of `m`) takes the plain argmax instead of the margin accept.
            let h = self.full_cfg.hidden_size;
            let mut row0 = 0usize;
            while row0 < m {
                let sub_m = (m - row0).min(16);
                let sub_x = x_ptr + (row0 * h * 2) as u64;
                self.weights.lm_head.as_ref().launch_greedy_argmax_with_margin(
                    &self.kernels,
                    &self.stream,
                    sub_x,
                    self.scratch.argmax_scratch.ptr(),
                    out_tok_ptr + (row0 * 4) as u64,
                    self.scratch.verify_toks_host.ptr() + (row0 * 4) as u64,
                    spec_margin,
                    sub_m,
                    self.weights.local_vocab,
                    self.full_cfg.hidden_size,
                    0.0,
                    self.weights.local_vocab,
                )?;
                row0 += sub_m;
            }
            Ok(())
        } else {
            self.weights.lm_head.as_ref().launch_greedy_argmax(
                &self.kernels,
                &self.stream,
                x_ptr,
                self.scratch.argmax_scratch.ptr(),
                out_tok_ptr,
                m,
                self.weights.local_vocab,
                self.full_cfg.hidden_size,
                0.0,
                self.weights.local_vocab,
            )
        }
    }

    fn prepare_sample_rows(&mut self, session: &mut inference_programs::Session,
        sample: Option<(&CudaSampleCfg,u64)>, index: usize, previous: &[u32]) -> Result<()> {
        use inference_programs::SamplePlan;
        let (cfg, seed) = sample.map_or(([0.,1.,0.,0.], 0), |(c,s)| (sampling_row(c),s));
        let plans = self.sample_plans.as_mut().unwrap();
        let base = plans.ptr();
        // Graphs retain the same addresses across requests. The mapped tail
        // stores [live rows (0 for no grammar), errors[rows], masks].
        let (plans, tail) = plans.host_slice_mut().split_at_mut(MAX_VERIFY_W * SamplePlan::STRIDE * size_of::<f32>());
        let values: &mut [f32] = bytemuck::cast_slice_mut(plans);
        let tail: &mut [u32] = bytemuck::cast_slice_mut(tail);
        let rows = previous.len();
        let (header, masks) = tail.split_at_mut(1 + rows);
        header.fill(0);
        let live = if let Some(cursor) = session.cursor() {
            let stride = self.weights.local_vocab.div_ceil(32);
            let n = if let Some(table) = &self.grammar_table {
                let offset = (MAX_VERIFY_W * SamplePlan::STRIDE + 1 + rows) * size_of::<u32>();
                grammar::project(&self.kernels, &self.stream, cursor, table,
                    previous, base + offset as u64, stride)?
            } else {
                cursor.project(previous, self.weights.local_vocab, &mut masks[..rows * stride])?
            };
            ensure!(n > 0, "sampling after profile completion");
            header[0] = n as u32;
            n
        } else { rows };
        let mut seeds = [0u64; MAX_VERIFY_W];
        let fixed = if let Some(inference_programs::SamplePolicy::Fixed { params, .. }) = self.graphs.sampler() {
            let effective = std::array::from_fn(|i| params[i].map_or(cfg[i], f32::from_bits));
            SamplePlan::check_params(effective)?;
            Some(effective)
        } else { None };
        for (i, &prev) in previous[..live].iter().enumerate() {
            let row = &mut values[i*SamplePlan::STRIDE..][..SamplePlan::STRIDE];
            if let Some(params) = fixed {
                // All sparse edits and the square flag are in the compiled policy.
                row[..4].copy_from_slice(&params);
            } else {
                session.sample_plan(index+i, prev, cfg, self.weights.local_vocab)?.pack(row);
            }
            seeds[i] = sample_seed(seed,index+i);
        }
        self.scratch.sample_seeds.write_async(0, bytemuck::cast_slice(&seeds[..previous.len()]), &self.stream)
    }

    fn check_sample_rows(&self, rows: usize) -> Result<()> {
        let values: &[u32] = bytemuck::cast_slice(self.sample_plans.as_ref().unwrap().host_slice());
        let errors = &values[MAX_VERIFY_W * inference_programs::SamplePlan::STRIDE + 1..][..rows];
        ensure!(errors.iter().all(|&x| x == 0), "empty allowed set");
        Ok(())
    }

    fn program_token(&mut self, hidden: u64) -> Result<u32> {
        self.launch_sampled_head(hidden, 1, true)?;
        self.stream.synchronize()?;
        self.check_sample_rows(1)?;
        self.graphs.completed_head(1);
        let mut id = [0u32];
        self.scratch.out_toks.read(0, bytemuck::cast_slice_mut(&mut id))?;
        Ok(id[0])
    }

    fn launch_sampled_head(&self, x_ptr: u64, m: usize, programmed: bool) -> Result<()> {
        let scores = &self.scratch.logits_f32;
        let mut args = LogitMapArgs::checked(scores.ptr(), scores.len(), m, self.weights.local_vocab)?;
        self.weights.lm_head.as_ref().gemm_f32(
            &self.kernels,
            &self.stream,
            x_ptr,
            self.scratch.logits_f32.ptr(),
            m,
            self.weights.local_vocab,
            self.full_cfg.hidden_size,
        )?;
        // Observe the raw target row, before any model behavior changes.
        self.launch_rows(args)?;
        // Sparse edits and grammar masks must follow the dense map.
        if programmed {
            if let Some(kernel) = self.graphs.kernel().and_then(|k| k.map.as_ref()) {
                unsafe { kernel.launch(&self.kernels, &self.stream, &mut args)?; }
            }
        }
        let mut sa = Ink2VocabRedArgs {
            logits: self.scratch.logits_f32.ptr(),
            draft_logits: 0,
            anchor_tok: 0,
            part_vals: 0,
            part_idxs: 0,
            out_tok: self.scratch.out_toks.ptr(),
            temp_ptr: self.scratch.sample_temps.ptr(),
            rng_ptr: self.scratch.sample_seeds.ptr(),
            rows: m as i32,
            vocab_size: self.weights.local_vocab as i32,
            unpadded_vocab: self.weights.local_vocab as i32,
            num_parts: 0,
        };
        let kernel = if programmed {
            sa.part_vals = self.sample_plans.as_ref().unwrap().ptr();
            sa.num_parts = inference_programs::SamplePlan::STRIDE as i32;
            sa.part_idxs = sa.part_vals + (MAX_VERIFY_W * sa.num_parts as usize * size_of::<f32>()) as u64;
            if let Some(sampler) = self.graphs.kernel().and_then(|k| k.sampler.as_ref()) {
                return unsafe { sampler.launch(&self.kernels, &self.stream, &mut sa) };
            }
            "q4_program_sample"
        } else { "ink2_sample_rows_f32" };
        unsafe {
            self.kernels.launch(kernel, &LaunchConfig::new([m as u32, 1, 1], [256, 1, 1], &self.stream), &mut sa)?;
        }
        Ok(())
    }

    fn sample_logits_gpu(&self, x_ptr: u64, m: usize, cfgs: &[Option<(CudaSampleCfg, u64)>]) -> Result<Vec<u32>> {
        let mut params = [[0.0f32; 4]; MAX_BATCH_SLOTS];
        let mut seeds = [0u64; MAX_BATCH_SLOTS];
        if cfgs.iter().any(|c| c.is_some_and(|(s, _)| s.temp > 0.0)) {
            if let Some(ep) = &self.tp_ep {
                ensure!(m == 1, "TP=2 HF Qwen4 stochastic sampling currently supports m=1, got {m}");
                let (sc, sd) = cfgs[0].expect("sampled TP=2 row");
                self.weights.lm_head.as_ref().gemm_f32(
                    &self.kernels,
                    &self.stream,
                    x_ptr,
                    self.scratch.logits_f32.ptr(),
                    1,
                    self.weights.local_vocab,
                    self.full_cfg.hidden_size,
                )?;
                let mut buf = [0u8; 24];
                buf[0..4].copy_from_slice(&(1.0f32 / sc.temp.max(1e-6)).to_le_bytes());
                buf[4..8].copy_from_slice(&sc.top_p.to_le_bytes());
                buf[8..12].copy_from_slice(&sc.min_p.to_le_bytes());
                buf[12..16].copy_from_slice(&(sc.top_k as i32).to_le_bytes());
                buf[16..24].copy_from_slice(&sd.to_le_bytes());
                self.scratch.sample_temps.write_async(0, &buf, &self.stream)?;
                ep.launch_vocab_sample(
                    &self.kernels,
                    &self.stream,
                    (2 * self.weights.layers.len()) as i32,
                    self.scratch.logits_f32.ptr(),
                    self.scratch.argmax_scratch.ptr(),
                    self.scratch.sample_temps.ptr(),
                    self.scratch.out_toks.ptr(),
                    self.weights.local_vocab,
                    self.weights.vocab_off,
                    self.full_cfg.vocab_size,
                )?;
                self.stream.synchronize()?;
                let mut raw = [0i32; 1];
                self.scratch.out_toks.read(0, bytemuck::cast_slice_mut(&mut raw))?;
                return Ok(vec![raw[0] as u32]);
            }
            for (i, c) in cfgs.iter().enumerate() {
                if let Some((sc, sd)) = c {
                    params[i] = sampling_row(sc);
                    seeds[i] = *sd;
                }
            }
            self.scratch.sample_temps.write_async(0, bytemuck::cast_slice(&params[..m]), &self.stream)?;
            self.scratch.sample_seeds.write_async(0, bytemuck::cast_slice(&seeds[..m]), &self.stream)?;
            self.launch_sampled_head(x_ptr, m, false)?;
        } else {
            self.launch_lm_head_greedy(x_ptr, m, self.scratch.out_toks.ptr())?;
        }
        self.stream.synchronize()?;
        let mut raw = vec![0i32; m];
        self.scratch.out_toks.read(0, bytemuck::cast_slice_mut(&mut raw))?;
        Ok(raw.into_iter().map(|v| v as u32).collect())
    }

    fn checkpoint_regions(&self, hidden: u64, draft: bool) -> Vec<(u64, usize)> {
        let slot = &self.slots[0];
        let mut regions = vec![(hidden, self.cfg.hidden_size * 2)];
        let mut add = |b: &DeviceBuffer| regions.push((b.ptr(), b.len()));
        add(&slot.ple_hist);
        add(&slot.d_ple_prev);
        for layer in &slot.gdn {
            add(&layer.ssm_state);
            add(&layer.conv_state);
        }
        for layer in &slot.qsa {
            add(&layer.idx_k_tail);
        }
        if let Some(d) = self.dflash2.as_ref().filter(|_| draft) {
            for ring in d.k_rings.iter().chain(&d.v_rings) {
                add(ring);
            }
        }
        regions
    }

    fn copy_checkpoint(stream: &Stream, regions: &[(u64, usize)], state: &DeviceBuffer, restore: bool) -> Result<()> {
        let mut offset = 0;
        for &(live, len) in regions {
            ensure!(offset + len <= state.len(), "Qwen4 prefix storage too small");
            let saved = state.ptr() + offset as u64;
            let (dst, src) = if restore { (live, saved) } else { (saved, live) };
            crate::runtime::copy_dtod_async(dst, src, len, stream)?;
            offset += len;
        }
        Ok(())
    }

    fn save_prompt(&mut self, ids: &[u32], hidden: u64, boundary: bool) -> Result<()> {
        let regions = self.checkpoint_regions(hidden, self.prefix.keys.draft);
        let capacity = if self.has_draft() && !self.prefix.keys.draft {
            self.checkpoint_regions(hidden, true).iter().map(|r| r.1).sum()
        } else {
            regions.iter().map(|r| r.1).sum()
        };
        let (key_ids, saved) = if boundary {
            (&mut self.prefix.keys.boundary, &mut self.prefix.boundary)
        } else {
            (&mut self.prefix.keys.end, &mut self.prefix.end)
        };
        key_ids.clear();
        if saved.state.is_none() {
            let Ok(buffer) = DeviceBuffer::alloc(&self.ctx, capacity) else { return Ok(()) };
            self.vram_used += capacity;
            saved.state = Some(buffer);
        }
        Self::copy_checkpoint(&self.stream, &regions, saved.state.as_ref().unwrap(), false)?;
        saved.previous = self.slots[0].ple_prev;
        key_ids.extend_from_slice(ids);
        Ok(())
    }

    fn begin_prompt(&mut self, ids: &[u32], scoring: bool, draft: bool) -> Result<usize> {
        let revision = if self.routes.active.0 { self.routes.loaded } else { None };
        let edit = self.activations.edit_revision();
        if self.routes.prefix_revision != revision || self.activations.prefix_revision != edit {
            self.activations.prefix_revision = edit;
            self.prefix.invalidate();
            self.routes.prefix_revision = revision;
        }
        ensure!(!ids.is_empty() && ids.len() < self.slot_ctx_cap, "invalid prompt length {}", ids.len());
        self.ctx.bind()?;
        let regions = self.checkpoint_regions(self.scratch.mixed_bf16.ptr(), draft);
        if let Some((saved, hit)) = self.prefix.lookup(ids, scoring, draft) {
            Self::copy_checkpoint(&self.stream, &regions, saved.state.as_ref().unwrap(), true)?;
            let previous = saved.previous;
            let slot = &mut self.slots[0];
            slot.ple_prev = previous;
            slot.pos = hit;
            slot.suffix.clear();
            self.suffix.clear();
        } else {
            self.reset()?;
        }
        Ok(self.prefix.keys.hit)
    }

    pub fn last_prefix_hit(&self) -> usize {
        self.prefix.keys.hit
    }

    pub fn prime_prefix(&mut self, ids: &[u32]) -> Result<usize> {
        if self.n_slots != 1 || self.tp_ep.is_some() || ids.is_empty() {
            return Ok(0);
        }
        let ids = &ids[..ids.len() / self.chunk * self.chunk];
        if ids.is_empty() {
            return Ok(0);
        }
        let hit = self.begin_prompt(ids, true, false)?;
        if hit != ids.len() {
            let hidden = self.prefill_body(0, &ids[hit..], false, None)?;
            self.save_prompt(ids, hidden, true)?;
            self.stream.synchronize()?;
        }
        Ok(hit)
    }

    fn prefill_body(&mut self, slot: usize, prompt: &[u32], feed_df2: bool, cache_prompt: Option<&[u32]>) -> Result<u64> {
        let mut pos = self.slots[slot].pos;
        let mut hidden = self.scratch.mixed_bf16.ptr();
        for (i, ch) in prompt.chunks(self.chunk).enumerate() {
            if i != 0 && self.weights.ple_table.is_some() && self.weights.device_ple.is_none() {
                self.stream.synchronize()?;
            }
            let m = ch.len();
            self.fill_ple_host_seq(slot, ch, true);
            let ch_i32: Vec<i32> = ch.iter().map(|&t| t as i32).collect();
            self.scratch.tok_ids.write_async(0, bytemuck::cast_slice(&ch_i32), &self.stream)?;
            self.forward_body(Phase::Prefill, slot, self.scratch.tok_ids.ptr(), m, pos, 0, false, false, feed_df2, pos + m <= self.cfg.indexer_budget)?;
            if feed_df2 {
                if let Some(df2) = &self.dflash2 {
                    let mxfp8_sc = if m > 16 {
                        Some((self.scratch.mxfp8_xq.ptr(), self.scratch.mxfp8_xs.ptr()))
                    } else {
                        None
                    };
                    df2.commit_context_batch(&self.stream, &self.kernels, self.scratch.df2_taps.ptr(), m, 1, slot, pos, 0, 0, 0, mxfp8_sc)?;
                }
            }
            pos += m;
            hidden = self.scratch.mixed_bf16.ptr() + ((m - 1) * self.cfg.hidden_size * 2) as u64;
            if let Some(ids) = cache_prompt {
                if ids.len() - pos < self.chunk {
                    self.save_prompt(&ids[..pos], hidden, pos % self.chunk == 0)?;
                }
            }
        }
        self.slots[slot].pos = pos;
        Ok(hidden)
    }

    pub fn eval_logits(&mut self, prompt: &[u32]) -> Result<Vec<f32>> {
        self.ctx.bind()?;
        ensure!(!prompt.is_empty(), "empty prompt");
        ensure!(prompt.len() < self.slot_ctx_cap, "prompt {} >= ctx {}", prompt.len(), self.slot_ctx_cap);
        let cache = self.n_slots == 1 && self.tp_ep.is_none();
        let hit = if cache {
            self.begin_prompt(prompt, true, false)?
        } else {
            self.reset()?;
            0
        };
        let last_h_ptr = self.prefill_body(0, &prompt[hit..], false, cache.then_some(prompt))?;
        self.weights.lm_head.as_ref().gemm_f32(
            &self.kernels,
            &self.stream,
            last_h_ptr,
            self.scratch.logits_f32.ptr(),
            1,
            self.weights.local_vocab,
            self.full_cfg.hidden_size,
        )?;
        self.stream.synchronize()?;
        let mut out = vec![0.0f32; self.weights.local_vocab];
        self.scratch.logits_f32.read(0, bytemuck::cast_slice_mut(&mut out))?;
        Ok(out)
    }

    pub fn prefill_slot(
        &mut self,
        slot: usize,
        prompt: &[u32],
        sample: Option<(&CudaSampleCfg, u64)>,
        feed_df2: bool,
    ) -> Result<u32> {
        self.prefill_first(slot, prompt, sample, feed_df2, false, false)
    }

    fn prefill_first(
        &mut self,
        slot: usize,
        prompt: &[u32],
        sample: Option<(&CudaSampleCfg, u64)>,
        feed_df2: bool,
        cache: bool,
        programmed: bool,
    ) -> Result<u32> {
        self.ctx.bind()?;
        if !cache && slot == 0 {
            self.prefix.invalidate();
        }
        ensure!(!prompt.is_empty(), "empty prompt");
        ensure!(prompt.len() < self.slot_ctx_cap, "prompt {} >= ctx {}", prompt.len(), self.slot_ctx_cap);
        if feed_df2 {
            if let Some(df2) = &mut self.dflash2 {
                df2.note_tokens_async(&self.stream, &self.kernels, &self.weights.lm_head, prompt)?;
            }
        }
        let hit = if cache { self.begin_prompt(prompt, false, feed_df2)? } else { 0 };
        let last_h_ptr = self.prefill_body(slot, &prompt[hit..], feed_df2, cache.then_some(prompt))?;
        self.slots[slot].suffix.push_tokens(prompt);
        if programmed { return self.program_token(last_h_ptr); }
        let tok0 = self.sample_logits_gpu(last_h_ptr, 1, &[sample.map(|(c, s)| (*c, s))])?[0];
        Ok(tok0)
    }

    fn ensure_graph_m1(&mut self, short_ctx: bool) -> Result<bool> {
        let variant = Variant::Decode(short_ctx);
        if self.graphs.get(variant).is_some() {
            return Ok(false);
        }
        let cap = Graph::begin_capture_relaxed(&self.stream)?;
        self.forward_body(Phase::Decode, 0, self.scratch.verify_toks_host.ptr(), 1, 0, self.scratch.d_pos.ptr(), false, false, false, short_ctx)?;
        self.launch_lm_head_greedy(self.scratch.mixed_bf16.ptr(), 1, self.scratch.out_toks.ptr())?;
        let g = cap.end()?;
        let exec = g.instantiate(0)?;
        exec.upload(&self.stream)?;
        self.stream.synchronize()?;
        self.graphs.captured(variant, exec);
        Ok(true)
    }

    fn run_df2_round(&mut self, plan: DflashRound, head: VerifyHead, confidence: u64) -> Result<()> {
        let DflashRound { width: w, short_ctx, .. } = plan;
        if !matches!(w, 4 | 8 | 12 | 16) || env_flag("Q4_NO_GRAPH") {
            self.launch_df2_round(w, short_ctx, head, confidence)?;
            self.graphs.stats.direct += 1;
            return Ok(());
        }
        let key = Variant::Verify(w, short_ctx, head, confidence != 0);
        if let Some(exec) = self.graphs.get(key) {
            exec.launch(&self.stream)?;
            self.graphs.stats.replays += 1;
        } else {
            let capture = std::time::Instant::now();
            let cap = Graph::begin_capture_relaxed(&self.stream)?;
            self.launch_df2_round(w, short_ctx, head, confidence)?;
            let exec = cap.end()?.instantiate(0)?;
            let upload = std::time::Instant::now();
            exec.upload(&self.stream)?;
            self.stream.synchronize()?;
            let stats = &mut self.graphs.stats;
            for stats in [&mut stats.logit_map, &mut stats.row_probe, &mut stats.sample_policy].into_iter().flatten() {
                stats.capture_instantiate_us += (upload - capture).as_micros() as u64;
                stats.upload_sync_us += upload.elapsed().as_micros() as u64;
            }
            exec.launch(&self.stream)?;
            self.graphs.captured(key, exec);
        }
        Ok(())
    }

    fn launch_df2_round(&self, w: usize, short_ctx: bool, head: VerifyHead, confidence: u64) -> Result<()> {
        let use_pdl = !env_flag("INK_NO_PDL");
        let n_gdn = self.cfg.num_gdn_layers();
        self.forward_body(Phase::Verify, 0, self.scratch.verify_toks_host.ptr(), w, 0, self.scratch.d_pos.ptr(), true, false, true, short_ctx)?;
        let h = self.scratch.mixed_bf16.ptr();
        match head {
            VerifyHead::Greedy => self.launch_lm_head_greedy(h, w, self.scratch.out_toks.ptr())?,
            VerifyHead::Sample => self.launch_sampled_head(h, w, false)?,
            VerifyHead::Program => self.launch_sampled_head(h, w, true)?,
        }

        let mut acc_a = Q4Df2SelectArgs {
            top_ids: self.scratch.out_toks.ptr(),
            d_anchor: self.scratch.d_anchor.ptr(),
            d_accepted: self.scratch.d_accepted.ptr(),
            d_pos: self.scratch.d_pos.ptr(),
            d_verify_toks: self.scratch.verify_toks_host.ptr(),
            round_out_host: self.scratch.round_out_host.ptr(),
            steps: w as i32,
            ..Default::default()
        };
        let mut lcfg_acc = LaunchConfig::new([1, 1, 1], [1, 1, 1], &self.stream);
        lcfg_acc.pdl = use_pdl;
        unsafe { self.kernels.launch("q4_df2_accept_advance", &lcfg_acc, &mut acc_a)? };

        let state_is_bf16 = self.n_slots > 1 || env_flag("Q4_SSM_BF16");
        let mut gca = Q4GdnCommitAllArgs {
            k_taps: self.scratch.gdn_tap_k.ptr(),
            v_taps: self.scratch.gdn_tap_v.ptr(),
            beta_taps: self.scratch.gdn_tap_beta.ptr(),
            decay_taps: self.scratch.gdn_tap_decay.ptr(),
            qkv_taps: self.scratch.gdn_tap_qkv.ptr(),
            ssm_ptrs: self.scratch.gdn_ssm_ptrs.ptr(),
            conv_ptrs: self.scratch.gdn_conv_ptrs.ptr(),
            d_accepted: self.scratch.d_accepted.ptr(),
            max_w: MAX_VERIFY_W as i32,
            qkvz_stride: (self.cfg.gdn_conv_dim() + self.cfg.gdn_val_dim() + 2 * self.cfg.linear_num_value_heads) as i32,
            n_k_heads: self.cfg.linear_num_key_heads as i32,
            n_v_heads: self.cfg.linear_num_value_heads as i32,
            d_state: self.cfg.linear_value_head_dim as i32,
            kern: self.cfg.linear_conv_kernel_dim as i32,
            state_is_bf16: i32::from(state_is_bf16),
            _pad: 0,
        };
        let mut lcfg_gc = LaunchConfig::new([(self.cfg.linear_num_value_heads + 1) as u32, n_gdn as u32, 1], [512, 1, 1], &self.stream);
        lcfg_gc.pdl = use_pdl;
        unsafe { self.kernels.launch("q4_gdn_commit_all", &lcfg_gc, &mut gca)? };

        if self.cfg.ple_layer.is_some() {
            let mut pca = Q4PleArgs {
                conv_hist: self.slots[0].ple_hist.ptr(),
                normed_buf: self.scratch.ple_normed.ptr(),
                d_accepted: self.scratch.d_accepted.ptr(),
                hidden: self.cfg.hidden_size as i32,
                hc: self.cfg.hc_count as i32,
                kern: self.cfg.ple_conv_kernel_size as i32,
                dil: self.cfg.ngram_size as i32,
                ..Default::default()
            };
            let mut lcfg_pc = LaunchConfig::new([(self.cfg.hc_dim() as u32).div_ceil(256), 1, 1], [256, 1, 1], &self.stream);
            lcfg_pc.pdl = use_pdl;
            unsafe { self.kernels.launch("q4_ple_commit_hist", &lcfg_pc, &mut pca)? };
            if let Some(mut dga) = self.make_dev_ple_args(
                0,
                self.scratch.verify_toks_host.ptr(),
                w,
                self.scratch.d_accepted.ptr(),
            ) {
                let mut lcfg_ap = LaunchConfig::new([1, 1, 1], [1, 1, 1], &self.stream);
                lcfg_ap.pdl = use_pdl;
                unsafe { self.kernels.launch("q4_ple_advance_prev", &lcfg_ap, &mut dga)? };
            }
        }

        if let Some(df2) = &self.dflash2 {
            df2.commit_ctx_async(
                &self.stream,
                &self.kernels,
                self.scratch.df2_taps.ptr(),
                w,
                0,
                self.scratch.d_pos.ptr(),
                self.scratch.d_accepted.ptr(),
                None,
            )?;
            df2.propose_block8_async(
                &self.stream,
                &self.kernels,
                self.weights.embed_w.ptr(),
                &self.weights.lm_head,
                self.scratch.d_pos.ptr(),
                self.scratch.d_anchor.ptr(),
                self.scratch.verify_toks_host.ptr(),
                confidence,
            )?;
        }
        Ok(())
    }

    pub fn generate_stream(
        &mut self,
        prompt: &[u32],
        max_new: usize,
        sample: Option<(&CudaSampleCfg, u64)>,
        sink: &mut dyn FnMut(u32) -> bool,
    ) -> Result<CudaSpecStats> {
        self.generate_inner(prompt, max_new, sample, None, sink, false, None)
    }

    pub fn chat_stream(
        &mut self,
        prompt: &[u32],
        max_new: usize,
        sample: Option<(&CudaSampleCfg, u64)>,
        sink: &mut dyn FnMut(u32) -> bool,
    ) -> Result<CudaSpecStats> {
        self.chat_stream_with_prediction(prompt, max_new, sample, None, sink)
    }

    pub fn chat_stream_with_prediction(
        &mut self,
        prompt: &[u32],
        max_new: usize,
        sample: Option<(&CudaSampleCfg, u64)>,
        prediction_tokens: Option<&[u32]>,
        sink: &mut dyn FnMut(u32) -> bool,
    ) -> Result<CudaSpecStats> {
        let cache = self.n_slots == 1 && self.tp_ep.is_none();
        if !cache {
            self.reset()?;
        }
        self.generate_inner(prompt, max_new, sample, prediction_tokens, sink, cache, None)
    }

    /// Measure the single-slot HF path using the normal prompt checkpoint protocol.
    pub fn study_rounds(
        &mut self,
        prompt: &[u32],
        max_new: usize,
        sample: Option<(&CudaSampleCfg, u64)>,
        sink: &mut dyn FnMut(u32) -> bool,
        study: &mut RoundStudy,
    ) -> Result<CudaSpecStats> {
        ensure!(self.n_slots == 1 && self.tp_ep.is_none() && self.has_draft(), "study requires single-slot DFlash2");
        ensure!(matches!(study.first_drafts.len(), 0 | 3 | 7 | 11 | 15)
            && study.first_drafts.iter().all(|&id| (id as usize) < self.cfg.vocab_size),
            "expected 3, 7, 11 or 15 valid draft tokens");
        if study.policy.needs_confidence() && self.draft_confidence.is_none() {
            self.draft_confidence = Some(HostMappedBuffer::alloc_zeroed(&self.ctx, 7 * size_of::<f32>())?);
        }
        study.rounds.clear();
        study.snapshot = None;
        if let Handoff::Fresh { anchor, emitted, .. } = study.handoff {
            ensure!(emitted > 0 && emitted < max_new && emitted <= prompt.len()
                && prompt.len() < self.slot_ctx_cap && (anchor as usize) < self.cfg.vocab_size,
                "invalid study continuation");
            self.reset()?;
            return self.generate_inner(prompt, max_new, sample, None, sink, false, Some(study));
        }
        self.generate_inner(prompt, max_new, sample, None, sink, true, Some(study))
    }

    fn study_snapshot(&self, anchor: u32, emitted: usize, poison: bool) -> Result<HandoffSnapshot> {
        fn append_bf16(out: &mut Vec<f32>, buf: &DeviceBuffer, count: usize) -> Result<()> {
            let mut bits = vec![0u16; count];
            buf.read(0, bytemuck::cast_slice_mut(&mut bits))?;
            out.extend(bits.into_iter().map(|x| half::bf16::from_bits(x).to_f32()));
            Ok(())
        }
        self.stream.synchronize()?;
        let slot = &self.slots[0];
        ensure!(slot.pos > 0 && slot.pos < self.slot_ctx_cap, "invalid handoff position");
        let mut snapshot = HandoffSnapshot {
            position: slot.pos, previous: slot.ple_prev, anchor, emitted,
            first_heads: Vec::new(), convolution: Vec::new(), ple: Vec::new(), last_kv: Vec::new(),
            corrupt_k_bytes_detected: 0,
        };
        // Sample the first complete value head of every layer, plus all convolution history.
        let head = self.cfg.linear_value_head_dim.pow(2);
        for g in &slot.gdn {
            if g.ssm_state.len() == head * self.cfg.linear_num_value_heads * 2 {
                append_bf16(&mut snapshot.first_heads, &g.ssm_state, head)?;
            } else {
                let start = snapshot.first_heads.len();
                snapshot.first_heads.resize(start + head, 0.);
                g.ssm_state.read(0, bytemuck::cast_slice_mut(&mut snapshot.first_heads[start..]))?;
            }
            append_bf16(&mut snapshot.convolution, &g.conv_state, g.conv_state.len() / 2)?;
        }
        append_bf16(&mut snapshot.ple, &slot.ple_hist, self.cfg.ple_hist_len() * self.cfg.hc_dim())?;
        let row = self.cfg.qsa_kv_dim() * if self.kv_fp8() { 1 } else { 2 };
        let read_last = || -> Result<Vec<u8>> {
            let mut out = Vec::new();
            for layer in &slot.qsa {
                let mut append = |buf: &DeviceBuffer, len| -> Result<()> {
                    let offset = out.len();
                    out.resize(offset + len, 0);
                    buf.read((slot.pos - 1) * len, &mut out[offset..])
                };
                append(&layer.k_cache, row)?;
                append(&layer.v_cache, row)?;
                if self.kv_fp8() {
                    append(&layer.kv_scales, 2 * self.cfg.num_key_value_heads * size_of::<u16>())?;
                }
            }
            Ok(out)
        };
        snapshot.last_kv = read_last()?;
        if poison {
            // Change a real retained K row, inspect it through the normal probe,
            // then restore it before decoding. No kernel observes this corruption.
            let first = &slot.qsa.first().ok_or_else(|| anyhow::anyhow!("missing attention layer"))?.k_cache;
            let saved = &snapshot.last_kv[..row];
            let inverted: Vec<u8> = saved.iter().map(|b| !b).collect();
            first.write((slot.pos - 1) * row, &inverted)?;
            let corrupt = read_last();
            first.write((slot.pos - 1) * row, saved)?;
            snapshot.corrupt_k_bytes_detected = corrupt?.iter().zip(&snapshot.last_kv)
                .filter(|(a,b)| a != b).count();
            ensure!(snapshot.corrupt_k_bytes_detected == row && read_last()? == snapshot.last_kv,
                "retained K corruption or restoration escaped detection");
            // Leave the first discarded row poisoned. The next step must replace it.
            let marker = vec![0xff; row];
            for layer in &slot.qsa {
                layer.k_cache.write(slot.pos * row, &marker)?;
                layer.v_cache.write(slot.pos * row, &marker)?;
            }
        }
        Ok(snapshot)
    }

    /// Reproject the latest two-slot target rows for diagnostics. The normal
    /// fused greedy head does not materialize scores. Keep its actual IDs too.
    pub fn study_batch_ranks(&self, spec: bool, slot: usize, count: usize)
        -> Result<(usize, usize, Vec<[(u32, f32); 2]>)>
    {
        let width = if spec { self.cur_batch_spec_w } else { 1 };
        ensure!(self.n_slots == 2 && self.tp_ep.is_none() && slot < 2
            && count > 0 && count <= width && width * 2 <= self.max_m, "invalid batch study rows");
        let mut logits = vec![0f32; self.weights.local_vocab];
        let mut ranks = Vec::with_capacity(count);
        for row in slot * width..slot * width + count {
            let hidden = self.scratch.mixed_bf16.ptr() + (row * self.full_cfg.hidden_size * 2) as u64;
            self.weights.lm_head.as_ref().gemm_f32(&self.kernels, &self.stream, hidden,
                self.scratch.logits_f32.ptr(), 1, self.weights.local_vocab, self.full_cfg.hidden_size)?;
            self.stream.synchronize()?;
            self.scratch.logits_f32.read(0, bytemuck::cast_slice_mut(&mut logits))?;
            let mut top = [(0, f32::NEG_INFINITY); 2];
            for (id, &score) in logits.iter().enumerate() {
                if score > top[1].1 {
                    top[1] = (id as u32, score);
                    if score > top[0].1 { top.swap(0, 1); }
                }
            }
            ranks.push(top);
        }
        Ok((width, self.slots[slot].pos, ranks))
    }

    // The captured graph contains device pointers. Rebind their contents for
    // a new revision and recapture only when the set of bound pointers changes.
    fn bind_routes(&mut self, programs: &mut inference_programs::Session) -> Result<()> {
        let revision = programs.selector_revision("before_route");
        let label = programs.wants("expert_launch") || programs.wants("expert_layer")
            || programs.reads("select_verify_width", &["last_distinct","last_groups","last_width"]);
        let count = programs.wants("expert_dispatch") || label;
        let mode = (revision.is_some(), count);
        let e = self.cfg.num_experts;
        let layers = self.weights.layers.len();
        if mode != (false, false) {
            ensure!(self.n_slots == 1 && self.tp_ep.is_none() && self.cfg.num_experts_per_tok == 8
                && e <= 512, "route programs require single-slot Qwen4 top-eight routing");
        }
        if revision != self.routes.loaded {
            if revision.is_some() {
                let rank = programs.route_plan(layers, e)?;
                if self.routes.rank.is_none() {
                    self.routes.rank = Some(DeviceBuffer::alloc(&self.ctx, size_of_val(rank.as_slice()))?);
                }
                self.routes.rank.as_ref().unwrap().write(0, bytemuck::cast_slice(&rank))?;
            }
            self.routes.loaded = revision;
        }
        if count {
            let bytes = layers * (2*e+3) * size_of::<u64>();
            if self.routes.totals.is_none() {
                let d = DeviceBuffer::alloc(&self.ctx, bytes)?;
                self.routes.totals = Some((d, HostMappedBuffer::alloc_zeroed(&self.ctx, bytes)?));
            }
            crate::runtime::memset_zero_async(self.routes.totals.as_ref().unwrap().0.ptr(), bytes, &self.stream)?;
        }
        if label && self.routes.footprint.is_none() {
            // One six-word record per layer. Its last writer completes before
            // the existing round fence. Captured pointers live with the runner.
            self.routes.footprint=Some(HostMappedBuffer::alloc_zeroed(&self.ctx, layers*6*size_of::<u32>())?);
        }
        self.routes.label_launch = label;
        self.routes.active = mode;
        Ok(())
    }

    // Read labels only after resolution. An active selector sees the preceding
    // launch at the earliest, and the first decision starts with empty history.
    fn launch_footprint(&self, programs:&mut inference_programs::Session, position:usize, width:usize) -> [f64;3] {
        let rows:&[u32]=bytemuck::cast_slice(self.routes.footprint.as_ref().unwrap().host_slice());
        let mut d4=0;
        let mut d8=0;
        let mut errors=0;
        let per_layer=programs.wants("expert_layer");
        for (layer,row) in rows.chunks_exact(6).enumerate() {
            d4+=row[0];
            d8+=row[1];
            let bad=row[5] | (u32::from(row[4] as usize != width * 8) << 7);
            errors|=bad;
            if per_layer {
                programs.observe("expert_layer",&[
                    ("position",position as f64),("width",width as f64),("layer",layer as f64),
                    ("distinct4",row[0].into()),("distinct8",row[1].into()),("distinct",row[2].into()),
                    ("groups",row[3].into()),("hits",row[4].into()),("errors",bad.into())
                ]);
            }
        }
        // With eight unique experts per token, each expert in a prefix of
        // at most eight tokens occupies exactly one eight-row group.
        programs.observe("expert_launch",&[
            ("position",position as f64),("width",width as f64),("distinct4",d4.into()),
            ("distinct8",d8.into()),("groups4",d4.into()),("groups8",d8.into()),("errors",errors.into())
        ]);
        if errors==0 { [d8.into(),d8.into(),width.min(8) as f64] } else { [0.;3] }
    }

    fn collect_routes(&self, programs: &mut inference_programs::Session) -> Result<()> {
        let (gpu, host) = self.routes.totals.as_ref().unwrap();
        let e = self.cfg.num_experts;
        let stride = 2*e+3;
        let bytes = self.weights.layers.len() * stride * size_of::<u64>();
        // One pinned transfer per request. The next request cannot reuse either
        // buffer until this stream completes, including early callback stops.
        unsafe { crate::runtime::copy_dtoh_raw_async(host.host_ptr(), gpu.ptr(), bytes, &self.stream)?; }
        self.stream.synchronize()?;
        let records: &[u64] = bytemuck::cast_slice(host.host_slice());
        for (layer, record) in records.chunks_exact(stride).enumerate() {
            let rows = record[2*e];
            if rows == 0 { continue; }
            let bad = record[2*e+2] | u64::from(record[..e].iter().sum::<u64>() != rows*8) << 7;
            for id in 0..e {
                if record[id] == 0 { continue; }
                programs.observe("expert_dispatch", &[
                    ("layer",layer as f64), ("expert",id as f64),
                    ("hits",record[id] as f64), ("groups",record[e+id] as f64),
                    ("rows",rows as f64), ("split_rows",record[2*e+1] as f64),
                    ("revision",self.routes.loaded.unwrap_or(0) as f64), ("errors",bad as f64),
                ]);
            }
        }
        Ok(())
    }

    fn bind_execution(&mut self, programs: &mut inference_programs::Session, sampled: bool) -> Result<()> {
        if programs.row_plan().is_some() {
            ensure!(self.n_slots == 1 && self.tp_ep.is_none(), "logits probe needs a single device and slot");
            ensure!(self.weights.local_vocab >= 2, "logits probe needs at least two scores");
            ensure!(sampled || programs.logit_map().is_some() || programs.wants("before_sample") || programs.cursor().is_some(),
                "logits probe requires materialized target scores");
        }
        self.bind_routes(programs)?;
        self.bind_activations(programs)?;
        let policy = programs.sample_policy(self.weights.local_vocab)?;
        // Per-request table. Its address never enters a captured graph.
        self.grammar_table = programs.cursor().filter(|_| policy.is_some())
            .map(|cursor| grammar::upload(&self.ctx, cursor, self.weights.local_vocab)).transpose()?;
        let binding = programs.logit_map();
        let rows = programs.row_plan().map(|(_, plan)| plan);
        // The preceding request fenced its last head, including cancellation.
        // Code identity is independent of the pinned publication revision.
        let reused = self.graphs.select(
            (self.routes.active.0, self.routes.active.1, self.routes.label_launch),
            programs.activation().map(|(_, plan)| &plan.spec),
            binding.map(|(_, map)| map),
            rows,
            policy.as_ref(),
            || Ok(DeviceKernels {
                map: binding.filter(|_| policy.is_none())
                    .map(|(_, map)| LogitKernel::compile(&self.ctx, map)).transpose()?,
                sampler: policy.as_ref()
                    .map(|p| Sampler::compile(&self.ctx, binding.map(|(_, map)| map), p)).transpose()?,
                rows: rows.map(|plan| RowKernel::compile(&self.ctx, plan)).transpose()?,
            }),
        )?;
        self.bind_rows(programs, reused)?;
        if policy.is_some() {
            let kernel = self.graphs.kernel().unwrap().sampler.as_ref().unwrap();
            self.graphs.stats.sample_policy = Some(LogitStats {
                revision: programs.selector_revision("before_sample").unwrap(), reused,
                cubin_bytes: kernel.bytes,
                compile_us: if reused { 0 } else { kernel.compile_us },
                load_us: if reused { 0 } else { kernel.load_us },
                ..Default::default()
            });
        } else if let Some((revision, _)) = binding {
            let kernel = self.graphs.kernel().unwrap().map.as_ref().expect("bound logit kernel");
            self.graphs.stats.logit_map = Some(LogitStats {
                revision, reused, cubin_bytes: kernel.bytes,
                compile_us: if reused { 0 } else { kernel.compile_us },
                load_us: if reused { 0 } else { kernel.load_us },
                ..Default::default()
            });
        }
        Ok(())
    }

    fn generate_inner(
        &mut self,
        prompt: &[u32],
        max_new: usize,
        sample: Option<(&CudaSampleCfg, u64)>,
        prediction_tokens: Option<&[u32]>,
        sink: &mut dyn FnMut(u32) -> bool,
        cache: bool,
        study: Option<&mut RoundStudy>,
    ) -> Result<CudaSpecStats> {
        self.ctx.bind()?;
        let mut programs = inference_programs::Session::begin();
        if let Err(error) = self.bind_execution(&mut programs, sample.is_some_and(|(cfg,_)| cfg.temp > 0.)) {
            self.routes.active = (false, false);
            self.finish_activations(&mut programs, false)?;
            self.stream.synchronize()?;
            return Err(error);
        }
        let result = self.generate_pinned(prompt, max_new, sample, prediction_tokens,
            sink, cache, study, &mut programs);
        let count = self.routes.active.1 && programs.wants("expert_dispatch");
        self.routes.active = (false,false);
        let rows = self.finish_rows(&mut programs, result.is_ok());
        self.finish_activations(&mut programs, result.is_ok())?;
        rows?;
        if result.is_err() {
            self.stream.synchronize()?;
            self.prefix.invalidate();
        } else if count {
            self.collect_routes(&mut programs)?;
        }
        result
    }

    fn generate_pinned(
        &mut self,
        prompt: &[u32],
        max_new: usize,
        sample: Option<(&CudaSampleCfg, u64)>,
        prediction_tokens: Option<&[u32]>,
        sink: &mut dyn FnMut(u32) -> bool,
        cache: bool,
        mut study: Option<&mut RoundStudy>,
        programs: &mut inference_programs::Session,
    ) -> Result<CudaSpecStats> {
        let observe_round = programs.wants("round_end");
        let mut stats = CudaSpecStats::default();
        if max_new == 0 {
            return Ok(stats);
        }
        let handoff = study.as_ref().map_or(Handoff::Normal, |s| s.handoff);
        let programmed = programs.logit_map().is_some() || programs.wants("before_sample") || programs.cursor().is_some();
        if programmed {
            ensure!(self.n_slots == 1 && self.tp_ep.is_none(), "sampling programs need a single device and slot");
            if self.sample_plans.is_none() {
                let words = inference_programs::SamplePlan::STRIDE + 1 + self.weights.local_vocab.div_ceil(32);
                let bytes = (1 + MAX_VERIFY_W * words) * size_of::<u32>();
                self.sample_plans = Some(HostMappedBuffer::alloc_zeroed(&self.ctx, bytes)?);
            }
            if !matches!(handoff, Handoff::Fresh { .. }) {
                self.prepare_sample_rows(programs, sample, 0, &[*prompt.last().ok_or_else(|| anyhow::anyhow!("empty prompt"))?])?;
            }
        }
        let greedy = !programmed && sample.is_none_or(|(c, _)| c.temp <= 0.0);
        let single_spark = self.sm == Sm::Sm121a && self.n_slots == 1 && self.tp_ep.is_none();
        let eligible = self.dflash2.is_some() && (greedy || single_spark)
            && !matches!(handoff, Handoff::Fresh { .. })
            && !study.as_ref().is_some_and(|s| s.ordinary);
        let use_df2 = eligible && programs.select("select_proposer",
            &[("available",8.),("can_burst",0.),("can_mtp",0.),("can_dflash",1.)],
            "dflash",&["plain","dflash"])=="dflash";

        let t_pf = std::time::Instant::now();
        let (tok0, mut emitted) = if let Handoff::Fresh { anchor, emitted, split_prompt } = handoff {
            // The prompt ends at the last retained input. No LM-head draw
            // here: the held-out anchor is already a visible output.
            if split_prompt {
                // Preserve the original prompt's launch shape. The remainder
                // contains the old anchor plus exactly the matching drafts.
                let (prefix, tail) = prompt.split_at(prompt.len() - (emitted - 1));
                self.prefill_body(0, prefix, false, None)?;
                self.stream.synchronize()?;
                self.prefill_body(0, tail, false, None)?;
            } else {
                self.prefill_body(0, prompt, false, None)?;
            }
            self.stream.synchronize()?;
            (anchor, emitted)
        } else {
            let first = self.prefill_first(0, prompt, sample, use_df2, cache, programmed)?;
            self.completed_rows(programs, 1)?;
            (first, 1)
        };
        if cache {
            stats.cached_tokens = self.prefix.keys.hit;
        }
        stats.prefill_secs = t_pf.elapsed().as_secs_f64();

        programs.observe("prefill_end", &[("prompt",prompt.len() as f64),("cached",stats.cached_tokens as f64),
            ("elapsed_us",stats.prefill_secs*1e6)]);
        let samples = programs.wants("sample_end");
        if !matches!(handoff, Handoff::Fresh { .. }) {
            if samples { programs.observe("sample_end", &[("index",0.),("sampled",f64::from(!greedy))]); }
            if !programs.deliver(tok0, sink)? || max_new <= 1 {
                return Ok(stats);
            }
        }
        let mut cur_tok = tok0;
        let sampling = sample.filter(|(cfg, _)| cfg.temp > 0.0);
        let head = if programmed { VerifyHead::Program } else if sampling.is_some() { VerifyHead::Sample } else { VerifyHead::Greedy };
        let room_for_round = |pos: usize, cap: usize| pos + MAX_VERIFY_W + 2 < cap;

        if use_df2 && room_for_round(self.slots[0].pos, self.slot_ctx_cap) {
            if let Some(pred) = prediction_tokens.filter(|p| !p.is_empty()) {
                self.suffix.push_tokens(pred);
            }
            self.suffix.push_tokens(prompt);
            self.suffix.push_tokens(&[tok0]);
            if let Some(df2) = self.dflash2.as_mut().filter(|_| single_spark) {
                df2.note_tokens_async(&self.stream, &self.kernels, &self.weights.lm_head, &[tok0])?;
            }
            let allow_w16 = !env_flag("Q4_NO_W16");

            let policy = study.as_ref().map_or(RoundPolicy::Native, |s| s.policy);
            let programmable = programs.wants("select_verify_width") || programs.wants("width_decision");
            let needs_scores = programs.needs_proposal_scores();
            let compiled = programs.reads("select_verify_width",&["compiled"]);
            let mut last_launch=[0.;3];
            if needs_scores && self.draft_confidence.is_none() {
                self.draft_confidence=Some(HostMappedBuffer::alloc_zeroed(&self.ctx,7*size_of::<f32>())?);
            }
            let confidence = if policy.needs_confidence() || needs_scores {
                self.draft_confidence.as_ref().unwrap().ptr()
            } else {
                0
            };
            let init_pos = [self.slots[0].pos as i32];
            let init_anc = [tok0 as i32];
            self.scratch.d_pos.write_async(0, bytemuck::cast_slice(&init_pos), &self.stream)?;
            self.scratch.d_anchor.write_async(0, bytemuck::cast_slice(&init_anc), &self.stream)?;
            if let Some(df2) = &self.dflash2 {
                df2.propose_block8_async(
                    &self.stream,
                    &self.kernels,
                    self.weights.embed_w.ptr(),
                    &self.weights.lm_head,
                    self.scratch.d_pos.ptr(),
                    self.scratch.d_anchor.ptr(),
                    self.scratch.verify_toks_host.ptr(),
                    confidence,
                )?;
            }
            let mut timeline = study.as_deref_mut().and_then(|s| s.timeline.take());
            if let Some(t) = &mut timeline { t.begin(&self.stream)?; }
            self.stream.synchronize()?;

            programs.observe("draft_end", &[("position",self.slots[0].pos as f64),("available",8.)]);
            let mut params = [[0.0f32; 4]; MAX_VERIFY_W];
            if let Some((cfg, _)) = sampling {
                params.fill(sampling_row(cfg));
                self.scratch.sample_temps.write_async(0, bytemuck::cast_slice(&params), &self.stream)?;
            }
            let mut ema_acc = 3.5f32;
            let mut finished = false;
            let t_dec = std::time::Instant::now();
            'verify: while emitted < max_new && room_for_round(self.slots[0].pos, self.slot_ctx_cap) {
                if let Some(t) = &mut timeline { t.prepare()?; }
                let start = (study.is_some() || observe_round).then(std::time::Instant::now);
                let position = self.slots[0].pos;
                let before = emitted;
                let previous_ema = ema_acc;
                let mut block = [0u32; MAX_VERIFY_W];
                {
                    let hs: &[i32] = bytemuck::cast_slice(self.scratch.verify_toks_host.host_slice());
                    for i in 0..8 {
                        block[i] = hs[i] as u32;
                    }
                }
                let extend = allow_w16 && ema_acc >= 2.0;
                let periodic = extend && self.sm == Sm::Sm121a
                    && self.suffix.propose_periodic(&mut block, self.cfg.vocab_size);
                let ext_w = if periodic {
                    16
                } else if extend {
                    self.suffix.try_extend(&mut block, 8)
                } else {
                    8
                };
                let override_ids = study.as_ref().filter(|s| stats.rounds == 0 && !s.first_drafts.is_empty())
                    .map(|s| s.first_drafts.as_slice());
                let plan = if let Some(ids) = override_ids {
                    block[0] = cur_tok;
                    block[1..=ids.len()].copy_from_slice(ids);
                    DflashRound::new(ids.len() + 1, position, self.cfg.indexer_budget)
                } else if policy.needs_confidence() {
                    // The preceding proposal has completed at the stream synchronization.
                    let probs = bytemuck::cast_slice(self.draft_confidence.as_ref().unwrap().host_slice());
                    ensure!(probs.iter().all(|&p| p > 0.0 && p <= 1.0), "invalid DFlash confidence");
                    DflashRound::adaptive(policy, ext_w, &block, probs, position, self.cfg.indexer_budget)
                } else {
                    DflashRound::choose(policy, ext_w, ema_acc, position, self.cfg.indexer_budget)?
                };
                let plan = if programmable && override_ids.is_none() {
                    let mut scores=[0f32;3];
                    let mut minimum=0f32;
                    if needs_scores {
                        let probs=bytemuck::cast_slice(self.draft_confidence.as_ref().unwrap().host_slice());
                        ensure!(probs.iter().all(|&p|p>0. && p<=1.),"invalid proposal confidence");
                        minimum=probs[..4].iter().copied().fold(1.,f32::min);
                        for (out,mode) in scores.iter_mut().zip([RoundPolicy::Confidence,RoundPolicy::Distinct,RoundPolicy::Groups]) {
                            *out=DflashRound::score(mode,&block,probs);
                        }
                    }
                    let widths=["4","8","12","16"];
                    let menu=&widths[..(ext_w/4).min(widths.len())];
                    let generated=if compiled {
                        DflashRound::choose(RoundPolicy::Compiled,ext_w,ema_acc,position,self.cfg.indexer_budget)?.requested
                    } else {0};
                    let selected=programs.select("select_verify_width",&[
                        ("compiled",generated as f64),("p_min",minimum.into()),
                        ("last_distinct",last_launch[0]),("last_groups",last_launch[1]),("last_width",last_launch[2]),
                        ("available",ext_w as f64),("ema",ema_acc.into()),("position",position as f64),
                        ("budget",self.cfg.indexer_budget as f64),("confidence",scores[0].into()),
                        ("distinct",scores[1].into()),("groups",scores[2].into())
                    ],widths[plan.requested/4-1],menu);
                    DflashRound::new(selected.parse()?,position,self.cfg.indexer_budget)
                } else { plan };
                let DflashRound { requested, width: w, short_ctx } = plan;
                let control_ns = start.map_or(0, |t| t.elapsed().as_nanos() as u64);
                if override_ids.is_some() || periodic || w > 8 {
                    let hs: &mut [u32] = bytemuck::cast_slice_mut(self.scratch.verify_toks_host.host_slice_mut());
                    hs[..w].copy_from_slice(&block[..w]);
                }

                self.fill_ple_host_seq(0, &block[..w], false);
                let mut seeds = [0u64; MAX_VERIFY_W];
                if programmed {
                    self.prepare_sample_rows(programs, sample, emitted, &block[..w])?;
                } else if let Some((_, seed)) = sampling {
                    for (i, s) in seeds[..w].iter_mut().enumerate() {
                        *s = sample_seed(seed, emitted + i);
                    }
                    self.scratch.sample_seeds.write_async(0, bytemuck::cast_slice(&seeds[..w]), &self.stream)?;
                }
                // Keep the exclusive slot borrow through synchronization and readout.
                // The completion cannot survive a reset, cancellation or slot reuse.
                let (produced, out_toks, new_pos) = plan.resolve(position, || {
                    if let Some(t) = &mut timeline {
                        let mode = if !matches!(w,4|8|12|16) || env_flag("Q4_NO_GRAPH") {
                            "direct"
                        } else if self.graphs.get(Variant::Verify(w, short_ctx, head, confidence != 0)).is_some() {
                            "replay"
                        } else { "capture_upload" };
                        t.dispatch(&self.stream,mode)?;
                    }
                    self.run_df2_round(plan, head, confidence)?;
                    if let Some(t) = &mut timeline { t.submitted(&self.stream)?; }
                    self.stream.synchronize()?;
                    if let Some(t) = &mut timeline { t.synced(); }
                    if programmed {
                        self.check_sample_rows(w)?;
                        self.graphs.completed_head(w);
                    }
                    self.completed_rows(programs, w)?;
                    let rh: &[i32] = bytemuck::cast_slice(self.scratch.round_out_host.host_slice());
                    let mut toks = [0u32; MAX_VERIFY_W];
                    for i in 0..(rh[0] as usize).min(w) {
                        toks[i] = rh[1 + i] as u32;
                    }
                    Ok((rh[0], toks, rh[63]))
                })?;

                if study.is_some() {
                    ensure!(block[0] == cur_tok && block[1..produced] == out_toks[..produced-1],
                        "invalid verification prefix");
                }
                if self.routes.label_launch {
                    last_launch=self.launch_footprint(programs,position,w);
                }
                if programs.wants("verify_end") {
                    let graph=self.graphs.get(Variant::Verify(w, short_ctx, head, confidence != 0)).is_some() && !env_flag("Q4_NO_GRAPH");
                    programs.observe("verify_end", &[("position",position as f64),("width",w as f64),
                        ("requested",requested as f64),("produced",produced as f64),
                        ("matched",(produced-1) as f64),("graph",f64::from(graph))]);
                }
                if samples {
                    for j in 0..produced {
                        programs.observe("sample_end",&[("index",(before+j) as f64),("sampled",f64::from(!greedy))]);
                    }
                }
                programs.observe("draft_end",&[("position",new_pos as f64),("available",8.)]);
                for &t in &block[..produced] {
                    self.slots[0].ple_prev = [Some(t), self.slots[0].ple_prev[0]];
                }
                self.suffix.push_tokens(&out_toks[..produced]);
                self.slots[0].pos = new_pos;

                let n_acc = produced.saturating_sub(1);
                ema_acc = 0.7 * ema_acc + 0.3 * (n_acc as f32);
                stats.rounds += 1;
                stats.drafted += w - 1;
                stats.accepted += n_acc;

                if let Some(t) = &mut timeline { t.callbacks(); }
                if matches!(handoff, Handoff::CancelBeforeDelivery) {
                    finished = true;
                }
                for &t in &out_toks[..if finished { 0 } else { produced }] {
                    emitted += 1;
                    if !programs.deliver(t, sink)? || emitted == max_new {
                        finished = true;
                        break;
                    }
                    cur_tok = t;
                }
                if let Some(t) = &mut timeline { t.resolved(); }
                let forced = override_ids.is_some();
                if let Some(start) = start {
                    let trace = RoundTrace {
                        position, remaining: max_new - before, ema: previous_ema,
                        available: if forced { requested } else { ext_w },
                        requested, width: w, short_ctx, forced,
                        graph: self.graphs.get(Variant::Verify(w, short_ctx, head, confidence != 0)).is_some() && !env_flag("Q4_NO_GRAPH"),
                        matched: n_acc, produced, delivered: emitted - before,
                        // Physical device advance can exceed delivery on a terminal round.
                        retained_inputs: new_pos - position, anchor: out_toks[produced - 1],
                        next_position: new_pos, control_ns, elapsed_us: start.elapsed().as_micros() as u64,
                    };
                    if observe_round {
                        programs.observe("round_end", &[
                            ("width", w as f64), ("requested", requested as f64),
                            ("position", position as f64), ("next_position", new_pos as f64),
                            ("remaining", trace.remaining as f64), ("matched", n_acc as f64),
                            ("produced", produced as f64), ("callback_count", trace.delivered as f64),
                            ("retained_inputs", trace.retained_inputs as f64), ("short_ctx", f64::from(short_ctx)),
                            ("graph", f64::from(trace.graph)), ("control_ns", control_ns as f64),
                            ("elapsed_us", trace.elapsed_us as f64),
                        ]);
                    }
                    if let Some(study) = study.as_deref_mut() { study.rounds.push(trace); }
                }
                if finished {
                    break 'verify;
                }
                if let Some(df2) = self.dflash2.as_mut().filter(|_| single_spark) {
                    df2.note_tokens_async(&self.stream, &self.kernels, &self.weights.lm_head, &out_toks[..produced])?;
                }
                if matches!(handoff, Handoff::Live { .. }) {
                    break 'verify;
                }
            }
            stats.verify_secs = t_dec.elapsed().as_secs_f64();
            if let Some(s) = study.as_deref_mut() { s.timeline=timeline; }
            if finished {
                return Ok(stats);
            }
        }

        if let Some(s) = study {
            if matches!(handoff, Handoff::Live { .. } | Handoff::Fresh { .. }) {
                let poison = matches!(handoff, Handoff::Live { poison_discard: true });
                ensure!(!poison || s.rounds.last().is_some_and(|r| r.produced < r.width),
                    "no discarded verification row");
                s.snapshot = Some(self.study_snapshot(cur_tok, emitted, poison)?);
            }
        }
        let t_dec = std::time::Instant::now();
        while emitted < max_new && self.slots[0].pos + 2 < self.slot_ctx_cap {
            let short_ctx = self.slots[0].pos + 1 <= self.cfg.indexer_budget;
            let use_graph = greedy && !env_flag("Q4_NO_GRAPH");
            let captured = use_graph && self.ensure_graph_m1(short_ctx)?;
            self.fill_ple_host_seq(0, &[cur_tok], true);
            {
                let hs: &mut [i32] = bytemuck::cast_slice_mut(self.scratch.verify_toks_host.host_slice_mut());
                hs[0] = cur_tok as i32;
            }
            let pos_arr = [self.slots[0].pos as i32];
            self.scratch.d_pos.write_async(0, bytemuck::cast_slice(&pos_arr), &self.stream)?;

            let next_tok = if greedy {
                if use_graph {
                    self.graphs.get(Variant::Decode(short_ctx)).unwrap().launch(&self.stream)?;
                    if !captured { self.graphs.stats.replays += 1; }
                } else {
                    self.forward_body(Phase::Decode, 0, self.scratch.verify_toks_host.ptr(), 1, self.slots[0].pos, 0, false, false, false, short_ctx)?;
                    self.launch_lm_head_greedy(self.scratch.mixed_bf16.ptr(), 1, self.scratch.out_toks.ptr())?;
                    self.graphs.stats.direct += 1;
                }
                self.stream.synchronize()?;
                let mut raw = [0i32; 1];
                self.scratch.out_toks.read(0, bytemuck::cast_slice_mut(&mut raw))?;
                raw[0] as u32
            } else {
                self.forward_body(Phase::Decode, 0, self.scratch.verify_toks_host.ptr(), 1, self.slots[0].pos, 0, false, false, false, short_ctx)?;
                self.graphs.stats.direct += 1;
                if programmed {
                    self.prepare_sample_rows(programs, sample, emitted, &[cur_tok])?;
                    self.program_token(self.scratch.mixed_bf16.ptr())?
                } else {
                    let sc = sample.map(|(c, seed)| (*c, sample_seed(seed, emitted)));
                    self.sample_logits_gpu(self.scratch.mixed_bf16.ptr(), 1, &[sc])?[0]
                }
            };

            self.completed_rows(programs, 1)?;
            self.slots[0].pos += 1;
            if samples { programs.observe("sample_end",&[("index",emitted as f64),("sampled",f64::from(!greedy))]); }
            if !programs.deliver(next_tok, sink)? {
                break;
            }
            cur_tok = next_tok;
            emitted += 1;
        }
        stats.verify_secs += t_dec.elapsed().as_secs_f64();
        Ok(stats)
    }

    /// Sub-millisecond `DtoD` clone of a prefilled sequence slot (GDN + PLE + QSA KV/indexer)
    /// so duplicate prompts in a 64-slot burst prefill ONCE instead of 64 times!
    fn clone_seq_slot(&mut self, dst: usize, src: usize) -> Result<()> {
        if dst == src {
            return Ok(());
        }
        let pos = self.slots[src].pos;
        let kv_elem = if self.opts.kv_fp8 { 1 } else { 2 };
        let kv_bytes = pos * self.cfg.qsa_kv_dim() * kv_elem;
        let sc_bytes = if self.opts.kv_fp8 { pos * 2 * self.cfg.num_key_value_heads * 2 } else { 0 };
        let n_pools = pos / self.cfg.indexer_compress_ratio;
        let ihd = self.cfg.indexer_head_dim;

        crate::runtime::copy_dtod_async(
            self.slots[dst].ple_hist.ptr(),
            self.slots[src].ple_hist.ptr(),
            self.slots[src].ple_hist.len(),
            &self.stream,
        )?;
        for l in 0..self.slots[src].gdn.len() {
            crate::runtime::copy_dtod_async(
                self.slots[dst].gdn[l].ssm_state.ptr(),
                self.slots[src].gdn[l].ssm_state.ptr(),
                self.slots[src].gdn[l].ssm_state.len(),
                &self.stream,
            )?;
            crate::runtime::copy_dtod_async(
                self.slots[dst].gdn[l].conv_state.ptr(),
                self.slots[src].gdn[l].conv_state.ptr(),
                self.slots[src].gdn[l].conv_state.len(),
                &self.stream,
            )?;
        }
        for l in 0..self.slots[src].qsa.len() {
            crate::runtime::copy_dtod_async(
                self.slots[dst].qsa[l].k_cache.ptr(),
                self.slots[src].qsa[l].k_cache.ptr(),
                kv_bytes,
                &self.stream,
            )?;
            crate::runtime::copy_dtod_async(
                self.slots[dst].qsa[l].v_cache.ptr(),
                self.slots[src].qsa[l].v_cache.ptr(),
                kv_bytes,
                &self.stream,
            )?;
            if sc_bytes > 0 {
                crate::runtime::copy_dtod_async(
                    self.slots[dst].qsa[l].kv_scales.ptr(),
                    self.slots[src].qsa[l].kv_scales.ptr(),
                    sc_bytes,
                    &self.stream,
                )?;
            }
            crate::runtime::copy_dtod_async(
                self.slots[dst].qsa[l].idx_k_tail.ptr(),
                self.slots[src].qsa[l].idx_k_tail.ptr(),
                self.slots[src].qsa[l].idx_k_tail.len(),
                &self.stream,
            )?;
            if n_pools > 0 {
                crate::runtime::copy_dtod_async(
                    self.slots[dst].qsa[l].idx_k_pool_and_sc.ptr(),
                    self.slots[src].qsa[l].idx_k_pool_and_sc.ptr(),
                    n_pools * ihd,
                    &self.stream,
                )?;
                let sc_off = (self.scratch.max_pools * ihd) as u64;
                crate::runtime::copy_dtod_async(
                    self.slots[dst].qsa[l].idx_k_pool_and_sc.ptr() + sc_off,
                    self.slots[src].qsa[l].idx_k_pool_and_sc.ptr() + sc_off,
                    n_pools * 2,
                    &self.stream,
                )?;
            }
        }
        if let Some(df2) = &self.dflash2 {
            if src < df2.max_slots && dst < df2.max_slots {
                let ring_bytes = df2.cfg.sliding_window * df2.cfg.num_key_value_heads * df2.cfg.head_dim * 2;
                let src_off = (src * ring_bytes) as u64;
                let dst_off = (dst * ring_bytes) as u64;
                for l in 0..df2.k_rings.len() {
                    crate::runtime::copy_dtod_async(df2.k_rings[l].ptr() + dst_off, df2.k_rings[l].ptr() + src_off, ring_bytes, &self.stream)?;
                    crate::runtime::copy_dtod_async(df2.v_rings[l].ptr() + dst_off, df2.v_rings[l].ptr() + src_off, ring_bytes, &self.stream)?;
                }
            }
        }
        self.slots[dst].ple_prev = self.slots[src].ple_prev;
        self.slots[dst].pos = pos;
        self.slots[dst].suffix = self.slots[src].suffix.clone();
        Ok(())
    }

    /// Multi-slot prefill with automatic sub-millisecond `DtoD` duplicate-prefix slot cloning!
    pub fn prefill_ragged_slots(
        &mut self,
        reqs: &[(usize, &[u32], Option<(CudaSampleCfg, u64)>)],
    ) -> Result<Vec<u32>> {
        let mut first_toks = vec![0u32; reqs.len()];
        let mut groups: Vec<(&[u32], Vec<usize>)> = Vec::new();
        for (idx, &(_, ids, _)) in reqs.iter().enumerate() {
            if let Some(g) = groups.iter_mut().find(|(p, _)| *p == ids) {
                g.1.push(idx);
            } else {
                groups.push((ids, vec![idx]));
            }
        }
        let max_df_slots = self.dflash2.as_ref().map_or(0, |d| d.max_slots);
        for (ids, idxs) in groups {
            let lead_i = idxs[0];
            let lead_sl = reqs[lead_i].0;
            let lead_samp = reqs[lead_i].2;
            let prime_df2 = lead_sl < max_df_slots;
            let t0 = self.prefill_slot(lead_sl, ids, lead_samp.as_ref().map(|(c, s)| (c, *s)), prime_df2)?;
            first_toks[lead_i] = t0;
            if idxs.len() > 1 {
                let last_m = ((ids.len() - 1) % self.chunk) + 1;
                let last_h_ptr = self.scratch.mixed_bf16.ptr() + ((last_m - 1) * self.cfg.hidden_size * 2) as u64;
                for &dup_i in &idxs[1..] {
                    let dup_sl = reqs[dup_i].0;
                    self.clone_seq_slot(dup_sl, lead_sl)?;
                    let dup_samp = reqs[dup_i].2;
                    first_toks[dup_i] = if dup_samp.is_none_or(|(c, _)| c.temp <= 0.0) && lead_samp.is_none_or(|(c, _)| c.temp <= 0.0) {
                        t0
                    } else {
                        self.sample_logits_gpu(last_h_ptr, 1, &[dup_samp])?[0]
                    };
                }
            }
        }
        Ok(first_toks)
    }

    fn ensure_graph_batch_short(&mut self, b_idx: usize) -> Result<()> {
        if self.graph_batch_short[b_idx].is_some() {
            return Ok(());
        }
        let b = BATCH_BUCKETS[b_idx];
        let cap = Graph::begin_capture_relaxed(&self.stream)?;
        let mut bind_a = Q4MslotBindArgs {
            slot_ids: self.scratch.b_slot_ids.ptr(),
            table_ple: self.scratch.b_table_ple.ptr(),
            table_gdn_s: self.scratch.b_table_gdn_s.ptr(),
            table_gdn_c: self.scratch.b_table_gdn_c.ptr(),
            table_qsa: self.scratch.b_table_qsa.ptr(),
            out_ple: self.scratch.b_out_ple.ptr(),
            out_gdn_s: self.scratch.b_out_gdn_s.ptr(),
            out_gdn_c: self.scratch.b_out_gdn_c.ptr(),
            out_qsa: self.scratch.b_out_qsa.ptr(),
            batch_b: b as i32,
            max_slots: self.n_slots as i32,
            n_gdn: self.cfg.num_gdn_layers() as i32,
            n_qsa: self.cfg.num_qsa_layers() as i32,
        };
        unsafe {
            self.kernels.launch("q4_mslot_bind", &LaunchConfig::new([1, 1, 1], [128, 1, 1], &self.stream), &mut bind_a)?;
        }
        self.forward_body(Phase::Decode, 0, self.scratch.tok_ids.ptr(), b, 0, 0, false, true, false, true)?;
        let g = cap.end()?;
        let exec = g.instantiate(0)?;
        exec.upload(&self.stream)?;
        self.stream.synchronize()?;
        self.graph_batch_short[b_idx] = Some(exec);
        Ok(())
    }

    /// Lockstep batched decode across `B` (`1..=64`) concurrent sequence slots with CUDA Graphs!
    pub fn step_batched_slots(
        &mut self,
        slot_ids: &[usize],
        toks: &[u32],
        positions: &[usize],
        samples: &[Option<(CudaSampleCfg, u64)>],
    ) -> Result<Vec<u32>> {
        let b = slot_ids.len();
        ensure!(b > 0 && b <= self.n_slots, "invalid batch size {b} (n_slots={})", self.n_slots);
        self.fill_ple_host_batched(slot_ids, toks);

        let sl_i32: Vec<i32> = slot_ids.iter().map(|&s| s as i32).collect();
        let pos_i32: Vec<i32> = positions.iter().map(|&p| p as i32).collect();
        let tok_i32: Vec<i32> = toks.iter().map(|&t| t as i32).collect();
        self.scratch.b_slot_ids.write_async(0, bytemuck::cast_slice(&sl_i32), &self.stream)?;
        self.scratch.b_slot_pos.write_async(0, bytemuck::cast_slice(&pos_i32), &self.stream)?;
        self.scratch.tok_ids.write_async(0, bytemuck::cast_slice(&tok_i32), &self.stream)?;

        let max_p = positions.iter().copied().max().unwrap_or(0);
        let short_ctx = max_p < self.cfg.indexer_budget;
        let bucket_idx = if short_ctx && !env_flag("Q4_NO_GRAPH") {
            BATCH_BUCKETS.iter().position(|&bk| bk == b)
        } else {
            None
        };

        if let Some(bi) = bucket_idx {
            self.ensure_graph_batch_short(bi)?;
            if let Some(g) = &self.graph_batch_short[bi] {
                g.launch(&self.stream)?;
            }
        } else {
            let mut bind_a = Q4MslotBindArgs {
                slot_ids: self.scratch.b_slot_ids.ptr(),
                table_ple: self.scratch.b_table_ple.ptr(),
                table_gdn_s: self.scratch.b_table_gdn_s.ptr(),
                table_gdn_c: self.scratch.b_table_gdn_c.ptr(),
                table_qsa: self.scratch.b_table_qsa.ptr(),
                out_ple: self.scratch.b_out_ple.ptr(),
                out_gdn_s: self.scratch.b_out_gdn_s.ptr(),
                out_gdn_c: self.scratch.b_out_gdn_c.ptr(),
                out_qsa: self.scratch.b_out_qsa.ptr(),
                batch_b: b as i32,
                max_slots: self.n_slots as i32,
                n_gdn: self.cfg.num_gdn_layers() as i32,
                n_qsa: self.cfg.num_qsa_layers() as i32,
            };
            unsafe {
                self.kernels.launch("q4_mslot_bind", &LaunchConfig::new([1, 1, 1], [128, 1, 1], &self.stream), &mut bind_a)?;
            }
            self.forward_body(Phase::Decode, 0, self.scratch.tok_ids.ptr(), b, 0, 0, false, true, false, short_ctx)?;
        }

        for (&sl, &p) in slot_ids.iter().zip(positions.iter()) {
            self.slots[sl].pos = p + 1;
        }
        self.sample_logits_gpu(self.scratch.mixed_bf16.ptr(), b, samples)
    }

    /// Returns true if all active slots can run lossless batched DFlash2 speculation (`W = 8`, `B <= 32`).
    pub fn can_batched_spec(&self, slot_ids: &[usize], positions: &[usize]) -> bool {
        if env_flag("Q4_NO_BATCH_SPEC") {
            return false;
        }
        let Some(df2) = &self.dflash2 else {
            return false;
        };
        let b = slot_ids.len();
        let max_p = self.slot_ctx_cap.min(self.cfg.indexer_budget);
        b >= 2
            && b <= df2.max_slots
            && slot_ids.iter().all(|&s| s < df2.max_slots)
            && positions.iter().all(|&p| p + MAX_BATCH_VERIFY_W + 2 <= max_p)
            && b.saturating_mul(8) <= self.max_m
    }

    fn launch_batch_spec_verify_commit(&self, b: usize, w: usize, short_ctx: bool) -> Result<()> {
        let m = b * w;
        ensure!(
            m <= self.max_m,
            "batched spec verify b={b} w={w} (m={m}) exceeds max_m={}",
            self.max_m
        );
        let use_pdl = !env_flag("INK_NO_PDL");
        let mxfp8_sc = if m > 16 {
            Some((self.scratch.mxfp8_xq.ptr(), self.scratch.mxfp8_xs.ptr()))
        } else {
            None
        };

        // 1. GPU-side pointer bind (`b_out_ple`, `b_out_gdn_*`, `b_out_qsa [n_qsa * B * W * 5]`) + position expand (`b_slot_pos [B * W]`)!
        let mut bind_a = Q4MslotBindArgs {
            slot_ids: self.scratch.b_slot_ids.ptr(),
            table_ple: self.scratch.b_table_ple.ptr(),
            table_gdn_s: self.scratch.b_table_gdn_s.ptr(),
            table_gdn_c: self.scratch.b_table_gdn_c.ptr(),
            table_qsa: self.scratch.b_table_qsa.ptr(),
            out_ple: self.scratch.b_out_ple.ptr(),
            out_gdn_s: self.scratch.b_out_gdn_s.ptr(),
            out_gdn_c: self.scratch.b_out_gdn_c.ptr(),
            out_qsa: self.scratch.b_out_qsa.ptr(),
            batch_b: b as i32,
            max_slots: self.n_slots as i32,
            n_gdn: self.cfg.num_gdn_layers() as i32,
            n_qsa: self.cfg.num_qsa_layers() as i32,
        };
        let mut lcfg_b = LaunchConfig::new([1, w as u32, 1], [256, 1, 1], &self.stream);
        lcfg_b.pdl = use_pdl;
        unsafe { self.kernels.launch("q4_mslot_bind_spec", &lcfg_b, &mut bind_a)? };

        let mut pe_a = Q4Df2SelectArgs {
            d_pos: self.scratch.d_pos.ptr(),
            d_verify_toks: self.scratch.b_slot_pos.ptr(),
            steps: w as i32,
            top_k: b as i32,
            ..Default::default()
        };
        let mut lcfg_pe = LaunchConfig::new([(m as u32).div_ceil(256), 1, 1], [256, 1, 1], &self.stream);
        lcfg_pe.pdl = use_pdl;
        unsafe { self.kernels.launch("q4_mslot_pos_expand", &lcfg_pe, &mut pe_a)? };

        // 2. Verify ALL `M = B * W` tokens in ONE Blackwell Tensor-Core target forward pass!
        self.forward_body(Phase::Verify, 0, self.scratch.verify_toks_host.ptr(), m, 0, 0, true, true, true, short_ctx)?;
        self.launch_lm_head_greedy(self.scratch.mixed_bf16.ptr(), m, self.scratch.out_toks.ptr())?;

        // 3. Accept + Commit ALL `B` slots in parallel on GPU!
        let mut acc_a = Q4Df2SelectArgs {
            top_ids: self.scratch.out_toks.ptr(),
            d_accepted: self.scratch.d_accepted.ptr(),
            d_anchor: self.scratch.d_anchor.ptr(),
            d_pos: self.scratch.d_pos.ptr(),
            d_verify_toks: self.scratch.verify_toks_host.ptr(),
            round_out_host: self.scratch.round_out_host.ptr(),
            steps: w as i32,
            ..Default::default()
        };
        let mut lcfg_acc = LaunchConfig::new([b as u32, 1, 1], [32, 1, 1], &self.stream);
        lcfg_acc.pdl = use_pdl;
        unsafe { self.kernels.launch("q4_df2_accept_advance", &lcfg_acc, &mut acc_a)? };

        let state_is_bf16 = self.n_slots > 1 || env_flag("Q4_SSM_BF16");
        let n_gdn = self.cfg.num_gdn_layers();
        let nv = self.cfg.linear_num_value_heads;
        let nk = self.cfg.linear_num_key_heads;
        let ds = self.cfg.linear_value_head_dim;
        let qkvz_stride = self.cfg.gdn_conv_dim() + self.cfg.gdn_val_dim() + 2 * nv;
        let mut gca = Q4GdnCommitAllArgs {
            ssm_ptrs: self.scratch.b_out_gdn_s.ptr(),
            conv_ptrs: self.scratch.b_out_gdn_c.ptr(),
            k_taps: self.scratch.gdn_tap_k.ptr(),
            v_taps: self.scratch.gdn_tap_v.ptr(),
            beta_taps: self.scratch.gdn_tap_beta.ptr(),
            decay_taps: self.scratch.gdn_tap_decay.ptr(),
            qkv_taps: self.scratch.gdn_tap_qkv.ptr(),
            d_accepted: self.scratch.d_accepted.ptr(),
            max_w: w as i32,
            n_k_heads: nk as i32,
            n_v_heads: nv as i32,
            d_state: ds as i32,
            kern: self.cfg.linear_conv_kernel_dim as i32,
            qkvz_stride: qkvz_stride as i32,
            state_is_bf16: i32::from(state_is_bf16),
            _pad: 0,
        };
        let mut lcfg_gc = LaunchConfig::new([(nv + 1) as u32, n_gdn as u32, b as u32], [512, 1, 1], &self.stream);
        lcfg_gc.pdl = use_pdl;
        unsafe { self.kernels.launch("q4_gdn_commit_all", &lcfg_gc, &mut gca)? };

        let mut pca = Q4PleArgs {
            conv_hist: 0,
            normed_buf: self.scratch.ple_normed.ptr(),
            d_accepted: self.scratch.d_accepted.ptr(),
            slot_hist_ptrs: self.scratch.b_out_ple.ptr(),
            m: w as i32,
            hidden: self.cfg.hidden_size as i32,
            hc: self.cfg.hc_count as i32,
            kern: self.cfg.ple_conv_kernel_size as i32,
            dil: self.cfg.ngram_size as i32,
            ..Default::default()
        };
        let mut lcfg_pc = LaunchConfig::new([(self.cfg.hc_dim() as u32).div_ceil(256), b as u32, 1], [256, 1, 1], &self.stream);
        lcfg_pc.pdl = use_pdl;
        unsafe { self.kernels.launch("q4_ple_commit_hist", &lcfg_pc, &mut pca)? };

        if let Some(df2) = &self.dflash2 {
            df2.commit_context_batch(
                &self.stream,
                &self.kernels,
                self.scratch.df2_taps.ptr(),
                w,
                b,
                0,
                0,
                self.scratch.d_pos.ptr(),
                self.scratch.d_accepted.ptr(),
                self.scratch.b_slot_ids.ptr(),
                mxfp8_sc,
            )?;
        }
        Ok(())
    }

    fn ensure_graph_batch_df2(&mut self, b: usize) -> Result<()> {
        if env_flag("Q4_NO_GRAPH") || self.graph_batch_df2.contains_key(&b) {
            return Ok(());
        }
        let df_mxfp8_sc = if b * 8 > 16 {
            Some((self.scratch.mxfp8_xq.ptr(), self.scratch.mxfp8_xs.ptr()))
        } else {
            None
        };
        let cap = Graph::begin_capture_relaxed(&self.stream)?;
        if let Some(df2) = &self.dflash2 {
            df2.propose_block8_batch_async(
                &self.stream,
                &self.kernels,
                self.weights.embed_w.ptr(),
                &self.weights.lm_head,
                b,
                self.scratch.d_pos.ptr(),
                self.scratch.d_anchor.ptr(),
                self.scratch.b_slot_ids.ptr(),
                self.scratch.verify_toks_host.ptr(),
                0,
                None,
                df_mxfp8_sc,
            )?;
        }
        let g = cap.end()?;
        let exec = g.instantiate(0)?;
        exec.upload(&self.stream)?;
        self.stream.synchronize()?;
        self.graph_batch_df2.insert(b, exec);
        Ok(())
    }

    fn ensure_graph_batch_spec(&mut self, b: usize, w: usize, short_ctx: bool) -> Result<()> {
        if env_flag("Q4_NO_GRAPH") || self.graph_batch_spec.contains_key(&(b, w, short_ctx)) {
            return Ok(());
        }
        let cap = Graph::begin_capture_relaxed(&self.stream)?;
        self.launch_batch_spec_verify_commit(b, w, short_ctx)?;
        let g = cap.end()?;
        let exec = g.instantiate(0)?;
        exec.upload(&self.stream)?;
        self.stream.synchronize()?;
        self.graph_batch_spec.insert((b, w, short_ctx), exec);
        Ok(())
    }

    /// Batched lossless speculative decode (`B <= 64` slots x `W = 8` or `W = 16` via SuffixHashTable = up to `1024` tokens verified in ONE CUDA-Graphed Blackwell Tensor-Core pass!).
    pub fn step_batched_spec_slots(
        &mut self,
        slot_ids: &[usize],
        cur_toks: &[u32],
        positions: &[usize],
    ) -> Result<Vec<Vec<u32>>> {
        let b = slot_ids.len();
        let df_mxfp8_sc = if b * 8 > 16 {
            Some((self.scratch.mxfp8_xq.ptr(), self.scratch.mxfp8_xs.ptr()))
        } else {
            None
        };

        // 1. Upload slot_ids, positions, anchor tokens -> run ONE batched DFlash2 draft (`[B, 8]`) for ALL `B` slots!
        let sl_i32: Vec<i32> = slot_ids.iter().map(|&s| s as i32).collect();
        let pos_i32: Vec<i32> = positions.iter().map(|&p| p as i32).collect();
        let anc_i32: Vec<i32> = cur_toks.iter().map(|&t| t as i32).collect();
        self.scratch.b_slot_ids.write_async(0, bytemuck::cast_slice(&sl_i32), &self.stream)?;
        self.scratch.d_pos.write_async(0, bytemuck::cast_slice(&pos_i32), &self.stream)?;
        self.scratch.d_anchor.write_async(0, bytemuck::cast_slice(&anc_i32), &self.stream)?;

        let use_graph_b = matches!(b, 8 | 16 | 32 | 64) && !env_flag("Q4_NO_GRAPH");
        if use_graph_b {
            self.ensure_graph_batch_df2(b)?;
            if let Some(g) = self.graph_batch_df2.get(&b) {
                g.launch(&self.stream)?;
            }
        } else if let Some(df2) = &self.dflash2 {
            df2.propose_block8_batch_async(
                &self.stream,
                &self.kernels,
                self.weights.embed_w.ptr(),
                &self.weights.lm_head,
                b,
                self.scratch.d_pos.ptr(),
                self.scratch.d_anchor.ptr(),
                self.scratch.b_slot_ids.ptr(),
                self.scratch.verify_toks_host.ptr(),
                0,
                None,
                df_mxfp8_sc,
            )?;
        }
        self.stream.synchronize()?;

        // 2. Read `[B, 8]` drafted tokens, try per-slot SuffixHashTable extension to `W = 16`!
        let mut blocks = vec![[0u32; MAX_VERIFY_W]; b];
        {
            let hs: &[i32] = bytemuck::cast_slice(self.scratch.verify_toks_host.host_slice());
            for bi in 0..b {
                for t in 0..8 {
                    blocks[bi][t] = hs[bi * 8 + t] as u32;
                }
            }
        }
        let max_p = positions.iter().copied().max().unwrap_or(0);
        let mut ext16_hits = 0usize;
        if b <= MAX_BATCH_SLOTS && max_p + MAX_BATCH_VERIFY_W <= self.cfg.indexer_budget && !env_flag("Q4_NO_W16") {
            for bi in 0..b {
                let ext = self.slots[slot_ids[bi]].suffix.try_extend(&mut blocks[bi], 8);
                if ext >= MAX_BATCH_VERIFY_W {
                    ext16_hits += 1;
                }
            }
        }
        let w = {
            let w16 = b <= MAX_BATCH_SLOTS && ext16_hits * 4 >= b * 3;
            if w16 && b * MAX_BATCH_VERIFY_W <= self.max_m {
                MAX_BATCH_VERIFY_W
            } else {
                8usize
            }
        };
        let m = b * w;
        ensure!(
            m <= self.max_m,
            "batched spec verify b={b} w={w} (m={m}) exceeds max_m={}",
            self.max_m
        );
        self.cur_batch_spec_w = w;

        let mut all_toks = vec![0u32; m];
        for bi in 0..b {
            for t in 0..w {
                all_toks[bi * w + t] = blocks[bi][t];
            }
        }
        if w > 8 {
            let hs_mut: &mut [i32] = bytemuck::cast_slice_mut(self.scratch.verify_toks_host.host_slice_mut());
            for i in 0..m {
                hs_mut[i] = all_toks[i] as i32;
            }
        }
        // Fill `ple_emb_host` for all `B * W` tokens without mutating `ple_prev` yet
        if let Some(ple) = &self.weights.ple_table {
            let ple_dim = self.cfg.ple_embed_dim;
            let dst_all: &mut [u16] = bytemuck::cast_slice_mut(self.scratch.ple_emb_host.host_slice_mut());
            for bi in 0..b {
                let sl = slot_ids[bi];
                let mut prev = self.slots[sl].ple_prev;
                for t in 0..w {
                    let row = bi * w + t;
                    let tok = all_toks[row];
                    ple.gather_token_bf16(tok, &prev, &mut dst_all[row * ple_dim..(row + 1) * ple_dim]);
                    prev = [Some(tok), prev[0]];
                }
            }
        }

        // 3. Launch ONE CUDA Graph (for B in {8, 16, 32, 64}) or direct GPU-bound verify + commit!
        let short_ctx = max_p + w <= self.cfg.indexer_budget;
        let use_graph = matches!(b, 8 | 16 | 32 | 64) && !env_flag("Q4_NO_GRAPH");
        if use_graph {
            self.ensure_graph_batch_spec(b, w, short_ctx)?;
            if let Some(g) = self.graph_batch_spec.get(&(b, w, short_ctx)) {
                g.launch(&self.stream)?;
            }
        } else {
            self.launch_batch_spec_verify_commit(b, w, short_ctx)?;
        }
        self.stream.synchronize()?;

        // 4. Read per-slot accepted tokens & update CPU `ple_prev` / `pos` / `suffix`
        let rh: &[i32] = bytemuck::cast_slice(self.scratch.round_out_host.host_slice());
        let mut out = Vec::with_capacity(b);
        for bi in 0..b {
            let sl = slot_ids[bi];
            let base = bi * 64;
            let prod = (rh[base] as usize).clamp(1, w);
            let new_pos = rh[base + 63] as usize;
            let mut toks = Vec::with_capacity(prod);
            for k in 0..prod {
                toks.push(rh[base + 1 + k] as u32);
            }
            for t in 0..prod {
                let tok = all_toks[bi * w + t];
                self.slots[sl].ple_prev = [Some(tok), self.slots[sl].ple_prev[0]];
            }
            self.slots[sl].suffix.push_tokens(&toks);
            self.slots[sl].pos = new_pos;
            out.push(toks);
        }
        Ok(out)
    }
}
