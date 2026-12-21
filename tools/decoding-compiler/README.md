# Qwen4 decoding compiler

**What if an inference request could select the code that controls decoding and get measurements back alongside the answer?**

This branch implements that experiment in [lunatic-local](../../README.md). You can count rejected proposals, change how many positions Qwen4 verifies, measure the gap between the two highest scores on the GPU, or change which token wins. You can switch policies between requests while the model stays loaded.

The design borrows two ideas from eBPF and Linux `sched_ext`. The engine exposes named hooks, and it checks small programs before letting them observe or influence a decision. Here the hooks live in a Rust inference engine. The programs run in its own interpreter or through a small set of CUDA operations. No Linux kernel extension is involved.

[CPU walkthrough](#replay-303-rounds-on-a-cpu) · [Write a mode](#put-two-policies-side-by-side) · [Run on Qwen4](#run-on-qwen4) · [Source map](#from-source-to-cuda) · [Results](#what-the-experiments-showed)

![Relay streaming an HTML artifact beside the RoundTrace source and a live chart of verified and matched positions](../../ttmp/2026/12/20/DC-023--relay-workspace-and-javascript-for-inference/various/dc023-live-code.png)

*One request in [Relay](workbench/README.md). The model is writing an HTML artifact on the left. The operator's program on the right emits a point for each verification round. Blue shows the width the engine executed. The dashed line shows how many proposals matched.*

## Replay 303 rounds on a CPU

The checkout includes [a recording of real Qwen4 runs](../../ttmp/2026/12/19/DC-002--compile-checked-decoding-rounds-with-ctk-and-rust/scripts/compiled.log). Use it to ask **how many positions the target actually verified in each round**.

In speculative decoding, a smaller **draft** model proposes a continuation. The **target** model checks several positions together. The **width** includes the current input token, called the anchor. At width eight, up to seven draft tokens can match. In the first two rounds of the recording, the target evaluated eight positions each time. It matched zero proposals in the first round and seven in the second.

You need Git, Node.js 22.18 or newer, npm, and a recent stable Rust toolchain with Cargo. The walkthrough uses a Unix shell. It runs the real program compiler and Rust interpreter without CUDA, model weights or a server.

```sh
git clone --branch research/decoding-compiler https://github.com/wesen/lunatic-local.git
cd lunatic-local
git submodule update --init tools/compiler-toolkit
(cd tools/decoding-compiler && npm ci --ignore-scripts)
```

If you already have the branch, start with the submodule command from the repository root. The compiler imports TypeScript directly from the pinned [Compiler Toolkit submodule](https://github.com/go-go-golems/compiler-toolkit/tree/77ed3c7d9e241c78129c1a7efa9f8ce2c9ae08b4) in `tools/compiler-toolkit`. A source ZIP omits that dependency.

Here is the complete [widths.ts](programs/widths.ts) program. The compiler parses a restricted subset of TypeScript. It never runs the file as JavaScript.

```ts
const counts = counterMap("widths", "width")
on("round_end", r => {
  counts[r.width].add(1)
})
```

Compile it to a JSON artifact. Feed the trace to the [Rust replay example](../../crates/inference-programs/examples/replay.rs), which calls the handler once for every recorded round.

```sh
dc=tools/decoding-compiler
demo=$(mktemp -d)
node "$dc/programs.mjs" "$dc/programs/widths.ts" > "$demo/widths.json"
cargo run --quiet --locked -p inference-programs --example replay -- "$demo/widths.json" \
  < ttmp/2026/12/19/DC-002*/scripts/compiled.log
```

Look for `"calls":303` and `counts.widths` in the output. Now change the field from `width` to `requested` in a temporary copy and run it again in the same shell.

```sh
sed 's/r\.width/r.requested/' "$dc/programs/widths.ts" > "$demo/requested.ts"
node "$dc/programs.mjs" "$demo/requested.ts" > "$demo/requested.json"
cargo run --quiet --locked -p inference-programs --example replay -- "$demo/requested.json" \
  < ttmp/2026/12/19/DC-002*/scripts/compiled.log
```

| Rounds by width | 1 | 2 | 3 | 4 | 8 | 12 | 16 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Executed (`r.width`) | 10 | 10 | 42 | 20 | 93 | 46 | 82 |
| Requested (`r.requested`) | 0 | 0 | 0 | 32 | 103 | 56 | 112 |

Why are there 62 rounds narrower than four? These tests deliberately cross the target's short-context indexer boundary. At position 2,045, only three positions remain before the boundary at 2,048. The runner's [`verify_span`](../../crates/cuda/src/host.rs) shortens even a request for sixteen to three. The selector proposes a width. The engine decides what can execute.

Replay can test a program against recorded inputs. It cannot tell you how a different decision would have changed the next draft or how fast it would have run. That requires a live generation.

## Put two policies side by side

Use a `.inference` file when you want to deploy several programs together. A **program** defines handlers and state. A **mode** names a combination of programs. An optional **inference function** describes a client-side call with a prompt, generation settings and typed results.

[trace.inference](programs/trace.inference) defines `RoundTrace`, which records width, matches and elapsed time. Here is the rest of that file.

```text
program Narrow {
  on select_verify_width(r) {
    return pick(4)
  }
}

mode Trace {
  use RoundTrace
  output text stream
  output round stream
  output metrics final
}

mode TraceFour {
  use RoundTrace
  use Narrow
  output text stream
  output round stream
  output metrics final
}
```

`Trace` leaves the engine's width policy in control. `TraceFour` requests four positions wherever the hook is eligible. Keeping the observer identical lets you compare the decisions. Compile the document locally and inspect the two mode bindings.

```sh
node "$dc/inference.mjs" "$dc/programs/trace.inference" > "$demo/trace.json"
node -p "require('$demo/trace.json').modes"
```

The document contains both definitions and the names each mode uses. The replay example above accepts **one artifact**. The [inference API](INFERENCE.md) accepts the definitions and publishes the modes.

### Things to try

| Question | Open this example | What to look for |
|---|---|---|
| Can the last round guide the next one? | [PreviousRound](programs/feedback.inference) | Request four after zero matches. State starts fresh per request. |
| Can I try a decision without applying it? | [Shadow selector](programs/shadow.ts) | Compare native, proposed and applied choices through the [operator socket](PROGRAMS.md#changing-execution). |
| Which output tokens did the engine send? | [TraceTokens](programs/trace_tokens.inference) | Join delivered IDs to rounds by output index. These IDs can reconstruct the answer. |
| How close were the best two candidates? | [ScoreMargins](programs/margins.inference) | Count score gaps on the GPU and emit details below a threshold. This includes evaluated rows that never reached the user. |
| How do I package a task? | [FastCode and GenerateCode](programs/code.inference) | Combine a selector, observer and sampler, then return text, metrics and usage from [Python](inference_functions.py). |
| Can I change the output distribution? | [Score transforms](programs/logits.inference) and [sampling](PROGRAMS.md#sampling-on-single-slot-qwen4-cuda) | Scale or clamp logits, bias or mask IDs, change filtering, or opt into a fused sampler. |
| Can I require an allowed result? | [Application profiles](PROGRAMS.md#request-scoped-application-profiles) | Restrict generation to an operator-defined finite set of outputs. |
| Can I investigate the model itself? | [Expert routing](PROGRAMS.md#measuring-and-changing-expert-selection) and [activations](PROGRAMS.md#gpu-activation-summaries) | Count expert assignments, change rankings, or run authorized steering and ablation experiments. |

The [hook schema](../../crates/inference-programs/schema.json) lists readable fields. The [program guide](PROGRAMS.md) explains which hooks may write state, emit events and change decisions. A score probe can report a distribution, but the width selector cannot read that device histogram directly. The feedback example uses completed rounds.

## Run on Qwen4

The live path was tested on a DGX Spark (NVIDIA GB10) with the Qwen4-35B-A3B Hugging Face safetensors runner, a matching DFlash2 draft, one CUDA device and one inference slot. Use a build of this branch. Model files are separate. The [server setup](INFERENCE.md#start-the-server) covers the CUDA build, model directories and private access file.

**In the workbench.** Follow [Relay setup](workbench/README.md#run-locally). Select **Trace**, ask for a small program and open **Metrics** under the answer. Select **TraceFour**, regenerate, then compare the two answers. Edit `trace.inference` in the Programs pane or on disk and save. The next turn can use the new revision while the current tool loop keeps its original one. The assistant edits a separate coding project. Publication remains under operator control.

**In Python.** Return to the shell where you compiled `$demo/trace.json`. From the repository root, replace `/path/to/operator-token` with the file created during server setup. This runs the same prompt twice and prints the text, measurements and completion record for each mode.

```sh
python3 - "$demo/trace.json" /path/to/operator-token <<'PY'
import json, sys
from pathlib import Path
sys.path.insert(0, "tools/decoding-compiler")
from infer import Client

client = Client("http://127.0.0.1:18764", Path(sys.argv[2]).read_text().strip())
pins = client.install(json.loads(Path(sys.argv[1]).read_text()))
for mode in ("Trace", "TraceFour"):
    print(pins[mode])
    for e in client.infer(mode=pins[mode], input="Count from 1 to 100.",
                          max_tokens=64, temperature=0):
        if e["type"] == "text.delta":
            print(e["text"], end="", flush=True)
        elif e["type"] in ("program.result", "inference.complete"):
            print("\n", e)
PY
```

`Client.install` registers the programs and publishes the modes. A name such as `Trace` selects the latest revision. The returned reference, for example `Trace@9`, pins a specific publication in that server process. Reuse those references across requests. After a restart, install again.

The [stream](INFERENCE.md#http-and-sdk-reference) also carries `program.event` records as generation proceeds. Inspect `lost` (events), `dropped` (statistic updates) and `saturated` before interpreting totals. GPU probes add `device_lost` and `probe_complete`. Relay can [export a standalone report](workbench/README.md#export-measurements) with the chat, selected plots and loss notices. Review exports for prompts, code and token IDs before sharing.

## From source to CUDA

The [original experiment](ROUNDS.md) adapted the finite model and width policy from the *Compiling the Decoding Round* companion archive. It generated a Rust function after checking that the requested width fit the available rows. The runtime hooks added two more paths, so you can change a policy or attach an observer without rebuilding the server.

| Path | Compiler and representation | Where it runs |
|---|---|---|
| Host hooks | [`inference.mjs`](inference.mjs) and [`programs.mjs`](programs.mjs) lower scalar handlers through Compiler Toolkit (CTK) to bounded register instructions. | The [Rust verifier and interpreter](../../crates/inference-programs/src/lib.rs) check and run handlers such as `round_end` and `select_verify_width`. |
| GPU programs | [`rows.mjs`](rows.mjs) parses reductions. [`logit.mjs`](logit.mjs) defines the score and device operations with `tk.ir` and translates them with `tk.lower`. | Rust checks [maps](../../crates/inference-programs/src/logit.rs) and [row plans](../../crates/inference-programs/src/rows.rs), then emits CUDA for [maps](../../crates/cuda/src/logit_jit.rs), [reductions](../../crates/cuda/src/logit_jit/rows.rs) or [fused sampling](../../crates/cuda/src/logit_jit/sampler.rs). |
| Original width experiment | [`compile.mjs`](compile.mjs) lowers a closed decision tree into [generated Rust](../../crates/cuda/src/host/generated.rs). | Cargo builds the checked-in function. See the [finite model, regeneration and policy benchmarks](ROUNDS.md). |

For the toolkit internals, start with [`tk.ir` and `tk.lower`](https://github.com/go-go-golems/compiler-toolkit/blob/77ed3c7d9e241c78129c1a7efa9f8ce2c9ae08b4/packages/toolkit/src/index.ts). The first defines an intermediate representation (IR). The second [translates operations](https://github.com/go-go-golems/compiler-toolkit/blob/77ed3c7d9e241c78129c1a7efa9f8ce2c9ae08b4/packages/toolkit/src/lower.ts) from one IR to another. For example, `logit.mjs` translates `bestPair` into `topTwo`, which emits the instruction `top2`.

Follow `margin(top2(r.values))` from [margins.inference](programs/margins.inference). You can inspect the instructions without a GPU.

```sh
node tools/decoding-compiler/inference.mjs tools/decoding-compiler/programs/margins.inference | python3 -m json.tool
```

Find `top2` and `margin` in the `Margins` program. The worker builds CUDA source from trusted templates, invokes NVIDIA's runtime compiler (NVRTC) on first use, then loads the resulting GPU module. The [Qwen4 runner](../../crates/cuda/src/qwen4_runner.rs) runs the observer on projected scores before sampling.

The [execution cache](../../crates/cuda/src/mode_graphs.rs) keeps two configurations and their CUDA graphs. The [resident catalog](../../crates/inference-programs/src/catalog.rs) separately tracks program and mode revisions. Switching revisions can reuse GPU code.

A native greedy head can skip writing the complete score rows. `ScoreMargins` explicitly requests the materialized head through `ProjectScores`. Keep that same head in your control when timing the probe. Otherwise the comparison includes the cost of making scores available.

For a request-level walkthrough, start in [the Python client](infer.py), follow [the HTTP handler](../../crates/serve/src/http/inference.rs) into the catalog, then search the runner for `select_verify_width` and `round_end`. The worker independently verifies the submitted operations. Clients cannot submit arbitrary CUDA source.

## What the experiments showed

**Changing the verification policy helped on one workload. Compiling more work to CUDA did not establish a general speedup.** These are separate experiments on one GB10. Compare numbers within a row. Workloads, cache state and timing boundaries differ across rows.

| Experiment | Observation | Evidence |
|---|---|---|
| Verification policy | On 13 held-out first turns with cached prompts, ordinary decoding delivered 60.67 tokens/s, stock DFlash2 110.44 and a fitted selector 115.75. The **4.81%** gain compares two policies on the same build. | [DC-025 results](../../ttmp/2026/12/20/DC-025--reproduce-inference-baselines-and-profile-qwen4-on-spark/index.md) |
| Score reductions | 4,380 GPU summaries matched the reference. Combining the map and reduction saved 8.48 µs at width eight and cost 184.61 µs at sixteen on synthetic scores. | [DC-026 tests](../../ttmp/2026/12/20/DC-026--compile-parallel-operations-and-device-state-with-ctk/index.md) |
| Probe overhead | Reporting every margin on a counting prompt reduced HTTP throughput from 161.55 to 158.11 tokens/s with graph replay. | [DC-027 paired runs](../../ttmp/2026/12/20/DC-027--program-gpu-probes-and-stream-metrics-into-relay/scripts/10-comparison.txt) |
| Sampling | Greedy generation on a coding prompt went from 136.09 to 133.28 tokens/s with a warm fused sampler. Fusion remains opt-in. | [DC-028 measurements](../../ttmp/2026/12/20/DC-028--compile-sampling-routing-and-activation-policies-to-cuda/scripts/08-results.txt) |
| Two rounds per launch | Removing the measured gap before every second round could improve throughput by less than 0.04% at fixed work. The runner still submits one round at a time. | [DC-029 timing bound](../../ttmp/2026/12/20/DC-029--evaluate-gpu-resident-speculative-decoding-across-rounds/index.md) |

For a new benchmark, hold the prompt, sampling settings, output budget and cache state fixed. Separate first-use compilation from steady-state work. Compare delivered IDs for policies that should preserve the output. Test the result when quality matters. In the [two-turn Relay study](../../ttmp/2026/12/20/DC-025--reproduce-inference-baselines-and-profile-qwen4-on-spark/scripts/03-runbook.md), both generated Sudoku versions rendered and both failed the Backspace test.

### Reproduce and explore

Run the compiler suite and the model-free interpreter tests from the repository root.

```sh
(cd tools/decoding-compiler && npm test)
cargo test --locked -p inference-programs
```

The research archive lives under [December 19, DC-001–016](../../ttmp/2026/12/19) and [December 20, DC-017–029](../../ttmp/2026/12/20). Each ticket starts at `index.md`. Look under `design-doc/` for the implementation guide, `reference/` for the engineering diary and `scripts/` for fixtures and measurements.

- [Round contract](../../ttmp/2026/12/19/DC-013--round-contracts-and-differential-state-verification/index.md) explains how to check both the output distribution and the state left for the next round.
- [Typed language](../../ttmp/2026/12/20/DC-019--typed-language-for-inference-programs-and-modes/index.md) explains how source, parameters and named outputs become a deployment document.
- [CTK to CUDA walkthrough](../../ttmp/2026/12/20/DC-024--compile-inference-programs-to-cuda-with-ctk/index.md) follows a score transform through the compiler and worker.
- [Benchmark reproduction guide](../../ttmp/2026/12/20/DC-025--reproduce-inference-baselines-and-profile-qwen4-on-spark/scripts/03-runbook.md) shows how to audit saved runs before scheduling new ones.
