// Fixed to the GB10-022 sampled panel. Shared by the replay and the isolated CUDA test.
// The target's row sampler adds one SplitMix step after indexing by output position.
LF_DEV float trial_draw(uint64_t seed, uint64_t position) {
    uint64_t z = seed + (position + 1) * 0x9E3779B97F4A7C15ull;
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
    z = z ^ (z >> 31);
    return (float)(z >> 40) * (1.0f / 16777216.0f);
}

LF_DEV int trial_pick(const float* scores, const int32_t* ids, float draw,
                      const uint8_t* first, int consumed, const int32_t* prefix, int count) {
    // Insertion order is decreasing adjusted score, then increasing token ID.
    float ordered[16];
    int index[16];
    for (int i = 0; i < 16; ++i) {
        const int id = ids[i];
        const int prior = first[id];
        bool present = prior > 0 && prior <= consumed;
        for (int j = 0; j < count; ++j) present |= prefix[j] == id;
        const float v = scores[i] - (present ? 1.f : 0.f);
        int rank = i;
        while (rank && (v > ordered[rank - 1] ||
                (v == ordered[rank - 1] && id < ids[index[rank - 1]]))) {
            ordered[rank] = ordered[rank - 1];
            index[rank] = index[rank - 1];
            --rank;
        }
        ordered[rank] = v;
        index[rank] = i;
    }
    const float best = ordered[0];
    float total = 0.f;
    for (int i = 0; i < 16; ++i) {
        total += expf((ordered[i] - best) * (1.f / .6f));
        ordered[i] = total;
    }
    int last = 0;
    while (last < 15 && ordered[last] < .95f * total) ++last;
    float x = draw * ordered[last];
    if (x >= ordered[last]) x = ordered[last] * .999999f;
    int rank = 0;
    while (rank < last && ordered[rank] < x) ++rank;
    return index[rank];
}
