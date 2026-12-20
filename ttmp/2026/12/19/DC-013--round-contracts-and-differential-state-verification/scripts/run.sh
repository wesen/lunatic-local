#!/bin/bash
# In the Spark workspace with perf_qwen4_cuda, ../q4 and ../draft.
set -eu
sha256sum ../q4/{config.json,model.safetensors.index.json,tiktoken.model,tokenizer_config.json,hf_quant_config.json} ../draft/config.json >identities.txt
perf=(./perf_qwen4_cuda --model ../q4 --draft ../draft --ctx 4096 --chunk 512)
run_case() {
    output=$1
    shift
    rc=0
    "${perf[@]}" "$@" >"$output" 2>&1 || rc=$?
    echo "EXIT=$rc" >>"$output"
}
run_case handoff.txt --qualify-handoff
LUNATIC_SLOTS=2 run_case batch.txt --diagnose-batch --iters 64
python3 reduce.py
