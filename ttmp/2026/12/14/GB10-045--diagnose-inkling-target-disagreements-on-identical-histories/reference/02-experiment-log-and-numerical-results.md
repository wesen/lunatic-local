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

## I04. Reproduce the toggle on identical raw IDs

The CPU-only second GB10-036 release build left the Spark available from 18:45 until approximately 19:02 UTC. In separate tmux sessions, run `bash repo/$D/scripts/02-pilot.sh ordinary` (18:49:17–18:51:51) and `bash repo/$D/scripts/02-pilot.sh spec` (18:52:41–18:55:53). The pilot checks that it is still in the build window, then extracts the free generation, short probe and initial prompt-scoring portions of the complete client. Ordinary was the initial one-mode version of the pilot. The stored version adds the mode argument and invokes the same existing run name for ordinary. It reproduces the two client workloads. To reproduce outside that specific scheduling window, run the full 02-serve procedure from I03 and retain the matching prefix in its logs. Each arm used a new container from `sha256:c2dc759f5984f69c1e2418c6af7c26eb756f5ed2a8934c768ae1253645d1449e` with Inco INT8 body and INT4 G128 head available. Only the spec arm enables the draft. These observations are for token identity and scores. The concurrent link precludes a performance claim.

Use `python3 04-contrast.py 02-pilot.txt 02-draft.txt >04-pilot.txt` in the scripts directory. The [analyzer](../scripts/04-contrast.py) reuses the native score decoder and checks that the keys align, that the returned log probabilities favor the selected token and that predicted and forced histories have identical indices. It verifies identical outputs with and without score collection separately for each arm. The [ordinary](../scripts/02-pilot.txt) and [speculative](../scripts/02-draft.txt) transcriptions contain the original full raw IDs. Results are in the [reduction](../scripts/04-pilot.txt).

| Prompt | vLLM spec vs archived spec | vLLM plain vs spec | Native vs spec | Native vs plain |
|---|---:|---:|---:|---:|
| Code | 160 | 50 | 50 | 53 |
| Math | 160 | 29 | 4 | 4 |
| Prose | 160 | 43 | 43 | 44 |

A value is the number of identical output IDs before a difference. Adding LP reporting changed zero IDs in either 480-token arm. At code 50 vLLM spec favors 170289 over 174520 by 0.210310 log units. Plain vLLM favors 174520 by 0.043880. On the same prefix our runner favors 174520 by 2.842962. At prose 43 the corresponding IDs are 170289 and 149904. Spec favors the first by 0.070057, plain the second by 0.233774 and our runner the second by 2.343967. An apparent disagreement with vLLM is therefore sensitive to vLLM's own speculation mode. Magnitudes still differ materially after the argmax happens to agree.

On math 4 both vLLM modes favor ` asks` (171960) over ` wants` (159306). The ordinary free run gives −0.451097 and −1.013536. A standalone next-token call with 48 IDs gives −0.612952 and −0.780503. A 49-ID prompt scores the same row at −0.759844 and −0.630993, reversing the ordering. The complete prompt plus archived completion gives −0.504738 and −0.925978. The native margin was 0.127880 for ` wants`. Predictions for one prefix depend on how the forward pass is evaluated. There is no semantic answer difference established by this choice of verb.

Ordinary full-sequence prompt scoring on the 480 archived external rows selects the archive 458 times and the local predictions 432 times. Of the 47 disputed rows, it favors the archived engine on 34, native on 8 and another token on 5. On the 480 native rows, it agrees with native on 424. There were no top ties. This test measures compatibility of numerical paths with a given history. It gives neither a ground truth model nor a correctness score. I05 will test growing next-token queries, with no access to the suffix, separately.

## I05. Capture one live final-row decision per prefix

At 20:38:52–20:43:45 UTC on 2026-12-14, Spark session `gb45-earlier` ran `bash repo/$D/scripts/02-serve.sh ordinary gb45-earlier`. Session `gb45-earlier-spec` followed from 20:43:46–20:47:04 using `spec gb45-earlier-spec`. Both returned zero. Concurrent builds were CPU work. These runs measure choices only. The [ordinary log](../scripts/02-ordinary.txt.gz) and [speculative log](../scripts/02-spec.txt.gz) retain all predictions and available log probabilities. From `scripts` run `python3 04-contrast.py 02-ordinary.txt.gz 02-spec.txt.gz >04-full.txt`.

[The comparison](../scripts/04-full.txt) confirmed that adding log probabilities kept all 480 free IDs in each mode. The speculative outputs reproduced each archived 160-ID sequence. Plain and speculative vLLM agreed through the first 50, 29 and 43 IDs on code, math and prose. With 480 external input prefixes, the ordinary final row agreed with the corresponding prompt row 472 times. With the 480 native prefixes that count fell to 467. Among the 47 original disagreements, the last-row and prompt methods both voted 34 for the archived speculative winner, eight for original native and five for another token. The independently computed [checkpoint scores](../../GB10-046--verify-the-inkling-forward-pass-against-independent-checkpoint-arithmetic/reference/02-experiment-log-and-numerical-results.md) give a different result, 37, six and four. Partial top-two log probabilities do not support a full-distribution conclusion.

The [trace and repair](../../GB10-048--localize-and-repair-the-inkling-native-cuda-arithmetic-discrepancy/reference/02-experiment-log-and-numerical-results.md) followed the disagreement to scaling before query clipping. On the repeated math prefix with index four, the independently calculated winner is 171960. The [fixed-history comparison](../../GB10-048--localize-and-repair-the-inkling-native-cuda-arithmetic-discrepancy/scripts/05-live.txt) shows the corrected default produces that ID. The original code and prose first divergences went the other way. Native and the ordinary vLLM final row both chose the FP32 winner for those.
