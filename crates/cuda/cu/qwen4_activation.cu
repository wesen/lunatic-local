// Qwen4 target activations. One ordered CTA owns the two adjacent records.
#include "qwen4_common.cuh"

struct ActivationRecord {
    uint64_t rows, selected, finite, zeros, nonfinite;
    double sum, squares, maximum;
};
struct Q4ActivationArgs {
    void* values;
    const int* ids;
    const float* vector;
    ActivationRecord* records;
    int rows, width, stride, expert, routes, fp32, operation;
    float scale;
};
static_assert(sizeof(ActivationRecord) == 64 && sizeof(Q4ActivationArgs) == 64);

LF_DEV void observe_scalar(ActivationRecord& r, float x) {
    if (!isfinite(x)) {
        ++r.nonfinite;
        return;
    }
    ++r.finite;
    r.zeros += (x == 0.f);
    r.sum += (double)x;
    r.squares += (double)x * (double)x;
    r.maximum = fmax(r.maximum, fabs((double)x));
}
LF_DEV void merge_record(ActivationRecord& a, const ActivationRecord& b) {
    a.rows += b.rows;
    a.selected += b.selected;
    a.finite += b.finite;
    a.zeros += b.zeros;
    a.nonfinite += b.nonfinite;
    a.sum += b.sum;
    a.squares += b.squares;
    a.maximum = fmax(a.maximum, b.maximum);
}

template<int operation>
LF_DEV void activation(const Q4ActivationArgs& a) {
    // One lane per channel of a 128-wide QSA head. Larger vectors use a
    // strided loop. Fixed reduction order, independent of scheduling.
    __shared__ ActivationRecord tmp[128];
    lf_pdl_wait();
    const int tid = threadIdx.x;
    ActivationRecord local[2] = {};
    if (!tid) local[0].rows = local[1].rows = a.rows;
    for (int v = 0; v < a.rows * a.routes; ++v) {
        if (a.expert >= 0 && a.ids[v] != a.expert) continue;
        if (!tid) {
            ++local[0].selected;
            ++local[1].selected;
        }
        for (int i = tid; i < a.width; i += blockDim.x) {
            const int64_t offset = (int64_t)v * a.stride + i;
            float x = a.fp32 ? ((float*)a.values)[offset] : lf_bf(((bf16_t*)a.values)[offset]);
            observe_scalar(local[0], x);
            // 0 read only, 1 steer BF16, 2 remove the selected contribution.
            if (operation == 1 && a.scale != 0.f) {
                bf16_t edited = lf_tobf(fmaf(a.scale, a.vector[i], x));
                ((bf16_t*)a.values)[offset] = edited;
                x = lf_bf(edited);
            } else if (operation == 2) {
                x = 0.f;
                if (a.fp32) ((float*)a.values)[offset] = x;
                else ((bf16_t*)a.values)[offset] = lf_tobf(x);
            }
            if (operation) observe_scalar(local[1], x);
        }
    }
    for (int stage = 0; stage <= (operation != 0); ++stage) {
        tmp[tid] = local[stage];
        __syncthreads();
        for (int n = blockDim.x / 2; n > 0; n /= 2) {
            if (tid < n) merge_record(tmp[tid], tmp[tid + n]);
            __syncthreads();
        }
        if (!tid) merge_record(a.records[stage], tmp[0]);
        __syncthreads();
    }
    lf_pdl_launch();
}

// Authorization and layout checks precede the selection of a specialization.
LF_KERNEL(q4_activation, Q4ActivationArgs) { activation<0>(a); }
LF_KERNEL(q4_steer, Q4ActivationArgs) { activation<1>(a); }
LF_KERNEL(q4_zero, Q4ActivationArgs) { activation<2>(a); }
