---
Title: Running the Spec-Bench pilot
Ticket: DC-011
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Input revision, setup and reduction commands for the two HTTP panels."
LastUpdated: 2026-12-19T22:28:39.545023971-05:00
WhatFor: ""
WhenToUse: ""
---

# Running the Spec-Bench pilot

This directory contains a first-turn smoke test from [Spec-Bench at fd2c1cd7d2201ef71db4c5f4e455008f017967bf](https://github.com/hemingkx/Spec-Bench/tree/fd2c1cd7d2201ef71db4c5f4e455008f017967bf). It is a workload transfer to Qwen4 on a shared NVIDIA GB10, driver 580.178.04. No upstream benchmark score is claimed. Only the first record per raw category is used. Eight of the thirteen categories are subcategories of MT-Bench. The mix therefore overweights chat relative to the full corpus. Keep these exact items out of any future held-out set.

## Inputs and build

The implementation was built from `03db0ed`. The measured release binary had SHA-256 `78cbdd884f7b0da82c6e5b05957e2dc24e9be840b2298d3a0bda1dedf43f8de2`. The target configuration digest was `a8ef46632c62dbc4a69372d806da844df0a7add1da899a8c9d4b973666f684e7` and the draft configuration digest was `62812584d0cb5a1824a8141d7996cd546a97df952fe785a8e6e0c07e96a0801f`. These identify configurations only. Full weight and tokenizer digests remain required for confirmation. The existing Qwen4 DFlash2 service stayed resident.

Run the following in the source tree with the compiler-toolkit submodule and parser installed per `tools/decoding-compiler/PROGRAMS.md`. Copy the resulting artifacts, the question file and the Python scripts to the dedicated benchmark directory alongside the CUDA binary. The runner checks the exact input digest.

```sh
curl -fsSL 'https://raw.githubusercontent.com/hemingkx/Spec-Bench/fd2c1cd7d2201ef71db4c5f4e455008f017967bf/data/spec_bench/question.jsonl' -o /tmp/dc11-questions.jsonl
for name in plain native confidence groups; do
  node tools/decoding-compiler/programs.mjs "tools/decoding-compiler/programs/$name.ts" > "/tmp/dc-$name.json"
done
node tools/decoding-compiler/programs.mjs ttmp/2026/12/19/DC-011--evaluating-adaptive-speculation-and-expert-cost/scripts/eight.ts > /tmp/dc-eight.json
cargo build --release --locked --no-default-features --features cuda -p lunatic-local --bin lunatic-local
```

## Server and exercise

Use one server in tmux at a time, with a fresh process and socket path per panel. Probe hardware and check model fit first on a new host. The following paths are relative to the dedicated Spark directory.

```sh
mkdir -p private
chmod 700 private
./lunatic-local serve ../q4 --draft ../draft --ctx 4096 --chunk 512 --slots 1 --port 18764 --host 127.0.0.1 --program-socket private/operator11.sock
```

In a second tmux session in that directory run `python3 01-panel.py dc11-questions.jsonl > pilot.jsonl`. For the second server change the socket to `private/operator11prime.sock`. Run `python3 01-panel.py dc11-questions.jsonl --prime --socket private/operator11prime.sock > paired.jsonl`. The original second run substituted the socket literal before launch. The saved driver exposes that same setting as an argument.

The request template follows DC-006's 64-token maximum, temperature zero, seed 42 and no reasoning. Arms rotate by prompt, then reverse to expose order sensitivity. One panel warms each arm once per prompt. The second primes every measured request with an identical immediate predecessor and replaces the attachment with the same artifact to reset counters. Each measured request is bounded by the HTTP client timer. The server has already loaded the policy when timing starts. The `native` artifact emits diagnostic records, while `base` uses the built-in governor with no program. Loaded and builtin overhead therefore include different instrumentation. `plain` chooses the ordinary proposer, `eight` requests width eight, and `groups` is the DC-003 width cost estimate.

## Recompute without the GPU

```sh
python3 02-reduce.py pilot.jsonl
python3 02-reduce.py paired.jsonl
```

Compare to `summary.txt` and `paired.txt`. Each record has a digest of the normalized message, termination reason and completion count. The denominator includes all measured HTTP durations, including cache and prefill effects, with no deletion of disagreements. The number of completion tokens comes from server usage. This pilot cannot report token-by-token equality, p95 inter-token latency, isolated control cost or a population confidence interval. Keep the warmups in the files for inspection.
