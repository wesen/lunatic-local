---
Title: Experiment log and numerical results
Ticket: GB10-022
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
LastUpdated: 2026-12-13T22:58:10.332344411-05:00
WhatFor: ""
WhenToUse: ""
---

# Replaying published Qwen4 workloads on the GB10

## N01 · 2026-12-14 03:59–04:26 UTC · Pin source and identify the inputs

The [single-Spark release table](https://github.com/Neroued/ninfer/blob/master/docs/performance/qwen4-35b-a3b.md) quotes C=1 structured JSONL 251.3 tokens/s over 32 complete intervals. Its wave contains 8,191 committed decode tokens and takes 32.72 s, or 250.3362 tokens/s over the full request using the rounded time. The 75-request corpus row gives 723,902 decode tokens over 5,046.15 s, 143.5 tokens/s at C=1. The 1,672.1 number uses C=32. It is outside this comparison. The [authors' definitions](https://github.com/Neroued/ninfer/blob/master/docs/performance/methodology.md) describe the separate clocks.

Run [00-source.sh](../scripts/00-source.sh) in the ticket's scripts directory to inspect the repository. [Source snapshot](../scripts/00-source.txt) records the initial tip `dc60e8e94c3562386389b3ded024223e7000ffd1`. The reported GB10 binary used `c64a4600f9603ab41c2455845907d754b33c495b`. [02-revision.sh](../scripts/02-revision.sh) fetches history when that object is unavailable. [The revision check](../scripts/02-revision.txt) records no changes between those commits to tools/bench or examples/cli. The public tree uses Apache-2.0. No external benchmark program executes on the measurement host.

The initial manifest check on the tip stopped at the [structured JSONL file](../scripts/01-stale.txt). Its recorded SHA-256 starts `7ef63d6a`, which `git -C /home/manuel/code/others/llms/ninfer show b2514a7^:examples/cli/messages/scenario_structured_jsonl.json | sha256sum` reproduces. The benchmark reads the file at the tested revision, with SHA-256 `2cf0c34853c8fe66851c2aabf57e8e3fa8e8c197b0c6c8305dac589e09900d2b`. [01-inputs.py](../scripts/01-inputs.py) pins that digest explicitly, records the stale one and checks the warm-up separately. Use `python3 01-inputs.py` from scripts to regenerate `inputs.json`. [Inputs and schedule](../scripts/01-inputs.txt) give the source hashes, CPython version, 20,392-byte output SHA-256 `394ae5f1a969e366246367178eaffa8dd6b5e6c82434c8e2ae51506beb522f51` and complete send order. The generated file is ignored so the durable copy of the public prompts resides with the authors.

We parse constant assignments through Python's AST and literal evaluation. Three AIME 2026 problems with thinking and twelve scenario fixtures without thinking each occur with five seeds. Construct the Cartesian product in the source order, then shuffle the indices with seed 20260811. The separate saturation point uses seed 7632647173703958409. Compare the model hashes in GB10-011 for the RadixArk native NVFP4 target and native DFlash2 inputs. The published deployment uses its own packed format, optimized Q4 draft head and device PLE on driver 615.71.09 and CUDA 13.4. Ours uses CUDA 13.0 with driver 580.178.04. Sharing fixture and seed does not imply identical model arithmetic, RNG stream, completion length or hardware load.

## N02 · 04:45–04:47 UTC · Validate the local client and clocks

Run `for s in smoke scenarios saturation corpus; do python3 03-run.py 0 "$s" greedy; done` to get [the dry run](../scripts/03-dry.txt). Each case/seed pair is unique, with 15 thinking jobs among the 75. The server answers `GET /v1/models`. The program checks the advertised context, warms on `text_smoke_zh` once, starts a monotonic clock, sends non-streaming loopback requests in order, checks for zero reported cached tokens and counts completion tokens minus one per response. The outer makespan includes client bookkeeping between requests. The independent reducer also sums client response times. Short and saturation tests use a 16,384-position context. The corpus uses 131,072 to permit 65,536-token answers. No concurrent benchmark jobs are admitted by our test queue.

For N02–N04, from the GB10-002 experiment root, set `a=repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts` and `b=repo/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts`. Copy the matching shared scripts and generated inputs first. Run `bash "$a/08-serve.sh" routed/target/release q4 df2 16384 1 --client "$b/03-run.py" smoke greedy`, then replace `smoke` by `saturation` and `scenarios` on separate launches. The original release SHA-256 is `fc30cf2dd90cc198d95069a0f867c8d2596d47f5366567c57ffc164327efc613`. This control predates the seeded CUDA verifier and presence penalty. [Initial probe](../scripts/04-smoke.txt) completed both 128-token caps, 254 decode tokens in 3.547927262 s. The short thinking answer is incomplete.

## N03 · 04:47:14–04:48:13 UTC · Greedy structured throughput

[05-sat.txt](../scripts/05-sat.txt) records 150 prompt tokens, 8,192 completions, zero reasoning characters, 44.291134754 s and 184.93542885035833 committed decode tokens/s for the full wave. The client parsed 130 complete JSON objects among 131 lines, with a length finish. A capped generation can end within a record. This measurement is a preliminary greedy control. A sampled comparison must include the published presence penalty and use the same time boundary.

## N04 · 04:48:14–04:57:22 UTC · Twelve greedy scenario requests

[06-greedy.txt](../scripts/06-greedy.txt) gives 2,422 prompt tokens, 39,804 completion tokens, 39,792 decode tokens and 534.259717648 seconds, or 74.48062933731639 committed decode tokens/s. The first version of the reducer counted the scenarios from zero in the fixture dictionary and raised `AssertionError` at the first scenario. The sender enumerated the dictionary before filtering, so the fixture indices start at three and send indices start at zero. [07-reduce.py](../scripts/07-reduce.py) now verifies both. Use `python3 07-reduce.py 04-smoke.txt 05-sat.txt 06-greedy.txt` for [07-summary.txt](../scripts/07-summary.txt).

| Category | Requests | Prompt | Output | Decode | Sum response s | Decode/s | Capped |
|---|---:|---:|---:|---:|---:|---:|---:|
| Code | 3 | 421 | 12288 | 12285 | 145.873662 | 84.216711 | 3 |
| Story | 3 | 426 | 12288 | 12285 | 265.894526 | 46.202531 | 3 |
| Translation | 3 | 1189 | 2940 | 2937 | 35.544703 | 82.628345 | 0 |
| Structured | 3 | 386 | 12288 | 12285 | 86.943583 | 141.298524 | 3 |

The 4,096-token JSONL case alone reached 197.963 whole-response tokens/s. The greater than threefold contrast between structured and story means on the same hardware motivates separating the draft acceptance rate from the cost of one verification round. A 12-request aggregate with no reasoning cannot be compared directly to the advertised 75-request makespan.
