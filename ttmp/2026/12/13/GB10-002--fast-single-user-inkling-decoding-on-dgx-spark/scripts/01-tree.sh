#!/bin/bash
# Create a new clean experimental tree. Overlay the desired engine revision before building.
set -euo pipefail
[[ "$1" =~ ^[a-z][a-z0-9-]+$ ]]
test ! -e "$1"
mkdir "$1"
git -C repo archive HEAD | tar -x -C "$1"
git -C repo rev-parse HEAD
touch "$1/.probe-root"
date -u
