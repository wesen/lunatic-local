---
Title: Experiment log and numerical results
Ticket: GB10-054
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
LastUpdated: 2026-12-14T17:27:32.141112904-05:00
WhatFor: ""
WhenToUse: ""
---

## A01 · 2026-12-14 22:26–22:29 UTC · Detect and freeze a second upstream release

From the checkout root, `git ls-remote origin refs/heads/main` returned `9ce565ee775e8e487afc2bd94ff631d555b9a2e9`. Fetch via `git fetch --no-tags origin main`. The 8 commits after `2f366c82afd8957118ec0a5f4e38f74fd9995d72` change 43 files, adding 7,663 lines and removing 888. See [00-review.sh](../scripts/00-review.sh) and [its output](../scripts/00-review.txt) for the full hashes and 13 shared files. A same-commit `git merge-tree --write-tree HEAD HEAD` probe returned the exact root tree `be18c3c66425512dc5ff18bfadfad19816e0abfa`. The mixed preview returned 1 with eight conflict regions across four files. The CLI usage, CUDA engine imports, HTTP generation handlers and pure HTTP tests require review. The other nine overlaps merged textually.

Reused the GB10-002 archive scan and push. The previous implementation is `2c4b7b6cf90eda04540b6b8c34a2fbb591322d43` (45 local commits). The research head `883b1e0d0de2cd69b91667021784b5998b60e0ba` (175 local commits) passed the scan of 2,302 blobs, 89 gzip payloads, 158,588,916 examined bytes and zero flagged matches. [00-freeze.sh](../scripts/00-freeze.sh) verified the existing heads, checked the trees outside `ttmp`, created two additional branch names, pushed and independently read both back. See [receipt](../scripts/00-freeze.txt). The v0.4.5 snapshots remain in place. The default upstream branch is untouched.

## A02 · 22:29 UTC · Define the integration and comparison

The supported domain remains one Linux ARM64 DGX Spark, one CUDA device, native Qwen4 and Inkling targets, and the GB10-053 QSC model matrix. Upstream adds Q8_0 expert decode with packed scale and weight loads, a PP×TP pipeline for larger GGUF models, and substantial Metal multi-turn work. No upstream edit touches the native Qwen4 runner, DFlash2, hyper-connection projections, sparse selection or the measured Inkling attention and MTP translation units. The Q8_0 change is in the same module as the earlier missing waits but in different functions. Test cubin loading, QSC parity and producer ordering in the merged release. No multi-device speed claim follows from the new code.

Merge the new release into the published history so existing clients can fast-forward. A second linear replay would require replacing both public heads and changing most local commit identities. The previous rebase already established a linear 0.4.7 baseline. Check that filtering out `ttmp` preserves that implementation as an ancestor, the new upstream commit as another ancestor and all non-ticket root entries byte for byte. Keep old instrumented jobs on pinned trees. Resolve cancellation guards, the shared reasoning parser and explicit thinking options together. Use the same host suite as GB10-050, the updated native tests, and controlled services on the same device before qualifying the release.

## A03 · 22:29–22:39 UTC · Resolve and check both histories

In a disposable clone on the saved research tip, name `9ce565ee775e8e487afc2bd94ff631d555b9a2e9` as `origin/main`. Invoke `git -c merge.conflictstyle=diff3 merge --no-ff --no-commit origin/main` and run [01-resolve.py](../scripts/01-resolve.py) from this ticket in the repository root. This driver matches the eight exact regions and checks replacement counts. Use Git's seven-character abbreviations. Compare the four file hashes to [the resolution receipt](../scripts/01-resolve.txt). Stage those four files, then run [01-host.sh](../scripts/01-host.sh). The staged tree ID was `9181bbd2297f19f575d3c9626726412e5a9bd52d`. The [host log](../scripts/01-host.txt.gz) records 105 passed, zero failed and seven ignored on Rust 1.90.0, Linux x86-64, locked dependencies, default features off. This tests host code and compiler integration. It cannot execute the new pipeline on this machine.

The merge commit `be2a8b830ce60da836114e18a72013eda0c19434` keeps both parent histories. The CLI help retains the new Metal slot contract and native draft support. CUDA keeps device selection and the new PP imports. In `http.rs`, the architecture check for Qwen4 tools is separate from the broader reasoning parser selection. The upstream cancellation guard stays armed through generation and disarms after buffered responses complete. The shared stream constructor retains the disconnect flag. Both pure test groups remain. The GB10-002 projection now checks ancestry through the merge and compares all root entries outside `ttmp`. [Dry run](../scripts/01-projection.txt) produced `d2423edd4730669cafadf927cbd66bf22cf280f6` with 46 local commits, preserving the v0.4.7 code tip. Additional fixes follow this dry run.

## A04 · 22:42–22:44 UTC · Default features expose two independent failures

1. [Ubuntu test](../scripts/02-ubuntu.sh) used local package extraction with checksums. The 336-byte compute probe compiled, but `GL_EXT_integer_dot_product` failed on the actual shader with Ubuntu's 2023.8-1build1 compiler. [Exit 101](../scripts/02-model-red.txt.gz).
2. [Use the compiler pinned by CI](../scripts/02-default.sh) with argument `model`. The Q6_K prefill shader compiled into 48,140 bytes. [Rust E0063](../scripts/02-ci-red.txt.gz) exposed missing `SampleCfg.presence_penalty` in `crates/model/tests/qwen4_q4km.rs`. The CUDA pipeline integration test used the same stale literal. Commit `a8ee69c` initializes both to zero, verifies symbols for all compiled cubin targets and exercises additional thinking options. No global package installation.
3. Run [02-stack.sh](../scripts/02-stack.sh) from the checkout. The Vulkan model check and the locked workspace test build completed. The first [server run](../scripts/02-stack.txt.gz) exited 101 after the real issue 27 test received its HTTP response. The process died with SIGSEGV. [GB10-055](../../GB10-055--fix-host-engine-shutdown-after-the-v0-4-8-live-disconnect-test/reference/02-experiment-log-and-numerical-results.md) isolates and reproduces the same shutdown on untouched upstream.

## A05 · 22:55–22:57 UTC · Full host retest and native protocol

Replayed `02-stack.sh` with the Vulkan field ordering repair `43ed07de0896ae25f42db94ab35f48ac8664dfef`. [Second run](../scripts/02-green.txt.gz) exited zero. Model check, workspace test compilation and the 22 server tests passed. The latter took 0.69 seconds. This is a complete build of the default-feature test executables, not a run of every hardware-dependent test.

From the Spark experiment parent use [02-device.sh](../scripts/02-device.sh) with `test`, then `release`. The v0.4.7 and first merged binaries use the exact heads recorded in that script. [03-retest.sh](../scripts/03-retest.sh) checks the repaired tests on a separate archive. [04-http.sh](../scripts/04-http.sh) and [client](../scripts/04-client.py) reuse the GB10-051 Chat Completions and GB10-050 Responses requests. Five configurations, two revisions, three prompts, two output modes and two APIs yield 120 requests. Native Qwen4 with and without DFlash2 receives an additional 16 Messages requests and four interrupted-stream and follow-up pairs. The short 64-token generation cap is inherited from GB10-051. The thinking metadata of 1,024 tokens, disconnect after three SSE records, generation limit of 450 and follow-up of three tokens come from the upstream issue 27 fixture. A long enumeration keeps the stream open. Follow-up latency measures service resumption. It does not count discarded GPU work directly.

## A06 · 22:58–23:00 UTC · Check the API reducer against a positive control

Tested [04-compare.py](../scripts/04-compare.py) on the previous two-family comparison. In the scripts directory run the command below. The older branch produced six visible thinking markers on each of the two APIs. The GB10-051 repair produced zero. All 24 buffered and streaming comparisons agreed within their respective branch and API. Graded items rose from 4/8 to 8/8 for chat and from 2/4 to 4/4 for Responses. The reducer also checks prompt and output token counts, finish status and channel content. It reports divergence without treating matching values as proof of semantic correctness.

```sh
python3 -c 'import sys,runpy; a=runpy.run_path("04-compare.py"); a["reduce"](a["read"](sys.argv[1]), ["merge50","chat51"], ["dense","moe"])' ../../GB10-051--*/scripts/02-trial.txt.gz
```

See [GB10-002 B11](../../../13/GB10-002--fast-single-user-inkling-decoding-on-dgx-spark/reference/02-running-benchmark-and-experiment-record.md) for the fast-forward receipts and tree check. The v0.4.8 device controls remain pinned to the pre-fix merge and to the repaired tree as specified in A05.

## A07 · December 14, 23:44–23:55 UTC · Separate compilation from the stalled execution

[02-device-red.txt.gz](../scripts/02-device-red.txt.gz) records Cargo exit 101 on the first merge. The compiler points at the initializer in `crates/cuda/tests/pp_qwen4_parity.rs:737`. The missing field is `presence_penalty`. The normal [release builds](../scripts/02-release.txt.gz) exited zero because the test target is separate. The [retest](../scripts/03-retest.txt.gz) used `43ed07d` on a fresh tree, with the corrected initializer. It ran for 335.796 seconds. Compute the count with `gzip -dc 03-retest.txt.gz | awk '/^test result:/{p+=$4}END{print p}'` in the scripts directory. **141 tests passed** in completed targets. This is a partial result.

At 23:50:24 the four-stage simulated pipeline reported cosine 1.000000 and argmax 40 on eval. More than four minutes later the log still held 8,751 bytes. The preceding two configurations had reached their next stages within seconds. [03-stall.sh](../scripts/03-stall.sh) verified the identity of the single test child, file length and PID before SIGTERM at 23:54:41. [Observation](../scripts/03-stall.txt) includes GPU utilization 96%, 13.55 W and 2,405 MHz. A utilization reading cannot tell a polling kernel from a productive one. Cargo continued and named only the stopped target. The final exit was 101. [GB10-059](../../GB10-059--resolve-the-qwen4-pipeline-simulation-stall-on-a-single-dgx-spark/reference/02-experiment-log-and-numerical-results.md) owns the original test case, including a time-bounded reproduction. A pipeline simulated by repeated ordinals on one GB10 exercises a different synchronization domain than a physical multi-GPU launch.

## A08 · December 14, after the native run · Test the changed API selection rules

From the scripts directory, `python3 04-compare.py 04-http.txt.gz >04-summary.txt`. SHA-256 of the [archive](../scripts/04-http.txt.gz) is `7534317f24969b32e5692148d2c28f73738b257b77473d33e878a71c65bb7132`. [Reduction](../scripts/04-summary.txt) retains every changed request. For each binary the 34 same-body buffered and streaming comparisons all agreed, with zero visible thinking delimiters and 34/34 passes on the explicitly graded requests.

| Endpoint | v0.4.8 matches v0.4.7 | Streaming pairs agreed per binary | Explanation |
| --- | ---: | ---: | --- |
| Chat Completions | 30/30 | 15/15 | Includes structured extraction and separate reasoning |
| Responses | 30/30 | 15/15 | Includes max-output truncation |
| Messages | 4/8 | 4/4 | Only the enabled setting changed |

In `crates/serve/src/http.rs` around lines 804–836, commit `3b91532` maps a request with `thinking.type=enabled` and a 1,024-token budget to low effort when no direct effort is present. The Qwen4 request enables thinking in the template. The plain and DFlash2 runs moved from 40 input and three output tokens to 39 input and 24 output tokens with 46 characters in the thinking block. All four still returned the text `408` and `end_turn`. The disabled setting was unchanged. It would be a mistake to score the expected template change as a kernel regression.

Each of four follow-up requests returned all three tokens. The elapsed follow-up times were 159.556867 and 99.792153 ms for plain, 309.446551 and 135.369302 ms for DFlash2, in release order. One observation per cell establishes that service resumed. Use a repeated trial with GPU event traces for a claim about cancellation latency.
