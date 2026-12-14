---
Title: Experiment log and numerical results
Ticket: GB10-011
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
LastUpdated: 2026-12-13T21:44:44.181292722-05:00
WhatFor: ""
WhenToUse: ""
---

# CUDA coverage and shared evidence

All experiments below start on 14 December 2026 UTC. Native builds use the Spark in the separate trees documented under GB10-002. The local workstation is x86_64 and does not supply a CUDA compiler. One Spark can test the single-GPU paths and the contents of additional compiled modules. It cannot test the physical links or peer synchronization of a two-GPU configuration.

## M01 · 02:44–02:47 · Inventory and reproducible downloads

Use [00-inventory.sh](../scripts/00-inventory.sh) to refresh upstream metadata, or use the [archived manifests](../scripts/sources/) to reproduce these exact revisions. Querying current metadata can change the returned commit. The [listing](../scripts/00-inventory.txt) shows the model sources, licenses as recorded upstream, sizes and object hashes. No Qwen4, Qwen3.5/3.6 or Flint weights were found in the inspected model and Hugging Face caches. The checked GGUF directory contained Inkling variants. Disk availability was about 1.1 TiB. Choose one representative data format per family with preference for the project's existing recipes. Reserve disk for persistent sidecars on the GGUF paths.

| Input | Pinned commit | Selected bytes | Motivation |
|---|---|---:|---|
| unsloth/Qwen3.5-4B-GGUF | e87f176479d0855a907a41277aca2f8ee7a09523 | 2,740,937,888 | Dense Q4_K_M with modest transfer cost |
| RadixArk/Qwen4-35B-A3B-Dflash2 | 162f0a55c9d0649a91eaf7d4514df15f6c5c95c8 | 790,328,424 | Shared CUDA proposer |
| RadixArk/Qwen4-35B-A3B-NVFP4 | b5e5f103d0413640b83981af5b9cb932fd0e6d53 | 46,909,818,878 | Same native NVFP4 format as the 5090 recipe, including tokenizer and all eleven shards |
| unsloth/Qwen3.6-35B-A3B-GGUF | a483e9e6cbd595906af30beda3187c2663a1118c | 17,730,509,792 | Routed experts with UD-IQ4_XS |
| ggml-org/Flint-v1.1-GGUF | 1b02bc87634fcb7d93250afdd9f4303f7aa118c8 | 22,624,090,944 | Separate native NVFP4 implementation with attention sinks |

The Qwen4 GGUF manifest is retained for comparison. The target and draft directories in the Qwen4 CUDA recipe use safetensors. The [data-only downloader](../scripts/02-fetch.py) selects the required model files and avoids executing external repository code. Check the plan with `python3 scripts/02-fetch.py --list` and compare [02-list.txt](../scripts/02-list.txt). A four-byte range request to the selected dense file returned `GGUF`. An initial `--max-filesize 4` probe rejected the redirect response, so the subsequent probe requested a byte range and read the first four bytes of the data stream. Run `bash repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/02-fetch.sh dense draft q4 moe flint` from the parent after the timed Inkling runs. All data go under `weights/<key>` there. Resume partial downloads, verify SHA-256 for LFS objects and Git blob IDs for small files, and retain the completed checkpoints for future runs.

## M02 · 02:47–02:48 · Find architecture-specific assumptions

The [initial run](../scripts/04-pre.txt) of `bash repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/04-tests.sh compact embedding` failed six symbol checks. The tests looked up `sm_86` and `sm_120a` directly even when the build contained a single `sm_121a` table. This occurred in Flint (one), quantized sidecars (four) and tensor-parallel communication symbols (one). The failure occurs without a GPU launch.

Follow the working Qwen4 test in `crates/cuda/tests/qwen4_kernels.rs`. Require a nonempty `cuda::CUBIN_TABLES`, then use every architecture and ELF table actually emitted. The independent `embedded_cubins_match_the_build_targets` in `kernels_smoke.rs` checks the architecture list itself. This keeps all symbol checks and handles single-architecture, mixed and desktop defaults. The [repeat](../scripts/04-post.txt) passed 1 + 4 + 1 = 6/6. The timing is compilation and test execution only. The changes are test-only. The `05-arch.sh` experiment repeats compilation for both desktop architectures separately.
