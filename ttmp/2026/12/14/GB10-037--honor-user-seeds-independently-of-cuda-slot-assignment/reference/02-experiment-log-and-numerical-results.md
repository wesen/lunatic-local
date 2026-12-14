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
