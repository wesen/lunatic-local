#!/bin/bash
set -eu
python3 18-routing.py
cd repo
CUDA_ARCHS=sm_121a CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 \
  ~/.cargo/bin/cargo build --locked --no-default-features --features cuda --bin perf_inkling
cd ..
INK_LOG_SPEC=1 repo/target/debug/perf_inkling --model /home/manuel/data/inkling/models/Inkling-2-Mini --ctx 32768 --tp 1 --iters 128 >routes.txt 2>counts.txt
python3 20-count.py
