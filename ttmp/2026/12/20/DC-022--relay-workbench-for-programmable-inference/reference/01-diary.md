---
Title: Diary
Ticket: DC-022
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/serve/src/http/inference.rs
      Note: Stream Qwen4 tool calls and program events
    - Path: repo://tools/decoding-compiler/workbench/README.md
      Note: Start and operate the local workbench
    - Path: repo://tools/decoding-compiler/workbench/server/catalog.ts
      Note: Watch files and retain mode dependencies
    - Path: repo://tools/decoding-compiler/workbench/server/tools.ts
      Note: Isolate the separate coding project
    - Path: repo://tools/decoding-compiler/workbench/server/turn.ts
      Note: Run multi-call turns and await permission
    - Path: repo://tools/decoding-compiler/workbench/src/Inspector.tsx
      Note: Render measurements and model widgets through Relay
    - Path: repo://tools/decoding-compiler/workbench/src/metrics.ts
      Note: Compute dashboard bindings and weighted medians
    - Path: repo://ttmp/2026/12/20/DC-022--relay-workbench-for-programmable-inference/scripts/02-browser.py
      Note: Reproduce the browser workflow with disposable copies
    - Path: repo://ttmp/2026/12/20/DC-022--relay-workbench-for-programmable-inference/various/browser-measurements.json
      Note: Eight completed invocations and measured widths
ExternalSources: []
Summary: Edit and reload inference modes while running a scoped coding agent on Qwen4.
LastUpdated: 2026-12-20T13:58:31.50925671-05:00
WhatFor: Design, implementation and verification of the local Relay workbench
WhenToUse: When extending the editor, coding tools, engine integration or inspector
---

## Step 1: Trace the two applications and deliver the guide

I followed Relay's chat reducer and Lunatic's Qwen4 stream to identify what the workbench can reuse. I opened DC-022, wrote the implementation guide and delivered it before starting the feature.

### Prompt Context

**User prompt (verbatim)**

> Ok, use as much of the relay codebase as is relevant.
>
> And yes in a second step we'll add self-editing, but not yet.
>
> Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.
>
> Then implement, commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> Take screenshots as needed for the diary and the ultimate report.
>
> Once done,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
>  Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Build and verify the Relay inference workbench in DC-022, preserving enough evidence for independent review.

**Inferred user intent** — Edit inference programs manually or from an external coding session, then compare their behavior in a real coding chat. Keep the in-app agent separate from the program editor.

**Commit (code)** — Design at `64fd0d0`

### What I did

Inspected `apps/relay/js/core.js`, `chat.js`, `views.js`, the native Qwen prompt renderer and the versioned catalog. Wrote five acceptance tasks and related the serving and compiler sources.

### Why

The user wants the same coding environment while keeping policy authorship outside the assistant. The design places two separate directories under different permissions.

### What worked

`node --test apps/relay/test/core.test.js` passed. A direct Node import returned one insertion and one deletion for a single line change. The existing source compiler changed only AdaptiveSpeculation on a threshold edit. Both guide JSON examples parsed.

### What didn't work

`bwrap --unshare-all --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 --dev /dev --proc /proc --clearenv -- /bin/echo probe` first reported `bwrap: loopback: Failed to create NETLINK_ROUTE socket: Operation not permitted`. The same isolated probe with approval outside the workspace sandbox printed `probe`. `pnpm view react version --offline` reported `ENOTCACHED`, so I started a scoped install with pnpm.

### What I learned

An invocation pin lasts for only one upstream call. A workbench has to hold the selection across the entire tool loop, including a human decision.

### What was tricky to build

Slop owns the provider and workspace API in Relay. The reducer has no DOM dependency, making direct reuse possible while moving project operations to the local service.

### What warrants a second pair of eyes

Review the separation of project paths from source files and the terminal state of suspended tool calls.

### What should be done in the future

Extend the native stream and exercise a real tool history before final browser testing.

### Code review instructions

Read the linked design document, especially its worked example of versions nine, thirteen and seventeen. Compare with baseline `64fd0d0`.

### Technical details

`remarquee upload bundle` confirmed `OK: uploaded DC-022 Relay workbench for programmable inference.pdf -> /ai/2026/12/20/DC-022`. The source was reviewed for project location, historical revision semantics and tool message structure.

## Step 2: Stream native calls and round-trip tool results

The first Spark run returned a prose refusal. I made the coding role and available tools explicit in the system prompt. The model proposed a structured read and explained the subtraction bug after receiving its result.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Build and verify the Relay inference workbench in DC-022, preserving enough evidence for independent review.

**Inferred user intent** — Edit inference programs manually or from an external coding session, then compare their behavior in a real coding chat. Keep the in-app agent separate from the program editor.

**Commit (code)** — 8428eb6

### What I did

Reused `drive_openai_chat_stream_inner` and the Qwen4 renderer. Added typed calls, tool history and finish reasons to `crates/serve/src/http/inference.rs`. Compiled release on bling and forwarded its isolated port to the workstation.

### Why

The same provider must expose text, calls and private program observations with one invocation sequence. The coding assistant must execute only a complete proposal.

### What worked

31 library and 30 pure tests passed. The live call had id `call_2_0` and path `sum.py`. The follow-up received the supplied file text and identified the bug in 26 tokens. This probe uses a fixed result, not a disk operation.

### What didn't work

`PYTHONPATH=tools/decoding-compiler python3 -B ttmp/2026/12/20/DC-022--relay-workbench-for-programmable-inference/scripts/01-tool-call.py http://127.0.0.1:18765 test-operator` initially reported `ValueError: not enough values to unpack (expected 1, got 0)`. See `various/initial.jsonl` for the model's response. The revised system instruction fixed this case.

### What I learned

Supplying a tool schema allows a call but does not compel the model to use it. We need a coding-specific system instruction and visible failures.

### What was tricky to build

The chat decoder flushes its own SSE buffer after each delta. The programmable stream must queue both the call and any available observations before that flush, with a final drain after the worker signals completion.

### What warrants a second pair of eyes

Check that incomplete textual call-like output never reaches the executor. Review the ID match in the Qwen4 history and the server-side tool allowlist.

### What should be done in the future

Exercise the complete loop with the actual browser and filesystem tools.

### Code review instructions

Run `cargo +1.90.0 test --offline --locked -p serve --lib --test pure`. Inspect `scripts/01-tool-call.py` and compare the two JSONL files.

### Technical details

Node 24.18.0 exposed the directory watcher, fetch and argument parser. A pnpm install completed and the React, Redux, Lucide and CodeMirror import probe rendered an SVG and verified a five-character editor document.

### Instrumentation request received while implementing

**User prompt (verbatim)**

> you can ofc reuse the widgets and UI DSL and all that for instrumentation purposes themselves, not just as language for the chatbot to use (especially since we will unify them in the next ticket).

I selected the same Relay widget model for program measurements and chatbot-created displays. The current ticket will expose data bindings through editable JSON. General language unification stays in the next ticket.

## Step 3: Keep a version across tool calls and isolate the project

I implemented a Node service and brought over the relevant Relay reducer, line comparison and widget modules. A local API request against the Spark read the fixture, ran two deliberately failing tests inside the sandbox and explained the bug.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Build and verify the Relay inference workbench in DC-022, preserving enough evidence for independent review.

**Inferred user intent** — Edit inference programs manually or from an external coding session, then compare their behavior in a real coding chat. Keep the in-app agent separate from the program editor.

**Commit (code)** — ba9e5cc

### What I did

Wrote `server/catalog.ts`, `engine.ts`, `turn.ts`, `tools.ts` and `main.ts`. Added `trace.inference` with the same observer in two modes. Reused the six widget normalizers and renderers from Relay with a bounded diff and cleanup for the chart observer.

### Why

The user can compare modes and edit source externally while a turn waits. I retained the previous good source and active leases, reused unchanged definitions and limited reclamation to locally created revisions.

### What worked

The directory replacement test retained a leased mode across two newer releases. The live Trace request returned 27 program events, a read call and a real `python3 -m unittest` command. The fixture correctly failed with `-7 != -1` and `1 != 7`. All five backend tests and `pnpm exec tsc --noEmit` passed.

### What didn't work

The command isolation probe initially reported `bwrap: --disable-userns requires --unshare-user`. I explicitly requested a user namespace and verified Python and writes inside the temporary filesystem. The first `pnpm test` reported `AssertionError [ERR_ASSERTION]: Missing expected rejection.` at workbench.test.ts:77. The decline branch ran on cancellation. I added signal checks after the approval wait and before each new generation.

### What I learned

The tool-history parser produced a pair of calls in one generation. They must execute in order, each with its own approval. A stable program digest avoids updating the unaffected sibling mode.

### What was tricky to build

The assistant can execute commands on a filtered snapshot. Its edits persist only through file tools. This separates the watched sources and limits changes to the selected project even in Auto mode.

### What warrants a second pair of eyes

Check path resolution, symbol and hard link rejection, the disjoint directories and lease disposal. The test assumes a local, operator-controlled project with no concurrent hostile filesystem process.

### What should be done in the future

Test the operator interface on a browser, including hot reload and instrumentation widgets.

### Code review instructions

From `tools/decoding-compiler/workbench`, run `pnpm test` on a Linux host with Bubblewrap user namespaces and inspect the saved sample source in `example/`.

### Technical details

A source compile failure leaves the old deployment selectable. The new source remains visible for repair. Output from each command is clipped for prompt use. The accepted tool policy is independent of mode selection.

## Step 4: Implement one widget path for chat and measurement

I built the React application around the Relay reducer and its original six widgets. The same stats renderer can now receive arguments supplied by the model or fields computed from program records.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Build and verify the Relay inference workbench in DC-022, preserving enough evidence for independent review.

**Inferred user intent** — Edit inference programs manually or from an external coding session, then compare their behavior in a real coding chat. Keep the in-app agent separate from the program editor.

**Commit (code)** — f596a06

### What I did

Added the CodeMirror editor with schema completions, publication, diagnostics, numeric parameter controls, source comparison and restoration. Built a local transcript with branches, answer versions, tool cards and per-call inspection. Connected RTK Query's state cache to the change stream. Documented setup and data bindings in `workbench/README.md`.

### Why

An operator should be able to make a new channel useful without changing the renderer or the engine. The inspector resolves a string such as `$events.round` before calling the existing Relay normalizer. No expression evaluator is needed.

### What worked

`pnpm run build` passed TypeScript and built 1,957 modules. The only JavaScript bundle was 940.35 kB minified and 304.38 kB compressed. `pnpm test` passed all six cases including a two-invocation example with unequal run times and a median spanning two histogram bins. A probe of the cached Prettier CLI produced `const x: number = 2`.

### What didn't work

Vite warned `Some chunks are larger than 500 kB after minification`. Most of the application, including the editor and Markdown renderer, is visible at launch. I left a single local browser bundle. The original chart labels overlapped at coincident end positions. I removed those labels and separated the legend entries.

### What I learned

A final result can contain an empty record for a program that chooses a width. Only programs declaring reduction fields contribute to those totals. A second run with the same text response can have a different set of events.

### What was tricky to build

The reducer updates mutable parts incrementally. Rebuilding it on each render would lose the identity of an approval. I held one reducer per answer, repainted on animation frames and serialized the finished transcript. Invocation start and completion records remain independently inspectable.

### What warrants a second pair of eyes

Review `src/metrics.ts` for aggregate time and histogram units. The summary assumes the example field names. Results preserve all program records. Browser local storage has a quota and keeps project excerpts. Clearing a conversation does not undo edits.

### What should be done in the future

Keep shared syntax for model and operator authoring in the next ticket. This ticket deliberately accepts declarative widget JSON and field references.

### Code review instructions

Follow one record from `src/api.ts` to `src/run.ts`, then through `src/metrics.ts` to `src/Inspector.tsx`. Compare the tool presentation in `src/Chat.tsx`. Run `pnpm test` and inspect `test/metrics.test.ts`.

### Technical details

The operator selects the mode independently of the source tab. A live selection follows new deployments. An exact pin must still be available at submission. Running turns retain a lease even across subsequent publications. A project path digest separates local histories for equally named directories.

## Step 5: Test a live deployment change during tool approval

The final Chromium run held `Trace@48` for four model calls while the watched file advanced to `Trace@51`. The next chat used the new version. Regenerating it with `TraceFour@52` changed the observed widths.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Build and verify the Relay inference workbench in DC-022, preserving enough evidence for independent review.

**Inferred user intent** — Edit inference programs manually or from an external coding session, then compare their behavior in a real coding chat. Keep the in-app agent separate from the program editor.

**Commit (code)** — f596a06

### What I did

Ran `scripts/02-browser.py` in tmux against the loopback Node service, a separate single-slot Qwen4 CUDA process on bling and disposable copies of the Python project and inference sources. Checked approval, editing, command execution, history after reload, two versions of the same prompt, a branch, raw events, an operator-defined table, broken source recovery, a conflicting draft, Ctrl+S, a manual pin and 390-pixel layout.

### Why

Pausing on the first read lets the test replace the source between two invocations without guessing GPU timing. A subsequent unchanged read-only prompt with `show_widget` tests both the actual native widget path and policy selection without editing the project twice.

### What worked

Invocations 37 through 40 returned 141 tokens in 2,060,633 worker microseconds. The file edit changed subtraction to addition. Both Python tests passed. All four start records named the original mode. The table bound to `$events.round` showed 31 rows for the fixed-width answer. Final checks printed `Save and reload OK` and `Pin and mobile layout OK`.

### What didn't work

`02-browser.py` first failed in `wait_for_function` with `Evaluating a string as JavaScript violates the following Content Security Policy directive`. I used a locator assertion and kept the policy. A second run hit `Locator.click: Timeout 20000ms exceeded` because it clicked Approve twice. I waited for the exact button to detach. The initial evidence reducer raised `KeyError: 'accepted'` on Narrow's result. I scoped it to RoundTrace. The shell shim said `pyenv: black: command not found`. The installed writehere-env executable formatted a one-line probe and then the script.

### What I learned

The comparison produced identical 70-token counts with different verification work. The native selector evaluated 172 positions. The fixed selector evaluated 124. The model supplied the demonstration widget's value from the prompt. The recorded test command in the first turn independently established that the tests passed.

### What was tricky to build

Regenerating the original edit prompt against the already fixed project led to an unhelpful proposed reversal in a preliminary read-only run. I replaced that comparison with the unchanged widget prompt. Branching restores history only. Reproduce code-changing trials on separate identical copies.

### What warrants a second pair of eyes

Review `various/browser-measurements.json` and the two answers in the comparison image. These are single observations. The second prompt is warm and timings include worker overhead. They establish that the mode choices reached the engine. They cannot establish a performance ranking.

### What should be done in the future

Retain a clean fixture for comparisons that edit code. A future benchmark needs repeated, order-balanced prompts and independent correctness checks.

### Code review instructions

Follow `workbench/README.md` using fresh `project/` and `programs/` copies under one fixture directory. Start the workbench with both explicit paths. Run `python3 scripts/02-browser.py FIXTURE --chrome CHROMIUM` from this ticket with Playwright installed. The test checks the server's project ID, uses the two-file example, modifies both copies and restores them. Keep it separate from the interactive instance.

### Technical details

Final run IDs 41 and 42 used Trace@51. IDs 43 and 44 used TraceFour@52. Both received the same temperature 0, seed 42 and limit of 512 tokens per generation. Aggregate throughput was 60.32 and 62.75 tokens per worker second respectively. Six workbench tests and 61 serving tests passed.

### Browser evidence

The first two views show a reviewed edit and a finished coding turn. The header advanced before the answer completed.

![Reviewing the code change with Trace@48 held](../various/dc022-approval.png)

![Two passing tests and the submitted revision](../various/dc022-complete.png)

These views compare the same read-only widget request, inspect a raw event and display a table bound directly to its channel.

![Two versions and their measurements](../various/dc022-compare.png)

![Raw program event](../various/dc022-events.png)

![Stats from the model and an operator table](../various/dc022-widgets.png)

The last view shows the compiler identifying a deliberately unknown hook.

![Compiler diagnostic and last good deployment](../various/dc022-invalid.png)

### Interactive handoff

After the tests I switched to a fresh dedicated Qwen4 process in the Spark tmux session `dchookwb22live`. The previous user service remained running. I generated a fresh operator credential after a successful random-byte probe and sent only its digest policy to the Spark. The workstation sessions `relay22-tunnel` and `relay22` serve the workbench at http://127.0.0.1:4174 and watch the real programs directory. The project is a separate fresh example copy. A live readiness turn returned text, event, result, completion and turn termination. The new process has its own revision numbering.

### Project report publication

I rendered both report diagrams with Mermaid, verified the four linked PNGs against the ticket copies and pushed the report with those screenshots in go-go-parc commit `a908b11`. The remote main branch matched that commit. All five ticket tasks were checked, and docmgr doctor reported that all checks passed. The report is stored at `Projects/2026/12/20/PROJECT REPORT - DC-022 - Editing and measuring live inference programs in Relay.md`.
