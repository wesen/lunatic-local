---
Title: Experiment log and numerical results
Ticket: GB10-050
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
LastUpdated: 2026-12-14T15:15:59.591662797-05:00
WhatFor: ""
WhenToUse: ""
---

## U01. Preserve the two pre-integration histories

On 2026-12-14 at 20:11 UTC, `git remote -v` identified the upstream as `lunaroute/lunatic-local`. The GitHub repository metadata and `gh api user --jq .login` identified the public parent and the account `wesen`. `gh repo fork --help` confirmed the switches for preserving the current checkout. Created the fork with `gh repo fork lunaroute/lunatic-local --clone=false --remote=false`. Verified the public parent, fork relationship and push permission with `gh api repos/wesen/lunatic-local` using only the four relevant metadata fields. Added `fork` as `ssh://git@github.com/wesen/lunatic-local.git`. Upstream remains `origin`.

Git 2.43.0 and git-filter-repo ed61b4050b71. A fresh bare test clone under GB10-002’s ignored `scripts/.external` produced 38 implementation commits and zero commits touching `ttmp` after `git filter-repo --quiet --path ttmp/ --invert-paths --refs 3b3fc97b35c64f1d2980006cc24f518d61032932..refs/heads/main`. The crate tree was `f8d70f66b998147c10d413727ee68662b30a7fa8` in both histories. Running [the review branch script](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-002--fast-single-user-inkling-decoding-on-dgx-spark/scripts/03-fork.sh) with `push` also compares root entry IDs, modes and names before publishing. The [archived code](https://github.com/wesen/lunatic-local/tree/gb10-spark-v045) at `85c2c4e33d49a0a7427c116814ba77a618a1e5fb` matched the [initial output](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-002--fast-single-user-inkling-decoding-on-dgx-spark/scripts/03-fork.txt) and the subsequent `git ls-remote` for the archive. The separate branch avoids requiring a reviewer of CUDA changes to download the profiler files.

The user authorized publishing the complete ticket history, including machine paths, prompts and logs. An initial `git cat-file --batch` probe on the tracked README returned a blob of 88,556 bytes. The [research branch script](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-002--fast-single-user-inkling-decoding-on-dgx-spark/scripts/04-research.py) checks the added Git objects, decompresses gzip payloads, prints only potential findings' locations and refuses to push on a finding. The [first seven hits](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-002--fast-single-user-inkling-decoding-on-dgx-spark/scripts/04-review.txt) were occurrences of a checkpoint prefix inside Rust symbols or test binary filenames. The [remaining match](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-002--fast-single-user-inkling-decoding-on-dgx-spark/scripts/04-initial.txt) came from Rust test names containing underscores. I restricted the Hugging Face token pattern to an alphanumeric payload and retested against a synthetic string. This heuristic does not guarantee absence of sensitive information. The [successful check and receipt](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-002--fast-single-user-inkling-decoding-on-dgx-spark/scripts/04-archive.txt.gz) for `python3 .../04-research.py push archive` covers 146 commits, 1,926 blobs, 51 gzip files and 148,954,325 bytes inspected. At 20:16 UTC [gb10-research-v045](https://github.com/wesen/lunatic-local/tree/gb10-research-v045) matched `e1e827c6c0ae2f9de81236b4c5f131ac205df39b`. The additional measurements gathered during publication were committed in `9382e46`.

## U02. Establish the integration base

At 20:15 UTC `git fetch --no-tags origin main` moved the upstream remote-tracking ref from `3b3fc97b35c64f1d2980006cc24f518d61032932` to `2f366c82afd8957118ec0a5f4e38f74fd9995d72`. `git rev-list --left-right --count HEAD...origin/main` yielded 146 and 11 at the first backup point. [The eleven changes](../scripts/00-upstream.txt) span 93 files, 12,022 insertions and 932 deletions. [Twenty-three paths](../scripts/00-overlap.txt) changed on both branches. Reproduce with `git diff --name-only 3b3fc97..2f366c8 | grep -Fxf <(git diff --name-only 3b3fc97..e1e827c)`. The intersections include host APIs and numerical kernels, making a text-only conflict count inadequate. Pin the before and after configurations. Keep pre-rebase experiments on their original trees.

Use a linear rebase on the full research branch to preserve the reviewable commit sequence. A merge would retain object IDs but put the two hardware implementations into a single integration diff. Preserve the old commit IDs on the archive for citation. The code branch is a deterministic projection of the full branch. The archive and exact previous remote tip permit an update with an explicit lease on that one fork ref. Leave the upstream remote untouched. Git's help confirmed `--no-update-refs` for keeping the archived pointers fixed.
