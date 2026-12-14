---
Title: Experiment log and numerical results
Ticket: GB10-054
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
LastUpdated: 2026-12-14T17:27:32.141112904-05:00
WhatFor: ""
WhenToUse: ""
---

## A01 · 2026-12-14 22:26–22:29 UTC · Detect and freeze a second upstream release

From the checkout root, `git ls-remote origin refs/heads/main` returned `9ce565ee775e8e487afc2bd94ff631d555b9a2e9`. Fetch via `git fetch --no-tags origin main`. The 8 commits after `2f366c82afd8957118ec0a5f4e38f74fd9995d72` change 43 files, adding 7,663 lines and removing 888. See [00-review.sh](../scripts/00-review.sh) and [its output](../scripts/00-review.txt) for the full hashes and 13 shared files. A same-commit `git merge-tree --write-tree HEAD HEAD` probe returned the exact root tree `be18c3c66425512dc5ff18bfadfad19816e0abfa`. The mixed preview returned 1 with eight conflict regions across four files. The CLI usage, CUDA engine imports, HTTP generation handlers and pure HTTP tests require review. The other nine overlaps merged textually.

Reused the GB10-002 archive scan and push. The previous implementation is `2c4b7b6cf90eda04540b6b8c34a2fbb591322d43` (45 local commits). The research head `883b1e0d0de2cd69b91667021784b5998b60e0ba` (175 local commits) passed the scan of 2,302 blobs, 89 gzip payloads, 158,588,916 examined bytes and zero flagged matches. [00-freeze.sh](../scripts/00-freeze.sh) verified the existing heads, checked the trees outside `ttmp`, created two additional branch names, pushed and independently read both back. See [receipt](../scripts/00-freeze.txt). The v0.4.5 snapshots remain in place. The default upstream branch is untouched.

## A02 · 22:29 UTC · Define the integration and comparison

The supported domain remains one Linux ARM64 DGX Spark, one CUDA device, native Qwen4 and Inkling targets, and the GB10-053 QSC model matrix. Upstream adds Q8_0 expert decode with packed scale and weight loads, a PP×TP pipeline for larger GGUF models, and substantial Metal multi-turn work. No upstream edit touches the native Qwen4 runner, DFlash2, hyper-connection projections, sparse selection or the measured Inkling attention and MTP translation units. The Q8_0 change is in the same module as the earlier missing waits but in different functions. Test cubin loading, QSC parity and producer ordering in the merged release. No multi-device speed claim follows from the new code.

Merge the new release into the published history so existing clients can fast-forward. A second linear replay would require replacing both public heads and changing most local commit identities. The previous rebase already established a linear 0.4.7 baseline. Check that filtering out `ttmp` preserves that implementation as an ancestor, the new upstream commit as another ancestor and all non-ticket root entries byte for byte. Keep old instrumented jobs on pinned trees. Resolve cancellation guards, the shared reasoning parser and explicit thinking options together. Use the same host suite as GB10-050, the updated native tests, and controlled services on the same device before qualifying the release.
