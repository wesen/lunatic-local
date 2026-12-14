---
Title: Experiment log and numerical results
Ticket: GB10-045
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
LastUpdated: 2026-12-14T13:32:38.495683775-05:00
WhatFor: ""
WhenToUse: ""
---

## I01. Rebuild the forced histories from the archived vLLM and native runs

As of 2026-12-14 18:33 UTC. `python3 00-fixture.py >00-fixture.txt` in the scripts directory reads GB10-009’s `03-ids.txt` and `07-force.txt` with their digests. It checks all three independently returned prompt counts, the exact external and local generated IDs and the local target evaluated on the external histories. Outputs are [fixed IDs](../scripts/00-fixed.json), a [Rust slice](../scripts/00-ids.rs) and [control summary](../scripts/00-fixture.txt). ID sequences refer to full unparsed model output, including special tokens. They come from three 160-token low-effort prompts, separately from the forty longer benchmark prompts. All answers are greedy, with temperature zero, top-p one and EOS ignored for this fixed-length comparison. In the external checkpoint generation configuration `do_sample=true` and temperature 1 are defaults. The requests explicitly set temperature zero. There is no repetition penalty in that configuration.

The checkpoint is `thinkingmachines/Inkling-2-Mini` revision `ed40e7da625f594fc9c4990f5f66be24873c22d7`. GB10-009 [verified the shard](../../../13/GB10-009--matched-spark-requests-and-independent-vllm-control/scripts/01-inputs.txt) at 19,526,019,168 bytes, SHA-256 `65e60f51aa1284d4fb022584908c315270334d991828bb774af60584523539d1`. It includes quantized experts and dense BF16 tensors. The optional local FP8 conversions are additional to that storage. A native run with them disabled is still running quantized experts. The image, overlays and template identities are in GB10-009. From the archived histories the target matches vLLM at 152, 132 and 149 positions, or 433 of 480. Report agreement rather than labeling either engine correct.

## I02. Factorial experiment on the native target

From the disposable workspace with engine code through `738b1c0`, create an `ink45` tree using GB10-002 `01-tree.sh`. Overlay the GB10 implementation and copy this ticket’s scripts. From the parent launch `bash ink45/$D/scripts/01-build.sh ink45 >gb45-build.log 2>&1` in tmux, saving exit status as `gb45-build.rc`. See [build log](../scripts/01-build.txt). The developer CUDA build succeeded in 23.22 seconds at 18:34:59 UTC, binary `9fc8d7af54001b2a817f68c3b7c73b1d808b7be43c25d015b1b06a91d73d4711`. The injection modifies only the CLI in the isolated tree and restores it after the build. It uses `CudaEngine::prefill` once per history, followed by `step_logits` with the previous **observed** token and absolute position. The first token has a prediction and no exported scores. A three-prompt comparison thus has 480 predictions and 477 scores. Each score records both leading IDs, label rank and natural log probabilities for the prediction, runner-up, forced label and archived local prediction. The unpadded vocabulary has 200,058 entries. The log partition is evaluated with a max shift and FP64 accumulation.

At 18:35:23–18:43:11 UTC, run `bash ink45/$D/scripts/01-runs.sh ink45 gb45-build serial` under tmux. Replace `serial` with `standalone` on an otherwise idle GPU. The serial guard allowed a run during the first CPU-only GB10-036 link and would stop launching new arms before its second link. This timing is unsuitable for speed claims. The [raw log](../scripts/01-factors.txt.gz) was compressed with `gzip -n`. Its one-step probe succeeded before the controls. Both draft-enabled and ordinary runs using mask 15 agreed exactly on all the recorded scores, chosen IDs, and second choices across both histories. No draft prediction was substituted into the fixed histories. The ordinary greedy path also reproduced all 480 local archived choices. One warmup probe is deliberately excluded.

The four binary choices map to bits in the [CLI fixture](../scripts/01-build.sh). Bit 0 controls dense inputs, including the control projections selected by the weight loader. Bit 1 controls MXFP8 attention output weights. Bit 2 controls the output vocabulary projection. Bit 3 controls the key and value cache. The automatic FP8 prefill path is below its 2,048 key threshold at every input size in this panel. Test all sixteen combinations because disabling a single option can change expert routes and modify another option's effect. Run `python3 03-native.py 01-factors.txt.gz >03-native.txt`. The [summary](../scripts/03-native.txt) lists exact counts, ranks, log odds and paired marginal effects.

| Configuration | Agrees with vLLM's recorded target choices | Disagrees | Median log odds on disagreements | Maximum log odds |
|---|---:|---:|---:|---:|
| Fast, mask 15 | 433 | 47 | 0.8308830 | 3.4297562 |
| No optional conversions, mask 0 | 434 | 46 | 0.9602499 | 4.6853867 |
| Highest agreement in this panel, mask 6 | 443 | 37 | 1.1448460 | 3.2697258 |
| Lowest agreement, mask 12 | 432 | 48 | 0.7774076 | 3.4609013 |

On the first code difference at zero-based position 50, the external choice is ID 170289, rank three under our target. The local ID 174520 has log odds 2.842962265, or 17.1665 to one. On prose at 43 the external choice is again 170289, rank six with odds 10.4225 to one. On math at 4 it ranks second at 1.1364 to one. With the conversions disabled, these odds are 11.6705, 31.1898 and 1.1002. The 47 disagreements include 32 runner-up choices and 15 below rank two. A close decision can plausibly explain the math branch. It cannot account for the magnitude of all the disagreements. Agreement or likelihood on a string chosen by the comparison engine cannot identify the more faithful implementation or the better answer.

## I03. Inspect the independent endpoint and prepare the controlled comparison

At 18:35:55 UTC `bash ink45/$D/scripts/02-capabilities.sh` reported the pinned image’s completion API fields, including token ID arrays, `add_special_tokens`, `return_tokens_as_token_ids`, `logprobs` and `prompt_logprobs`. This CPU-only [capability probe](../scripts/02-api.txt) read installed package source, the model configuration and tensor metadata. The first module glob missed a nested directory. GB10-046 locates the full package tree. `python3 02-client.py offline` passed a synthetic token-ID key and shape check. `bash 02-serve.sh ordinary ordinary check` and the analogous `spec` command both generated valid shell and differed only by the speculative configuration and client mode. A staging attempt targeted the primary disposable clone with a helper requiring a secondary-tree sentinel. The check stopped before copying. The normal primary-tree helper subsequently started `gb45-ordinary` and `gb45-spec` after the earlier GB10 GPU jobs.

From the parent run `bash repo/$D/scripts/02-serve.sh ordinary gb45-ordinary` and then `bash repo/$D/scripts/02-serve.sh spec gb45-spec`. The image remains offline, with pinned source overlays and read-only weights. The [client](../scripts/02-client.py) asks for exact free-run IDs before attaching score requests. Its first log-probability probe uses the first observed math disagreement. This separates whether the other implementation reproduced its own history, whether adding log probabilities changes that history and whether the prediction depends on prefill layout. The independent arithmetic and answer controls live in GB10-046 and GB10-047.
