---
Title: Experiment log and numerical results
Ticket: GB10-012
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
LastUpdated: 2026-12-13T21:52:52.528598445-05:00
WhatFor: ""
WhenToUse: ""
---

# Comparing prefill and follow-up generation at long context

All times are UTC on 14 December 2026. Use the isolated GB10-002 Spark parent, the GB10-008 `slim` release (08d119c), one CUDA device, the original native Inkling model and the pinned Inco directory `df2`. Launch each script from the isolated parent in tmux. Paths below are relative to `repo/ttmp/2026/12/13/GB10-012--inkling-prefill-and-long-context-release-checks/scripts/` unless otherwise indicated. Test files include the model and binary digests. Keep the two model directories fixed.

## L01 · 02:54:02–04 and 02:57:11–03:00:00 · Record the unmodified behavior

The [diagnostic source helper](../scripts/00-record.py) inserts prints of the live position and complete generated IDs after the two timed regions. Run [00-record.sh](../scripts/00-record.sh) with argument `slim` to build the disposable instrumented binary. This [initial build](../scripts/00-build.txt) took 1.53 s after the existing release libraries. The script restores the source and release executable. [01-long.sh](../scripts/01-long.sh) with the same argument uses the release binary for `--pp` and the diagnostic binary for `--niah`. Capture [all output](../scripts/01-long.txt). The prompt lengths exercise a partial chunk, a full 4,096-token chunk and a two-chunk prompt. The retrieval cases exceed the 2,048-position draft window. A 31,744-token input reserves 1,024 positions under a 32,768-token request limit to include a complete follow-up and the separate one-token timing loop.

| Prompt | Forward order, tokens/s | Reverse order, tokens/s |
|---|---:|---:|
| 512 | 2,415.85 | 2,434.10 |
| 4,096 | 3,362.09 | 3,341.99 |
| 8,192 | 6,488.90 | 6,430.67 |

The longer line took essentially the same time as the middle one. The old benchmark calls `runner.reset()` before repeating the identical input. In `crates/cuda/src/runner.rs` a zero position permits a previous snapshot to be restored when its IDs form a strict prefix. At 8,192 inputs a 4,096-token snapshot qualified. The denominator counted work on only the second chunk and the numerator counted both. This was a within-process repeat effect. No cross-process prefix reuse is involved.

The three returned retrieval IDs matched at both lengths. The stop callback is inclusive. The speculative device graph commits an entire accepted block before delivering individual IDs to the host. Plain execution therefore ended at input length plus two and speculative execution at length plus four. The original follow-up appended a user question directly to the live state. [Comparison](../scripts/03-compare.txt) found 13/128 matching IDs at 8,192 and 21/128 at 31,744. The first common prefixes were 13 and 15. That second question was being evaluated at different positions with different histories. A change to general graph rollback would address a different contract. The chat API starts its next turn from the supplied visible transcript.

## L02 · 03:01:52–03:05:50 · Isolate the two benchmark errors

Use [02-initial.py](../scripts/02-initial.py) on the L03 source to produce the intermediate benchmark on stdout. Save it outside the input path and verify its SHA-256 `5201fbcd893d76a3efd49b9ce2f7af2d8b492480acf0838f553cfb9652b54c29`. Overlay this Rust source in `slim` while the original executable is still present. Run [02-check.sh](../scripts/02-check.sh) with `slim` and capture [the control and repeats](../scripts/02-check.txt). The old executable with `INK_NO_PREFIX_CACHE=1` gave 3,284.08 tokens/s at 8,192. Changing the first synthetic input ID on each timed repetition gave 3,268.56 and 3,245.29 with normal caching, and 3,239.17 with caching disabled. This preserves the normal software path and ensures the complete prompt is evaluated. The first token is part of a synthetic sequence of valid IDs.

The intermediate follow-up reset the runner and replayed the full prompt, visible answer and new question. Both modes then agreed on all 128 IDs for each length. This version still omitted the end-of-sampling delimiter inserted by `serve::Engine::render_chat_inkling_effort` following a completed assistant response. The next run corrected that omission. From the local ticket scripts directory execute `python3 03-compare.py 01-long.txt 02-check.txt` to reproduce the two sets of comparisons.

## L03 · 03:09:16 and 03:16:30–03:18:51 · Verify complete message boundaries and the release checks

The first `cargo test --release --locked --no-default-features --features cuda --bin perf_inkling` invocation included workspace Vulkan targets and failed because `glslc` was unavailable. See [the compiler log](../scripts/04-build-workspace.txt). The remaining work from that failed build was interrupted. Scoping the command to `-p lunatic-local` selected the intended CUDA binary and passed its one test. Run [04-final.sh](../scripts/04-final.sh) with `slim` on the Rust source with digest `3a0a3f7dc103a602d823f48c32cc580627a870ba1d8c98b8e7a8d2e8f5153464`. Reproduce [the reduction](../scripts/04-compare.txt) by running `python3 03-compare.py 04-final.txt`. The [raw log](../scripts/04-final.txt) contains full IDs and exact cache positions. The test used an explicit 32,768 context. The CLI now chooses at least the retrieval length plus its existing 4,096 reserve when the context is omitted.

| Prompt | Mode | Prefill tokens/s | Three-ID answer tokens/s | Follow-up tg128 tokens/s | Accepted / proposed follow-up |
|---|---|---:|---:|---:|---:|
| 8,192 | Plain | 3,273.9 | 64.77 | 45.45 | — |
| 8,192 | DFlash2 | 3,226.0 | 26.07 | 106.90 | 109 / 136 |
| 31,744 | Plain | 3,066.4 | 58.89 | 41.27 | — |
| 31,744 | DFlash2 | 3,100.8 | 23.02 | 94.29 | 110 / 128 |

All four answers were `[103905, 72398, 200010]`, representing 739184 and the message delimiter. Both follow-ups matched at 128/128 and ended at positions 8,342 or 31,894 respectively. The standalone corrected pp8192 was 3,256.22 tokens/s. The harness reports generated count divided by wall time less prefill, including the first predicted ID in the numerator. To compare with a rate excluding the first ID, multiply the 128-token rows by 127/128. Do not compare the three-ID measurement with a steady-state rate. The speculative first block costs more than the small number of one-token calls in this case. The separate 32-token step loop remains a separate measurement.

## L04 · 03:19:53–03:20:25 · Test a complete HTTP history

Run the two commands in GB10-011 M05 with plain followed by DFlash2. Save [plain](../scripts/05-plain.txt) and [DFlash2](../scripts/05-df2.txt). In this ticket's scripts directory run `python3 ../../GB10-011--gb10-validation-across-cuda-model-families/scripts/09-reduce.py 05-plain.txt 05-df2.txt` to obtain [the summary](../scripts/05-summary.txt). Each arithmetic check returned 408. Both requests for a six-digit code in the technical passage returned 485217 and then 712584. The histories, lengths, digests, finish reasons and completion counts agreed on all three cases.

| Prompt IDs | Task | Plain first / total ms | DFlash2 first / total ms |
|---:|---|---:|---:|
| 6,935 | Retrieve | 2,308.623 / 2,355.960 | 2,343.424 / 2,463.183 |
| 6,956 | Reverse | 395.595 / 442.508 | 2,341.862 / 2,463.764 |

Each measured answer contained two completion tokens. This is a latency test. The slow repetition for DFlash2 follows an explicit disable in the runner because draft rings lie outside the saved target state. Both arms reported zero cached tokens. The CUDA serving code also left its return value at the initial zero, so the field alone does not show whether reuse occurred. Track the remedy and repeat this comparison under GB10-018.

## L05 · 03:39:21–03:41:41 · Normalize both stop forms and the generation cap

The L03 version used the verified token marker 200010 followed by the end-of-sampling ID. A review of the callback showed two other possible successful endings. A model can return its sampling delimiter directly or hit the 64-token cap after returning the answer. Follow the template rule for all three endings. Take only content before the first stop and encode the canonical pair exactly once, followed by the new user turn. The measured file at L03 is retrievable via `git show c1e77d6:crates/cli/src/bin/perf_inkling.rs`, including for [02-initial.py](../scripts/02-initial.py).

Repeat `04-final.sh slim` using the revised Rust file SHA-256 `3aa8bd644ad19f833520493276fda1abe6d0583f3dcc1b5359c5d21c6278ccfe`. [Raw log](../scripts/06-final.txt) and [summary](../scripts/06-compare.txt) result from the same wrapper and `python3 03-compare.py 06-final.txt`. All ANSWER and FOLLOW lines compare identically against L03 using `diff`. The CLI test passed. The prefill result was 3,257.88 tokens/s. The follow-up rates were 106.48 versus 45.45 at 8,192 and 90.33 versus 41.92 at 31,744. The two other endings were covered by the code review, not observed on these four runs. This is a repeat with unchanged IDs. The rate difference from the earlier observation cautions against ranking close configurations from a single run.
