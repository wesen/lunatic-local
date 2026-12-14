---
Title: Experiment log and numerical results
Ticket: GB10-049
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
LastUpdated: 2026-12-14T14:42:04.036170479-05:00
WhatFor: ""
WhenToUse: ""
---

# Held-out distributions and runtime

## P01. Register the panel and scoring rule before evaluating the engines

2026-12-14, 19:44:16–17 UTC. The [freezer](../scripts/00-windows.py) ran inside the pinned, network-disabled ARM image on the Spark. This step only used the CPU. Raw text stays under `scripts/.external`. For the two source files run from the project root with `D` set to this ticket.

```bash
mkdir -p "$D/scripts/.external"
curl -qfsSL https://www.gutenberg.org/files/11/11-0.txt -o "$D/scripts/.external/11-0.txt"
git show 3b3fc97:crates/gguf/src/lib.rs > "$D/scripts/.external/lib.rs"
bash "$D/scripts/00-freeze.sh" > "$D/scripts/00-freeze.txt"
sed -n 's/^IDS //p' "$D/scripts/00-freeze.txt" > "$D/scripts/00-ids.json"
sha256sum "$D/scripts/00-ids.json"
```

Selection is mechanical. Begin [Lewis Carroll's prose](https://www.gutenberg.org/ebooks/11) at the first sentence of chapter one. Begin the [Rust GGUF reader](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/gguf/src/lib.rs) at byte zero. Serialize a deterministic JSONL tool trace with an unsuccessful region lookup, corrected lookup and updates. Freeze the first 512 tokens of each without automatic markers, a prompt size already measured throughout this project. The tokenizer round trip on each entire document was exact. The documents contained 41,440, 3,987 and 1,376 tokens. [Recorded hashes](../scripts/00-freeze.txt) include the source and tokenizer. [Locked IDs](../scripts/00-ids.json) have SHA-256 `7fdf278edca5fbd30ce6e5e230d6c1fa3c53418492b24a42541fd658c8d127d9`. These samples were held out of diagnosis. Nothing in this design establishes absence from model training.

Score each second half as in the [published Diffbot protocol](https://huggingface.co/diffbot/Inkling-2-Mini-DFlash2-DGX-Spark#quality). For zero-based label `j` from 256 through 511 use the prefix ending at `j−1`. This gives 768 conditions. Each model receives identical prior IDs. Compare the GB10-046 BF16-boundary reference, expanded quantized weights without activation quantization, with every combination of the four optional CUDA conversions. The FP32 profile is a sensitivity control. Include the pre-repair masks 15 and 0 to test transfer. The main statistic is mean full-vocabulary forward KL, in nats per scored token, over 200,058 outputs. Compute the normalization and reduction in FP64. Also record the empirical negative log probability of the observed label, top choice, and error by source. Preserve every conditional row and score file hashes.

For vLLM request the twenty highest prompt log probabilities plus the teacher label. Collapse remaining mass into a common tail category on the same reported IDs for every engine. This gives a lower bound and is a different measurement from full KL. If any row has rounded probabilities summing above one, quantify and report the adjustment or use a smaller common support. Do not infer an ordering of full KL from dissimilar supports. The public source used other windows, a different revision and the Transformers reference. Compare the scale of the results only.

Measure speed separately from forced scoring, which copies over 800 kB of logits for every prediction. Include both endpoints and the single most effective conversion to remove from mask 15 by mean BF16-reference KL. Report any source-specific reversals. Prefer the existing default for speed unless an alternative improves both measured throughput and fidelity. A separate high-fidelity recommendation can be slower. A small difference on a few texts will not justify a global policy change.

## P02. Build the two native probes and check storage layout

At 19:46:21–19:47:24, `bash prob49/$D/scripts/02-build.sh prob49` generated the pair of [binaries](../scripts/02-build.txt). Start with an archive of the code at `cd83701` in a disposable `prob49` tree with the marker described in GB10-002. Add the scripts under GB10-045, GB10-046 and GB10-049. To provide the control source from the local repository, run the following, then transfer the three files under `.external/pre` to the same paths in the working copy. The three CUDA digests match the original failing case in GB10-048. All other source files remain fixed.

```bash
for f in crates/cuda/cu/inkling2_{attn.cu,norm_res.cu,common.cuh}
do
    p="$D/scripts/.external/pre/$f"
    mkdir -p "$(dirname "$p")"
    git show "cd83701^:$f" > "$p"
done
```

The shared CLI injector is GB10-045 `01-build.sh`. Each arm opens with `--ctx 32768 --tp 1 --no-draft`. `02-write.rs` performs 255 prefill inputs then `step_logits` at positions 255–510. It writes one little-endian FP32 vector of 200,058 finite logits per target, checking every score against the actual candidate from the runner. Per arm the expected file size is `768 × 200058 × 4 = 614578176` bytes. Original masks 15 and 0 plus all 16 repaired masks require 11,062,407,168 bytes. The two reference matrices bring the total to 12,291,563,520 bytes. Keep them in the remote ticket's ignored `.external/dist` directory. Save all output hashes and per-row numerical results in Git. The program writes separate files for the old and corrected code. The release executable for latency is built separately with `05-release.sh` and only calls `step_m1` inside the forced timed loop.

## P03. Plan the reference, server and reduction checks

The reference [driver](../scripts/01-reference.py) checks the GB10-046 code hash, then selects the three fixed 511-input windows with positions 255–510 for the output. It uses the exact same model calculation through final softcap. The GB10-045 [server query](../scripts/03-client.py) retains the ordinary vLLM settings. I validated the generated launcher with `bash "$D/scripts/03-serve.sh" gb49-serve check` and checked its derived Python client without a server. The command created an intermediate `replay-gb49-serve.sh` under the older ticket. Its contents are generated by the existing script. `03-serve.sh` records the final server command and hashes. The API request uses `prompt_logprobs=20` and raw prompt IDs.

A CPU-only Spark probe found NumPy 1.26.4. A two-row FP32 memmap round trip, indexing and logarithmic reductions returned the expected values. Both local and remote `python3 04-divergence.py` passed an explicit four-outcome distribution, exact self comparison, a grouped lower bound, a rounded probability mass of one and a check that grouping leaves input arrays unchanged. The scalar test allows four FP64 epsilons for four weighted terms. A group of four vocabulary rows uses 6.1 MiB per FP64 array. The active work arrays fit in a 128 MiB scratch allocation excluding input mappings.

If the server returns twenty or twenty-one log probabilities with a represented sum at least one after exponentiation, merge the largest returned category into the omitted group across all candidates for that row. This retains the remaining reported probabilities and an exact positive residual mass. Record the number of such rows. For native and reference vectors, sum the omitted mass directly to avoid loss of significance. Score all engines with the same grouping chosen from the server output. Only the two reference and native arms have full-vocabulary divergence measurements.

Use the following ordered commands in tmux, one GPU consumer at a time. The working directory is the shared scratch parent. `gb49-*` status files hold each exit value. The release compiler runs during untimed scoring. Record quality separately from latency.

```bash
bash prob49/$D/scripts/01-reference.sh bf fp32 >gb49-reference.log 2>&1
bash prob49/$D/scripts/02-native.sh >gb49-native.log 2>&1
bash repo/$D/scripts/03-serve.sh gb49-serve >gb49-serve.log 2>&1
bash prob49/$D/scripts/04-summary.sh >gb49-summary.log 2>&1
bash prob49/$D/scripts/05-release.sh prob49 >gb49-release.log 2>&1
```

## P04. Preserve the permission failure and complete all 20 full distributions

At 19:52:35 UTC, the [first reference call](../scripts/01-initial.txt) passed the device round trip but exited when opening `/out/ref-bf.bin` with `PermissionError: [Errno 13] Permission denied`. The output directory belonged to the invoking user. The isolated image had dropped its capabilities. A short create/write test at 19:53:28 using the directory owner's numeric user and group succeeded. I passed that pair to Docker's `--user` option. All code and model mounts remained read-only. The only writable mount was the named result directory. The order below supersedes the plan in P03.

- [Native](../scripts/02-native.txt.gz) ran from 19:52:38 through 20:02:35. The two versioned binaries, SHA prefixes `b6359e2c` and `78b7a5ac`, each processed 768 histories per configuration. Both masks 15 and 0 ran before and after `cd83701`. The remaining fourteen ran after. Every target had a finite vector with the reported ID at its maximum.
- [Reference](../scripts/01-reference.txt.gz) ran from 20:02:35 through 20:03:56. SHA prefixes `49ae2845` and `a2567a59` identify BF16-boundary and FP32 outputs. Each of the twenty little-endian FP32 files has 614,578,176 bytes. Keep the 12,291,563,520 bytes in `prob49/$D/scripts/.external/dist` on the Spark. Source, IDs, row results and all hashes are versioned here.
- [Ordinary vLLM](../scripts/03-serve.txt.gz) ran from 20:03:57 through 20:06:00. It passed the small prompt query and all input ID checks. There were 761 sets of 20 scores and seven of 21 including the label.
- [Full reduction](../scripts/04-full.txt.gz) ended at 20:06:36, with 35.325 s elapsed. Grouping moved the highest category into the residual for 176 positions under the P03 rule. The maximum reported mass was 1.0000002805207036. No inference speed follows from these logging runs.

## P05. Compare the two precision references, check hashes and select a timing arm

Archive the four logs with `gzip -n`. From this ticket's scripts directory run `python3 04-reduce.py >04-summary.txt`. The [reducer](../scripts/04-reduce.py) validates each mask against the logged kernel options, all 13,824 native argmax IDs, all twenty SHA-256 values against their producers, all prompt labels and all 32,256 paired scores. Every full KL is at least the grouped value on its row, including exact self-comparisons. I verified the Python mean and exponential on the pair 1,3 and on zero before using them. The [summary](../scripts/04-summary.txt) uses natural logarithms and equal weight per label. Below, reference means the BF16-boundary profile.

| Arm | Agreements of 768 | Label perplexity | Full KL | Grouped KL |
|---|---:|---:|---:|---:|
| Pre-fix 15 | 725 | 1.423203 | 0.08588541 | 0.08370694 |
| Pre-fix 0 | 729 | 1.432319 | 0.08560382 | 0.08369882 |
| Corrected 15 | 753 | 1.351890 | 0.01502959 | 0.01444820 |
| Corrected 0 | 756 | 1.338714 | 0.01276303 | 0.01222832 |
| Corrected 14 | 754 | 1.338914 | 0.01205884 | 0.01142104 |
| vLLM prefill | 754 | 1.347104 | pending observation | 0.00918540 |

Full KL fell by 82.5% after the repair with mask 15. Single omissions from mask 15 give means of 0.01205884 (14), 0.01262875 (13), 0.01490504 (11) and 0.01285969 (7). Choose 14, retaining MXFP8 output projection, FP8 unembedding and FP8 KV while disabling FP8 dense input. Mask 14 is also the winner among the single omissions using the FP32 profile. By BF16 source, the best single omission gives 7 for prose, 14 for code and 13 for the tool trace. The average effect of toggling each bit across the eight matching backgrounds changes sign within its range. This is a conditional choice and the same texts were used to select it.

## P06. Plan the graph timing and obtain the complete external distribution

[The release build](../scripts/05-release.txt) took 16m05.430s, finishing at 20:06:52. SHA-256 `8c8f1ef26a8f4f6795ed68e29d61625f6622184a39f15dfb46699100a4aca1ad`. The [timing launcher](../scripts/05-speed.sh) passed `bash -n`. Run `bash prob49/$D/scripts/05-speed.sh 14 >gb49-speed.log 2>&1` after GB10-036. It enumerates all six permutations once to place each arm in each ordinal position twice and balance all ordered transitions within blocks. The [clock](../scripts/05-clock.rs) warms the one-row path on two calls, corresponding to eager warm-up and graph capture in `CudaEngine::step_m1`. Prompt caching is disabled. Time 255 input IDs in prefill, then 256 one-row steps per text. Compare every returned ID with P04.

The P01 measurement leaves unknown mass outside the API response. To remove that limitation I added a follow-up observation. A CPU [package probe](../scripts/06-locate.txt) located the exact vLLM workers in the pinned container. `bash repo/$D/scripts/06-capture.sh gb49-probe check` ran at 20:09:12 and [verified](../scripts/06-probe.txt) both source digests, Python compilation and the derived shell launcher. A two-value NumPy save/load with pickle disabled returned the exact array. The [observation script](../scripts/06-instrument.py) appends helpers to transient copies of the two already installed files. The new mounts are read-only. The first observation is immediately after `logits_fn` in the prompt scorer. The second is before sampling for a request for one generated token. The [client](../scripts/06-client.py) enables one capture at a time on just the three fixtures. Both observations synchronize the worker. Discard their times.

Run `bash repo/$D/scripts/06-capture.sh gb49-capture >gb49-capture.log 2>&1` after GB10-045's early repeats. Preserve the original grouped results, check new prompt scores against the uninstrumented HTTP log, and verify positions, labels and last-row top choices before comparing distributions. The external one-token calls use growing prompts and may reuse prefix blocks. They do not have identical scheduling to a native one-row decode.

## P07. Measure the cost of each precision choice

Session `gb49-speed`, 20:29:30–20:38:52 UTC on 2026-12-14. Ran `bash prob49/$D/scripts/05-speed.sh 14` from the Spark parent and reduced [the transcript](../scripts/05-speed.txt.gz) with `python3 05-reduce.py >05-summary.txt`. The [reducer](../scripts/05-reduce.py) checks each of six possible process orders exactly once, the four flags per process, three source names per order and 256 warmed graph predictions per source. [All 13,824 IDs](../scripts/05-summary.txt) matched eager export. Average the rates by total tokens divided by total time and separately compute the mean and sample standard deviation of paired relative changes over the six orders. Each prefill consumes 255 IDs, each step loop consumes 256 IDs. The wait for each next token is timed, along with the host loop. There is no draft.

| Mask | Pooled prefill tok/s | Pooled steps/s | Mean paired step change | SD in points |
|---|---:|---:|---:|---:|
| 15 | 1315.786242 | 46.771783 | reference | 0 |
| 14 | 1154.618836 | 36.743161 | −21.440067% | 0.445271 |
| 0 | 1126.033379 | 31.340464 | −32.990695% | 0.320651 |

The smallest measured cost for removing dense-input conversion was 20.789296% over a block. A modest distribution improvement on this panel does not justify silently changing the production default. The next experiment obtains full logits on identical histories using two worker locations. The local reduction probe `python3 07-score.py` passed the explicit four-event KL, identity, mass rounding, grouping and buffer checks.

## P08. Observe both vLLM worker paths and repeat the full-support comparison

At 20:47:04–20:51:19 UTC on 2026-12-14, `bash repo/$D/scripts/06-capture.sh gb49-capture` used the same image and model as P05. [The transcript](../scripts/06-capture.txt.gz) has the script hashes, all returned top scores, and the SHA-256 of both arrays. The [observer](../scripts/06-instrument.py) installs a read-only file in place of each of two hash-checked Python modules within this one container, recording only the marked intervals. The three prompt tensors were 512 × 200,058, and 768 last rows were 1 × 200,058. The raw NumPy streams are 1,229,169,840 and 614,882,304 bytes, retained on the Spark in `repo/$D/scripts/.external/gb49-capture/{prefill,last}.bin`. The model and multi-gigabyte scratch matrices stay outside Git. The scripts, immutable image ID, array hashes, frozen IDs, predicted IDs, per-token scores and full reductions are in Git.

At 20:51:19–20:51:26, `bash repo/$D/scripts/07-score.sh` verified every token offset, position, vocabulary size and returned winner using [07-score.py](../scripts/07-score.py). The [score trace](../scripts/07-score.txt.gz) records all 3,072 rows. All 768 prompt dictionaries exactly matched the unmodified server run, and both call sites reproduced all API top choices from their respective full logits. Maximum absolute errors of the FP64 log-softmax against the returned log probabilities were 0.000003128734 and 0.000002507355. No arbitrary cutoff was applied.

From `scripts` run `python3 07-reduce.py >07-summary.txt` to [join the two experiments](../scripts/07-summary.txt). For every common history and reference the join verifies the reference winner and label loss agree exactly. Worker prompt scoring and final-row scoring agreed on 757 of 768 winners. Full-vocabulary results follow.

| Arm | Top-1 vs BF | Mean KL vs BF | Top-1 vs FP32 | Mean KL vs FP32 | Teacher NLL |
|---|---:|---:|---:|---:|---:|
| vLLM prompt | 754 | 0.009819299 | 754 | 0.010907104 | 0.297957122 |
| vLLM last row | 759 | 0.011356935 | 757 | 0.011957902 | 0.294298998 |
| Native default | 753 | 0.015029588 | 755 | 0.015236437 | 0.301503261 |
| Native 14 | 754 | 0.012058837 | 758 | 0.012231311 | 0.291858675 |
| Native 12 | 756 | 0.011576101 | 756 | 0.011679637 | 0.291906443 |
| Native 0 | 756 | 0.012763034 | 752 | 0.014246671 | 0.291709423 |

By the primary metric the external worker won overall. The native default led on code at 0.005890653 versus 0.008946649 for the last row, lost on prose at 0.031643658 versus 0.021108883 and lost on tool JSONL at 0.007554452 versus 0.004015274. The best pooled native condition, 12, differed from the last row by +1.93% under BF and −2.33% under FP32. This is an exploratory selection on three texts. It cannot decide overall answer quality. To quantify the cost of this exploratory point, allowed 12 as an extra input to the P07 scripts and reproduced `05-summary.txt` byte-for-byte with the original arm before scheduling the extra timing.

## P09. Time the exploratory mask and verify the graph predictions

2026-12-14 21:27:34–21:37:17 UTC. Run `bash prob49/$D/scripts/05-speed.sh 12` on the Spark from the GB10-002 parent. This reused the release timing binary `8c8f1ef26a8f4f6795ed68e29d61625f6622184a39f15dfb46699100a4aca1ad` from P07 and fixed text windows. Transfer the [completed run](../scripts/08-best.txt.gz) to scripts, preserving the original bytes with `gzip -n`. From the same directory `python3 05-reduce.py 08-best.txt.gz 12 >08-summary.txt` checks all six order permutations, three sources, four flag bits and every one of the 4,608 predictions per condition against the uninstrumented runner's saved winners. [The full output](../scripts/08-summary.txt) contains the individual per-block rates. All 13,824 predicted IDs match.

| Mask | Pooled prefill tokens/s | Pooled steps/s | Mean paired step change | Sample SD in points |
| ---: | ---: | ---: | ---: | ---: |
| 15 | 1330.220215 | 47.665742 | Reference | 0 |
| 12 | 1152.782762 | 34.432724 | −27.752267% | 0.815242 |
| 0 | 1140.180876 | 31.907274 | −33.052572% | 0.603922 |

Every comparison for 12 vs 15 fell between −29.142411 and −27.015680 percent. This is the result of a post-selection experiment. P07 remains the registered single-omission comparison. No configuration measured here dominates the default on both throughput and mean primary divergence. Keep mask 15 as the production default. For numerical inspection the choice of reference can reverse the ranking of mask 12 against the last-row vLLM path. Neither reference is an answer oracle.

For the report, `MPLCONFIGDIR=/tmp/gb10-mpl python3 09-figure.py` reads the two timing reductions and P08. The [figure](../scripts/gb10-049-precision.png) averages equal work across panels via the harmonic mean of pooled rates at masks 15 and 0. The paired percentages always use within-panel controls. Inspection verified the axis labels, legend, tick marks, source order and right-hand labels.
