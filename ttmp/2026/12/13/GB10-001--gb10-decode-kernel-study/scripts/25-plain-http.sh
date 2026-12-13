#!/bin/bash
set -eu
sed -e 's@target/debug@target/release@g' \
    -e 's/--slots 1 --tp 1/--slots 1 --tp 1 --no-draft/' \
    -e 's/serve.log/plain-serve.log/' 09-serve.sh > plain-stream.sh
bash plain-stream.sh
