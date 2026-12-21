// Per-request immutable edge table. The graph sees only a stable mask address.
#include "common.cuh"
struct Q4MaskArgs {
    const uint2* table;
    uint32_t* masks;
    uint2 rows[32]; // MAX_VERIFY_W pairs (node, remaining budget)
    uint32_t words, reserved;
};
static_assert(sizeof(Q4MaskArgs) == 280);

LF_KERNEL(q4_grammar_mask, Q4MaskArgs) {
    const uint2 row = a.rows[blockIdx.x];
    uint32_t* mask = a.masks + (uint64_t)blockIdx.x * a.words;
    for (unsigned w = threadIdx.x; w < a.words; w += blockDim.x) mask[w] = 0;
    if (!row.y) return; // dead suffix, uniform across this block
    __syncthreads();
    const uint2 range = a.table[row.x];
    // Each sorted group of IDs in one word has one writer. This also avoids
    // relying on system-wide atomics for the host-mapped sampling scratch.
    for (uint64_t i = (uint64_t)range.x + threadIdx.x; i < range.y; i += blockDim.x) {
        const unsigned word = a.table[i].x >> 5;
        if (i != range.x && a.table[i-1].x >> 5 == word) continue;
        unsigned bits = 0;
        for (uint64_t j = i; j < range.y; ++j) {
            const uint2 edge = a.table[j];
            if ((edge.x >> 5) != word) break;
            if (edge.y < row.y) bits |= 1u << (edge.x & 31);
        }
        mask[word] = bits;
    }
}
