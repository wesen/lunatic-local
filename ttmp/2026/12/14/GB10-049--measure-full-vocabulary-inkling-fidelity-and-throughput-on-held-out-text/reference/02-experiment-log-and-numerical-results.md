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
