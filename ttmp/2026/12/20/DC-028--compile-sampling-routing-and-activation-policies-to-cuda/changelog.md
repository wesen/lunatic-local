# Changelog

## 2026-12-20

- Initial workspace created

## 2026-12-20

Wrote and reviewed the implementation guide, reproduced the ticket experiment and uploaded DC-028 to /ai/2026/12/20/DC-028. Implementation remains open.

## 2026-12-20

Shared the native CUDA sampler in c1ac53e. Added opt-in fused policies, device mask rendering, affine ranking and activation specializations in 72d0a05. Host and Spark builds passed. Hardware comparisons follow.

## 2026-12-20

Validated the opt-in sampler, both routing branches, activation summaries and grammar projection on GB10. Graph and direct calls matched. Greedy graph throughput fell 2.068 percent, so fusion stays opt-in.

## 2026-12-20

Published the reviewed technical analysis in go-go-parc at 2ae639b7cf5c152bca006af4aa61454640fd338d. Verified the main branch on origin.
