#!/usr/bin/env python3
"""Add a proposal-only coupling probe to an isolated archive. Keep the target draw unchanged."""
from pathlib import Path
import sys,hashlib

tree=Path(sys.argv[1])
assert (tree/".probe-root").read_text().strip()=="c5279e1aa0292e0234644699ab6021a340845a64"
cuda=tree/"crates/cuda"
d=Path(__file__).resolve().parent
def patch(name,edits):
    path=cuda/name
    src=path.read_text()
    for a,b in edits:
        assert src.count(a)==1,(path,a,src.count(a))
        src=src.replace(a,b)
    path.write_text(src)
    print("PATCH",name,hashlib.sha256(src.encode()).hexdigest())

# One optional pointer in the selector descriptor. Other call sites use its zero default.
patch("src/params.rs",[
    ("    pub confidences: DPtr,  // optional f32", "    pub coupled: DPtr,\n    pub confidences: DPtr,  // optional f32"),
    ("size_of::<Q4Df2SelectArgs>() == 160","size_of::<Q4Df2SelectArgs>() == 168")])
patch("cu/qwen4_common.cuh",[
    ("    float* confidences;\n};\nstatic_assert(sizeof(Q4Df2SelectArgs) == 160",
     "    const uint64_t* coupled;\n    float* confidences;\n};\nstatic_assert(sizeof(Q4Df2SelectArgs) == 168")])
patch("src/qwen4_dflash2.rs",[
    ("pub struct Qwen4DFlash2 {", "pub struct Qwen4DFlash2 {\n    pub(crate) coupled: crate::runtime::HostMappedBuffer,"),
    ("            valid_vocab: vocab_size,\n            fc,", """            valid_vocab: vocab_size,
            coupled: crate::runtime::HostMappedBuffer::alloc_zeroed(ctx, 4 * size_of::<u64>())?,
            fc,"""),
    ("            confidences,\n        };", "            coupled: self.coupled.ptr(),\n            confidences,\n        };")])
patch("src/qwen4_runner.rs",[
    ("            let allow_w16 = !env_flag(\"Q4_NO_W16\");", """            // The pointer stays fixed across graph replays. This experiment
            // has a single supported sampled configuration, fixed by GB10-022.
            if let Some(df2) = self.dflash2.as_mut() {
                let meta: &mut [u64] = bytemuck::cast_slice_mut(df2.coupled.host_slice_mut());
                meta.fill(0);
                if let Some((cfg, seed)) = sampling.filter(|_| single_spark) {
                    assert_eq!((cfg.temp, cfg.top_k, cfg.top_p, cfg.min_p, cfg.presence_penalty),
                               (0.6, 20, 0.95, 0.0, 1.0));
                    meta[..4].copy_from_slice(&[seed, self.slots[0].pos as u64,
                        self.scratch.presence_first.ptr(), self.scratch.d_accepted.ptr()]);
                }
            }
            let allow_w16 = !env_flag("Q4_NO_W16");""")])
patch("cu/qwen4_dflash2.cu",[
    ("LF_KERNEL(q4_df2_selector_walk, Q4Df2SelectArgs) {",
     (d/"02-draw.cuh").read_text()+"\nLF_KERNEL(q4_df2_selector_walk, Q4Df2SelectArgs) {\n    __shared__ int32_t path[8];"),
    ("        s_pred_tok = anc;", "        s_pred_tok = anc;\n        path[0] = anc;"),
    ("""            int chosen = a.top_ids[(int64_t)s_idx * K + best_k];
            s_pred_tok = chosen;""", """            const int32_t* ids = a.top_ids + (int64_t)s_idx * K;
            if (a.coupled && a.coupled[2] && K == 16 && gridDim.x == 1) {
                // The previous accept kernel commits produced inputs, including
                // the previous anchor. The latest bonus is path[0]. Later
                // proposals can only see this round's already proposed prefix.
                uint64_t emitted = (uint64_t)a.d_pos[0] - a.coupled[1] + 1;
                int consumed = emitted == 1 ? 0 : *(const int32_t*)a.coupled[3];
                float draw = trial_draw(a.coupled[0], emitted + step);
                best_k = trial_pick(s_scores, ids, draw, (const uint8_t*)a.coupled[2],
                                    consumed, path, step + 1);
            }
            int chosen = ids[best_k];
            path[step + 1] = chosen;
            s_pred_tok = chosen;""")])
