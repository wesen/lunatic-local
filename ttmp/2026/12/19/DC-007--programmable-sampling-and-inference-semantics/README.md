# Programmable sampling and inference semantics

Define programmable target sampling and verify the same rules across ordinary and speculative generation.

Build on DC-004 through DC-006. Use the point-proposal semantics and exact examples in DC-002.

## Start here

- [Intern guide and API reference](design-doc/01-defining-a-target-distribution-and-sampling-it-consistently.md)
- [Reproducible exercise](scripts/01-filter.rs)
- [Implementation tasks](tasks.md)
- [Engineering diary](reference/01-diary.md)
- [Changelog](changelog.md)

## Completion criteria

A custom sampler runs for the first token and later draws, respects masks and advances request state only for the resolved prefix.

The implementation remains open. The guide distinguishes existing functions at 0a3d1c4 from proposed APIs.
