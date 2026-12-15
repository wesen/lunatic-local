---
Title: Experiment log and numerical results
Ticket: GB10-061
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
LastUpdated: 2026-12-14T20:14:58.344223193-05:00
WhatFor: ""
WhenToUse: ""
---

## C01. Trace the five serving paths before changing code

Baseline c7f0b78. GB10-053 V08 showed zero reuse on 9,534 identical tokens. The v0.4.8 code at 9ce565e resets both native Qwen4 variants in CudaGraph::chat_stream. GGUF Qwen3.5 and routed Qwen3.6 use Qwen35Cuda::restore_prefix_or_reset, Flint restores its sliding window and Inkling copies local state into a host snapshot at a complete chunk. The native target has recurrent state in addition to KV. The native activation buffers, rolling draft windows and exact input token IDs determine which prefix can be reused. The existing one-slot Spark profile selects a 4,096-row native chunk.

At 01:16:18 UTC started `bash repo/ttmp/2026/12/14/GB10-061--reuse-native-qwen4-cuda-prompt-state-and-verify-all-spark-chat-profiles/scripts/01-run.sh final53/target/release/lunatic-local active dense moe flint inkling` in gb61-base. Use the live endpoint only for the Qwen4 baseline. The remaining tests bind port 18677 on loopback and finish one model before the next. The client records the time from before POST to the first nonempty SSE delta including reasoning. It retains the complete text as a digest only. Compare repeated and appended histories, an unrelated request, the cold appended history and a late edit. Check both decision routes with the same question.

## C02. Choose safe replay boundaries

Test exact replays and extensions separately. A complete prompt can reuse its final hidden row and run the requested sampling algorithm afresh. For a different prompt reuse the last identical complete prefill chunk to keep matrix shapes unchanged. Do not keep outputs or use a text similarity match. Save only overwritten state on the device. KV rows and completed sparse pools are append-only. Invalidate any later snapshot before overwriting rows. Handle explicit shared scoring prefixes separately because scoring does not need a drafter. A full second KV copy would grow with the context capacity. A single snapshot at the very end of a prompt would lose hits when the assistant generation marker changes.

## C03. Compare first candidate with baseline

See scripts/01-base.txt, 02-failed.txt, 03-candidate.txt and 04-build2.txt. Run 02-build.sh from the remote experiment root with the listed source paths mirrored under scripts/.external. The original build omitted the extra integration test. During the five-profile matrix cuDevicePrimaryCtxRetain failed on the GQA test with CUDA_ERROR_OUT_OF_MEMORY. The second build ran all twelve library tests successfully. The original server stayed up throughout. The candidate ran over loopback. These single trials include transport and CPU costs.

| Profile | baseline repeated tokens | repeated ms | appended tokens reused | appended ms |
|---|---:|---:|---:|---:|
| q4 | 0 | 2765.458 | 0 | 2808.760 |
| dense | 9216 | 170.470 | 9216 | 175.813 |
| moe | 9216 | 237.617 | 9216 | 256.249 |
| flint | 0 | 1798.083 | 7220 | 83.175 |
| inkling | 6144 | 587.093 | 6144 | 597.046 |

The first native build reused 9534 in 37.742 ms and 8192 in 514.151 ms, with 2817.031 ms on the cold appended control. Reject it. SystemOne's refund score was 0.992361 versus 0.999968 before. The second build added a synthetic HF test with 65 tokens at chunk size 64, a one-token tail after the boundary. The greedy output matched but scoring after priming 64 tokens changed the first logit from -7.2170115 to -7.215619. Investigate both chunk grouping and the lifetime of host staging during repeated prefill. Preserve equality as the test criterion.

## C04. Control preceding work

For 05-build3.txt I restricted explicit priming to complete chunks, added exact scoring replays, and fenced the mapped PLE staging rows before reuse. This fixture has no PLE table. The repeated scoring pass passed but the partial replay still disagreed. For 06-build4.txt I synchronized every chunk and inserted a second cold pass after reset. That cold pass reproduced the same discrepancy. Thus a difference between a cold pass immediately following chat and one following scoring is insufficient to diagnose a bad restore. I removed the unconditional fence. The origin of this cold variation is unresolved. 07-flint.txt shows the intermediate Flint repeat at 361.442 ms and append at 89.608 ms.

Run 02-build.sh with 159392efdc2f9d110ce442d092974adda6bf95f7 over the c7f0b78 tree. Verify the first four lines of 08-build5.txt with sha256sum -c from repository root. All four matched, 12 library tests passed, and native_prompt_restore passed. The synthetic maximum absolute difference between the two cold histories was 0.0028719902. Exact repeat matched its originating prefill. A separate 64+1 replay matched every logit of a reset pass following scoring. No tolerance applied.

Run 01-run.sh cache61/target/release/lunatic-local q4 dense moe flint inkling in the same workspace. Verify SHA256 85e8575b693a0f9d527b793503798f34d0ef8e8220415c9001211a0d8a41e47c. The native repeat was 19.901 ms, appended turn 489.371 ms and cold append 2943.414 ms. SystemOne returned 0.999968 and 0.000007 again. The isolated server coexisted with the production instance, so use the post-install run to assess actual interactive latency.

## C05. Compare the final replay and install

The matrix ran 01:25:19–01:29:09 UTC on December 15. See scripts/09-verify.txt and the table in the analysis. From scripts run `python3 09-check.py 09-verify.txt`. All five showed unchanged hashes and decision answers compared with baseline. All repeated and extended prompts reused tokens, all unrelated prompts missed. The edit differed in each profile. These tests use a single short arithmetic answer and one late edit per model. The test does not evaluate how often real agent prompts preserve a prefix.

At 01:29:11 UTC scripts/10-install.sh began switching the active service after checking for open connections, the active q4 model, the old revision and the release digest. Arguments were 159392efdc2f9d110ce442d092974adda6bf95f7 and 85e8575b693a0f9d527b793503798f34d0ef8e8220415c9001211a0d8a41e47c. The installation keeps a backup with the old revision as a suffix. The launcher retains the LAN address, port, context, reasoning default and draft directory.

## C06. Post-restart replay

10-deploy.txt reports readiness at 01:30:03 UTC. PID 981829 in lunatic-chat serves 159392e. From the workstation curl -qfsS --max-time 6 http://192.168.0.93:18672/v1/models returned q4 with 32768 context, chat, decisions and systemone. Timings below were taken locally on the server through its LAN address.

Run 11-live.sh from the experiment root. Check `python3 09-check.py 11-live.txt live`. No changed hashes or decision answers. Cold 4298.106 ms, repeated 14.468 ms (9534/9534), follow-up 491.253 ms (8192/9554), forced cold follow-up 2810.088 ms, late edit 485.252 ms. The 80-token predicate score stayed 0.99767 when the hit went from zero to 80. A 31-token writing prompt returned the same 17-token response at seed 31 cold and warm and a different 18-token response at seed 72 on a full hit. See 11-live.txt for usage and text.
