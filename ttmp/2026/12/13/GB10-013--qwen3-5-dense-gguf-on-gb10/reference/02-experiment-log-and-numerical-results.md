---
Title: Experiment log and numerical results
Ticket: GB10-013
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
LastUpdated: 2026-12-13T21:58:23.199429691-05:00
WhatFor: ""
WhenToUse: ""
---

# Running Qwen3.5-4B on the Spark

All times UTC on 14 December 2026. Run from the isolated Spark parent under tmux. Use the `weights/dense/Qwen3.5-4B-Q4_K_M.gguf` checkpoint pinned in GB10-011. The SHA-256 is `00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4`. Retain the sibling `.qsc` across processes. All numbers below concern a single GB10 and a single active user.

## D01 · 02:59:23–03:00:26 · Verify the loader and budget

Run `bash repo/ttmp/2026/12/13/GB10-013--qwen3-5-dense-gguf-on-gb10/scripts/00-probe.sh slim`. The [information probe](../scripts/00-probe.txt) gave 2.54 GiB of weights, 0.25 GiB KV, 0.05 GiB state and 0.48 GiB fixed, or 3.32 GiB in the estimator for 8,192 positions and one slot. There are 24 recurrent and eight full attention layers. This probe also captured the flags of the installed llama.cpp CUDA commands and the clean tracked revision `afe77e18fadc2e673c6a6299495a443e17378ce4`. The binaries have independent recorded hashes.

With `01-baseline.sh slim` the first process built 426 tensors into a 2,730,622,976-byte sidecar in 7.7 seconds. [All seven attempts](../scripts/01-baseline.txt) reported `missing .qsc tensor output.weight`. The source file has a tied token embedding. See GB10-014 for the red and green regression tests and `a9b2bdd` for the production repair. No model or sidecar was edited.

## D02 · 03:00:56–03:01:15 · Measure a second runtime on the same GGUF

Run `bash repo/ttmp/2026/12/13/GB10-013--qwen3-5-dense-gguf-on-gb10/scripts/02-llama.sh`. [llama-bench](../scripts/02-llama.txt) in offline mode with flash attention requested on gave these five-repeat results. There is no fixed prompt preceding its generation test.

| Test | Reported mean tokens/s | Sample SD | Median of individual rates |
|---|---:|---:|---:|
| pp512 | 5,156.588471 | 265.274745 | 5,279.73 |
| pp4096 | 5,286.956339 | 62.395223 | 5,299.93 |
| tg128 | 63.425026 | 0.466584 | 63.5975 |

## D03 · 03:29:47–03:30:36 · Repeat with the release incorporating the tied projection

Use `01-baseline.sh multi` with the GB10-011 M06 release. The [raw output](../scripts/03-release.txt) confirms that all seven invocations reached inference. No draft. The 19-token control returned 68.44 tokens/s over 32 outputs. Restoring 1,043 of 1,063 tokens reduced prompt processing from 241.2 ms to 37.0 ms, with identical 16-token continuations. The 3,961-token retrieval returned the full passphrase and a stop delimiter. The prompt rate was 4,796.9 tokens/s.

| Prompt | Prompt rates, tokens/s | Generation after prompt, tokens/s | Median prompt | Median generation |
|---|---|---|---:|---:|
| 512 | 4,938.5 and 5,009.7 | 72.42 and 72.37 | 4,974.1 | 72.395 |
| 4,096 | 4,870.0 and 4,867.4 | 68.80 and 68.58 | 4,868.7 | 68.69 |

Each process warms on a short prefix, resets and evaluates its whole timed input. `crates/cli/src/bin/perf_qwen35.rs` uses completion count minus one over elapsed time after the reported prefill, with no EOS break for this fixed-length test. It generates text after each prompt. The independent test's separate tg128 is a different measurement. Use GB10-011 `10-direct.py 03-release.txt 02-llama.txt` to reproduce the table.

## D04 · 03:30:36–03:31:33 · Use the same loopback client on both servers

Run GB10-011 `08-serve.sh multi/target/release dense plain 8192 1 single features long` and then replace `plain` with `llama`. Reduce [the native server](../scripts/04-local.txt) and [llama-server](../scripts/04-llama.txt) with `09-reduce.py 04-local.txt 04-llama.txt`. [Summary](../scripts/04-summary.txt) covers both sets of 19 requests. The three 128-token cases repeat in cyclic order so each occupies each position. There are zero reported cached tokens on the timed cases. Native cache telemetry was not wired at this revision.

| Server | Code | Structured | Prose | Pooled t/s | Whole request t/s | First event ms |
|---|---:|---:|---:|---:|---:|---:|
| lunatic-local | 72.109307 | 72.507057 | 72.325598 | 72.325598 | 71.295913 | 38.830343 |
| llama.cpp | 62.381962 | 62.119206 | 62.097693 | 62.306208 | 61.213108 | 50.828125 |

The pooled difference was 16.08% in favor of the native runtime. Both servers finished all nine cases by length and produced stable per-question hashes. The structured question matched across servers, while code and prose differed. The input message histories and reported prompt lengths agreed. No full rendered ID comparison was made here. D02 has stronger prefill performance on this checkpoint.

Both arithmetic outputs were 408. The local JSON contained the intended keys in a Markdown fence, failing direct JSON parsing. The comparison returned a plain object. Both hid the requested stop at 5. In seeded mode the native runtime repeated the initial word and a small number of alternatives for 64 tokens on both attempts. llama.cpp answered in sixteen tokens. Both returned the exact code and its reverse. Native first-event latencies were 1,520.255 and 1,657.724 ms. The repetition and zero cache fields triggered GB10-019. Keep this reference even if the correction improves the behavior.
