---
Title: Experiment log and numerical results
Ticket: GB10-005
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Chronological test inputs, raw artifacts, controls, numerical results and limits."
LastUpdated: 2026-12-13T19:54:51.150143017-05:00
WhatFor: ""
WhenToUse: ""
---

# DFlash2 integration experiments

## D01 · December 14 2026, 00:55 UTC · Freeze the inputs

On the isolated Spark run `bash repo/ttmp/2026/12/13/GB10-005--native-inkling-dflash2-drafting-on-gb10/scripts/00-weights.sh`. The sibling directory `df2` holds [Inco's native draft checkpoint](https://huggingface.co/incoai/Inkling-2-Mini-DFlash2/tree/4f9088ea66c21f2b99ed657d1941c306b03e84d2). Compared the 989,975,616 bytes to the published LFS SHA-256 217980ab00d116693fa5946df7bbfd967caf5fac1f529afd541fbd470ddb54ee before using the file. [00-weights.txt](../scripts/00-weights.txt) includes the full JSON, 81 BF16 tensor entries, byte intervals and both hashes. The 1,311-byte config has SHA-256 d094e435eb939e01fca6297f637c5af35e3da4b552f8e1ab0a181cd278a1cefa. Weights remain on the Spark.

Local copies of external references live under `scripts/sources` as inert text, excluded from Git. Run `bash .../scripts/01-resources.sh` and `bash .../scripts/02-upstream.sh` to recreate them. [01-resource-map.txt](../scripts/01-resource-map.txt) and [02-upstream.txt](../scripts/02-upstream.txt) record pinned URLs, content digests and symbol locations. No program from a model repository was run. The GitHub API and git hash-object agreed on blob 532f83ff913abe05e5efacab9a3c18e9b0d3cd09 of z-lab/dflash/dflash/model.py, revision 1a3834c3bcadca24a3b996ef102ec8dd957514a0. The Inco compatibility patch has SHA-256 14223ae2f3aa1d661da67cf0143ec33070d952a6e28a119e6cec64fcc0bebe50.

| Observation | Implementation implication |
|---|---|
| `_attention_mask` at line 157 of [model.py](https://github.com/z-lab/dflash/blob/1a3834c3bcadca24a3b996ef102ec8dd957514a0/dflash/model.py) allows both directions within a noncausal window. | Attend to all eight noise rows. Context positions are still restricted to the sliding window. |
| Lines 238–253 use raw target embeddings and ignore the anchor's final hidden row when forming proposals. | Share the target embeddings directly and score rows 1 through 7. |
| Lines 474–508 use two dynamic taps in current, previous order, in groups of 16 channels. | For 2304 hidden channels, dynamic projection width is 576. |
| Lines 511–541 apply a dot product with the preceding chosen token and candidate. | Walk the candidates in order. The [Inkling-specific patch](https://huggingface.co/incoai/Inkling-2-Mini-DFlash2/blob/4f9088ea66c21f2b99ed657d1941c306b03e84d2/sglang_inkling_dflash2.py) adds the score cap after that correction and restricts vocabulary. |
| Config specifies 32 query heads, eight KV heads, head width 128, RoPE theta 10000 and four taps. | Launch four query warps per KV head. Parse the nested `rope_parameters`. Use visits 5, 23, 41 and final normalization at 48. |

No performance inference follows from the checkpoint's public H200 evaluation. The starting Spark engine with both attention changes is 1017fb0.

## D02 · December 14, 01:15:48–01:16:16 UTC · Compile the shared numerical path

Use an isolated tree `df` at the upstream revision with the GB10-003 and GB10-004 implementations through 1017fb0, the shared DFlash2 changes and the new pack kernel. Run `bash df/ttmp/2026/12/13/GB10-005--native-inkling-dflash2-drafting-on-gb10/scripts/03-shared.sh df` from its parent. [03-shared.txt](../scripts/03-shared.txt) gives source digests, exact dependency versions and build times. CUDA test build finished in 17.34 s, 2/2 config tests passed (existing Qwen4 and Inco), 1 unrelated case filtered. Both optimized development clients built in 10.88 s. Only the existing unnecessary mutability warning in serve appeared. No GPU throughput or correctness claim in this entry.

Changes at this point include the parsed nested RoPE value and post-correction mode, typed 136-byte attention and 160-byte selection argument structs on both sides of the ABI, the shared KV commit, four or eight warps per key head, independent physical and valid vocabulary bounds, and conditional confidence returned alongside the seven guesses. The CUDA compiler's static assertions and Rust size assertions compiled together. We start with the full projection on a padded model to measure proposal quality before shortlist effects. Both previous Qwen4 batch callers pass a null confidence output. These checks do not constitute a Qwen4 model run.
