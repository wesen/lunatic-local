# Programmable GPU execution and expert routing

Collect expert workload statistics on the GPU and admit explicit experiments that change the routing decision.

Uses DC-004, DC-005 and DC-006. Coordinate the identity of changed target semantics with DC-007.

## Start here

- [Intern guide and API reference](design-doc/01-observing-and-changing-expert-routing-on-dgx-spark.md)
- [Reproducible exercise](scripts/01-route-groups.py)
- [Implementation tasks](tasks.md)
- [Engineering diary](reference/01-diary.md)
- [Changelog](changelog.md)

## Completion criteria

A device observer matches reference histograms with no per-layer host wait. A separate opt-in routing experiment preserves selection and dispatch consistency.

The implementation remains open. The guide distinguishes existing functions at 0a3d1c4 from proposed APIs.
