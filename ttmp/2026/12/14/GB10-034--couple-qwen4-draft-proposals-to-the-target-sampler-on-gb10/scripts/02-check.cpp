// Replay the exact device-side selection function with ordinary C++ expf.
#include <cmath>
#include <cstdint>
#include <cstdio>
#define LF_DEV static inline
#include "02-draw.cuh"
struct Entry {
    uint64_t seed, position;
    float scores[16];
    int32_t ids[16];
    uint8_t present[16];
};
static_assert(sizeof(Entry) == 160);

int main() {
    Entry row;
    while (std::fread(&row, sizeof(row), 1, stdin) == 1) {
        const float draw = trial_draw(row.seed, row.position);
        // Dense local IDs preserve numerical tie order. Split seen tokens
        // between old rows, committed inputs and the current proposal prefix.
        uint8_t first[16];
        int32_t prefix[8];
        int n = 0;
        for (int j = 0; j < 16; ++j) {
            const int t = row.ids[j];
            first[t] = row.present[j] ? 1 + (j % 2) : (j % 2 ? 3 : 0);
            if (row.present[j] && j % 3 == 0) {
                prefix[n++] = t;
                first[t] = 0;
            }
        }
        int32_t index = trial_pick(row.scores, row.ids, draw, first, 2, prefix, n);
        if (std::fwrite(&draw, sizeof(draw), 1, stdout) != 1 ||
            std::fwrite(&index, sizeof(index), 1, stdout) != 1) return 1;
    }
    return std::ferror(stdin) || !std::feof(stdin);
}
