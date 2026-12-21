---
Title: Running and auditing the matched Qwen4 panels
Ticket: DC-025
Status: active
Topics: [analysis]
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Regenerate the frozen controllers, repeat the Spark measurements and inspect the evidence locally."
WhatFor: "Keep workload, clock and service choices consistent across experiments."
WhenToUse: "Before attributing a throughput difference to the compiler."
---

# Running and auditing the matched Qwen4 panels

The supported configuration is one Qwen4 HF target and its DFlash2 draft on a single GB10, one active caller and the greedy request settings in the DC-011 schedule. All launch paths refer to a private working directory next to the existing `q4` and `draft` model directories. No interactive server or operator socket participates. The measurements here include one other workbench process resident on the machine. The launcher records its presence. There is no claim of exclusive hardware occupancy.

## Audit the saved run

From the repository root, Python 3.11 and NumPy 1.26.4 suffice for the reduction. The gap reduction also uses the Python standard library. The browser check requires Playwright and an installed, sandbox-capable Chrome. The saved outputs below live in this ticket.

```sh
s=$(echo ttmp/2026/12/20/DC-025*/scripts)
p=$(echo ttmp/2026/12/19/DC-011*/scripts)
g=$(realpath ttmp/2026/12/19/DC-010*/scripts)
python3 -B "$p/test_paired.py"
python3 -B "$s/test_measure.py"
python3 -B "$s/measure.py" | diff "$s/report.json" -
(cd "$s/gaps" && python3 -B "$g/02-bound.py")
python3 -B "$s/08-browser.py" /opt/google/chrome/chrome
```

The JSON report retains all 14 policy comparisons, all per-family rates and build comparisons, failure lists, typed counting pairs, mixed-program results and the two-turn transcript timings. The HTML stays inside the synthetic JSONL records. The browser checker mounts it in an opaque-origin frame with isolated storage and networking disabled.

## Reconstruct the inputs

Install the existing authoring dependencies in `tools/decoding-compiler/PROGRAMS.md` with the compiler toolkit submodule at `77ed3c7`. Use a fresh directory for each attempt. These commands reconstruct the exact sixteen artifacts checked against the historical manifest. The 2026-12-20 acquisition reused the existing matching Spark artifacts. The local rebuild also verified every digest. Do not refit on evaluation questions.

```sh
python3 -B "$s/04-prepare.py" /tmp/dc025-input
curl -fsSL 'https://raw.githubusercontent.com/hemingkx/Spec-Bench/fd2c1cd7d2201ef71db4c5f4e455008f017967bf/data/spec_bench/question.jsonl' -o /tmp/dc025-input/dc11-questions.jsonl
```

Transfer that directory to `input/` on the Spark and copy `05-typed.py`, `06-relay.mjs` and `07-acquire.sh` to its parent. In this parent extract `git archive 5179ac4 Cargo.toml Cargo.lock crates tools/decoding-compiler/workbench tools/decoding-compiler/infer.py` and the DC-010 and DC-024 script directories at their repo-relative paths from the same revision. Extract `git archive 65568f6 Cargo.toml Cargo.lock crates` into `old/`. Use the qualified binary from the DC-024 checkout for `target/release/lunatic-local`, or record its new digest if rebuilt. The actual run used a fresh build for the 65568f6 binary and the 5179ac4 profiler. In the corresponding checkout use the following command, choosing the appropriate binary.

```sh
cargo build --offline --release --locked --no-default-features --features cuda -p lunatic-local --bin lunatic-local
cargo build --offline --release --locked --no-default-features --features cuda -p lunatic-local --bin perf_qwen4_cuda
```

Run `target/release/lunatic-local probe --json` and verify available memory before loading. The standalone `info` command did not accept the HF directory in this deployment. The archived measurements used a GB10 reporting 90.23 GiB free at the start.

## Acquire in order

Run these commands inside an isolated tmux session in the private parent directory. The launcher needs loopback port 18825, and the unmodified DC-024 fixture uses 18824. Choose an idle host and check availability before starting. Create fresh output paths for retries. The parent should contain no existing timing files.

```sh
set -eu
umask 077
cp input/{paired.py,dc11-questions.jsonl,schedule.json} .
sha256sum ../q4/*.safetensors ../draft/*.safetensors ../q4/*.json ../q4/tiktoken.model ../draft/config.json dc11-questions.jsonl > input/weights.txt
cp -r input run-5179ac4
cp -r input run-65568f6
cp target/release/lunatic-local run-5179ac4/
cp old/target/release/lunatic-local run-65568f6/
cp target/release/perf_qwen4_cuda .
(cd run-5179ac4 && python3 -B panel.py 5179ac46564670dc708c6a21675e6928e630e1bb)
(cd run-65568f6 && python3 -B panel.py 65568f6d64a2edb5bff2ec2494268eb63335ad65)
bash 07-acquire.sh
```

The final series requires Nsight Systems and Node with native TypeScript support. This setup used Nsight Systems 2025.3.2 and Node 26.8.1. The CUDA collector writes the raw profile in the private parent. Archive the interval export and graph, direct and profiled rows. The `counting` and `typed` folders contain the two counting sessions and three typed workloads. Keep logs, raw profiles, executables and temporary credentials out of Git. Transfer only the data files already illustrated in this ticket's `scripts/` tree. For independent repetitions, place them in an independent checkout of the ticket so the reducer can use its documented relative paths.

## Interpret measurements

The held-out endpoint returns usage, times and the text digest. The recorder contributes IDs, server sends and ordered verification rounds. DC-011 verifies all event counts, channel order and policy calls. The acquisition pins the original questions, request settings, controller artifacts and weights. The endpoint does not expose the encoded prompt ID vector. A fixed-output comparison requires an identical question, order, policy or designated treatment, matching lengths, full cache hits, matching usage, finish, digest and observed IDs. Failures stay visible. The family bootstrap holds both passes together. Its 3,900 replicates follow the original tail-error calculation in DC-011.

For the mixed typed run, `Program` retains the programmed sampler without a generated score transform, `Identity` multiplies by one, and `Scaled` halves each score. Each group uses a width-four selector. The same-arm prime precedes the measured call. The records separate cold compilation from reuse. Counting repeats the original 32-token graph and direct tests, including `Half`, a clamped transform that changes outputs.

The live coding run executes the workbench turn loop, actual artifact tool definitions and a synthetic in-memory workspace. Only create, read and update operations are approved. The system header stays fixed while the assistant transcript records the created artifact ID. The browser interface normally refreshes workspace metadata in that header, which can change which prefix matches. The live timestamps are measured from turn submission. Time to code is the first tool delta completing the HTML doctype. The measurement excludes renderer and browser paint time. The replay starts a fresh process and supplies the exact saved request bodies to `Client.infer`. Replay times are per model invocation and do not include execution of page tools. The ID comparison is incomplete on recorder loss.
