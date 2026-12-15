#!/bin/bash
# Run from the checkout root. Keep the same private Pi session across both reads.
set -euo pipefail
d=$(realpath "$(dirname "$0")")
doc=$(realpath "$d/../design-doc/01-concurrent-prompt-reuse-for-qwen4-on-dgx-spark.md")
tag=$1
stage=$2
run=$d/.external/$tag
mkdir -p "$run"
common=(--no-extensions -e /home/manuel/.pi/agent/npm/node_modules/@lunaroute/pi-extension
        --no-context-files --no-approve --no-mcp --no-skills --no-prompt-templates
        --model lunaroute/deepseek-4.1-flash --thinking high
        --session-dir "$run" -p)
case "$stage" in
reader)
    test ! -e "$run/reader.md"
    sed '1,/^---$/d' "$doc" >"$run/body.md"
    sha256sum "$run/body.md" | cut -d' ' -f1 >"$run/body.sha256"
    flags=(--no-tools)
    prompt=$(cat "$d/02-reader.txt";printf '\n\n--- BEGIN DRAFT ---\n';cat "$run/body.md")
    ;;
source)
    test -s "$run/reader.md"
    test "$(cat "$run/reader.rc")" = 0
    test ! -e "$run/source.md"
    sessions=("$run"/*.jsonl)
    test "${#sessions[@]}" = 1
    flags=(--session "${sessions[0]}" --tools read,grep,find,ls)
    prompt=$(cat "$d/03-source.txt")
    ;;
*) exit 2;;
esac
date -u
pi "${common[@]}" "${flags[@]}" "$prompt" </dev/null >"$run/$stage.md"
date -u
test -s "$run/$stage.md"
wc -wc "$run/$stage.md"
