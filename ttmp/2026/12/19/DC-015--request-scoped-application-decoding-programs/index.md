---
Title: Request scoped application decoding programs
Ticket: DC-015
Status: complete
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Projected rows and absolute seeds
    - Path: repo://crates/inference-programs/src/lib.rs
      Note: Pure transforms and registry
    - Path: repo://crates/model/src/program_sample.rs
      Note: FP32 reference semantics
    - Path: repo://crates/serve/src/http.rs
      Note: Request admission and sampling controls
ExternalSources: []
Summary: Bind a grammar and application policy at admission. Derive legal token sets from the committed prefix and qualify partial delivery against the same target.
LastUpdated: 2026-12-20T00:07:59.622051285-05:00
WhatFor: ""
WhenToUse: ""
---

# Request scoped application decoding programs

Bind a grammar and application policy at admission. Derive legal token sets from the committed prefix and qualify partial delivery against the same target.

## Work items

- Bind an authorized application policy and its revision at request admission with an explicit target contract
- Implement committed parser state, trial prefixes, legal token masks, stop handling and deterministic grammar fixtures
- Qualify ordinary and speculative decoding against the same constraints, including tool calls and partial delivery

## Workspace

[Implementation guide](design-doc/01-implementation-guide-for-request-scoped-application-decoding-programs.md) · [Tasks](tasks.md) · [Diary](reference/01-diary.md) · [Changelog](changelog.md)

## Results on the Spark

The optional application profile pins an authorized, finite set of text answers or declared tool calls for one single-slot Qwen4 CUDA request. The catalog maps an authenticated caller to a profile, and the tokenizer compiler converts legal bytes to token edges and a minimum remaining distance. Only committed sends advance the cursor. Each speculative row walks a private trial prefix. Its bitset intersects the legal grammar with tokens that still leave enough room to finish. A terminal prefix cuts off later rows. The graph uses stable storage for the masks and per-row error flags.

In the [live comparison](scripts/spark.txt), all five pairs of ordinary and streamed DFlash2 requests produced the same IDs and successful finish categories. The JSON choice and sampler override each ran four verification graphs. The UTF-8 case ran twelve. The tool call ran eight, with one computed token left undelivered. A one-token response terminated at the first draw. After a client disconnect the worker reported one successful send and a cancellation. A subsequent tool request completed all 25 sends.

This result covers declared tools with fixed typed arguments and finite, prefix-free text choices. See the [operator contract](../../../../../tools/decoding-compiler/PROGRAMS.md#request-scoped-application-profiles). It does not establish general schema support, transport receipt for every worker send or equivalence of other cache handoffs.

### Reproduction

From the repository root, compile the three JSON artifacts with `node tools/decoding-compiler/programs.mjs FILE`. The mapping is `scripts/probe.ts` from this ticket to `dc-probe15.json` and the compiler examples `programs/plain.ts` and `programs/square.ts` to `dc-plain.json` and `dc-square.json`. Put those files and [live15.py](scripts/live15.py) beside the CUDA release executable in an isolated directory. Use a synthetic credential only. The fixture intentionally grants access to its own profiles.

```sh
python3 live15.py prepare
tmux new-session -d -s profiles './lunatic-local serve ../q4 --draft ../draft --ctx 4096 --chunk 512 --slots 1 --host 127.0.0.1 --port 18764 --decoding-profiles private/profiles.json --program-socket private/operator15.sock'
curl -fsS http://127.0.0.1:18764/v1/models
python3 live15.py run
```

Wait for the model listing to succeed before running the client. The archived repeat supplied `private/operator16.sock` as the optional third argument to the script to share the isolated server with the subsequent activation test. No interventions were active during profile qualification.
