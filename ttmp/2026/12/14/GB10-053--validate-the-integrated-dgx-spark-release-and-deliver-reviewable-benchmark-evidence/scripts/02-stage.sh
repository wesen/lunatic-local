#!/bin/bash
# Supply a parent directory on the Spark already used for these tests, a new simple name and the pinned code tip.
set -euo pipefail
root=$1
tree=$2
commit=$3
[[ "$root" =~ ^/tmp/[a-zA-Z0-9.-]+$ && "$tree" =~ ^[a-z0-9]+$ && "$commit" =~ ^[0-9a-f]{40}$ ]]
test "$(git rev-parse "$commit")" = "$commit"
git merge-base --is-ancestor 9ce565ee775e8e487afc2bd94ff631d555b9a2e9 "$commit"
test -z "$(git ls-tree "$commit" ttmp)"
d=$(realpath "$(dirname "$0")")/.external
mkdir -p "$d"
tarball="$d/$commit.tar"
git archive -o "$tarball" "$commit" Cargo.toml Cargo.lock README.md crates
sha256sum "$tarball"
git rev-parse "$commit" "$commit:crates"
unpack=$(mktemp -d "$d/archive.XXXXXXXX")
tar -xf "$tarball" -C "$unpack"
( cd "$unpack"; find Cargo.toml Cargo.lock README.md crates -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum ) > "$unpack/.files.sha256"
wc -l "$unpack/.files.sha256"
sha256sum "$unpack/.files.sha256"
date -u
tar -C "$unpack" -cf - Cargo.toml Cargo.lock README.md crates .files.sha256 | \
  ssh manuel@bling.local "cd '$root' && mkdir '$tree' && cd '$tree' && tar -xf - && sha256sum -c --quiet .files.sha256 && sha256sum .files.sha256 && echo '$commit' >.probe-root && cat .probe-root"
date -u
