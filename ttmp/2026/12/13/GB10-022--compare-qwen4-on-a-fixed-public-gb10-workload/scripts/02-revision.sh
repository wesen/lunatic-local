#!/bin/bash
# Resolve the revision printed next to the Spark result without changing checked out files.
set -euo pipefail
date -u
cd /home/manuel/code/others/llms/ninfer
git rev-parse HEAD --is-shallow-repository
ref=c64a4600f
if ! git rev-parse --quiet --verify "$ref^{commit}"; then
    git fetch --quiet --unshallow origin master
fi
git rev-parse --verify "$ref^{commit}"
git log -1 --format='%H %ci %s' "$ref"
git log -1 --format='%H %ci %s' -- examples/cli/messages/scenario_structured_jsonl.json
git diff --stat "$ref" dc60e8e94c3562386389b3ded024223e7000ffd1 -- tools/bench examples/cli
git show "$ref:examples/cli/messages/scenario_structured_jsonl.json" | sha256sum
git status --short
date -u
