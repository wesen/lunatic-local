---
Title: Experiment log and numerical results
Ticket: GB10-060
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
LastUpdated: 2026-12-14T19:21:43.680571673-05:00
WhatFor: ""
WhenToUse: ""
---

## T01 · December 15 00:21–00:25 UTC · Freeze two-slot transfer cases

[GB10-031 M12](../../GB10-031--reconcile-native-qwen4-cuda-decoding-across-request-slots/reference/02-experiment-log-and-numerical-results.md) measured a shift from 0/28 to 28/28 non-reference matches for a narrow two-slot worker. The 28 observations repeatedly exercise two inputs. Additional memory for FP32 recurrent state is 30 layers × 32 value heads × 128 × 128 elements × two extra bytes × two slots = 62,914,560 bytes, or 60 MiB. Gating the existing rowwise HC rule at 16 rows accommodates two active eight-token proposals. An extension to 16 positions at two active slots exceeds that geometry.

The comparison is one physical GB10, one native Qwen4 model, context 8,192 per slot, prompt chunk 2,048 and 128 generated IDs, the same output count as M12. Use the fifteen public prompts once per primary comparison, with a repeated first prompt as the second member of the last pair. Their roles, contents, thinking selection and first seed per case come from the machine-readable input set used by GB10-022. The endpoint itself is bypassed. This is a fixed-width token comparison with complete streams, independent of the long service benchmark and independent of its normal stopping criteria. It does not establish the quality of a completion.

[00-cases.py](../scripts/00-cases.py) selects the first occurrence of each fixture after sorting by job number. It preserves raw UTF-8, renders the messages with `serve::qwen4_chat::render_qwen4_tokens`, and invokes the same sampling convention as GB10-031, including temperature 0.6, top-k 20, top-p 0.95, presence penalty 1, and wrapping unsigned position seeds. There are three AIME, three code, three story, three translation and three structured prompts. [Generated cases and hash](../scripts/00-cases.txt). A Rustfmt parse of the generated probe succeeded. The first seed is 7632647173703958409 for each case. This makes token-by-token comparison independent of slot ID. Never count the repeated prompt as a sixteenth distinct example.

## T02 · December 15 00:25–00:27 UTC · Register the two-order screen

Create a clean `pair60` from `git archive 1336786b4e3f19ff38d4f692e91c4de0d623f7be Cargo.toml Cargo.lock README.md crates`. Record the SHA in `.probe-root`. The Cargo.lock SHA-256 was `1c43f7d5f483ea3400940ed889a3d94da61cbda4a96d7f78e2bdb162a76ff513`. Copy this ticket's launch scripts and GB10-031 `01-build.sh`, `00-probe.rs`, `05-tp1.py`, GB10-024 `00-build.sh` and GB10-022 `inputs.json` to matching paths. The controller emits a direct worker probe in the ticket's ignored `.external` directory. It reuses the two GB10-031 source transformations. The single-user oracle always comes from the original build.

```sh
bash pair60/$D/scripts/01-build.sh pair60
bash pair60/$D/scripts/02-run.sh
```

[Builder](../scripts/01-build.sh) and [run sequence](../scripts/02-run.sh). Run original, candidate, candidate, original with slots interchanged for the last two. The candidate is the diagnostic build with FP32 recurrence, rowwise HC where M ≤ 16 and `Q4_NO_W16=1`. For each process perform the same eight fixed pairs. Launch ordinary greedy, draft-assisted greedy and seeded ordinary as separate processes. This allows direct comparison with the GB10-031 settings. The crossed order mitigates first-launch effects. Only results within each slot assignment provide the direct comparison for a given pair. Both configurations must retain slot-swap invariance. If exact reference transfer fails, record where it fails and decline a default change based solely on the original two prompts. A positive rate on a changed answer has a different interpretation from a gain at identical IDs.

[03-read.py](../scripts/03-read.py) checks all 14 sections, all input and output lengths and paired elapsed time. Each process contributes 16 × 127 = 2,032 output intervals. The formula counts each pair's elapsed time only once. Two processes per arm give 4,064 intervals. From the ticket scripts directory, `python3 03-check.py` returned the [expected synthetic counts](../scripts/03-check.txt), including a changed token on the swapped pass and rejection of a truncated pair. This is a parser test only. For the GPU result run `python3 03-read.py 02-run.txt.gz`.
