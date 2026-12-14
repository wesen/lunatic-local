---
Title: Experiment log and numerical results
Ticket: GB10-037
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
LastUpdated: 2026-12-14T12:06:46.301697503-05:00
WhatFor: ""
WhenToUse: ""
---

## S01. Reproduce admission with the original expressions

The OpenAI parser in `crates/serve/src/http.rs::sample_of` uses the request's unsigned seed where supplied. Without a seed it chooses one at parse time. Greedy generation carries no sample. The single-request CUDA path converted the parameters directly. The batched path in `crates/serve/src/lib.rs::drain_generation_queue` previously added a hash of slot and admission order before calling `prefill_ragged_slots`. A sampled request on a multi-slot worker uses this admission path even when alone.

At 17:08 UTC on 2026-12-14, run `bash "$D/scripts/00-host.sh"` from the repository root. It extracts the exact old and new expressions, both production parameter declarations and the new helper's unit test. A minimal request contains the sample tuple observed by both expressions. The control is `6e08dfd` with serving source SHA-256 `48795e18f17bd99fbf799f6a024a8bd597c30e7f06e24dd588be7eacaea39b30`. The candidate is `62c176a6f2dd2f0cc863a34a0ce614d1f1a1aa8c`. See `00-host.txt`. The archive removes the final empty line of rustc's test report. The compiler was rustc 1.90.0. Both tests passed, the 18 sampled admissions all changed the seed in the control and preserved it in the candidate. The unsampled request remained unsampled in both. The three inputs cover zero, the public service control 37, and the largest 64-bit unsigned value.

| Requested seed | Physical slot | Position in admission | Original seed passed to CUDA | Candidate |
| ---: | ---: | ---: | ---: | ---: |
| 37 | 0 | 0 | 13787848793156543966 | 37 |
| 37 | 1 | 1 | 3424207214817525576 | 37 |
| 37 | 1 | 0 | 9128953512603536279 | 37 |
| 37 | 0 | 1 | 17400893056476548637 | 37 |

The helper replaces two field-by-field conversions. The position-dependent increment after each accepted output remains unchanged. Neither request order nor physical slot is an input to `cuda_sample`.

## S02. Register service tests on the two CUDA schedulers

From an isolated `slots37` tree with source at `62c176a`, place `git show 6e08dfd:crates/serve/src/lib.rs` at `slots37/crates/serve/src/lib.rs.37base`. Copy GB10-011 `07-stream.py` and `08-serve.sh` and this ticket's scripts to matching paths. Execute `bash slots37/$D/scripts/01-run.sh slots37` from the parent. This script temporarily logs admission width, index, physical slot, prompt length, supplied seed and actual seed for these synthetic requests only. It restores the serving code on exit. The two diagnostic binaries use the same compiler profile and CUDA sources. Their results are correctness controls.

The script runs Qwen4 and Inkling on each revision with context 8,192 and two slots as in the GB10-031 replay. Each test has three individual requests, five simultaneous pairs and a final repeat. Within a pair the delay is half of the scheduler's two-millisecond polling interval. `01-analyze.py` checks the **actual** admission widths and ordering from the diagnostic output. The difference between this measurement and client submission order is observable. The duplicate pair shares seed and prompt, one pair varies only seed and one varies seed and text. Both distinct pairs are sent in both orders. The 64-token limit matches the GB10-011 seeded check. The dry probe reported nine groups, fourteen requests, three distinct request identities. See `01-dry.txt`. At registration the hardware comparison is queued as `gb37-http` after `gb31-fixed`.

Report actual seed agreement separately from text digests. Identical seeds provide identical pseudorandom inputs when the sampler and emitted position match. The test provides no general guarantee of identical floating-point probabilities across batch shapes or runtimes.

## S03. Compare initial seeds, duplicate rows and reversed orders

On 2026-12-14 from 19:18:42 to 19:20:18 UTC `gb37-http` completed successfully. [The log](../scripts/01-http.txt) has SHA-256 `047000a5412675dea6eba2fa43de7a0be4c4d914c609d17be14cad23111bc4d1`. Run `python3 01-analyze.py 01-http.txt >01-summary.txt` in this ticket's scripts directory. The first parse failed because some concurrent calls printed two complete `REPLY` objects before either newline. The [reducer](../scripts/01-analyze.py) now consumes complete JSON values with `JSONDecoder.raw_decode`, checking for another literal prefix at each next byte. No line was removed. Each of 36 waves has as many responses as admissions, every request hash matches its individual control, and the twenty simultaneous pairs were each admitted as two rows in the intended order. The paired tests have no speculative model. Both servers use the native checkpoint, 8,192-token context, two slots and the same client parameters. This run predates the separate Inkling correction in GB10-048.

| Arm | Seeds preserved | Matching duplicate pair | Per-request matches across reversed orders | Repeats matching isolated run |
|---|---:|---:|---:|---:|
| Qwen4 before | 0/14 | 0/1 | 0/4 | 1/11 |
| Qwen4 after | 14/14 | 1/1 | 4/4 | 1/11 |
| Inkling before | 0/14 | 1/1 | 2/4 | 9/11 |
| Inkling after | 14/14 | 1/1 | 4/4 | 11/11 |

The [summary](../scripts/01-summary.txt) shows the results for each request. Compare waves 4→5 and 6→7 by unique name. Wave 3 has two identical names, so compare the two digests and finish reasons directly. The six appearances of the seed-37 code request in two-row Qwen4 admissions produced two distinct response digests before the change and one afterward. All six matched each other after the change. None matched the first single-row response. In ordinary isolated generation the same code prompt with seeds 37 and 18,446,744,073,709,551,615 produced distinct digests in every arm.

This establishes correct admission and order-invariance on the tested pairs. The remaining Qwen4 single-to-batched arithmetic question is tracked in [GB10-031](../../GB10-031--reconcile-native-qwen4-cuda-decoding-across-request-slots/reference/02-experiment-log-and-numerical-results.md). The generation change only removes the seed perturbation on admission. Once a token is emitted, the stream advances the existing counter by `0x9E3779B97F4A7C15` modulo \(2^{64}\).
