---
Title: GB10 decode kernel study
Ticket: GB10-001
Status: complete
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: DGX Spark measurements, reproducible CUDA experiments and an intern guide for Inkling-2-Mini.
LastUpdated: 2026-12-14T11:57:08.59958099-05:00
WhatFor: ""
WhenToUse: ""
---

# GB10 decode kernel study

On the measured GB10, native Inkling-2-Mini reached 48.91 tok/s plain and 68.76 tok/s with DSpark in the matched release HTTP runs. Output hashes differed across modes for all three prompts. Keep the existing staged NVFP4 kernels while investigating greedy divergence. All changes in this ticket are research artifacts.

## Read in this order

The [illustrated project report](analysis/02-how-lunatic-local-runs-inkling-on-dgx-spark.md) connects the benchmark counters to the engine, CUDA source and independent Spark results.

1. [Intern guide](analysis/01-tuning-lunatic-local-on-dgx-spark.md) explains the architecture, kernel ABI, numerical constraints, implementation sequence and decisions.
2. [Running experiment logbook](reference/02-experiment-logbook-and-numerical-results.md) contains E01–E16, exact conditions, controls and negative results. Append future measurements here.
3. [Investigation diary](reference/01-investigation-diary.md) records the chronological decisions, failures and recoveries.
4. [External source notes](sources/01-spark-sources.md) distinguish published results from runs on bling.local.
5. [Scripts and evidence](scripts/) hold the port patch, GPU probes, replay commands, test output, prompt hashes and routing counts.

From this ticket directory, run `python3 scripts/26-audit.py` for an offline consistency check. For a new hardware run, use a fresh scratch directory and follow the logbook. No model weights or executables are tracked here.
