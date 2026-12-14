---
Title: Experiment log and numerical results
Ticket: GB10-017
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
LastUpdated: 2026-12-13T22:26:06.314819109-05:00
WhatFor: ""
WhenToUse: ""
---

# Flint v1.1 NVFP4 on one GB10

The times below are UTC on 2026-12-14. F01–04 are reconstructed from the original time-stamped logs. The service has a single active slot in this experiment. Preserve the .qsc sidecar on the machine. The pinned checkpoint is [ggml-org/Flint-v1.1-GGUF at 1b02bc87](https://huggingface.co/ggml-org/Flint-v1.1-GGUF/tree/1b02bc87634fcb7d93250afdd9f4303f7aa118c8), `Flint-v1.1-NVFP4.gguf`, 22,624,090,944 bytes, SHA-256 `f4a6e31e25ceb96a9b774d3981242e9fc702cb85003290d355cc917e94ed8529`. Use the Spark parent of the trees described in [GB10-011](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/reference/02-experiment-log-and-numerical-results.md). Run the GPU consumers one at a time in tmux.

## F01 · 03:34:33–03:37:52 · Load, evaluate and exercise the prefix

Run [00-baseline.sh](../scripts/00-baseline.sh) with `multi`. Its [output](../scripts/00-baseline.txt) includes the initial `info` calculation for 8,192 positions. There are 49 attention blocks and zero linear attention blocks, hidden width 2,048. The general estimator prints all 49 as full attention. Flint's actual kernels support both sliding and global attention. Weights 21.33 GiB, KV 0.14, state 0.03 and fixed 0.29, total 21.79 GiB. The 1,264-tensor sidecar was built in 67.0 seconds and occupies 22,621,077,504 bytes. The initial process loaded in 86.59 s. The measured CUDA path uses TP1, chunk 2,048, NVFP4 and Q8_0 KV. `perf_flint` SHA-256 begins `e3744383` and the service begins `5cc6c909`.

The direct 512-token stepped versus grouped prompt check returned 9/16 matching generated positions. The CLI prints this value and returns success regardless of how many match. The separate prefix check on 1,052 tokens restored 1,036. Fresh prefill took 291.5 ms, restored prefill 55.6 ms, agreement 16/16. The 3,945-token retrieval reported 4,495.4 prompt and 94.45 generated tokens/s. The passphrase occurred in the output followed by additional control text. The harness's substring check passed. This fails a strict whole-answer contract.

## F02 · 03:37:52–03:38:25 · Direct llama.cpp control

Use [01-llama.sh](../scripts/01-llama.sh) with the same file and the existing reference build `afe77e18`, offline with flash attention enabled. Collect [01-llama.txt](../scripts/01-llama.txt). From scripts, run GB10-011 `10-direct.py 00-baseline.txt 01-llama.txt >01-summary.txt`. [Summary](../scripts/01-summary.txt). The native runs use lengths 512, 4096, 4096, 512 with 128 outputs following each prompt. The other program times prompt processing and 128 outputs separately. Each reference test has five repetitions.

| Measurement | Native observations, tokens/s | Native median | llama.cpp mean ± SD | llama.cpp median |
|---|---|---:|---:|---:|
| pp512 | 2,594.9 and 2,609.4 | 2,602.15 | 2,501.817 ± 69.566 | 2,532.36 |
| pp4096 | 4,717.5 and 4,749.5 | 4,733.50 | 2,393.493 ± 45.165 | 2,405.50 |
| tg128 after 512 | 104.65 and 107.40 | 106.025 | — | — |
| tg128 after 4096 | 101.32 and 103.10 | 102.210 | — | — |
| tg128 alone | — | — | 103.697 ± 0.465 | 103.762 |

## F03 · 03:38:26–03:39:20 · Same client, different response format

Run GB10-011 `08-serve.sh multi/target/release flint plain 8192 1 single features long` and substitute `llama` for `plain` in the second process. Capture [02-local.txt](../scripts/02-local.txt) and [02-llama-http.txt](../scripts/02-llama-http.txt). GB10-011 `09-reduce.py 02-local.txt 02-llama-http.txt >02-summary.txt` reproduces [the original analysis](../scripts/02-summary.txt). Three prompts rotate over nine 128-token generations. The two clients use the same request histories and prompt lengths in the short suite. No pair of short response digests agrees. Their rates include reasoning and should not be presented as final-answer token rates.

| Server | Code | Structured | Prose | Median of nine | Whole tokens/s | First event ms |
|---|---:|---:|---:|---:|---:|---:|
| Native | 115.408103 | 116.100913 | 115.926923 | 115.926923 | 109.189715 | 79.695704 |
| llama.cpp | 101.083605 | 102.153695 | 101.890715 | 101.707776 | 95.679382 | 90.644422 |

A 13.98 percent higher median on the native path is an observation on these generated streams. Native output contains inline reasoning. The comparison runtime separates it. The first document answer had a cap of 32 tokens. The original client printed RETRIEVAL True because the digits appeared within an unfinished reasoning segment. The current client requires a stop and the exact answer. The saved reducer echoes the historical flag. Use F05 to interpret it. A follow-up using the incomplete answer has a different history between runtimes.

## F04 · 05:07:24–05:08:37 · Give reasoning enough space and hold history fixed

Run GB10-011 `08-serve.sh routed/target/release flint plain 16384 1 --client repo/ttmp/2026/12/13/GB10-017--flint-v1-1-nvfp4-inference-on-dgx-spark/scripts/03-complete.py` and repeat with `llama`. This newer release includes the common QSC expert scratch refactor. The [client](../scripts/03-complete.py) uses the repository's recommended 1,024-token reasoning budget and supplies the extracted final answer to the next turn. It records exact literal output and a diagnostic parsed result separately. All six stop naturally. [Native](../scripts/03-local.txt) and [llama.cpp](../scripts/03-llama.txt) logs.

| Case | Expected | Native tokens | Separate reasoning chars | llama.cpp tokens | Separate reasoning chars |
|---|---|---:|---:|---:|---:|
| Arithmetic | 408 | 20 | 0 | 21 | 57 |
| Document | 485217 | 44 | 0 | 41 | 145 |
| Reverse | 712584 | 47 | 0 | 49 | 178 |

## F05 · 16:29–16:30 · Recheck output contracts

Run `python3 04-outcomes.py >04-outcomes.txt`. [Code](../scripts/04-outcomes.py), [results](../scripts/04-outcomes.txt). For a reply starting with the opening reasoning tag require its closing tag and a stop before comparing the trimmed suffix. Compare the entire literal content separately. The fixture JSON requires count 37 and zone eu. With 32 outputs neither service passed the first document question. With 1,024 slots in the generation budget all three histories matched across services. Each gave the correct final answer after parsing but only llama.cpp returned the three literal answers directly. The [model authors' service notes](https://huggingface.co/RecursiveSI/flint-v1.1/blob/main/sglang/README.md) describe optional model-generated reasoning, a separate reasoning field on chat and raw text on the completions interface. A [public Spark test](https://cyberq.tw/2026/12/10/real-world-testing-with-flint-11-and-dgx/) reports 97 tokens/s for one stream and 228 in aggregate across four on SGLang NVFP4. The server settings and input histories differ from F03.

## F06 · 16:31–16:32 · Prepare an aligned numerical probe

First run the unmodified `sampled` release to compare `--prefill-parity` after the scratch refactor. Then run [05-align.sh](../scripts/05-align.sh) with argument `pool32` in the Spark parent, after copying [05-align.rs](../scripts/05-align.rs) to the same directory in that tree. The script includes the release control. It compiles an isolated development probe and restores the original CLI source. It was queued as `gb17-align` after the other runs. The local Rust syntax check of the injected source passed with rustfmt 1.90. A small Rust selection probe compiled using metadata sent to stdout. Writing directly to /dev/null with rustc -o failed with device busy. The redirection variant succeeded.

The original input is the pp512 repeated sentence. Save all 16 next IDs and logit rows after 512 single steps. Compare grouped evaluation, two equal pieces, a one-row tail and individual one-row prefills using those original IDs as continuation inputs. Replay single steps at the end. Also collect a freely decoded grouped trajectory. Repeat with graph capture disabled. Each forced row reports actual and reference IDs, cosine, relative L2 error, maximum absolute error, differing values, reference logit minus current winner and five leading token scores. Use the accepted output length and exact ID differences. No numerical tolerance is introduced.

## F07 · 17:42 UTC · Distinguish score changes from a diverged history

The [reducer](../scripts/06-compare.py) expects `python3 06-compare.py 05-align.txt`. For each configuration it checks the 16-step reference, all five forced continuations, the terminal repeat and both free continuations. Report separate cosine, relative and maximum differences along the same history. For each changed winner retain the gap from the stepped logits and the margin over that candidate under grouped evaluation. If a free continuation diverges, count its common prefix rather than interpreting later text as observations at a shared input. The host probe for `common` returned 2 for [1,1] and [1,1], 1 for [4,3] and [4,5], and 0 for [0,1] and [1,0]. No numerical tolerance is assigned to the model by this test.

## F08 · 18:00:00–18:02:41 UTC · Isolate the first changed decision

[Raw replay](../scripts/05-align.txt), SHA-256 `c1e574a79da4a37140f1b6d2c7d3049569860c37ef32d96fc018c9c8fb93aa24`, 239 lines. GB10 job `gb17-align` exited 0 at 18:01:58. Run `python3 06-compare.py 05-align.txt >06-summary.txt` from `scripts` to regenerate the [full table](../scripts/06-summary.txt). The release still showed 9/16 at 1,835.0 pp512 tokens/s. In the development diagnostic there are 16 rows with 150,144 logits each. Graph and eager agree on reported decisions and numerical summaries. The terminal single-step rerun reproduces every score. Single-row prefill through the public method also reproduces all scores.

| Graph enabled | Prompt seconds | Changed scores / 2,402,304 | Worst cosine | Median relative L2 | Largest absolute change | Changed argmax index |
|---|---:|---:|---:|---:|---:|---:|
| One group of 512 | 0.200062402 | 2,402,302 | 0.9959289209 | 0.03366116645 | 14.42651749 | 9 |
| Two groups of 256 | 0.300644108 | 2,402,302 | 0.9959289209 | 0.03366116645 | 14.42651749 | 9 |
| 511 plus 1 | 0.207258142 | 2,402,303 | 0.9961975177 | 0.0351986238 | 16.06409073 | 9 |
| Individual prefill | 4.960384891 | 0 | 1 | 0 | 0 | None |
| Individual steps repeated | 4.568090102 | 0 | 1 | 0 | 0 | None |

At zero-based row 9 the stepped choice is 1688 at −7.7118163, with the second score −9.485104 and token 5552 only fifth at −10.679405. Grouped prefill chooses 5552 by 11.12594986 over 1688. This is a substantial score difference. All other choices agree on identical prior tokens. The 9/16 free-run count describes histories that diverged after this decision. It does not measure seven independent decisions on the same input. No conclusion about which result is preferable follows from agreement with a separately quantized route.

## F09 · 18:04–18:06 UTC · Separate NVFP4 matrix operations

The stock branches in `crates/cuda/src/qsc_cuda.rs` can use BF16 input tensor-core multiplication on grouped NVFP4 layers while the one-token kernels read Q8. [07-policies.py](../scripts/07-policies.py) uses the existing integer tensor-core kernels in `qsc_gemm_imma.cu` in place of the NVFP4 floating-point tensor-core selections. Test the ordinary build, dense projections only, routed experts only and both. Preserve scalar weights and all attention code. The probe checks 2, 4, 8, 9, 16, 64 and 512 rows per chunk. These span the small-row dispatches through 4 and 8, the first general dispatch at 9, the first possible BF16 tile at 16, the 64-row integer tile and the original full prompt. Repeat the single-row reference at the end.

A temporary local tree under this ticket generated the four source pairs. Rustfmt 1.90.0 parsed all eight. `bash -n` passed. [08-reduce.py](../scripts/08-reduce.py) on `05-align.txt` reproduced F08, including the index and maximum error in the [probe](../scripts/08-probe.txt). From the Spark parent, `bash pool32/ttmp/2026/12/13/GB10-017--flint-v1-1-nvfp4-inference-on-dgx-spark/scripts/07-policies.sh pool32` tests each in order, queued in tmux as `gb17-policy`. The original sources are restored by the shell exit handler. Collect `07-policies.txt` and run `python3 08-reduce.py 07-policies.txt >08-summary.txt`. A matching winner on one question is insufficient to select a production quantization rule.

## F10 · 22:06:09–22:09:22 UTC · Run all four prefill dispatches

[Source hashes and raw results](../scripts/07-policies.txt) came from the F09 procedure on the isolated pre-rebase tree. [The full reduction](../scripts/08-summary.txt) holds a stepped token history fixed and also generates freely from each prefill. These are individual development-profile timings, with one 512-token prompt and 16 decisions. The comparison varies which NVFP4 paths leave the half-precision matrix implementation and use the existing integer implementation.

| Integer path | Free common prefix | Fixed history changed rows | Minimum cosine | Median relative difference | Max absolute difference | 512 prefill ms |
|---|---:|---|---:|---:|---:|---:|
| None | 9 | 9 | 0.9959289209 | 0.03366116645 | 14.42651749 | 193.78075 |
| Dense | 9 | 9 | 0.9966215582 | 0.03159197525 | 14.22686386 | 202.57891 |
| Experts | 9 | 9 | 0.9956713554 | 0.02547305415 | 18.74472046 | 221.23893 |
| Both | 5 | 5, 9 | 0.9959319606 | 0.02247666635 | 15.16784286 | 228.18274 |

The combined change lowers the median relative error by approximately one third at the cost of an extra winner change and 34.40199 ms of prefill. Keep all four measurements as diagnostic results. None recovers the desired 16/16. Row 9 remains different in all four. This test measures prefill partition sensitivity. GB10-052 separately repeats exactly the same launch configuration on the rebased build and isolates ordering of dependent operations. A deterministic arithmetic difference and an intermittent launch-order bug require distinct tests.
