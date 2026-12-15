"""Count logical prefill rows on invented token IDs. No CUDA or timing model."""
from dataclasses import dataclass
from itertools import permutations


def aligned(n, chunk):
    return n // chunk * chunk


def common(a, b):
    return next((i for i, (u, v) in enumerate(zip(a, b)) if u != v), min(len(a), len(b)))


@dataclass
class Record:
    ids: bytes = b""
    fork: int = 0

    def hit(self, other, chunk):
        if self.ids == other:
            return len(other)
        return max(k for k in (0, self.fork, aligned(len(self.ids), chunk))
                   if len(other) >= k and other[:k] == self.ids[:k])


def wave(slots, prompts, chunk, policy):
    # Each request in this example stays busy until all peers are admitted.
    free = set(range(len(slots)))
    stats = []
    for i, ids in enumerate(prompts):
        scores = [s.hit(ids, chunk) for s in slots]
        if policy == "cold":
            scores = [0] * len(slots)
        if policy == "local":
            scores = [score if j in free else 0 for j, score in enumerate(scores)]
        src = max(range(len(slots)), key=lambda j: (scores[j], j in free, -j))
        hit = scores[src]
        dst = src if hit and src in free else min(free, key=lambda j: (len(slots[j].ids), j))
        fork = 0
        if policy == "fork":
            # A shared point is useful only if this pass actually visits it.
            last = aligned(len(ids), chunk)
            cuts = [aligned(common(ids, peer), chunk) for peer in prompts[i + 1:]]
            fork = max((k for k in cuts if hit < k < last), default=0)
        slots[dst] = Record(ids, fork)
        free.remove(dst)
        stats.append((dst, hit, len(ids) - hit))
    return stats


def run():
    small = [bytes([11, 12, 13, 14, 15, 16, 17, 18, x]) for x in (19, 29)]
    slots = [Record(), Record()]
    assert wave(slots, small, 4, "fork") == [(0, 0, 9), (1, 8, 1)]
    assert wave(slots, [small[1], small[0] + b"X"], 4, "fork") == [(1, 9, 0), (0, 8, 2)]
    print("toy: first wave 0/8 hits, reversed replay and append 9/8")
    prompts = [b"P" * 20000 + bytes([i]) * length
               for i, length in enumerate((2000, 3000, 1000, 4000), start=1)]
    for chunk in [4096, 2048]:
        for policy in ["cold", "local", "last", "fork"]:
            slots = [Record() for _ in prompts]
            first = wave(slots, prompts, chunk, policy)
            again = wave(slots, [p + b"+" for p in reversed(prompts)], chunk, policy)
            rows = sum(r for _, _, r in first)
            print(chunk, policy, "first hits", [h for _, h, _ in first], "rows", rows,
                  "append rows", sum(r for _, _, r in again))
            if policy == "fork":
                assert rows == 90000 - 3 * aligned(20000, chunk)
                for order in permutations(prompts):
                    result = wave([Record() for _ in prompts], order, chunk, policy)
                    assert sum(r for _, _, r in result) == rows
        late = [Record(prompts[0]), Record()]
        assert wave(late, [prompts[1]], chunk, "fork")[0][1] == 0
        changed = [bytes([i]) + p[1:] for i, p in enumerate(prompts)]
        assert sum(r for _, _, r in wave([Record() for _ in prompts], changed, chunk, "fork")) == 90000
        print(chunk, "24 orders agree; staggered no fork and first-ID edits miss")


if __name__ == "__main__":
    run()
