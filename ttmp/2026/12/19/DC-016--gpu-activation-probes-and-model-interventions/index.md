---
Title: GPU activation probes and model interventions
Ticket: DC-016
Status: complete
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/inkling2_moe_sm120.cu
      Note: Validated device reductions and routing
    - Path: repo://crates/cuda/src/params.rs
      Note: Kernel ABI
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Activation lifetimes and graph bindings
    - Path: repo://crates/cuda/src/runtime.rs
      Note: Pinned readout and stream synchronization
ExternalSources: []
Summary: Expose bounded GPU activation summaries and evaluate authorized interventions with isolated caches and matched controls.
LastUpdated: 2026-12-20T00:10:20.749910605-05:00
WhatFor: ""
WhenToUse: ""
---

# GPU activation probes and model interventions

Expose bounded GPU activation summaries and evaluate authorized interventions with isolated caches and matched controls.

## Work items

- Define read-only activation summaries and explicit intervention capabilities with shape and resource bounds
- Instrument GPU reductions and versioned interventions for steering, layer and expert experiments with cache isolation
- Measure zero adjustment, perturbation, restore, output changes and performance against matched hardware controls

## Workspace

[Implementation guide](design-doc/01-implementation-guide-for-gpu-activation-probes-and-model-interventions.md) · [Tasks](tasks.md) · [Diary](reference/01-diary.md) · [Changelog](changelog.md)

## Results on GB10

Two execution modes used the same 65-token prompt and eight-token continuation. Each mode ran 16 scoring calls and 64 measured generations. The arms cover ordinary and speculative generation, cleared and reused prompt state, and two orders of the nonzero interventions. The [comparison](scripts/01-compare.py) matched scores, IDs, chosen widths and activation records across CUDA graphs and direct launches. It also checked row counts, revisions, finiteness and both sides of each intervention.

| Operation | Maximum absolute logit change | Changed continuations per mode | Median warm DFlash2 time with graphs |
| --- | ---: | ---: | ---: |
| Disabled | 0 | 0/8 | 32.968 ms |
| MLP input probe | 0 | 0/8 | 32.899 ms |
| Zero steering scale | 0 | 0/8 | 33.061 ms |
| Unit steering scale | 20.078 | 8/8 | 99.055 ms |
| Zero head 0 in layer 3 | 6.049 | 0/8 | 32.658 ms |
| Zero expert 0 in layer 0 | 5.908 | 8/8 | 33.312 ms |
| Zero layer 0 updates | 19.906 | 8/8 | 172.394 ms |
| Detached | 0 | 0/8 | 32.969 ms |

The head intervention demonstrates why the scoring comparison matters. Logits changed even though all eight greedy outputs stayed fixed. The expert was selected for two prefill rows. Layer ablation zeroed the projected, routed and shared contributions. It preserved the residual path. The alternating steering vector has unit root mean square, with equal magnitude and opposite signs on adjacent coordinates.

Each timing cell has two observations. Different outputs can change acceptance and the number of verification launches. The large end-to-end differences after nonzero edits include that effect. The unchanged controls provide a descriptive measurement of instrumentation cost on this prompt. They do not establish quality, a production overhead limit or general equivalence for other workloads.

### Reproduce the comparison

Run the following commands sequentially beside the release binary in the isolated Spark workspace. Copy the scripts into the results directory or pass the two paths to the reducer.

```sh
./perf_qwen4_cuda --model ../q4 --draft ../draft --ctx 4096 --chunk 512 --study-activations --iters 8 > graph.txt 2>&1
Q4_NO_GRAPH=1 ./perf_qwen4_cuda --model ../q4 --draft ../draft --ctx 4096 --chunk 512 --study-activations --iters 8 > direct.txt 2>&1
python3 01-compare.py graph.txt direct.txt
```

[Graph runs](scripts/graph.txt) · [Direct runs](scripts/direct.txt) · [Reduction](scripts/results.txt) · [Kernel fixture](scripts/kernel.txt)

For the operator path, run [02-operator-example.py](scripts/02-operator-example.py) with `../q4 private16`. This creates the test policy and three artifacts. Start the isolated Qwen4 server with `--activation-policy private16/policy.json --program-socket private/operator16.sock` on loopback port 18764. Copy [live15.py](../DC-015--request-scoped-application-decoding-programs/scripts/live15.py) beside [03-live.py](scripts/03-live.py) for the shared client functions. Run `python3 -B 03-live.py` with an empty registry. The [operator result](scripts/operator.txt) records a hit on all 29 prompt IDs for the observer, zero hits on each edit and detach, a changed response under steering, and exact restoration. The first request may reuse a previous unedited prefix.
