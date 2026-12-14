---
Title: Experiment log and numerical results
Ticket: GB10-044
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
LastUpdated: 2026-12-14T13:32:35.693924834-05:00
WhatFor: ""
WhenToUse: ""
---

## N01. Tie the benchmark to a source revision

At 18:43 UTC on 2026-12-14, from the project root, set `D=ttmp/2026/12/14/GB10-044--explain-the-ninfer-inference-architecture-and-its-qwen4-performance-on-gb10`. Execute `bash "$D/scripts/00-pin.sh" ../ninfer >"$D/scripts/00-pin.txt"`. The Git probe resolved both revisions in the existing clone. The [result](../scripts/00-pin.txt) records the dates, Git objects and code history. We used the Spark executable revision [c64a4600f](https://github.com/Neroued/ninfer/tree/c64a4600f9603ab41c2455845907d754b33c495b) and the [published numbers](https://github.com/Neroued/ninfer/blob/218171ca023945861d64f5e4373499ab6d96a06e/docs/performance/qwen4-35b-a3b.md) at `218171ca0`. Both `src` trees were `4af6cc8c21b0fcb8cc9e5f82a5883c7d67853d3b`. No diff appeared for the application, headers, sources or presets covered by the command. The publication's performance Markdown has SHA-256 `3e5c07360b52dc273bdc2dab51633c048d4bad3883168d648090e73b11a80a95`. Direct web inspection of the public performance report worked. The local pinned git archive provides stable line numbers even for source blobs that the web reader did not render.

The extracted tree is ignored under `scripts/.source`. The pinning program restores it without changing a source checkout's index. Inside the ticket's scripts folder, `python3 03-check.py >03-sources.txt` checked 49 references across 35 source files. The [anchor map](../scripts/03-sources.json) identifies both the sparse acceptance path and the precision gates on the Spark. The [manifest](../scripts/03-sources.txt) includes SHA-256 per file. Keep the path and line ranges in the final report matched to those pins.

## N02. Recompute the time and byte budgets

At 18:48 UTC run `python3 01-budget.py >01-budget.txt` after N01. The [reduction](../scripts/01-budget.txt) first validates the pinned report digest, the corpus row and a phase row. On one Spark the published fixed-corpus numerator and denominator yield 723,902 / 5,046.15 = 143.45629836608109 intervals/s, or 3.632623771816257 per step for 199,278 steps. Rounding each mean step to the printed 25.28 ms gives 5,037.74784 seconds or 8.40216 s below the reported makespan. Step and wall rounding alone allow about ±1.00139 seconds in this difference. Time boundaries and accounting preclude assigning the remaining difference to any one component. At the local 776,302 intervals, the wall-time gap at a fixed local output length is 1,675.4756857586517 seconds.

For K=7 and 248,320 physical rows of width 2,048, Q4 with one FP16 scale per 64 codes occupies 270,172,160 code and scale bytes. A single stream at the GB10-001 measured 235.77 GB/s would take 1.14591 ms. At 128 rows per producer there are 1,940 groups. Sixteen eight-byte keys per group per column cost 1,738,240 bytes at seven columns. The corresponding FP32 score matrix costs 6,952,960 bytes. These are estimates of logical payload excluding workspace for further merges. The script also checks a three-token rejection example in rational arithmetic and the equal-distribution and deterministic-proposal cases.

## N03. Apply a source-derived feature to observed routes

At 18:49 UTC run `python3 02-routes.py >02-routes.txt`. This [experiment](../scripts/02-routes.py) imports the earlier GB10-028 decoder and verifies its per-block prefixes, descriptor counts and paired timing groups. A second scan checks the distinctness of all eight expert IDs for every token. Compare the saturation formula in `src/models/common/speculative/cost_model.cpp` against these **local** routes, which include repeated prompts and deliberate controls. The NInfer fit uses this as a regressor. It can compensate for its scale.

| Rows | Rounds | Layer observations | Uniform estimate | Observed experts per layer | Maximum load at least 16 |
|---:|---:|---:|---:|---:|---:|
| 4 | 244 | 9,760 | 30.531006 | 19.460041 | 0 |
| 8 | 106 | 4,240 | 57.420831 | 34.522642 | 0 |
| 12 | 1 | 40 | 81.103728 | 46.650000 | 0 |
| 16 | 215 | 8,600 | 101.962162 | 57.068140 | 80 |

See [per-workload counts](../scripts/02-routes.txt). The set contains 566 rounds or 22,640 layer observations. The 47 dense width-eight structured rounds sent 59.12234% of assignments to groups with one or two members. The corresponding share for the 17 code rounds was 48.02390%. Expertise sharing and occupancy need to be profiled per workload. No NInfer profiler measurements are implied by these local route counts.

## N04. Prepare the illustrations

At 18:51 UTC run `MPLCONFIGDIR="$PWD/.mpl" python3 04-figure.py` from scripts. Reused the GB10-022 Matplotlib Agg path. Checked the exported PNGs for labels and axis order. In [phase statistics](../scripts/ninfer-decode.png) each horizontal group uses the same per-request phase row. In [expert count](../scripts/ninfer-routes.png) width 12 has one observation. The local width 16 is outside the single-sequence NInfer K=7 measurement domain.

## N05. Validate the technical report

At 19:03–19:04 UTC, run `python3 "$D/scripts/03-check.py" "$D"/analysis/*.md >"$D/scripts/03-article.txt"`. All 58 source and table anchors resolved against their stated revisions. The [check](../scripts/03-article.txt) computes 49 source selections from 35 files, then checks every linked blob in the article separately. Resolve the four abbreviated commit IDs via `git -C ../ninfer rev-parse b6d18d47 9c4557a9 14a12935 cfd123cf`. The resulting full hashes are in the article. The article uses 6,593 whitespace-separated words including its figures, tables and references in the vault body. Source and copy were identical after adjusting the path of the two PNGs and replacing ticket metadata with vault metadata. Pandoc parsed the copy, all local and Obsidian references resolved and all three flowcharts rendered using the previously tested local Chromium and Mermaid setup, with 11, 12 and 12 nodes respectively.

Keep the inference boundaries explicit when citing this article. The one-request mixed result and the server phase statistics are published observations on the authors' Spark. The independent checks here are arithmetic reconstruction, conditional distribution proof, schema verification and route replay using local observations. GB10-040 tracks a separate attempt to run the published artifact on our own device.

## N06. Isolate extracted Markdown from the ticket index

The initial `docmgr doctor` traversal checked 21 ignored upstream Markdown files for docmgr frontmatter. They are source documents without ticket metadata. The probe `git -C ../ninfer archive c64a4600f README.md | tar --transform='s/\.md$/.md.src/' --show-transformed-names -tf -` emitted `README.md.src`. I gave only those extracted files the extra suffix inside the ignored source directory, taught the extractor to do that on every clean run and used the matching local name when reading data. Public file names, links and source bytes remain unchanged.

At 19:05:41 UTC, each of the extractor, budget and article-link checks reproduced its archived output byte for byte through `cmp`. The repeated `docmgr doctor --root "$PWD/ttmp" --ticket GB10-044 --stale-after 30` passed.
