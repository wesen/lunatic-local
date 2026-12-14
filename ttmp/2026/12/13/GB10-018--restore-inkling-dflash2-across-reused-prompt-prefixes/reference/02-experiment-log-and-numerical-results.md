---
Title: Experiment log and numerical results
Ticket: GB10-018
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
LastUpdated: 2026-12-13T22:28:34.499959177-05:00
WhatFor: ""
WhenToUse: ""
---

# Inkling draft state, cache eligibility and measured latency

All tests run on 14 December UTC from the isolated Spark working directory in GB10-002. The device, model files and DFlash2 directory are those of GB10-012. Each wrapper runs in tmux under the parent directory. Keep the exact README from upstream `3b3fc97` for the public technical passage. Do not change the service template.

## I01 · 03:48:29–03:49:59 · Restore every bounded K and V region on a real DFlash2 model

In GB10-012 L04, with one sequence and `--ctx 32768`, the repeated request took 2,463.764 ms with Inco versus 442.508 ms plain. The existing prefix logic set `pf_enabled = !df2 && ...`. Its target snapshot omitted the draft model’s ten ring allocations. The draft model retains a sliding window at each layer. A restored target position alone cannot recover those values after an intervening branch overwrites them.

Use the GB10-019 development archive `compact` and the changed `runner.rs` and `mtp_spec.rs` in this ticket. For the first version run `python3 00-initial.py <final-runner.rs>` into a separate file and overlay that version in the archive. The [helper](../scripts/00-initial.py) checks that the original digest starts with `e745a76e`. From the parent invoke `bash compact/ttmp/2026/12/13/GB10-018--restore-inkling-dflash2-across-reused-prompt-prefixes/scripts/00-build.sh compact` then the same prefix with `01-ring.sh compact`. The initial [build](../scripts/00-build.txt) compiled the two binaries and prepared the development test. The [second wrapper](../scripts/01-ring.sh) ran all eleven existing CUDA integration tests with the required GPU, appended a [private comparison test](../scripts/01-ring.rs) temporarily to the runner module and ran that test with the normal device. It restores the source after each run. [Output](../scripts/01-rings.txt) includes the model configuration, exact IDs, cache length, absolute positions, timings and accept counts. All twelve checks passed.

## I02 · 03:50:00–32 · Test HTTP accounting and the actual second question

Use GB10-011 `08-serve.sh compact/target/debug ink df2 32768 1 long` and then `08-serve.sh compact/target/debug ink plain 32768 1 long` from the parent. Each invocation opens its own loopback server. Save [DFlash2](../scripts/02-df2.txt) and [plain](../scripts/02-plain.txt). From the scripts directory use `python3 ../../GB10-011--gb10-validation-across-cuda-model-families/scripts/09-reduce.py 02-plain.txt 02-df2.txt` for the [comparison](../scripts/02-summary.txt).

| Server | Retrieve first / total ms | Reverse first / total ms | Restored IDs |
|---|---:|---:|---:|
| Plain | 2,229.879 / 2,275.018 | 383.242 / 429.445 | 6,144 |
| DFlash2 | 2,291.065 / 2,409.757 | 393.187 / 506.182 | 6,144 |

All three histories, outputs, completion lengths and finish reasons agree. The final strings are 408, 485217 and 712584. At 6,935 and 6,956 input IDs the client reports zero and 6,144 restored IDs respectively. The two-token completion makes latency more appropriate than a steady generation rate. The apparent 4.87× improvement over L04 is cross-build. A separate release control is required before assigning the gain to this change alone.

## I03 · 03:55:19–03:56:06 · Confirm the final shared logits path

Deduplicate the last-row operation in sampling and `eval_logits`. Re-run `01-ring.sh compact` with the final `d889680e` runner. [Second trace](../scripts/01-final-rings.txt) again passed 11+1 tests. The real transcript uses a 4,096-token chunk, 32 generated IDs for complete comparisons, a stop on the third delivered ID for the alternate tail, and fixed proposal width to make round counts deterministic. Every ID of the prompt is `371 + (i mod 100)` before explicit branch edits.

| Input, action | Cached | Prefill seconds | Rounds / drafted / accepted | Final position |
|---|---:|---:|---:|---:|
| 4,097 cold | 0 | 1.283471 | 18 / 126 / 14 | 4,128 |
| 4,097 change tail and stop | 4,096 | 0.038618 | 2 / 14 / 0 | 4,099 |
| 4,097 original after stop | 4,096 | 0.038931 | 18 / 126 / 14 | 4,128 |
| 8,193 extend | 4,096 | 1.319102 | 20 / 140 / 11 | 8,224 |
| 8,193 new boundary | 8,192 | 0.040192 | 20 / 140 / 11 | 8,224 |
| 8,193 change saved ID | 0 | 2.551197 | 20 / 140 / 13 | 8,224 |
| 8,193 rebuild | 0 | 2.573911 | 20 / 140 / 11 | 8,224 |
| 8,192 exact saved length | 0 | 2.534101 | 20 / 140 / 10 | 8,223 |

The snapshot was absent before the first long prompt. Afterward its 885,342,208 bytes comprised 843,399,168 bytes of target state and ten times 4,194,304 bytes of draft state. Each comparison after a stopped branch, extension or rebuild found zero differing bytes of 41,943,040 across the draft K/V rings. All three pairs matched every output ID and all three counters. The target and draft positions agreed on each return. A final logits call returned 200,058 elements and reused 4,096 IDs. The toy test additionally proves that a longer target-only snapshot cannot be used for a later speculative request. These observations establish restoration for the tested inputs. Arbitrary rolling continuations outside the reset-and-replay API were excluded.
