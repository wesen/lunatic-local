---
Title: Diary
Ticket: DC-023
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/serve/src/http/inference.rs
      Note: Streams Qwen draft input and program events
    - Path: repo://tools/decoding-compiler/workbench/public/js/tools.js
      Note: Relay tool executors
    - Path: repo://tools/decoding-compiler/workbench/server/turn.ts
      Note: Page tool lifecycle
    - Path: repo://tools/decoding-compiler/workbench/src/Inspector.tsx
      Note: Highlights invocation results as YAML
    - Path: repo://tools/decoding-compiler/workbench/src/workspace.ts
      Note: Turn handling and IndexedDB
    - Path: repo://ttmp/2026/12/20/DC-023--relay-workspace-and-javascript-for-inference/scripts/01-relay.py
      Note: Real Chromium and Spark verification
    - Path: repo://ttmp/2026/12/20/DC-023--relay-workspace-and-javascript-for-inference/scripts/02-stream.py
      Note: Source and trace timing, approval and YAML verification
ExternalSources: []
Summary: Implementation decisions, failed experiments and Chromium evidence from the live Qwen4 workbench.
LastUpdated: 2026-12-20T14:38:12.881262342-05:00
WhatFor: ""
WhenToUse: ""
---

# Diary

## Step 1: Set a working context for coding sessions

Separated the per-call generation setting from the model's allocated context and verified a long request on the Spark.

### Prompt Context

**User prompt (verbatim)**

> can we do artifacts and eval() and all the relay stuff? did you even find the original relay code?
>
> make default value "real-world values" please.
>
> use the tiling window manager, the eval() + JS API, the artifacts and the export to tile and export to HTML and all that aesthetics and all that basically already built look.
>
> well the JS API and the run_js() tool can do all kinds of things, in relay, right?
>
> wouldn't we want like, 200k or so context window?
>
> you can kill the other process, honestly
>
> can we visualize streaming code in the UI? I just asked "make a sudoku game" and I don't see any of the tokens past that for a while, and only then get all the results and trace events and all that at once [Image #1][Image #2]
>
> you can use a subtle color palette instead of onochrome dashed lines and all, although i do like the concept of dashing and such  ass well, for graphs, btw. (or just in general to different thiings by font color)
>
> show results not as json but as syntax highlighted yaml (under metrics) [Image #1]

**Assistant interpretation** — Build and verify the Relay inference workbench in DC-023, preserving enough evidence for independent review.

**Inferred user intent** — Edit inference programs manually or from an external coding session, then compare their behavior in a real coding chat. Keep the in-app agent separate from the program editor.

**Commit (code)** — f1519a6

### What I did

Raised the first workbench output default from 512 to 4,096 and set up a 32,768-position trial. After the request for roughly 200k positions, checked the model configuration, stopped the redundant server with permission and ran the dedicated Qwen4-HF DFlash2 instance with `--ctx 204800 --chunk 512 --slots 1`. The later Sudoku test informed the final 8,192 default.

### Why

The tool descriptions and Relay instructions alone consumed much of the original 4,096-position context. The allocator reserves the prompt first, then one position and the generation allowance. Tools extend the next invocation's prompt.

### What worked

`/v1/models` advertised 204,800 positions. A real request with 36,206 prompt tokens and the 4,096 allowance returned READY. First output took 13,753 ms. Total elapsed time was 13,800 ms. This exceeded the previous 32,768 limit.

### What didn't work

`./lunatic-local info ../q4 --ctx 32768 --slots 1` reported `No such device (os error 19)` for this Hugging Face directory. The GGUF estimate could not establish memory requirements for this CUDA path.

### What I learned

The HF config and `crates/cuda/src/qwen4_runner.rs` describe this model's FP8 KV layout. The main position-dependent terms sum to 10,660 bytes per position, or about 2.03 GiB at 204,800 positions. This excludes weights, the draft model, scratch and runtime allocations.

### What was tricky to build

The model service owns the context. A browser field controls only the maximum generated tokens. Rebuilding a fresh catalog also requires restarting the application publisher so its revision references exist on the new engine.

### What warrants a second pair of eyes

Repeat a real long repository session before drawing conclusions about latency near the context limit. The probe established capacity past 32k. It measured neither quality nor throughput at the upper bound.

### What should be done in the future

Measure long-prompt prefix reuse and the cost of repeated tool results separately if this becomes a benchmark.

### Code review instructions

Inspect the settings in `src/workspace.ts`, admission in `crates/serve/src/http/inference.rs` and the launcher example in `tools/decoding-compiler/INFERENCE.md`. Query the model through the loopback tunnel.

### Technical details

At admission the server takes `min(max_new, max_model_len.saturating_sub(prompt + 1))`. The command and context change were deployed separately from the early default change.

## Step 2: Restore the Relay workspace and browser tools

Reused the Relay dock, chat lifecycle, browser tools and export viewer. Connected the workbench editor and measurements to the selected inference revision.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Build and verify the Relay inference workbench in DC-023, preserving enough evidence for independent review.

**Inferred user intent** — Edit inference programs manually or from an external coding session, then compare their behavior in a real coding chat. Keep the in-app agent separate from the program editor.

**Commit (code)** — baf3883

### What I did

Read the original `slop-computer/apps/relay` source at `7d1ce04c`. Used its core, UI, chat, documents, images, tool executors, views and export scripts in `public/js`. Added workbench storage and per-answer inference state. Removed the parallel fragments under `src/relay`.

### Why

The original agent depends on object IDs, version histories, tool results and call identity. Copying the visual components alone would leave a JavaScript request or a follow-up edit without the state it needs.

### What worked

A minimal browser probe round-tripped 42 through IndexedDB. The evaluator returned 42 for `return 6*7`. The real Qwen session made a counter artifact, ran JavaScript over inference data, returned a stats widget, tiled a chart, edited the artifact and exported an offline chat and chart. Chromium exercised the exported counter. Regeneration, comparison, branching and TraceFour also passed.

### What didn't work

An early response claimed to have updated the counter without issuing a call. Restored the Relay system instructions, object inventory and tool transcript, and checked an actual new version. An offline test originally clicked a hidden sidebar entry. It now uses the visible Open action. The package manager rejected the offline remove flags, so I updated the manifest and ran `pnpm install --offline --ignore-scripts`.

### What I learned

Relay's worker and the operator evaluator can share a read-only snapshot of inference data. A live widget uses the selected answer, whereas a detached widget records data at the instant the user exports it.

### What was tricky to build

Page tools must wait for an approved browser result before a new inference call. Abort signals remove pending callbacks. The project remains a separate directory and the assistant has no tool to edit inference sources.

### What warrants a second pair of eyes

Review object ownership on restore, browser worker boundaries and cancellation while an approval is open. Neither the model nor exported HTML receives the operator credential.

### What should be done in the future

Treat cloud sharing and assistant-directed inference edits as separate work. This client is local. Its image context uses pixel statistics. The delegation path was not part of the browser run.

### Code review instructions

Start at `server/turn.ts`, follow `src/workspace.ts` and `public/js/tools.js`, then review `public/js/export.js`. Run `scripts/01-relay.py` against the disposable workbench described in the ticket index.

### Technical details

The new workspace uses IndexedDB by project digest. Earlier local-storage transcripts remain separate. The browser tool registry contains 16 Relay operations in addition to the five project tools. The latest standalone chart was 225,173 bytes and the chat including both artifact versions was 222,034 bytes.

## Step 3: Emit Qwen draft input and program events together

Reproduced the pause after the opening sentence. Added tool.delta to the programmable stream while keeping the complete call as the only input to execution.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Build and verify the Relay inference workbench in DC-023, preserving enough evidence for independent review.

**Inferred user intent** — Edit inference programs manually or from an external coding session, then compare their behavior in a real coding chat. Keep the in-app agent separate from the program editor.

**Commit (code)** — c42025a

### What I did

Followed `ChatAction::ToolCallBody` into `tc_buf` in `crates/serve/src/http.rs`. The shared parser collected the whole body before emitting the next OpenAI delta. Added a private `ChatSink` extension and `InvocationSink` so the programmable endpoint can queue UTF-8 fragments, drain programs and flush the existing SSE sender.

### Why

`out.drain()` previously ran on text or a completed tool call. Several seconds of verification rounds could fill the program's 256-event queue. Waiting for a complete call in the browser could never recover those events or show source early.

### What worked

On the same Sudoku prompt, the first successful run showed HTML at 0.81 s and reached approval at 30.82 s. Its first invocation produced 5,367 tokens and delivered 966 events, with zero lost events. The browser saw progress before completion and before any preview existed.

### What didn't work

The first Chromium test attempted a string-evaluated wait under Relay's content policy. Replaced that wait with Playwright locators and direct observations. The content policy remained unchanged. The early output setting of 4,096 could stop in the middle of an argument, as in the submitted trace.

### What I learned

The server tracks event loss and dropped statistic updates independently. `Stats::publish` and `Stats::add` have separate bounds. Draining an event queue cannot free the distinct counter and histogram keys accumulated over an invocation. In this run 686 statistic updates were dropped.

### What was tricky to build

Network fragments can split a function name, an argument name or the closing parameter delimiter. Unclosed arguments and abandoned drafts must remain visible without entering the tool queue. Only the existing parser creates a structured call and only `server/turn.ts` proposes it after completion.

### What warrants a second pair of eyes

Review connection cancellation and the distinction between raw untrusted markup and approved arguments. The Rust test inserts a delivery event while the tool name is still incomplete and asserts that the event precedes the second fragment.

### What should be done in the future

Evaluate latency bins in an explicit instrumentation experiment. Preserving the existing program's per-microsecond bins makes the remaining statistic loss visible.

### Code review instructions

Run `cargo test --locked --offline -p serve --no-default-features --lib` and `cargo test --locked --offline -p serve --no-default-features --test pure qwen4_sse_stream`. All 31 library tests and two Qwen stream tests passed. The complete-call surface still passed its single and parallel tool tests.

### Technical details

A `tool.delta` carries `id`, `seq`, `call_id`, `first` and `text`. The final `tool.call` replaces the draft with authoritative parsed arguments. Ordinary OpenAI streams continue to use the existing complete-call callback.

## Step 4: Render live source, colored traces and YAML receipts

Displayed growing tool input in the original Relay tool card, fixed the event viewer after rollover and verified the artifact stays mounted while inspecting GPU usage.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Build and verify the Relay inference workbench in DC-023, preserving enough evidence for independent review.

**Inferred user intent** — Edit inference programs manually or from an external coding session, then compare their behavior in a real coding chat. Keep the in-app agent separate from the program editor.

**Commit (code)** — bcce093

### What I did

Used Relay's `ChatToolArgumentsPatch` and `RunReducer` with a Qwen display mode. Added a growing character count, escaped source, caret, tail following and incomplete status. Set the generation default to 8,192, matching the server's standard response allowance and covering the measured 5,367-token game. Explicit chat settings take precedence.

### Why

The Events tile was tracking the length of a capped array, so after 3,000 entries it would stop appending. An absolute position and removal of expired rows keep the latest entries in view. The instrumentation panel has a separate per-call record.

### What worked

`scripts/02-stream.py` captured live HTML, interleaved trace events, the approval boundary and the same interactive Sudoku document after switching to Metrics. The final test observed HTML at 2.05 s and approval at 32.75 s. It saw 958 events and reported zero lost events, zero overwritten records and 687 dropped statistic updates.

### What didn't work

An earlier Results screenshot showed a blank preview. `renderDock` detached the iframe, destroying the loaded game. A Chromium probe moved an iframe with `moveBefore` and read its original marker 42. The revised dock moves connected views before removing the previous layout. The test now verifies a marker inside the actual game. The first sandboxed project test could not open Bubblewrap namespaces. It passed with the required namespace access.

### What I learned

`RelayCore.toYAML` serialized GPU execution, nested data, empty lists and quoted string IDs in the probe. The existing `hl` renderer supports YAML. Reused both and extended the token colors. Width is solid blue, matched positions are dashed rust and trace labels use teal. The line pattern also distinguishes series without color.

### What was tricky to build

An iframe remounted after being hidden has a new browsing context. The preview supplies source to each new context and avoids re-sending it to the current one. The tool card never runs the markup. The artifact appears only after the approval step in Ask mode.

### What warrants a second pair of eyes

Check the draft and final state transitions, scroll position, both light and dark token palettes and escaped source. The new loss message names the affected program, call and measurement category. The GPU receipt is still the exact worker result. YAML is a presentation choice.

### What should be done in the future

Long sessions could benefit from measuring widget redraw cost. The Vite production build still warns about its roughly 750 kB client chunk. No additional code-splitting was introduced for these changes.

### Code review instructions

Run `pnpm test` and `pnpm run build` from the workbench directory. Twelve tests passed. Both scripts passed with a disposable project in Chrome 138. See the screenshots below. Use a fresh browser profile for repeatable runs.

### Technical details

Built the CUDA release into a separate directory on bling. Tested on a second loopback port, verified the old engine had no active requests, and moved the streaming build to the original endpoint. The initial check ran during mode publication. A subsequent check returned all four mode references and HTTP 200. Shut down the QA publisher, tunnel and engine. One Qwen4 DFlash2 process remained.

### Browser evidence

The counter and JavaScript sessions used a disposable project. The browser was closed before starting the Sudoku session.

![The approved counter app](../various/dc023-artifact.png)

![A JavaScript tool reading the inference snapshot](../various/dc023-run-js.png)

![A detached verification chart](../various/dc023-tile.png)

![The two versions of the counter](../various/dc023-diff.png)

![The growing Sudoku source and verification rounds before a complete tool call](../various/dc023-live-code.png)

![The raw tool and program stream during source generation](../various/dc023-live-events.png)

![The approved app stays mounted while the GPU execution receipt is expanded as YAML](../various/dc023-results-yaml.png)

## Step 5: Export selected measurements, a chat turn and recorded token IDs

A metrics report can include every invocation for the selected answer. The panel picker produces a separate report with only the chosen views and their display data. The optional chat export adds the current prompt, answer paragraphs and generated tool input. It excludes previous turns, other branches, tool outputs and file diffs.

### Prompt Context

**User prompt (verbatim)**

> Ok, can I also have a "export to HTML" and other options for the metrics view? so I can export all the metrics but also just some of the graphs or so? [Image #1]
>
> do you have also enough metadata to like, add the inference round HTML from the chat in there too? so we get the actual tokens and such?

**Assistant interpretation** — Reuse the existing Relay exporter for the inspector. Preserve the selected call or answer and distinguish the measured token stream from the saved chat text.

**Inferred user intent** — Share the measurements independently or include enough generated content to study what happened in each verification round.

**Commit (code)** — `2932dac` and `a4f5178`.

### What I did

Added an Export menu to the toolbar, the tab context menu and each widget. The interactive HTML viewer uses Relay's chart and table renderers. Extended the normalizer to validate entire captured series during export. The live row limits still apply to the dashboard. Recorded a paragraph's invocation ID when first receiving it. Added the separate operator-selected TraceTokens mode.

### Why

A screenshot omits samples outside the live chart. The selected answer contains per-call events even after the chat event viewer has rolled over. Text patches do not reliably identify tokens. The delivery hook supplies the actual index and ID.

### What worked

The 503-point fixture produced 14 downloads, including an offline two-panel report, one scoped call, the selected chat turn, raw measurement data, and chart SVG, PNG and PDF. The chart contained 503 points while the dashboard displayed 500. Twelve workbench tests and the production build passed. The real Spark HTTP probe produced 55 IDs and eight rounds. In a separate Chrome session the saved report matched all 54 output IDs against eight rounds. Both counts matched their own completion records.

### What didn't work

Earlier chats lack exact output IDs. Older multi-call answers have paragraphs without a saved invocation ID. The full answer remains available through All calls. A synthetic run logged a failed favicon request from the private browser profile. The HTML files were opened offline with no application server.

### What I learned

The first output token precedes speculative verification. Stop callbacks can terminate a round without sending the terminal token. The ID table uses the first callback index and callback count and displays only recorded deliveries.

### What was tricky to build

Filtering out unrelated panels requires limiting the serialized objects as well as the rendered views. The exporter constructs a fresh bundle and snapshots the invocation data when the menu opens. The test checks the serialized data and includes a literal closing script tag in program output to exercise the embedding rules.

### What warrants a second pair of eyes

Output IDs are reconstructible content. Full HTML, JSON and event CSV exports from TraceTokens include them. The normal Trace mode remains available for sessions that should not record those IDs. The response option can include generated code. Relay's saved card limits can shorten source on reload.

### What should be done in the future

If per-token text becomes necessary, decode the ID sequence with the exact model tokenizer. Retain byte offsets where characters span two or more token IDs.

### Code review instructions

From the checkout root, build the workbench and run `python3 ttmp/2026/12/20/DC-023--relay-workspace-and-javascript-for-inference/scripts/03-metrics-export.py --chrome /usr/bin/google-chrome`. The synthetic test supplies all model responses. The separate `scripts/04-token-report.py` test uses a public counting prompt on port 4174. It reopens the downloaded file in a fresh offline browser context.

### Technical details

The request start hook saves the output budget. At each round, `budget - remaining` gives the first callback index. The viewer groups observed delivery indices in the half-open range starting there and extending for `callback_count` positions. The compiler uses `tk.ir('inference-program')` in `tools/decoding-compiler/programs.mjs`, and `compileHandler` verifies SSA before producing the instruction stream.

![Metrics export menu](../various/dc023-export-menu.png)

![Choosing two panels](../various/dc023-choose-panels.png)

![Offline report with per-call results](../various/dc023-offline-metrics.png)

![Delivered IDs from the counting prompt](../various/dc023-token-report.png)
