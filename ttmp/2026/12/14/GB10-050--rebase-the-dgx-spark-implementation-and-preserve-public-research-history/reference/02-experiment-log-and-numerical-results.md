---
Title: Experiment log and numerical results
Ticket: GB10-050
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
LastUpdated: 2026-12-14T15:15:59.591662797-05:00
WhatFor: ""
WhenToUse: ""
---

## U01. Preserve the two pre-integration histories

On 2026-12-14 at 20:11 UTC, `git remote -v` identified the upstream as `lunaroute/lunatic-local`. The GitHub repository metadata and `gh api user --jq .login` identified the public parent and the account `wesen`. `gh repo fork --help` confirmed the switches for preserving the current checkout. Created the fork with `gh repo fork lunaroute/lunatic-local --clone=false --remote=false`. Verified the public parent, fork relationship and push permission with `gh api repos/wesen/lunatic-local` using only the four relevant metadata fields. Added `fork` as `ssh://git@github.com/wesen/lunatic-local.git`. Upstream remains `origin`.

Git 2.43.0 and git-filter-repo ed61b4050b71. A fresh bare test clone under GB10-002’s ignored `scripts/.external` produced 38 implementation commits and zero commits touching `ttmp` after `git filter-repo --quiet --path ttmp/ --invert-paths --refs 3b3fc97b35c64f1d2980006cc24f518d61032932..refs/heads/main`. The crate tree was `f8d70f66b998147c10d413727ee68662b30a7fa8` in both histories. Running [the review branch script](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-002--fast-single-user-inkling-decoding-on-dgx-spark/scripts/03-fork.sh) with `push` also compares root entry IDs, modes and names before publishing. The [archived code](https://github.com/wesen/lunatic-local/tree/gb10-spark-v045) at `85c2c4e33d49a0a7427c116814ba77a618a1e5fb` matched the [initial output](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-002--fast-single-user-inkling-decoding-on-dgx-spark/scripts/03-fork.txt) and the subsequent `git ls-remote` for the archive. The separate branch avoids requiring a reviewer of CUDA changes to download the profiler files.

The user authorized publishing the complete ticket history, including machine paths, prompts and logs. An initial `git cat-file --batch` probe on the tracked README returned a blob of 88,556 bytes. The [research branch script](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-002--fast-single-user-inkling-decoding-on-dgx-spark/scripts/04-research.py) checks the added Git objects, decompresses gzip payloads, prints only potential findings' locations and refuses to push on a finding. The [first seven hits](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-002--fast-single-user-inkling-decoding-on-dgx-spark/scripts/04-review.txt) were occurrences of a checkpoint prefix inside Rust symbols or test binary filenames. The [remaining match](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-002--fast-single-user-inkling-decoding-on-dgx-spark/scripts/04-initial.txt) came from Rust test names containing underscores. I restricted the Hugging Face token pattern to an alphanumeric payload and retested against a synthetic string. This heuristic does not guarantee absence of sensitive information. The [successful check and receipt](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-002--fast-single-user-inkling-decoding-on-dgx-spark/scripts/04-archive.txt.gz) for `python3 .../04-research.py push archive` covers 146 commits, 1,926 blobs, 51 gzip files and 148,954,325 bytes inspected. At 20:16 UTC [gb10-research-v045](https://github.com/wesen/lunatic-local/tree/gb10-research-v045) matched `e1e827c6c0ae2f9de81236b4c5f131ac205df39b`. The additional measurements gathered during publication were committed in `9382e46`.

## U02. Establish the integration base

At 20:15 UTC `git fetch --no-tags origin main` moved the upstream remote-tracking ref from `3b3fc97b35c64f1d2980006cc24f518d61032932` to `2f366c82afd8957118ec0a5f4e38f74fd9995d72`. `git rev-list --left-right --count HEAD...origin/main` yielded 146 and 11 at the first backup point. [The eleven changes](../scripts/00-upstream.txt) span 93 files, 12,022 insertions and 932 deletions. [Twenty-three paths](../scripts/00-overlap.txt) changed on both branches. Reproduce with `git diff --name-only 3b3fc97..2f366c8 | grep -Fxf <(git diff --name-only 3b3fc97..e1e827c)`. The intersections include host APIs and numerical kernels, making a text-only conflict count inadequate. Pin the before and after configurations. Keep pre-rebase experiments on their original trees.

Use a linear rebase on the full research branch to preserve the reviewable commit sequence. A merge would retain object IDs but put the two hardware implementations into a single integration diff. Preserve the old commit IDs on the archive for citation. The code branch is a deterministic projection of the full branch. The archive and exact previous remote tip permit an update with an explicit lease on that one fork ref. Leave the upstream remote untouched. Git's help confirmed `--no-update-refs` for keeping the archived pointers fixed.

## U03. Replay and check the complete sequence

2026-12-14 20:18:53–20:30:25 UTC. The pre-integration head `b154a019fab30860fb948369104423c4e611c0a9` is reachable at `gb10-research-v045`. I ran `git rebase --no-update-refs --no-autostash --onto 2f366c8 3b3fc97 main`. Each time Git stopped, I read the incoming file and the two parents, resolved the individual regions and ran `git add -- <resolved paths>` followed by `git -c core.editor=true rebase --continue`. One approval timed out, and I repeated that command after checking the index. [All resolutions](../scripts/00-conflicts.tsv) record 21 regions in seven files and ten source commits. The [impact table](../scripts/00-impact.tsv) lists all 23 intersecting paths, including those resolved by Git. `python3 <ticket>/scripts/00-map.py` verifies order, subjects, absence of merge commits and the ticket tree on both ends. It matched 148 commits to 148 commits and produced [the full SHA map](../scripts/00-map.tsv). The post-replay tip was `9c58a246f85e95060c360514bb46f8bbdbb7964a`. Both `ttmp` trees have object ID `73fd873beab056accba51ddc8b36fc459472c675`. This comparison covers tracked evidence only.

The highest-risk decisions concern logical versus physical extents. Qwen4 verification has a logical vocabulary, a rank-local projection width and a bounded row capacity. The new rank-local path needs the logical IDs even though it never executes the single-GPU gather kernel. Upload the padded list before the rank path copies BF16 rows. Keep upstream’s rank exchange for sampling. Restrict the new sampled speculation policy to a single Spark slot with no tensor-parallel endpoint. Retain the 128-SM threshold on upstream's split projection and keep our row-wise verification separately controlled. For Flint, the dependent-launch annotations belong on the shared route and the kernel's completion path. Take the prefix count from the runner that actually handled the request.

## U04. Build both sides and audit silent merges

Run [01-host.sh](../scripts/01-host.sh) from the workspace root on x86. [First attempt](../scripts/01-host.txt.gz) failed with an unknown `job.is_qwen4` at the new Responses route and a Vulkan-only test in a CPU build. After adapting the parser and that test, [second attempt](../scripts/01-fixed.txt.gz) found a second Vulkan-only test. [Third attempt](../scripts/01-features.txt.gz) using the actual Cargo feature on both test modules passed 103 tests, zero failed and seven explicitly ignored because they need GGUF fixtures. All eight workspace packages named in the script ran with `--locked --no-default-features`. The associated `.rc` files preserve process outcomes. Commit `25b4d54` also supplies the new sampler fields and a common buffered chat text splitter shared with Responses. The streaming entry uses the same reasoning policy.

For Spark stage `git archive <ref> Cargo.toml Cargo.lock README.md crates` into new directories below `/tmp/lunatic-gb10-dev.lxr1jNC4`. Record the ref in `.probe-root`. `old50` is `b154a01`. `merge50` is `9c58a24` overlaid with the five files in `git diff --name-only 9c58a24 25b4d54 -- crates` and then the test-only change to `qsc_parity.rs` below. The overlay explains why the provenance marker alone is insufficient. The two runner scripts hash the affected files and binaries.

At 20:38:52 [02-spark.sh](../scripts/02-spark.sh) built all six CUDA programs in 25.27 s. The test build [failed three times in one file](../scripts/02-spark.txt.gz) with E0425. Three newly added tests still used a removed import and an unconditional pair of target names. The [old test build](../scripts/02-old.txt.gz) passed (24.65 + 5.55 s). I changed the three loops to the same nonempty `cuda::CUBIN_TABLES` traversal as the rest of this test file, preserving symbol checks. One orchestration attempt with an empty wait list produced no log or tmux pane. I started the script directly in tmux. The [rebuild](../scripts/02-targets.txt.gz) at 20:41:21 passed the previously broken test compilation in 4.58 s. Compilation alone does not exercise CUDA. [03-test.sh](../scripts/03-test.sh) is the serialized execution step. [04-release.sh](../scripts/04-release.sh) builds both release variants.

## U05. Verify all four public references

On 2026-12-14 20:38–20:41 UTC, reran GB10-002 `scripts/04-research.py push archive` then `push`. The archive advanced from `e1e827c` to `b154a01`. The latter check read 149 commits, 1,970 blobs and 52 gzip streams for 150,116,352 examined bytes and no pattern matches. Git confirmed [the complete rebased branch](https://github.com/wesen/lunatic-local/tree/gb10-research) at `25b4d54ea963374bacfab718f59bcb21829f900f`. See GB10-002 `scripts/04-final-v045.txt` and `04-v047.txt.gz`.

After changing the base in `03-fork.sh`, the disposable clone in GB10-002 `scripts/03-rebase.txt` yielded 39 code commits at `a23c8acd03e54ace33567a3880b059e7a0d41c3f`. The one-time [publication command](../scripts/00-publish.sh) checked both local and remote v0.4.5 snapshots, verified the new root entries against the research branch and updated only `refs/heads/gb10-spark` with the previous SHA as the explicit lease. The [receipt](../scripts/00-publish.txt) predates completion of the separate research upload. Subsequent updates are ordinary fast forwards. No upstream branch or pull request was changed.

## U06. Check the native binaries and the published state

On 2026-12-14 20:41:51–20:58:48 UTC the two [release builds](../scripts/04-release.txt.gz) took 28.453 and 988.129 s, respectively. The order was `merge50` then `old50`. These are wall times for the six binaries in [04-release.sh](../scripts/04-release.sh). They include the state of each build directory, machine activity, and the compiler cache. They do not measure inference or establish a change in compiler speed. `merge50` includes the test fix at `a0dbbdd`. Both runs used Cargo on the same host. The [native test run](../scripts/03-test.txt.gz) from 20:55:25–20:56:04 overlapped compilation but ended before timing inference. `bash merge50/$D/scripts/03-test.sh merge50` counted 137 passed, zero failed, zero ignored on NVIDIA GB10, compute capability 12.1, driver 580.178.04. The synthetic HF TP=2 test checks two logical ranks on the same device. No second physical GPU participated. The final x86 test transcript `01-features.txt.gz` counted 103 passed and seven ignored without either hardware backend.

At 21:04 UTC the update to the [code branch](https://github.com/wesen/lunatic-local/commit/afc671c49085d634b1c47c68826a634f8e366ac4) had 40 code commits. The [complete record](https://github.com/wesen/lunatic-local/commit/72613cda8cecd1609045e538dcee242ab932d075) had 153 local commits. GB10-002 `scripts/03-qsc.txt` and `scripts/04-inkling.txt` contain the verification receipts. Scanning 2,036 blobs including 66 gzip streams reported no credential pattern matches across 152,473,859 examined bytes. The scan is a safeguard with limited coverage.

## U07. Compare fresh HTTP servers in both orders

At 20:58:49–21:13:08 UTC, from the Spark parent, run `bash merge50/$D/scripts/05-compare.sh compare q4df q4 dense moe flint inkdf ink`. [The complete capture](../scripts/05-compare.txt.gz) retains the request hashes, server and model parameters, first and subsequent event timestamps, response text, reasoning length, joint digest and usage. In the ticket scripts directory run `python3 05-reduce.py 05-compare.txt.gz 05-prefetch.txt >05-early.txt` to reproduce the [full table](../scripts/05-early.txt). GB10-011 supplies `08-serve.sh`, `07-stream.py` and the historical test prompts. The GPU handled one active benchmark server at a time. A separate checkpoint download used the same host. Page faults, compilation, clock state and concurrent host activity remain possible confounders.

Each model ran on old, rebased, rebased and old binaries in that order. Each launch used one slot, temperature zero, a 64-token arithmetic request, a warmup and nine 128-token streams. Each of the nine requested generations reached its cap. Three repeats of code, JSON and prose rotate the order. Use `(completion_tokens − 1)/(last_event − first_event)` in seconds, take the median of the nine requests for each process, then average the two process medians for each binary. The pooled column recomputes a rate from sums across the nine responses within each trial. All rates include reasoning tokens. Check identity over all eleven responses, including warmup. The identity key combines the digest of reasoning plus a NUL byte plus visible content, completion token count, finish reason and reasoning character count. It does not detect two tokenizations of identical text.

| Model and route | Old tok/s | New tok/s | Paired changes in order | Old / new pooled tok/s | Same within old / new |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen4 DFlash 2 | 138.333 | 156.171 | +29.529%, −0.094% | 104.746 / 118.735 | 11 / 11 |
| Qwen4 plain | 58.010 | 58.005 | +0.165%, −0.184% | 58.010 / 57.928 | 11 / 11 |
| Qwen3.5 4B | 71.888 | 72.150 | −0.147%, +0.875% | 71.914 / 72.101 | 11 / 11 |
| Qwen3.6 MoE | 72.399 | 71.013 | −3.361%, −0.416% | 72.316 / 70.946 | 11 / 8 |
| Flint | 111.300 | 112.936 | +1.709%, +1.238% | 111.113 / 112.835 | 11 / 3 |
| Inkling Inco | 100.915 | 94.522 | +1.218%, −13.832% | 89.029 / 86.986 | 11 / 11 |
| Inkling plain | 47.356 | 47.481 | +0.502%, +0.026% | 47.350 / 47.437 | 11 / 11 |

The earliest old Qwen4 DFlash 2 trial reached 121.313. The next three reached 157.135, 155.208 and 155.353. Warm the resident file ranges explicitly in U11 before interpreting the apparent 12.9% increase. The two draft routes do not show a stable effect in both orders. The changes on Qwen3.6 and Flint cannot be accepted as matched-work comparisons. See [the repeatability investigation](../../GB10-052--recover-repeatable-greedy-decode-on-the-rebased-gb10-cuda-moe-paths/reference/02-experiment-log-and-numerical-results.md). Flint spent the entire 128-token budget on internal reasoning in these cases. The MoE arithmetic response contained `408\n</think>\n\n408` on both versions. See [the separate prompt experiment](../../GB10-051--separate-qwen3-reasoning-from-visible-answers-on-the-spark-http-server/reference/02-experiment-log-and-numerical-results.md).

## U08. Test forced Inkling prefetch and validate the Responses client

Run `bash merge50/$D/scripts/05-compare.sh prefetch` after U07. The [direct measurements](../scripts/05-prefetch.txt) keep the same 39-token input, 128 generated tokens, context 32768 and two opposite pairs of run orders per route. Set `INK_L2_PREFETCH` to each bit of `01101001` and `INK_NO_L2_PREFETCH` to its complement before starting each process. Mean plain decode was 46.670 off vs 47.290 on (+1.328%). The first off run at 42.95 dominates that difference. The other three pairs favored off. DFlash 2 with Inco gave 140.950 off vs 138.115 on (−2.011%). No positive effect replicated across the two routes. Retain the existing GB10 default.

At 21:17:39 UTC the [initial API transcript](../scripts/05-responses-initial.txt) records a harness failure. The [first client](../scripts/05-client-initial.py) required every response to have visible text or reasoning. Flint can emit just a delimiter under a one-token cap. [The corrected checker](../scripts/05-client.py) permits an empty output only for that exhausted one-token request with status `incomplete`. It still verifies token accounting, event sequence, concatenated delta content and terminal items. The dense low-effort unpatched response already showed a generated opening tag in the message. Quantify this separately in GB10-051.

## U09. Prompt throughput and forced arithmetic choices

2026-12-14 21:17:39–21:27:25 UTC, Spark parent. Run `bash merge50/$D/scripts/06-prompt.sh dense moe flint q4 precision`. Save the [capture](../scripts/06-prompt.txt.gz) and reduce it with `python3 06-reduce.py 06-prompt.txt.gz >06-summary.txt`. The [result](../scripts/06-summary.txt) checks that each length has both AB and BA trials. Rates below are the average of the two rates per build in tokens per second. PP measures the command's own prompt processing clock. TG follows the specified prompt with 128 ordinary decode steps. Qwen4's `--pp` mode measures prompt only. All data below come from the same GB10. The precision runs overlap the final part of the NInfer model transfer until 21:24:56.

| Family | pp512 before → after | pp4096 before → after | tg128 after pp512 | tg128 after pp4096 |
| --- | ---: | ---: | ---: | ---: |
| Qwen3.5 4B | 4989.70 → 5007.85 | 4887.30 → 4943.75 | 72.135 → 71.945 | 68.695 → 68.925 |
| Qwen3.6 MoE | 3373.25 → 3353.10 | 4166.65 → 4193.90 | 72.010 → 73.495 | 70.480 → 71.095 |
| Flint | 2783.80 → 2654.75 | 4814.45 → 4577.80 | 107.810 → 111.325 | 101.305 → 102.625 |
| Qwen4 35B | 1962.55 → 2749.25 | 3581.00 → 3499.00 | n/a | n/a |

Qwen4 pp512 began at 1215.4, then measured 2725.6, 2772.9 and 2709.7. Report the first measurement without attributing the apparent 40.09% increase to code. At pp4096 both pairs slowed (−1.83%, −2.75% approximately). Flint pp512 and pp4096 fell 4.64% and 4.92% on average. Both signs persisted in both orders at each length. The two MoE decode series need the independent repeatability checks in GB10-052.

For Flint the screen fixes `--chunk 2048`, `--ctx 8192` and one GPU. Each policy gets one `--prefill-parity --prompt-len 512` and a different launch with `--prompt-len 4096 --iters 128`. `--prefill-parity` compares generated tokens after the two prefill computations. An exit-zero check is insufficient to establish exact equality.

| Precision override | Matched positions | pp512 | pp4096 | tg128 |
| --- | ---: | ---: | ---: | ---: |
| Defaults | 9/16 | 2624.5 | 4610.6 | 90.63 |
| `LUNATIC_NO_SM120_NVFP4=1` | 9/16 | 2689.5 | 4263.4 | 104.05 |
| `LUNATIC_NVFP4_DENSE_W4A4=1` | 16/16 | 2689.0 | 4563.4 | 104.74 |
| `LUNATIC_FORCE_SM120_NVFP4_MOE=1` | 16/16 | 2714.1 | 4013.7 | 102.94 |
| Both force settings | 9/16 | 2649.9 | 4307.3 | 105.59 |

These are one-pass observations on an unstable release. Neither agreement on one continuation nor one higher rate justifies changing arithmetic in the shipping path. A repeat with ordered dependencies is necessary. Compare GB10-017 for the earlier arithmetic tests.

## U10. Check the public branches and repeat the long structured request

The 21:31 UTC [code receipt](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-002--fast-single-user-inkling-decoding-on-dgx-spark/scripts/03-chat.txt) verifies 42 projected commits at `103fdcc003343a703c442afbc93267dd2b473ab4`. [The research receipt](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-002--fast-single-user-inkling-decoding-on-dgx-spark/scripts/04-repeats.txt) covers 159 commits at `0c43e1863d1916df536192bd76cd2ff9afa537ac`, 2,118 blobs, 72 compressed streams and 154,036,679 bytes examined. Both are later than the timed builds. For reproducibility keep the exact snapshots in U04 and U06.

On 2026-12-14 at 21:37:18–21:40:46 UTC run `bash merge50/$D/scripts/07-wave.sh old50 merge50` from the Spark experiment parent. The wrapper invokes GB10-029 `06-abba.sh`. Pass the uncompressed [transcript](../scripts/07-wave.txt.gz) to GB10-029 `06-analyze.py`. The [result](../scripts/07-summary.txt) verifies identical request and response digests across four fresh servers. This unstreamed workload generates 8,192 tokens on 150 prompt tokens. The numerator uses 8,191 steps. The clock includes the whole timed request.

| Trial | Source | Tokens/s |
| --- | --- | ---: |
| A1 | old50 | 262.143735 |
| B1 | merge50 | 307.680409 |
| B2 | merge50 | 306.462720 |
| A2 | old50 | 311.344015 |

Means 286.743875 and 307.071564 give +7.089145%. Within-order comparisons give +17.370880% and −1.567814%. These signs disagree. Do not label this a speedup from the rebase. The rebased mean is 22.6637% over the published 250.336 comparison for this one prompt. It is a different population from the mixed 75-request corpus. The four binary SHA-256 values in the transcript collapse to exactly two distinct values as expected.

## U11. Prepare and debug the resident-table control

At 21:43:21–21:43:52 UTC on 2026-12-14, the [first attempt](../scripts/08-failed.txt) used the [old command](../scripts/08-initial.sh) and [client](../scripts/08-initial.py) from `merge50`. The [header probe](../scripts/08-ranges.txt.gz) enumerated 128 E4M3 tensor ranges across the safetensors files. The first live `os.pread` loop covered 20,480,458,752 bytes in 19,362.792127 ms. Its own storage reads were 20,241,428,480 bytes. The client then tried to open `/proc/--with-server-pid/stat`. No inference timing came from this process. The helper on the shared tree used SHA-256 `720ffe26912e5e40f224f807ba72373c564e418fa333f4543bf14dff7c3f5c31`. It predates the PID option introduced in `83371c5`. The host helper is `84482e36d3e0bc2c25c24f44654244b422cc5f3643a66f0e50d4c33662bd4bf8`. Stage that helper and its sibling GB10-011 stream client inside `merge50` and point both the [wrapper](../scripts/08-warm.sh) and [measurement client](../scripts/08-warm.py) there. This leaves older trials and any other pending clients unchanged.

## U12. Recheck Responses transport behavior

2026-12-14 21:53:13–21:54:26 UTC, `bash merge50/$D/scripts/05-compare.sh responses`. The [second trace](../scripts/05-responses.txt) uses `05-client.py`. Run `python3 05-reduce.py 05-compare.txt.gz 05-prefetch.txt 05-responses.txt >05-summary.txt` in the ticket scripts directory. [All nine pairs](../scripts/05-summary.txt) agreed on items, status and usage. With the 64-token arithmetic budget and effort none the Qwen3.5, Flint and Qwen4 pairs used 3, 20 and 3 output tokens. With one token all were incomplete. With low effort and 64 tokens the same families used 64, 22 and 15, respectively. Only the first low-effort pair hit its budget. Identical wire results can share a presentation error. GB10-051 checks actual channel contents.

## U13. Recheck Qwen4 after reading the actual embedding ranges

Run `bash merge50/$D/scripts/08-warm.sh warm` with both GB10-011 helper files from `83371c5` or the checked versions in U11. On 2026-12-14 at 22:00:07–22:03:07 UTC all four servers completed. In the ticket scripts directory run `python3 05-reduce.py 08-warm.txt.gz --partial >08-summary.txt`. The flag accepts a one-model subset. [Each complete pair](../scripts/08-summary.txt) has identical keys on all eleven responses and zero cached prompt tokens on the 1,152 measured output tokens per process. The [trace](../scripts/08-warm.txt.gz) records the counters for the server PID across the eleven requests separately from the reading process. Every pass read exactly 20,480,458,752 logical bytes.

| Build | Reader ms | Reader storage bytes | Server minor | Server major | Server storage bytes | Median tok/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| old50 A1 | 19514.406792 | 20434571264 | 17032 | 333 | 40349696 | 154.196160 |
| merge50 B1 | 6122.474183 | 580886528 | 16775 | 255 | 32043008 | 149.896779 |
| merge50 B2 | 5456.326665 | 451461120 | 17018 | 0 | 0 | 155.908198 |
| old50 A2 | 5211.096944 | 0 | 17025 | 0 | 0 | 154.785146 |

Across the four processes, mean medians 154.490653 → 152.902488 (−1.028000%, pairs −2.788254%, +0.725555%). Pooled stream 117.313058 → 116.867984 (−0.379390%). Wall 111.744161 → 111.412653 (−0.296668%). First event 62.562590 → 62.532471 ms. In the last two processes where the server registered zero major faults and zero storage reads the median contrast is +0.725555%. Pre-reading in another process cannot guarantee zero faults. Neither the earlier +12.9% apparent change nor a meaningful loss is supported by this control.

## U14. Tie the regression to the observed dependency

[The ordering experiment](../../GB10-052--recover-repeatable-greedy-decode-on-the-rebased-gb10-cuda-moe-paths/reference/02-experiment-log-and-numerical-results.md) reached 88/88 agreement with the original serial control using only four added waits, with PDL still enabled in half the processes. [The presentation experiment](../../GB10-051--separate-qwen3-reasoning-from-visible-answers-on-the-spark-http-server/reference/02-experiment-log-and-numerical-results.md) matched 24/24 transport pairs and repaired the MoE arithmetic case. At 22:02 UTC the [review receipt](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-002--fast-single-user-inkling-decoding-on-dgx-spark/scripts/03-ordered.txt) verified 45 code patches through `2c4b7b6cf90eda04540b6b8c34a2fbb591322d43` and the [research receipt](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-002--fast-single-user-inkling-decoding-on-dgx-spark/scripts/04-ordered.txt) verified `57f1566c7f26bc3baf07757f4a4551f9f6e04316` (169 commits, 2,228 blobs, 85 compressed payloads, no pattern hits). Those tips include the later `c5279e1` restoration of the original single-token projection. The integrated branch is newer than either measured binary in U13. GB10-053 owns its qualification.
