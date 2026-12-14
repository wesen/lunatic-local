---
Title: Experiment log and numerical results
Ticket: GB10-014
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
LastUpdated: 2026-12-13T22:02:38.10237143-05:00
WhatFor: ""
WhenToUse: ""
---

# Dense Qwen output selection

All times UTC 2026-12-14. Reuse the Spark working directory and pinned file listed in GB10-011 M01. The model is `weights/dense/Qwen3.5-4B-Q4_K_M.gguf`. It has SHA-256 `00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4` and a retained sibling `.qsc` from GB10-013.

## H01 · 03:05:50–03:05:52 · Confirm the source and reproduce the load failure

Stage only the changed `crates/cuda/tests/tp2_qwen35_parity.rs` against the original 0a595a0 tree called `compact`. Place this ticket under that tree. Run `bash compact/ttmp/2026/12/13/GB10-014--tied-qwen-output-projections-on-cuda/scripts/00-probe.sh compact` in the parent. The wrapper stages [00-inspect.rs](../scripts/00-inspect.rs) as a temporary integration test and returns it to the ticket. This probes `Gguf::open`, `Sidecar::needs_rebuild`, `Qwen35Config::from_gguf` and `output_weight_name` on the real model before using them in the test. It reports the expected layout and a fresh sidecar. See [initial run](../scripts/00-before.txt).

| Tensor | GGUF dimensions | GGML type | Bytes | QSC |
|---|---|---:|---:|---|
| token_embd.weight | [2560, 248320] | 14 | 521,472,000 | Q6K |
| output.weight | absent | | | absent |
| output_norm.weight | [2560] | 0 | 10,240 | F32 |

The CPU config chooses `token_embd.weight`. The existing synthetic separate-head test passes, while the new quantized tied test fails with `missing .qsc tensor output.weight` in the CUDA loader. The script exits after this failure as intended. Compare the GB10-013 seven failing real invocations and the successful independent llama.cpp load.

## H02 · 03:08:52–03:09:15 · Select from the source layout and validate

Overlay `crates/cuda/src/qwen35.rs` on the H01 tree. Run `bash compact/ttmp/2026/12/13/GB10-014--tied-qwen-output-projections-on-cuda/scripts/01-dense.sh compact`. [Complete output](../scripts/01-dense.txt) includes source, model metadata, tests, binary digests and the exact generated IDs on a short input. The one-device TP2 simulation follows the repository's existing test route. Physical dual-device communication is unmeasured.

The inspection repeated unchanged. Both synthetic cases passed. Each executed the CPU oracle comparison to TP1, TP1 to simulated TP2, exact greedy output with and without the MTP head, prefix restoration and recovery after early cancellation. The pre-existing logit checks remain cosine above 0.999 and maximum absolute difference below 0.1 for CPU vs TP1 and cosine above 0.9995 with the same absolute bound for TP1 vs TP2. We introduced no new tolerance.

On the GB10 with 8,192 context, TP1 and no draft, `perf_qwen35` selected chunk 1,024 and FP16 KV. The first 19-token question generated an answer beginning with Paris at 71.64 tokens/s over 32 requested outputs. A second-turn prefix retained 1,043/1,063 tokens. The 16 outputs matched fresh evaluation. Its prefill cost changed from 242.1 to 38.0 ms. The timed region is prompt processing, despite the harness also printing “TTFT”. The 3,961-token retrieval returned `AMBER-QUARTZ-94812` followed by the end marker. Prompt processing was 4,850.7 tokens/s. All these measurements used the development build and serve as functional checks. GB10-013 contains the release comparison.
