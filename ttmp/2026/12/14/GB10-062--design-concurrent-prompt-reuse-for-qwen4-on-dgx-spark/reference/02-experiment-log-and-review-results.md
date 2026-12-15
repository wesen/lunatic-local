---
Title: Experiment log and review results
Ticket: GB10-062
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Follow the investigation, proposed policy experiment and reading review."
LastUpdated: 2026-12-14T20:39:48.514164819-05:00
WhatFor: ""
WhenToUse: ""
---

## P01. Determine which common token positions are recoverable

At repository revision f5cb7a4, run `python3 scripts/01-checkpoints.py` from the ticket using Python 3.11.3. The raw result is [01-results.txt](../scripts/01-results.txt). Each byte stands for one invented token. The toy case checks a two-member wave at a four-token chunk and the reversed follow-up. For the larger case, four requests share 20,000 IDs, then 2,000, 3,000, 1,000 and 4,000 distinct suffix IDs. A second wave in reverse order appends one ID to each original request. No active request finishes during a wave.

Cold start always replays the entire prompt. Local reads only available destinations. Last also reads other slots' last full chunk or an identical prompt end. Fork adds one earlier aligned point selected using the remaining requests. The first three conditions all require 90,000 initial rows at both sizes. Fork requires 40,848 at 4,096 and 34,704 at 2,048. The repeated local, last and fork treatments each require 8,084 and 3,988 rows respectively. Passwords, chat histories and real inference are absent from this simulation.

Changing position zero removed all sharing. A staggered request with a prior terminal state and no earlier shared checkpoint also missed. The script verifies the first-wave totals over all 24 permutations at both chunk sizes. It assumes storage succeeds and omits GPU operations, exact duplicate grouping, sampling, eviction pressure and transport. The earlier single-slot HTTP comparison belongs to GB10-061, scripts/11-live.txt.
