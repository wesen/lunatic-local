# DC-029 — Evaluate GPU resident speculative decoding across rounds

Test whether keeping successive speculative rounds on the GPU can reduce exposed host time while preserving state, delivery and cancellation.

Read [the intern guide](design-doc/01-executing-bounded-speculative-rounds-on-the-gpu.md) first. The [ticket index](index.md) links to the other projects and explains how to reproduce [the measurement](scripts/02-results.txt).

- [Implementation tasks](tasks.md)
- [Research and delivery diary](reference/01-diary.md)
- [Experiment source](scripts/01-pair-bound.py)
- [Changelog](changelog.md)
