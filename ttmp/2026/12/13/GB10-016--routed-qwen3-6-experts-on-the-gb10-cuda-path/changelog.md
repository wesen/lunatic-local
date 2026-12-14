# Changelog

## 2026-12-13

- Initial workspace created

## 2026-12-13

Inspect the 256-way checkpoint and compare llama.cpp. Share the QSC expert launch with Flint and add the optional gate. Fourteen focused tests passed.

## 2026-12-13

Implemented native routed Qwen3.6 inference, verified both expert layouts and captured the initial real-checkpoint failures in E04–E06.

## 2026-12-13

7774301 completed the routed model. E07–E08 measured 73.152 vs 65.341 tokens/s across 18 pairs. b44b49f restored real prefix parity.

## 2026-12-14

Implemented routed GGUF inference in 84a2c47 and 7774301. Paired medians 73.152319 versus 65.340641 tokens/s on one GB10, single slot. Extra reasoning marker under investigation. Vault report 45745a033.
