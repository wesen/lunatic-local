#!/bin/bash
# Install beside lunatic-local and the q4 and draft model directories on the Spark.
set -euo pipefail
cd "$(dirname "$0")"
exec ./lunatic-local serve "$PWD/q4" --draft "$PWD/draft" --tp 1 --slots 1 --ctx 32768 \
    --reasoning-effort none --host 127.0.0.1 --port 18672
