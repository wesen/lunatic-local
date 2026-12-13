#!/bin/bash
set -eu
sed 's@target/debug@target/release@g' 04-run.sh > release-cli.sh
sed 's@target/debug@target/release@g' 09-serve.sh > release-stream.sh
bash release-cli.sh baseline > release-cli.txt 2>&1
bash release-stream.sh > release-http.txt 2>&1
grep 'out=160 ' serve.log >> release-http.txt
