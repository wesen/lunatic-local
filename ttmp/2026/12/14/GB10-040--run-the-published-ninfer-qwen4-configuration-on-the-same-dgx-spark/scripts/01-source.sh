#!/bin/bash
set -euo pipefail
date -u
python3 -u "$(dirname "$0")/01-source.py"
date -u
