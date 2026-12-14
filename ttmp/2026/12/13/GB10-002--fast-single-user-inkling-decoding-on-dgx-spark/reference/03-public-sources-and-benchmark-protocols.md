---
Title: Public sources and benchmark protocols
Ticket: GB10-002
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Annotated public references for the Spark port, model adapter and performance comparisons."
LastUpdated: 2026-12-13T19:56:37.919629269-05:00
WhatFor: ""
WhenToUse: ""
---

# Public sources and benchmark protocols

Checked on 2026-12-14 UTC. Repository and model links include immutable revisions when used as experimental inputs. Timings from outside the project are reports from the named authors. The hardware in these comparisons is a single Spark unless stated otherwise.

## Platform and toolchain

- [NVIDIA GPU list](https://developer.nvidia.com/cuda/gpus) lists GB10 at 12.1. [CUDA 13 NVCC options](https://docs.nvidia.com/cuda/archive/13.0.2/cuda-compiler-driver-nvcc/index.html) give the distinct Blackwell targets. [CUDA compatibility](https://docs.nvidia.com/cuda/archive/12.9.1/cuda-c-programming-guide/index.html#ptx-compatibility) describes architecture-specific instructions. Direct compiler and driver evidence is in GB10-001 `03-results.txt`. The default and explicit list controls are in GB10-003.
- [Cargo's build script reference](https://doc.rust-lang.org/cargo/reference/build-scripts.html#inputs-to-the-build-script) explains why the build script uses Cargo's target settings even when the build host is different.
- [DGX Spark hardware](https://docs.nvidia.com/dgx/dgx-spark/hardware.html) gives the nominal 273 GB/s LPDDR5x bandwidth. GB10-001 measured 235.77 GB/s with a reading kernel. A logical payload divided by elapsed time measures something else, because it counts cache hits as well as off-chip loads.

## Algorithm and comparators

- [Thinking Machines Inkling-2-Mini](https://huggingface.co/thinkingmachines/Inkling-2-Mini) is the target. The actual local files have their own recorded sizes and hashes. The embedded DSpark is the same-checkpoint control.
- [Inco's Inkling DFlash2](https://huggingface.co/incoai/Inkling-2-Mini-DFlash2/tree/4f9088ea66c21f2b99ed657d1941c306b03e84d2) supplies the alternate drafter. [The SGLang integration](https://huggingface.co/incoai/Inkling-2-Mini-DFlash2/blob/4f9088ea66c21f2b99ed657d1941c306b03e84d2/sglang_inkling_dflash2.py) specifies the feature semantics and selector. GB10-005 records the exact weight file digest, tensor shapes, config and source provenance. Treat model-hosted Python as reference text.
- [sxuff, pinned Spark experiment](https://github.com/sxuff/inkling-2-mini-spark/tree/8a4ed98b6b6d8e493adb569640194b4a36c5c4a2) and [streaming client](https://github.com/sxuff/inkling-2-mini-spark/blob/8a4ed98b6b6d8e493adb569640194b4a36c5c4a2/scripts/bench.py). The comparison here uses code, prose and arithmetic, low reasoning effort, greedy, 160 requested tokens, three repeats. Published medians include 66.69 tok/s with INT8 DSpark and 83.34 tok/s with DFlash2. The published 262K configuration and local 32K capacity differ. Record actual output count, first and last content event, rendered digest and finish reason because HTTP adapters can stop differently.
- [TensorFold and vLLM evaluation](https://github.com/tonyd2wild/Inkling-2-Mini-NVFP4-DGX-Spark) reports 105.5 tok/s for TensorFold plus DFlash2, 68.2 for TensorFold plus DSpark and 88.2 for vLLM plus DFlash2. Those are means across eight prompt types. Computing a median of nine responses on the three prompts above cannot establish a win on that test.
- [MiaAI-Lab's TensorFold port](https://github.com/MiaAI-Lab/Inkling-2-Mini-DGX-Spark-TensorFold) distinguishes an alternate Derisked checkpoint. [Kindling's exlr8 results](https://huggingface.co/kindlingai/inkling-2-mini-exlr8-k2-k3-k4/blob/main/README.md) use different quantization. [Seppia](https://github.com/sfumato-ai/seppia) reports Inkling on an RTX PRO 6000. Those are useful for questions about implementation but are excluded from the same-checkpoint Spark table.
