# DC-026 — Compile parallel operations and device state with CTK

Lower parallel row operations, associative reductions and request-local device state through CTK. Fuse compatible operations and validate the generated plan.

Read [the intern guide](design-doc/01-designing-parallel-inference-programs-with-ctk-and-cuda.md) first. The [ticket index](index.md) links to the other projects and explains how to reproduce [the measurement](scripts/02-results.txt).

- [Implementation tasks](tasks.md)
- [Research and delivery diary](reference/01-diary.md)
- [Experiment source](scripts/01-reduction.mjs)
- [Changelog](changelog.md)
