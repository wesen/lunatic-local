---
Title: Experiment log and numerical results
Ticket: GB10-035
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Chronological test inputs, raw artifacts, controls, numerical results and limits."
LastUpdated: 2026-12-14T11:50:00.220031333-05:00
WhatFor: ""
WhenToUse: ""
---

## H01. Verify the GGUF metadata before choosing a parser

The CPU-only probe at 16:50 UTC read the Spark checkpoint's metadata. `llama-tokenize` was absent from the local build. Importing `GGUFReader` from its `gguf-py` checkout succeeded with NumPy 1.26.4. From the GB10-002 workspace parent run `python3 repo/$D/scripts/00-vocab.py /home/manuel/code/wesen/2026-11-21--inkling-small/vendor/llama.cpp weights/flint/Flint-v1.1-NVFP4.gguf`. The source revision was `afe77e18fadc2e673c6a6299495a443e17378ce4`. `00-vocab.txt` records the real tokenizer and SHA-256 of the template. Both architecture and pretokenizer were `flint`. The vocabulary has 150,144 entries.

| Token | ID | GGUF type |
| --- | ---: | ---: |
| `<think>` | 150006 | 4 |
| `</think>` | 150007 | 4 |
| `<|user|>` | 150003 | 3 |
| `<|assistant|>` | 150004 | 3 |
| `<tool_call>` | 150010 | 4 |
| `</tool_call>` | 150011 | 4 |

The model template can consume a separate reasoning field. The server encodes role delimiters with the existing renderer. This change covers generated output only. Use the runtime tokenizer lookup so checkpoint-specific ID values stay out of the HTTP code.

## H02. Reproduce the formatting failure without loading weights

At 16:52 UTC the first `cargo +1.90.0 test --offline --locked -p serve --no-default-features --test pure flint_chat_routes` failed to acquire atomic-waker 1.1.2. See `01-red.txt`. After allowing the locked dependencies to download, `bash "$D/scripts/01-host.sh" flint_chat_routes` ran the experimental fixture against the original decoder. Its true flag enabled the Qwen4 reasoning handler. This **forced-path** test exposed a missing terminal `!` after the literal `<tool_call>x</tool_call>`. See `01-download.txt`. Production Flint had left the entire reasoning span in content, independently recorded by GB10-017.

At 16:53 and 16:54 UTC the same script without a filter ran the gateway suite after the change. `01-green.txt` and `01-final.txt` report 19 passed, zero failed, in 0.10 and 0.11 seconds of test execution. The latter used the final source at `f93ca08fa4752f2e8e2c335f6e8967b93537aaf8`. A pre-existing unused `cached` binding warns in the host configuration without either backend. The regression covers a length-limited Unicode trace, a content stop that also occurs inside the reasoning, empty and absent spans, literal embedded delimiters, a second span and tool text with trailing punctuation. Existing Qwen4 SSE tests cover tool arguments and reasoning-prefilled output.

## H03. Precompute the live HTTP checks

`python3 "$D/scripts/02-reference.py"` reads GB10-017 `02-local.txt` and `03-local.txt`. It derives the expected digest of reasoning, a NUL and the answer, stores the exact completion and prompt counts, and checks that the arithmetic stop text occurs in both fields. See `02-expected.json` and `02-reference.txt`. `02-client.py` in dry mode rebuilt all six exact history hashes using a `repo/README.md` from `git show 3b3fc97:README.md`. See `02-dry.txt`.

| Case | Input tokens | Generated tokens | Expected answer | Finish |
| --- | ---: | ---: | --- | --- |
| Arithmetic | 17 | 20 | `408` | stop |
| Stop on `408` | 17 | 20 | empty | stop |
| JSON | 29 | 53 | `{"count":37,"zone":"eu"}` | stop |
| Retrieval with generation cap 32 | 5,962 | 32 | empty | length |
| Retrieval with cap 1,024 | 5,962 | 44 | `485217` | stop |
| Reverse following the correct assistant turn | 5,978 | 47 | `712584` | stop |

Queued `gb35-api` after `gb34-capture`. In a GB10-002 disposable tree named `api35` with the engine at `f93ca08`, preserve the GB10-011 and this ticket's script paths. Execute `bash api35/$D/scripts/02-run.sh api35` from the Spark parent. The helper calls the existing model information check before launching one temporary loopback process. It compares both transport modes against these expectations, even for truncated output. The status of the host tests is independent of this pending live comparison.
