#!/bin/bash
set -euo pipefail
test "$(cat gb38-checkb.rc)" = 0
exec bash merge50/ttmp/2026/12/14/GB10-050--rebase-the-dgx-spark-implementation-and-preserve-public-research-history/scripts/07-wave.sh merge50 hc38b
