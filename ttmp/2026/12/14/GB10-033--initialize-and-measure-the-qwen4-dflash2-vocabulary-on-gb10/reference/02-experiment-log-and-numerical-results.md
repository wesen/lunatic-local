---
Title: Experiment log and numerical results
Ticket: GB10-033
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
LastUpdated: 2026-12-14T11:34:43.474573386-05:00
WhatFor: ""
WhenToUse: ""
---

## V01. Trace every consumer of the dynamic tail

On 2026-12-14, start at `397a5f5fe026fb2c76f4d1668ebb2db0c6d9e87a`. `crates/cuda/src/qwen4_dflash2.rs` had SHA-256 `fa2fe23d83d60d8a4df82917edb8c7c60e09fe1b13927c9049ac59c73ef9bedf`. `Qwen4DFlash2::load` constructed 36,864 prior tokens and uploaded their IDs with 4,096 zero placeholders. It gathered nine chunks of 4,096 codes and scales. The allocations for the remaining rows used `DeviceBuffer::alloc` in `runtime.rs`, a call to `cuMemAlloc_v2` without a fill. `prefill_slot` called `note_tokens_async` once per prompt. There was no call on accepted output. The number of untouched rows on the first request with \(p\) prompt tokens was at least \(\max(4096-p,0)\). With 150 tokens the lower bound is 3,946.

The projection in `propose_block8_batch_async` and the selector in `crates/cuda/cu/qwen4_dflash2.cu` use the entire width when the ID pointer is nonzero. A token ID of zero is itself a valid entry. The reported defect is missing initialization and an ambiguous identity at these rows. The observation does not establish that a garbage value won any measured top-k. The earlier speed data remain observations of the archived builds.

## V02. Exercise the rank partition on the host

The first implementation is `5fc77bcf875fa8733fe9944b3f071f088ec72f05`. Run `bash "$D/scripts/00-host.sh"` from the repository root with `D` set to this ticket. `00-host.txt` contains the SHA, toolchain and test output. A standalone rustc 1.90 test of the exact production order statistic and test body passed, one test and zero failures. The fixture has a pinned zero and the smallest eligible domain, 40,961 tokens. With distinct scores it checks the exact sorted 36,864 IDs, then the 4,096 spare IDs in replacement order. With all scores equal it checks that all 40,960 projected identities differ. The loader still enforces the original vocabulary size condition. The fixed Inkling vector has no ring. The original gather kernel writes the IDs along with the codes and scales.

## V03. Register the GPU comparison before looking at timings

`bash "$D/scripts/01-local.sh"` materialized the 16 cases from the pinned GB10-022 input SHA, validated their roles, parsed all five temporary Rust overlays and the injected benchmark using rustfmt. See `01-parse.txt`. Input bytes stay outside Git and can be regenerated with GB10-022 `01-inputs.py`. The CLI dependencies already include the native chat renderer. The fixture writer supplies each argument as a separate UTF-8 file so no new Rust JSON dependency is needed.

Prepare a disposable GB10-002 `01-tree.sh vocab33` tree with the `5fc77bc` source overlay. Put `git show 397a5f5:crates/cuda/src/qwen4_dflash2.rs` in `vocab33/crates/cuda/src/qwen4_dflash2.rs.33base`. Copy GB10-024 `scripts/00-build.sh`, GB10-022 `scripts/inputs.json` and this ticket's scripts to the same paths in the tree. Run `bash vocab33/$D/scripts/01-matrix.sh vocab33` from its parent. Queued in `gb33-matrix` at 16:43 UTC after GB10-022, 031, 032, 015 and 017. No timing available at registration.

| Arm | Projection | Feedback |
| --- | ---: | --- |
| base | 36,864 populated + 4,096 reserved | Prompt |
| fill | 40,960 populated | Prompt |
| feedback | 40,960 populated | Prompt and emitted IDs |
| large | 61,440 populated | Prompt |
| combined | 61,440 populated | Prompt and emitted IDs |
| full | Full target head via `Q4_NO_SHORTLIST=1` | None |
| fill--no-draft | Ordinary target with `--no-draft` | None |
| fill repeated | 40,960 populated | Prompt |

The 61,440-row variant matches the prior total measured for Inkling in GB10-008. The screen uses the first 512 output tokens, matching the earlier GB10-030 short controls and staying in the short QSA regime. Each process gets the same eight-token warmup, first public seed, temperature 0.6, top-k 20, top-p 0.95, min-p 0 and presence penalty 1.0, one request from each of the 15 public tasks. `01-inspect.rs` compares all **populated** rows to the actual target FP8 bytes and four scale bytes on the host before timing. It never copies uninitialized codes or scales from the original. Record generated IDs, terminating token, prefix IDs, rounds, accepted count, drafted count, prefill, verification and overall seconds. The first and last fill runs bound order drift. A single screen is diagnostic. Confirm a winning candidate in an interleaved release comparison before selecting a performance default.
