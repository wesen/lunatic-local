---
Title: Experiment log and numerical results
Ticket: GB10-053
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
LastUpdated: 2026-12-14T16:52:18.581744323-05:00
WhatFor: ""
WhenToUse: ""
---

## V01. Determine which claims the integrated build must support

Freeze these checks on 2026-12-14 at 21:52 UTC, before the same-machine competitor and revised full corpus results. The working implementation is [the code branch](https://github.com/wesen/lunatic-local/tree/gb10-spark). It contains the 43 local patches through `119906e686875092dfb55434329de8317f4ccf80`. [Its verification receipt](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-002--fast-single-user-inkling-decoding-on-dgx-spark/scripts/03-indexer.txt) corresponds to [the complete record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-002--fast-single-user-inkling-decoding-on-dgx-spark/scripts/04-indexer.txt) at `59583e503318745207b62a08f86811b6c296db91` with 164 local changesets and 2,174 examined blobs. This is a checkpoint, not the final build. Both v0.4.5 archives remain frozen. The research history retains failed trials as well as candidate implementations that may later be withdrawn.

| Question | How to settle it | Exclusions |
| --- | --- | --- |
| Does the port build? | Export a committed tree with Cargo manifests and lockfile. Run the host feature tests and the CUDA tests and release build on the Spark, without experimental source overlay. Hash the binaries and source tree. | A Linux ARM build cannot validate macOS, Vulkan or a second GPU. |
| Is a greedy run repeatable? | Repeat identical inputs in independent processes on the two unstable model families. Compare fields and digests and inspect control text. Check the scalar GEMV against an analytic result. | Agreement of two strings cannot prove general numerical identity. |
| Does verification preserve the intended result? | Exercise Qwen4's eager and captured-graph cases, ties, tails, the sparse boundary and single versus multiple slots. Check any bit-preserving change against a control for IDs and graph outputs. | Distinct sampling algorithms need distribution and quality controls. Do not require equal text from unrelated engines. |
| Which changes help? | Keep release measurements in both orders on the matching workload and investigate reversals and regular one-token regressions. Distinguish microseconds saved in isolation from output rate. | A peak kernel ratio cannot qualify an implementation by itself. |
| How close are the two serving stacks? | Same GB10, same 75 requests, seed schedule, token caps and uncached one-slot wave. Retain stop counts, output lengths, math answers, structured validity, executed parameters and absolute time. | Different checkpoints and proposal algorithms preclude attributing the whole gap to the engine. |
| Can another person reproduce it? | Record all ticket scripts and measured logs, exact commits, build instructions, limitations and review scope. Verify the public heads and the article commit. | A PR or a request to merge upstream would require a separate decision. |

The clean build is necessary because most experiments used isolated overlays. The simpler alternative, copying the fastest binaries together, can combine incompatible changes or compare two copies of the same executable. For the large corpus the unit is \(\sum_i(n_i-1)/T\). Here \(T\) is elapsed wall time from after the unmeasured warmup to completion of all 75 requests and \(n_i\) is generated tokens for request \(i\). Match [the input schedule and original reduction](../../../13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/reference/02-experiment-log-and-numerical-results.md). The previous local 109.540517 intervals/s and the public 143.456298 intervals/s are descriptive reference values. Preserve the result even where it falls short of the latter.

The primary matrix covers Inkling-2-Mini with and without Inco, Qwen3.5 4B Q4_K_M, Qwen3.6 35B UD-IQ4_XS, Flint v1.1 NVFP4, and Qwen4 35B NVFP4 with and without DFlash 2. [The cross-model ticket](../../../13/GB10-011--gb10-validation-across-cuda-model-families/reference/02-experiment-log-and-numerical-results.md) owns the detailed family comparisons. [The independent runtime ticket](../../GB10-040--run-the-published-ninfer-qwen4-configuration-on-the-same-dgx-spark/reference/02-experiment-log-and-numerical-results.md) owns the local competitor build. [The integration audit](../../GB10-050--rebase-the-dgx-spark-implementation-and-preserve-public-research-history/reference/02-experiment-log-and-numerical-results.md) fixes the upstream reference and reports the first complete matrix. New model architectures, broad quantization coverage, multi-GPU speed claims and any unrelated scheduler redesign are outside this release study.

## V02 · 2026-12-14 23:02–23:04 UTC · Qualify a published code-only tree

The first clean candidate is `f208b4c7c213278c2b93d44ab7a14eed83ced3b0` on `gb10-spark` after GB10-054 and GB10-055. [01-host.sh](../scripts/01-host.sh) checks Git ancestry and root equality, then locally clones exactly one branch without tags into the excluded ticket work area and requires the ticket directory to be absent. Run from the checkout root with the full commit as its argument. The clone probe returned the expected commit and the `crates` tree `ca6880c1819487fff31c1de4d0cf4b3f33fce7a1`. The selected archive SHA-256 was `7940e7b39311c6682a8f060be3a2abc9052e4af7647de7ef5c1a7ddc7589be24`. Local scripts stay in the original checkout and run with the clone as the working directory. No compilation artifacts are copied into the clone.

[02-stage.sh](../scripts/02-stage.sh) takes the experiment parent, an unused tree name and commit as arguments. A two-file NUL-separated sorting and hash probe returned the Cargo lockfile digest `1c43f7d5f483ea3400940ed889a3d94da61cbda4a96d7f78e2bdb162a76ff513` followed by the manifest digest `069dca83b84f02b27ab6fc38a9ce0189c6521e61c845a57154d8e7f2c9d368f1`. The stage verifies a full per-file checksum manifest at the destination. [02-device.sh](../scripts/02-device.sh) repeats that check before and after the build, running the same GB10-050 commands used in the previous release.

[03-serve.sh](../scripts/03-serve.sh) takes tree, revision and phase. Use `compare` for the seven configuration ABBA trials against the published v0.4.7 runtime at `2c4b7b6cf90eda04540b6b8c34a2fbb591322d43`. Use `features` for the seeded, stop-string, JSON and two-turn retrieval observations. Use `corpus` for all 75 requests on native Qwen4 plus DFlash 2. The v0.4.7 control already contains the GB10 kernels and the producer-ordering repair. This is a check on integration risk. The full corpus comparison against GB10-022 measures cumulative gains over the earlier system. Repeated the GB10-050 reduction with the two arm labels parameterized. The new output compared byte-for-byte equal to the earlier `05-summary.txt`. The remote public input bundle and retrieval source still have the pinned hashes `394ae5f1a969e366246367178eaffa8dd6b5e6c82434c8e2ae51506beb522f51` and `d4ca512f1a046c5ce4fd5af3b200b4f472f17b7ad4c561d8dda481589fe4ffc3`.

## V03 · 2026-12-14 23:03–23:26 UTC · Resolve the two failures from the default host build

The first [complete host run](../scripts/01-host.txt.gz) exited 101. On Rust 1.90.0 the portable selection passed 105 tests with seven ignored, and the server's API selection passed 22. Within the default feature workspace 131 tests passed, 33 were ignored and two failed. These are overlapping suites and must not be added. The Qwen4 branching fixture received a reusable length of 0 instead of 64. The Inkling fixture measured a cosine of 0.5169749652058645 against CPU, below its 0.985 requirement. The earlier default-feature compile and the focused API suite had exercised neither case.

[04-model.sh](../scripts/04-model.sh) is the common test driver, called by the individual ticket wrappers. It uses the exact Rust toolchain and shader compiler from GB10-054. The `upstream` arm checks all 292 selected file payloads against `git archive 9ce565ee`. A first probe with `tar -df` compared archive ownership too, which is immaterial to the source comparison. The byte checks permit warm build outputs in the disposable checkout. The `trace` and `stages` arms inject diagnostic code into isolated copies of `f208b4c`. The `stagesfixed` arm replaces only `crates/vk/src/pipe.rs` from `ce1b6c3`. The `tracefixed` arm uses `b940090`. The `suite` arm uses the source checkout. Every intervention records file hashes. The two failures reproduced on upstream and have separate mechanisms, [periodic checkpoint cadence](../../GB10-056--verify-the-qwen4-periodic-prefix-anchors-exposed-by-the-clean-workspace-build/reference/02-experiment-log-and-numerical-results.md) and [specialization data offsets](../../GB10-057--explain-the-inkling-vulkan-all-quantization-parity-failure-during-release-validation/reference/02-experiment-log-and-numerical-results.md). Neither required changing an accuracy tolerance.

The code-only publication verified at 23:25 UTC was `b9400908278560c352a0470f38b26450b6fc4c0e`, comprising 51 changes relative to v0.4.8. At 23:26:06 UTC a fresh single-branch clone started the same procedure with `crates` tree `47ab9fcf9572918eeb2899e99b924cb549a6a5f0` and source archive SHA-256 `1dc076c48faed1ca4cb9e67b16ddb7f5ba982dee5a321a1d95844d71a21e476e`. This commit predates the purely descriptive change to the dispatch limit label. The final Spark qualification must identify its own exact revision.

## V04 · 23:26:06–23:32:08 UTC · Repeat from the public branch with all three host fixes

[Clean run](../scripts/01-recheck.txt.gz), `bash "$D/scripts/01-host.sh" b9400908278560c352a0470f38b26450b6fc4c0e` from the repository root. The clone returned 0 and the integrated host suite passed. In the ticket's scripts directory run `python3 05-host.py 01-host.txt.gz 01-recheck.txt.gz`. The [checked reducer](../scripts/05-host.py) emits a digest of each uncompressed stream, the exact revision and distinct phase counts. Its [output](../scripts/05-host.txt) gives the following numbers.

| Suite | f208b4c pass / fail / ignored | b940090 pass / fail / ignored |
|---|---:|---:|
| Portable | 105 / 0 / 7 | 105 / 0 / 7 |
| API | 22 / 0 / 0 | 22 / 0 / 0 |
| Default workspace | 131 / 2 / 33 | 134 / 0 / 33 |

The extra executed test is the memory and dispatch diagnostic probe, added in the course of GB10-056. The two build-only phases emit no test counts. The default workspace test set includes GPU fixtures on Intel Vulkan. Do not report their durations as performance measurements. The machine was simultaneously running two instrumented GPU traces.

## V05 · 23:34 UTC · Prevent dependency trees from entering the document index

The first GB10-056 doctor run treated an upstream README in `scripts/.external/trace` as a ticket article. A direct `--ignore-glob .external` option did not remove the earlier parse error. The docmgr workspace matcher supports pruning at index time. Installed a single pattern `**/scripts/.external/` in `ttmp/.docmgrignore`. The three `docmgr ignore explain --root "$PWD/ttmp" PATH` probes reported true for the copied README and false for both this record and `05-host.txt`. No tracked research files fall within the excluded directory. A second `docmgr doctor --root "$PWD/ttmp" --ticket GB10-056 --stale-after 30` returned all checks passed. The new pattern changes only local document discovery, with no change to Git history selection.

## V06 · 2026-12-15 00:39–00:40 UTC · Pin the release and separate the throughput run from test diagnostics

The candidate is `c7f0b780403ebb36ecc27d2c6511b5119cceae0d`, public branch `gb10-spark`. This includes the GB10-058 fix for the prefill setting used with more than one slot. The diff against research commit 8e60ddd outside ttmp is empty. The code-only tree contains no ticket sources. The independent host and Spark commands are

```sh
d=ttmp/2026/12/14/GB10-053--validate-the-integrated-dgx-spark-release-and-deliver-reviewable-benchmark-evidence/scripts
rev=c7f0b780403ebb36ecc27d2c6511b5119cceae0d
bash "$d/01-host.sh" "$rev"
bash "$d/02-stage.sh" /tmp/lunatic-gb10-dev.lxr1jNC4 final53 "$rev"
# On bling in the experiment directory, one foreground tmux command at a time
bash "repo/$d/02-only.sh" final53 "$rev"
bash "repo/$d/03-serve.sh" final53 "$rev" corpus
```

[Staging record](../scripts/02-stage.txt). The Git archive of Cargo.toml, Cargo.lock, README.md and crates has SHA-256 `93adaa4ee4719f2ae9e90c43d64fd9c4859487f311d4fbcec4ca99103f6dc9f4`. The 293-entry manifest has SHA-256 `9dae407326ac70361c7b0e634b7f98db10c98ee5f01e6ed1df70cade8aea91dc` on both machines. The remote GB10-022 input digest is `394ae5f1a969e366246367178eaffa8dd6b5e6c82434c8e2ae51506beb522f51`.

The tmux queue runs the same-device NInfer corpus first. The release window waits for that process to finish and the HTTP window waits for the release build to finish. Subsequent paired controls wait for the entire session to close. [02-only.sh](../scripts/02-only.sh) reuses the GB10-050 release script and checks the source manifest on both sides of compilation. This keeps a separate hang during four simulated ranks in GB10-059 from holding the one-slot measurement. Neither the simulator nor its instrumentation is linked into the release binary. The independent native test suite still needs a recorded outcome.

## V07 · December 15 00:40–01:01 UTC · Deliver the single-user LAN service

The [clean clone](../scripts/01-pinned.txt.gz) at c7f0b78 passed 105 portable tests, 22 API tests and 134 default workspace tests. Seven portable and 33 default tests were ignored. The suites overlap. Run `python3 05-host.py 01-pinned.txt.gz` to recreate [the counts](../scripts/05-pinned.txt). The user requested a wrap-up, so we stopped our benchmark queue and built only the server in final53.

```sh
CUDA_ARCHS=sm_121a /home/manuel/.cargo/bin/cargo build --locked --release --no-default-features --features cuda -p lunatic-local --bin lunatic-local
```

[Build log](../scripts/06-build.txt). Binary SHA-256 `56b6c2073785b627be2a01486c1ae52bbfbef9b0e1c1b2cd537309cc01819441`. Install target/release/lunatic-local and [07-switch.sh](../scripts/07-switch.sh) as executable files named lunatic-local and switch.sh under ~/data/lunatic-spark on bling. Copy weights/{q4,draft,dense,moe,flint} and df2 there preserving sidecars. Inkling uses ~/data/inkling/models/Inkling-2-Mini. At 32,768 context and one slot, info reported 4.07, 17.67 and 22.14 GiB per card for dense, moe and flint. The native q4 directory gave OS error 19 in info. The actual server loaded successfully. [Initial loopback test](../scripts/06-smoke.txt) ran through SSH with [this client](../scripts/06-smoke.py).

The final LAN configuration replaces the initial loopback launch. Each command stops the current lunatic-chat process first. Wait for the JSON model listing. The service listens on the LAN interface only, with no authentication or TLS.

| Switch argument | Pi model | LAN port |
|---|---|---:|
| q4 | bling/q4 | 18672 |
| inkling | bling/Inkling-2-Mini | 18673 |
| dense | bling/Qwen3.5-4B | 18674 |
| moe | bling/Qwen3.6-35B-A3B | 18675 |
| flint | bling/Flint-v1.1-NVFP4 | 18676 |

```sh
ssh manuel@bling.local '~/data/lunatic-spark/switch.sh q4'
curl http://192.168.0.93:18672/v1/models
pi --list-models bling
pi --model bling/q4
ssh manuel@bling.local '~/data/lunatic-spark/switch.sh stop'
```

[08-pi.py](../scripts/08-pi.py) inserted a bling provider into the workstation Pi 1.8.0 models.json without changing existing defaults. The local-only test returned 408 with a completed SSE stream. LAN verification returned q4 with context 32768. A no-session, tool-free Pi request with no project context returned 408 for 17 times 24. Pi listed all five entries. Only q4 was loaded through this launcher. The other ports remain closed until selected on the server. A browser preflight on the native server returned 404. Use a backend connector for browser UIs.

## V08 · Live Pi effort control and prompt reuse

Run [09-thinking.py](../scripts/09-thinking.py) on the models.json that contains the bling provider. The installed Pi 1.8.0 listed reasoning on Qwen4, Inkling and the two Qwen3 variants. Qwen4 normalizes minimal to low, medium to high and max to xhigh. Offer each distinct mode once. Inkling accepts numeric levels through its template. Qwen3 switches between enabled and disabled thinking. The Flint template does not take an effort argument. [Pi verification](../scripts/11-pi-check.txt) via [11-pi-check.py](../scripts/11-pi-check.py) confirmed off and high both returned 408. High produced a thinking event followed by text. Only the event types and counts were retained.

[10-first.py](../scripts/10-first.py) ran over the LAN with temperature zero, one short arithmetic prompt, a numbered list and the same question, an exact replay, then a new turn following that reply. [Raw timings](../scripts/10-first.txt). All off-mode cases returned three generated tokens. Time to the first nonempty delta was 82 ms at 38 prompt tokens, 3.191 s at 9,534, 2.797 s on repeat, 2.817 s at 9,554 after append. All reported zero cached tokens. One observation per case gives a latency example. The branch behavior independently explains why the server must evaluate each prompt from the beginning.

Upstream 9ce565e crates/serve/src/lib.rs lines 101–129 returns zero for prefix priming and resets native Qwen4 before chat. The same behavior remains at c7f0b78 lines 129–157. The GGUF path dispatches to crates/cuda/src/engine.rs CudaEngine::chat_stream and Qwen4Cuda::restore_prefix_or_reset in crates/cuda/src/qwen4.rs. On the active HF path crates/cuda/src/qwen4_runner.rs reset clears position, PLE history, GDN state, sparse index tail, suffix and draft state. Preserving only KV tensors would leave those other dependencies unresolved. No cache implementation was changed.
