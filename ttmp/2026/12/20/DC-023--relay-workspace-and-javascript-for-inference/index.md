---
Title: Relay workspace and JavaScript for inference
Ticket: DC-023
Status: complete
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Interactive Relay coding chat, JavaScript tools, live source, inference telemetry and portable HTML.
LastUpdated: 2026-12-20T15:14:24.346428633-05:00
WhatFor: ""
WhenToUse: ""
---

# Relay workspace and JavaScript for inference

This follow-up to DC-022 brings the original Relay workspace to programmable Qwen4 inference. The model can operate on a separate coding project, create versioned artifacts, use page tools and report results. The operator owns the inference program sources.

- [Implementation diary and screenshots](reference/01-diary.md)
- [Workbench instructions](../../../../../tools/decoding-compiler/workbench/README.md)
- [Inference API](../../../../../tools/decoding-compiler/INFERENCE.md)

## Reproduce the browser checks

Use a separate QA workbench with the sample coding project. Copy the supplied programs to the QA directory so no one edits a live program during the test. Start it in tmux using the README instructions and pass `--port 4175`. Supply a dedicated Qwen4 DFlash2 server with the streaming change, loopback tunnel and operator token file. The scripts require Python Playwright and Chromium. Each creates a fresh browser session. From this ticket directory run

```sh
python3 scripts/01-relay.py --chrome /usr/bin/google-chrome
python3 scripts/02-stream.py --chrome /usr/bin/google-chrome
```

The first session verifies an approved interactive counter, a JavaScript call, widget creation, a detached chart, editing, offline HTML, a project file read, regeneration, comparison and a branch. The second uses the reported Sudoku prompt. It checks that HTML and trace events advance before approval, that approval is required for a live iframe and that inspecting YAML keeps the loaded game. Screenshots are written under `various/`. These are live-model smoke tests. Different models or prompts can choose different tool sequences.

## Reading the evidence

In the last run the first model call emitted 5,367 output tokens. The first recorded HTML observation was at 2.05 seconds and approval at 32.75 seconds. The model delivered 958 verification events. The receipt reported zero event losses and 687 dropped statistic updates. Count those separately. Timing includes the browser and network. No performance improvement is inferred from these runs.
