---
Title: Experiment log and numerical results
Ticket: GB10-051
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
LastUpdated: 2026-12-14T16:12:11.742789702-05:00
WhatFor: ""
WhenToUse: ""
---

## C01. Establish the input and output boundary

On 2026-12-14 at 21:13:08 UTC, [the cross-release benchmark](../../GB10-050--rebase-the-dgx-spark-implementation-and-preserve-public-research-history/reference/02-experiment-log-and-numerical-results.md) finished. Its `05-compare.txt.gz` contains four responses to the arithmetic question in each family. The two Qwen3.5-4B-Q4_K_M processes per release all returned `408` using three generated tokens. All four Qwen3.6-35B-A3B-UD-IQ4_XS processes returned `408\n</think>\n\n408` in nine tokens. Both families encoded 29 prompt tokens. The hidden channel length was zero throughout. Use [the identity study](../../GB10-052--recover-repeatable-greedy-decode-on-the-rebased-gb10-cuda-moe-paths/reference/02-experiment-log-and-numerical-results.md) and its `00-original.txt` to check these records. The duplicate occurred before the upstream change. The separate GB10-050 `05-responses-initial.txt` contains a low-effort dense output which begins with an explicit opening tag and ends at the cap before closing it.

[00-inspect.sh](../scripts/00-inspect.sh) reused GB10-035's metadata reader at 21:17:41–21:17:48 UTC. Run it from the Spark parent with the GB10-011 paths. This [record](../scripts/00-vocab.txt) identifies llama.cpp `afe77e18fadc2e673c6a6299495a443e17378ce4` and both real templates. Their vocabularies each have 248,320 entries. The special IDs are 248068 and 248069, both type 4. The 7,816-byte dense template enables explicit thinking on true. The 8,057-byte MoE template disables it on false. Their implicit defaults differ. For explicit false both finish the assistant prefix with `<think>\n\n</think>\n\n`. At `0e1fd35`, `Engine::render_chat_effort` used `<think>\n</think>\n\n`.

## C02. Reproduce and repair the host behavior

At 21:19 UTC run `bash "$D/scripts/01-host.sh" qwen35_chat_closes` from the project root. The [red run](../scripts/01-red.txt) failed with adjacent IDs `259,10,260` vs `259,10,10,260` in the byte-level tokenizer fixture. These IDs belong to the fixture only. Use UTF-8 strings with `Tokenizer::encode` for both real models. After the renderer change, the nested or top-level `enable_thinking=false` control closes the prompt and `ChatPhase` handles an explicit leading generated span for either Qwen or Flint. It continues to parse tool calls only on Qwen4. Both non-streamed and streamed OpenAI chat and Responses routes share `drive_openai_chat_stream` on the Qwen3 path. We do not trim unmatched closing tags from arbitrary user-visible text. No-effort requests retain the engine's existing generation prefix.

At 21:19:57 UTC [the full test target](../scripts/01-green.txt) passed 20/20 with Rust 1.90.0. The [Spark script](../scripts/02-trial.sh) stages `chat51` as `0e1fd35` plus the four path hashes printed there. The HTTP comparison uses `merge50` as control. Its CUDA differences are confined to Qwen4's HC route. Run `bash chat51/$D/scripts/02-trial.sh` from the Spark parent, with the same GB10-050 corrected Responses client and GB10-011 chat client in both arms. Set `INK_NO_PDL=1` for both, because GB10-052 is independently testing launch ordering. Compare the arithmetic text, JSON object, low-effort reasoning, terminal protocol fields and counts from [02-http.py](../scripts/02-http.py). No claim about exact generated text on hardware follows from the host test alone.

## C03. Verify on the two real checkpoints

2026-12-14 21:54:26–21:55:53 UTC. From the Spark parent run `bash chat51/$D/scripts/02-trial.sh`. The [release and HTTP log](../scripts/02-trial.txt.gz) records the build, launcher hashes, all chat records and the Responses item payloads. Locally in the ticket scripts directory run `python3 02-reduce.py 02-trial.txt.gz >02-summary.txt`. The [reduction](../scripts/02-summary.txt) requires identical request hashes across the two servers for each checkpoint, endpoint, prompt and streaming mode. Every one of 24 buffered/streamed pairs agreed on decoded items or channel digest, reasoning length, output count and terminal status. Each build had 12 pairs, or 24 requests.

| Checkpoint | Chat prompt | Inputs both | Old outputs | New outputs | Old visible content | New visible content |
| --- | --- | ---: | ---: | ---: | --- | --- |
| Qwen3.5 4B | Arithmetic, none | 29 | 3 | 3 | 408 | 408 |
| Qwen3.5 4B | JSON, none | 40 | 25 | 20 | Markdown-fenced JSON | Correct raw object |
| Qwen3.5 4B | Product, low | 26 | 64 | 64 | Opening tag and unfinished reasoning | Empty, 208 characters of separate reasoning |
| Qwen3.6 35B | Arithmetic, none | 29 | 9 | 3 | 408, closing tag, duplicate 408 | 408 |
| Qwen3.6 35B | JSON, none | 40 | 13 | 13 | Correct raw object | Correct raw object |
| Qwen3.6 35B | Product, low | 26 | 7 | 7 | Explicit tags then 408 | Two newlines then 408, two characters in reasoning |

The 64-token arithmetic and low-effort requests to `/v1/responses` have the same counts and text effects. All four one-token requests per checkpoint used a 35-token input and returned incomplete. In all six scenarios per checkpoint the post-fix content had no unintended marker. The JSON check decodes the entire answer, then requires `{"count":37,"zone":"eu"}`. Think-marker tests in the host suite cover deliberate tags in ordinary prose as well. Prompt lengths alone would miss the changed tokenization. All tests on hardware used temperature zero with launch overlap disabled in both arms. This test supplies no speed estimate.

The shared parser tests in `crates/serve/tests/pure.rs` cover Qwen4 tools and Flint leading spans as well as Qwen3. GB10-050 U12 exercises all three families on the original Responses handler. The single-slot Qwen3 suffix change and the first-token classification are the only changed semantics in this trial. Preserve leading whitespace in subsequent answer text. That is model output.
