# DC-025 — Reproduce inference baselines and profile Qwen4 on Spark

Reproduce historical and current Qwen4 measurements under matching prompts, cache state and clocks. Locate the cost that a compiler change could remove.

Read [the intern guide](design-doc/01-measuring-qwen4-throughput-on-comparable-workloads.md) first. The [ticket index](index.md) links to the other projects and explains how to reproduce [the measurement](scripts/02-results.txt).

- [Implementation tasks](tasks.md)
- [Research and delivery diary](reference/01-diary.md)
- [Experiment source](scripts/01-clock-comparison.py)
- [Changelog](changelog.md)
