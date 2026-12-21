LF_DEV int32_t ink2_cta_argmax(float best_v, int32_t best_i, float* s_val, int32_t* s_idx) {
    for (int mask = 16; mask > 0; mask >>= 1) {
        float ov = __shfl_xor_sync(0xffffffffu, best_v, mask);
        int32_t oi = __shfl_xor_sync(0xffffffffu, best_i, mask);
        if (ov > best_v || (ov == best_v && oi < best_i)) {
            best_v = ov;
            best_i = oi;
        }
    }
    int lane = threadIdx.x & 31;
    int wid = threadIdx.x >> 5;
    int nwarps = (blockDim.x + 31) >> 5;
    if (lane == 0) {
        s_val[wid] = best_v;
        s_idx[wid] = best_i;
    }
    __syncthreads();
    int32_t winner = -1;
    if (wid == 0) {
        float wv = (lane < nwarps) ? s_val[lane] : -INFINITY;
        int32_t wi = (lane < nwarps) ? s_idx[lane] : INT32_MAX;
        for (int mask = 16; mask > 0; mask >>= 1) {
            float ov = __shfl_xor_sync(0xffffffffu, wv, mask);
            int32_t oi = __shfl_xor_sync(0xffffffffu, wi, mask);
            if (ov > wv || (ov == wv && oi < wi)) {
                wv = ov;
                wi = oi;
            }
        }
        winner = (wv > -INFINITY) ? wi : -1;
        if (lane == 0) {
            s_val[0] = wv;
        }
    }
    __syncthreads();
    return winner;
}

LF_DEV void ink2_sort_candidates(float* s_cval, int32_t* s_cidx) {
    const int tid = threadIdx.x;
    for (int k = 2; k <= 256; k <<= 1) {
        for (int j = k >> 1; j > 0; j >>= 1) {
            int ixj = tid ^ j;
            if (ixj > tid) {
                bool desc = ((tid & k) == 0);
                float va = s_cval[tid], vb = s_cval[ixj];
                int32_t ia = s_cidx[tid], ib = s_cidx[ixj];
                bool a_before_b = (va > vb) || (va == vb && ia < ib);
                if (desc != a_before_b) {
                    s_cval[tid] = vb; s_cidx[tid] = ib;
                    s_cval[ixj] = va; s_cidx[ixj] = ia;
                }
            }
            __syncthreads();
        }
    }
}

LF_DEV uint64_t ink2_candidate_key(float value, int token) {
    const uint32_t key = lf_f32_mono_key(value == 0.f ? 0.f : value);
    return ((uint64_t)key << 32) | (uint32_t)~token;
}

struct PackedSample {
    static constexpr bool mapped = false;
    LF_DEV float map(float x) { return x; }
    LF_DEV void edit(float* scores, const float* plan, int V) {
        for (int i = 0; i < (int)plan[5]; ++i) {
            const int id = (int)plan[6 + 2*i];
            if ((unsigned)id < (unsigned)V) scores[id] += plan[7 + 2*i];
        }
    }
    LF_DEV float param(const float* plan, int i) { return plan[i]; }
};

// On-GPU per-row greedy / stochastic (`temperature, top_p, min_p, top_k`) sampler (`grid = [rows, 1, 1], block = [256, 1, 1]`):
// One CTA owns a row. A program supplies a validated sparse edit list
// before reduction and an optional weight transform after nucleus selection.
template<bool Programmed, class Policy = PackedSample>
__device__ __forceinline__ void sample_rows_f32(const Ink2VocabRedArgs& a) {
    __shared__ float s_val[32];
    __shared__ int32_t s_idx[32];
    __shared__ uint32_t s_hist[256];
    __shared__ float s_cval[256];
    __shared__ int32_t s_cidx[256];
    __shared__ uint32_t s_cnt;
    constexpr int shortlist = 6 * 256;
    __shared__ int32_t s_ids[shortlist];
    __shared__ uint64_t s_prefix;
    __shared__ int s_needed;
    __shared__ bool s_done;
    __shared__ float s_tot_exp;

    const int row = (int)blockIdx.x;
    const int tid = (int)threadIdx.x;
    lf_pdl_wait();
    if (row >= a.rows || a.unpadded_vocab <= 0) {
        lf_pdl_launch();
        return;
    }

    const float* lrow = a.logits + (int64_t)row * a.vocab_size;
    const int V = a.unpadded_vocab;

    const float* plan = Programmed ? a.part_vals + (int64_t)row * a.num_parts : nullptr;
    if constexpr (Programmed) {
        // Qwen4 supplies a mapped header, per-row error words and dense bitsets.
        // A row after the first impossible proposal can never be delivered.
        const int live = a.part_idxs ? a.part_idxs[0] : 0;
        if (live && row >= live) {
            if (tid == 0) a.out_tok[row] = 0;
            lf_pdl_launch();
            return;
        }
        float* scores = const_cast<float*>(lrow); // Qwen4 private FP32 scratch
        if constexpr (Policy::mapped) {
            for (int i = tid; i < V; i += blockDim.x) scores[i] = Policy::map(scores[i]);
            __syncthreads();
        }
        if (tid == 0) Policy::edit(scores, plan, V);
        __syncthreads();
        if (live) {
            const uint32_t* mask = reinterpret_cast<const uint32_t*>(a.part_idxs + 1 + a.rows)
                                  + (int64_t)row * ((V + 31) / 32);
            for (int i = tid; i < V; i += blockDim.x) {
                if (!(mask[i >> 5] & (1u << (i & 31))) || !isfinite(scores[i]))
                    scores[i] = -INFINITY;
            }
            __syncthreads();
        }
    }
    float best_v = -INFINITY;
    int32_t best_i = INT32_MAX;
    const int vec4_end = (V & ~3);
    const bool aligned16 = ((((uintptr_t)lrow) & 15u) == 0u);
    if (aligned16) {
        for (int i = tid * 4; i < vec4_end; i += 256 * 4) {
            float4 fv = ((const float4*)(lrow + i))[0];
            if (fv.x > best_v) { best_v = fv.x; best_i = i + 0; }
            if (fv.y > best_v) { best_v = fv.y; best_i = i + 1; }
            if (fv.z > best_v) { best_v = fv.z; best_i = i + 2; }
            if (fv.w > best_v) { best_v = fv.w; best_i = i + 3; }
        }
        for (int i = vec4_end + tid; i < V; i += 256) {
            float v = lrow[i];
            if (v > best_v || (v == best_v && i < best_i)) { best_v = v; best_i = i; }
        }
    } else {
        for (int i = tid; i < V; i += 256) {
            float v = lrow[i];
            if (v > best_v || (v == best_v && i < best_i)) { best_v = v; best_i = i; }
        }
    }
    int32_t greedy_tok = ink2_cta_argmax(best_v, best_i, s_val, s_idx);
    if constexpr (Programmed) {
        // Only warp zero receives the argmax. Broadcast failure before indexing.
        if (tid == 0) s_done = greedy_tok < 0;
        __syncthreads();
        if (s_done) {
            if (tid == 0) {
                if (a.part_idxs) a.part_idxs[1 + row] = 1;
                a.out_tok[row] = 0;
            }
            lf_pdl_launch();
            return;
        }
    }
    if (greedy_tok < 0) greedy_tok = 0;
    if (tid == 0) s_val[0] = lrow[greedy_tok];
    __syncthreads();
    const float max_l = s_val[0];

    float temp = 0.f, top_p = 1.f, min_p = 0.f;
    int top_k = 0;
    if constexpr (Programmed) {
        temp = Policy::param(plan, 0); top_p = Policy::param(plan, 1);
        min_p = Policy::param(plan, 2); top_k = (int)Policy::param(plan, 3);
    } else if (a.temp_ptr != nullptr) {
        const float* cfg = a.temp_ptr + row * 4;
        temp  = cfg[0];
        top_p = cfg[1];
        min_p = cfg[2];
        top_k = (int)(cfg[3] + 0.5f);
    }
    if (!(temp > 1e-5f) || top_k == 1 || !(max_l > -1e30f)) {
        if (tid == 0) a.out_tok[row] = greedy_tok;
        lf_pdl_launch();
        return;
    }

    const float inv_temp = 1.f / temp;
    const float min_p_cut = min_p > 0.f ? max_l + logf(min_p) * temp : -INFINITY;
    const int limit = (top_k > 0) ? min(top_k, 256) : 256;

    s_cval[tid] = best_v;
    s_cidx[tid] = best_i;
    if (tid == 0) s_cnt = 0;
    __syncthreads();
    ink2_sort_candidates(s_cval, s_cidx);
    const float floor_l = fmaxf(min_p_cut, s_cval[limit - 1]);
    __syncthreads();
    float my_exp = 0.f;
    for (int i = tid; i < V; i += 256) {
        const float lv = lrow[i];
        if (Programmed && lv == -INFINITY) continue;
        if ((top_k <= 0 || top_k > 256) && lv >= min_p_cut)
            my_exp += expf((lv - max_l) * inv_temp);
        if (lv >= floor_l) {
            const uint32_t pos = atomicAdd(&s_cnt, 1u);
            if (pos < shortlist) s_ids[pos] = i;
        }
    }
    float tot_exp = ink2_block_sum(my_exp, s_val);
    if (tid == 0) s_tot_exp = tot_exp;
    __syncthreads();

    if (s_cnt > 256) {
        const bool compact = s_cnt <= shortlist;
        const int count = compact ? (int)s_cnt : V;
        uint64_t prefix = 0, mask = 0;
        int remaining = limit;
        for (int shift = 56; shift >= 0; shift -= 8) {
            s_hist[tid] = 0;
            __syncthreads();
            for (int j = tid; j < count; j += 256) {
                const int i = compact ? s_ids[j] : j;
                const float lv = lrow[i];
                if (lv < floor_l || (Programmed && lv == -INFINITY)) continue;
                const uint64_t key = ink2_candidate_key(lv, i);
                if ((key & mask) == prefix)
                    atomicAdd(&s_hist[(key >> shift) & 255u], 1u);
            }
            __syncthreads();
            if (tid == 0) {
                int above = 0;
                for (int b = 255; b >= 0; --b) {
                    const int through = above + (int)s_hist[b];
                    if (through >= remaining) {
                        s_prefix = prefix | (uint64_t(b) << shift);
                        s_needed = remaining - above;
                        s_done = limit - remaining + through <= 256;
                        break;
                    }
                    above = through;
                }
            }
            __syncthreads();
            prefix = s_prefix;
            remaining = s_needed;
            mask |= uint64_t(255) << shift;
            if (s_done) break;
        }
        if (tid == 0) s_cnt = 0;
        __syncthreads();
        for (int j = tid; j < count; j += 256) {
            const int i = compact ? s_ids[j] : j;
            const float lv = lrow[i];
            if (Programmed && lv == -INFINITY) continue;
            if (lv >= floor_l && ink2_candidate_key(lv, i) >= prefix) {
                const uint32_t pos = atomicAdd(&s_cnt, 1u);
                if (pos < 256) {
                    s_cval[pos] = lv;
                    s_cidx[pos] = i;
                }
            }
        }
        __syncthreads();
    } else if (tid < s_cnt) {
        const int i = s_ids[tid];
        s_cval[tid] = lrow[i];
        s_cidx[tid] = i;
    }

    const int n_cand = (int)min(s_cnt, 256u);
    if (tid >= n_cand) {
        s_cval[tid] = -INFINITY;
        s_cidx[tid] = INT32_MAX;
    }
    __syncthreads();
    ink2_sort_candidates(s_cval, s_cidx);

    if (tid == 0) {
        int lim = n_cand;
        if (top_k > 0 && top_k < lim) lim = top_k;
        if (lim <= 0) {
            a.out_tok[row] = greedy_tok;
        } else {
            uint64_t z = (a.rng_ptr != nullptr ? a.rng_ptr[row] : 0x9E3779B97F4A7C15ull) + 0x9E3779B97F4A7C15ull;
            z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
            z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
            z = z ^ (z >> 31);
            float u01 = (float)((z >> 40) & 0xFFFFFFull) * (1.0f / 16777216.0f);

            float cand_sum = 0.f;
            for (int i = 0; i < lim; ++i) {
                cand_sum += expf((s_cval[i] - max_l) * inv_temp);
            }
            float denom = (top_k > 0 && top_k <= 256) ? cand_sum : fmaxf(cand_sum, s_tot_exp);
            float p_target = (top_p > 0.f && top_p < 1.f) ? (top_p * denom) : denom;

            float kept_sum = 0.f;
            int kept = 0;
            for (int i = 0; i < lim; ++i) {
                kept_sum += expf((s_cval[i] - max_l) * inv_temp);
                kept = i + 1;
                if (kept_sum >= p_target) break;
            }
            const bool square = Programmed && Policy::param(plan, 4) != 0.f;
            if (square) {
                kept_sum = 0.f;
                for (int i = 0; i < kept; ++i) {
                    float w = expf((s_cval[i] - max_l) * inv_temp);
                    kept_sum += w * w;
                }
            }
            float draw = u01 * kept_sum;
            if (draw >= kept_sum) draw = kept_sum * 0.999999f;
            float run = 0.f;
            int32_t picked = s_cidx[0];
            for (int i = 0; i < kept; ++i) {
                float w = expf((s_cval[i] - max_l) * inv_temp);
                run += square ? w * w : w;
                picked = s_cidx[i];
                if (draw <= run) break;
            }
            a.out_tok[row] = (picked >= 0 && picked < V) ? picked : greedy_tok;
        }
    }
    lf_pdl_launch();
}
