#!/bin/bash
# Run in the source checkout. Supply a full code-only branch tip, for example the one in 01-host.txt.
set -euo pipefail
d=$(realpath "$(dirname "$0")")
testdir=$(realpath ttmp/2026/12/14/GB10-054--integrate-the-v0-4-8-cuda-and-serving-changes-without-losing-gb10-results/scripts)
id=$1
test "$(git rev-parse gb10-spark)" = "$id"
git merge-base --is-ancestor 9ce565ee775e8e487afc2bd94ff631d555b9a2e9 "$id"
git diff --exit-code "$id" HEAD -- . ':(exclude)ttmp'
mkdir -p "$d/.external"
work=$(mktemp -d "$d/.external/check.XXXXXXXX")
date -u
git clone --quiet --local --single-branch --branch gb10-spark --no-tags . "$work"
cd "$work"
git rev-parse HEAD HEAD:crates
test "$(git rev-parse HEAD)" = "$id"
test ! -e ttmp
git status --short
git diff --check 9ce565ee775e8e487afc2bd94ff631d555b9a2e9 HEAD
git archive HEAD Cargo.toml Cargo.lock README.md crates | sha256sum
echo 'SUITE portable'
bash "$testdir/01-host.sh"
bash "$testdir/02-stack.sh"
echo 'SUITE default-tests'
cargo +1.90.0 test --workspace --locked --no-fail-fast -- --test-threads=1
git status --short
date -u
