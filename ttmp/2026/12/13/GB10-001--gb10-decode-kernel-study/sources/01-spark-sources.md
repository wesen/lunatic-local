---
Title: DGX Spark source notes
Ticket: GB10-001
Status: active
Topics: [architecture, intern-guide]
DocType: reference
Intent: long-term
Summary: "Primary hardware documentation and authors’ benchmark procedures, checked 2026-12-13."
LastUpdated: 2026-12-13T18:52:00-05:00
---

# External evidence and its limits

These notes preserve the relevant observations in condensed form. All hardware runs in the [logbook](../reference/02-experiment-logbook-and-numerical-results.md) were ours. We did not run the competing engines. Live benchmark pages may change.

## Device

The [NVIDIA DGX Spark hardware overview](https://docs.nvidia.com/dgx/dgx-spark/hardware.html) specifies 128 GB shared LPDDR5x, a 256-bit bus and a 273 GB/s bandwidth rating. The headline FP4 figure assumes sparsity. Use the device probe and streaming control for this machine's limits. The memory figure in the CLI is a global driver reading.

## Most closely matched workload

The [sxuff procedure at 8a4ed98](https://github.com/sxuff/inkling-2-mini-spark/blob/8a4ed98b6b6d8e493adb569640194b4a36c5c4a2/scripts/bench.py) defines its prompts at lines 22–26, SSE accounting at 44–67 and the repetition loop near the end. See [the pinned project description](https://github.com/sxuff/inkling-2-mini-spark/tree/8a4ed98b6b6d8e493adb569640194b4a36c5c4a2) for the vLLM recipe. The reported median progresses from 60.5 to 66.69 to 83.34 tok/s for stock DSpark, INT8 draft and DFlash2. The reference script's hash is in [24-results.txt](../scripts/24-results.txt).

The local test used the published prompt strings as data only. The endpoint capacity and runtime differ. Greedy responses differed even between the two local modes. Match case, exact token budget and timing convention before comparing engine rates.

## Other useful work

- [tonyd2wild’s single-Spark measurements](https://github.com/tonyd2wild/Inkling-2-Mini-NVFP4-DGX-Spark) compare eight prompt categories. Its 68.2 to 105.5 tok/s TensorFold change tests a different drafter. A mean over eight types cannot be pooled with our nine-request median.
- [MiaAI Lab's TensorFold port](https://github.com/MiaAI-Lab/Inkling-2-Mini-DGX-Spark-TensorFold) documents a hot draft vocabulary, calibrated width selection and separate prefill optimizations. Its 72.5 tok/s result is sampled prose on a modified checkpoint. The v3 four-arm comparison reports 5,818 tok/s at 4K prefill under a separate protocol.
- [The SM121 CUTLASS study](https://forums.developer.nvidia.com/t/sm121-cutlass-kernel-optimization-results-nvfp4-356-tflops-moe-grouped-gemm-on-dgx-spark/359960) reports a 356 TFLOPS dense FP4 peak in a community benchmark. The grouping and shared memory observations are useful design guidance. Its large-matrix rate is not a decoder benchmark.
- [Pinned lunatic-local source](https://github.com/lunaroute/lunatic-local/tree/3b3fc97b35c64f1d2980006cc24f518d61032932) supplies the precise implementation. The repository history and architecture notes carry the earlier NVIDIA results. The remote clone and GPU test build products are separate from this ticket.
