# DC-013 qualification decision

The finite checker passes. The live single-slot handoff agrees with uninterrupted ordinary generation in the exercised cases. Reconstructing the history by prefill is **not interchangeable** with those continuations. Two-slot cross-shape equivalence also fails. The nonzero status of both GPU diagnostics preserves those failures for automated review.

## How to reproduce

- Run `node tools/decoding-compiler/calculus/test.ts` and `node ttmp/2026/12/19/DC-013*/scripts/01-coupling.mjs` from the checkout. The [finite report](finite.txt) also includes the Rust matched-seed test.
- Build with `cargo build --release --locked --no-default-features --features cuda -p lunatic-local --bin perf_qwen4_cuda`. Use [run.sh](run.sh) in a dedicated Spark directory with a copy of the binary, [reduce.py](reduce.py), Qwen4 in `../q4` and DFlash2 in `../draft`. The [fingerprints](identities.txt) identify configuration, tokenizer and model index files. They do not cover every weight byte.
- Run `python3 reduce.py` inside this directory for offline verification. Compare [the reduction](results.txt), [handoff records](handoff.txt) and [fixed membership records](batch.txt). The reference record describes the common contract. Trace rows carry prompt identity, mode, draw index, visible IDs, width, graph and retained positions. The experiment uses a fixed token budget and forced callback stops. No inference programs were installed.

## Terminal law and visibility

The exact binary model has two flags and histories through four draws. Each of 62 entries preserved the terminal law with independent target draws, maximal coupling and block verification. Their expected root progress was 15/8, 41/12 and 167/48 respectively. The block gain of 1/16 is in outputs per round. Its verifier consumes a joint draft law. A list of realized tokens alone is insufficient. Choosing the action after inspecting a private draft changed the probability of one from 1/2 to 3/4. The checker detected the bias. The production fixed-candidate sampler has its own matched-seed test. This experiment makes no GPU cost or identical-seed claim for the other two laws.

## One slot on NVIDIA GB10

Each forced round starts with an ordinary anchor. The first differing candidate determines the number of retained input rows. The runner synchronizes the owning stream, checks its advance, withholds the new anchor from the reconstructed history and generates eight ordinary successors from the same logical draw index. The cases cover greedy and seeded sampling with regular widths 4, 8, 12, 16 and a three-row launch ending at the indexer boundary.

| Comparison with the live continuation | Matching eight-token suffixes | Total |
| --- | ---: | ---: |
| Ordinary execution from the original prompt | 182 | 182 |
| One fresh prefill of the history | 142 | 182 |
| Fresh prefill split at the prompt | 122 | 182 |
| Both reconstructed histories | 110 | 182 |

The two fresh comparisons fail on overlapping sets. Forty cases differ from the first, sixty from the second, and twenty-eight from both. After six retained inputs at width eight, one greedy case first disagreed at suffix offset four. The live token is 8160 and the fresh token is 71093. The first visible disagreement can occur several draws after the handoff.

All 86 cold versus prompt-restored control pairs had equal sampled state. All 182 comparisons to a single fresh prefill changed physical values. The probe covers one GDN head per layer, convolution and PLE histories, and the last retained KV row and scales. It does not compare every device allocation. Ten controls each detected 512 changed bytes in a deliberately corrupted live key row and restored the original bytes. The next step overwrote the poisoned discarded row. The 618 interruptions include cancellation before the first callback, partial delivery and immediate reuse from the saved prompt. Delayed completion is tested with a host rendezvous in `crates/cuda/src/host.rs`. The GPU path uses its existing stream synchronization. No asynchronous cross-stream resume is qualified.

## Two slots

Both repetitions of each shape agree internally. With unchanged slot order and prompts, ordinary and speculative runs disagree on both slots. Slot zero first changes at generated index 7, position 34, after input 8672. The output changes from 1124 to 2791. Slot one first changes at index 17, position 44, after input 6330. Output 593 changes to 332. Reprojection of saved hidden rows reverses the top two ranks in both cases. The records localize the first observed token difference without establishing the first differing arithmetic operation. Batch proposals in the service retain the native choice until a wider menu can be qualified.

**Later** — Compare intermediate layer values at the first unequal prefix to isolate accumulated numerical drift from any earlier state discrepancy. No performance promotion is justified across these execution shapes.
