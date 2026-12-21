# Running a resident inference mode

The inference API is opt-in and local. Use the CUDA Qwen4 safetensors runner with one slot. Prepare the model and DFlash2 draft as described in the repository README. Keep the server bound to loopback. Other HTTP endpoints retain their existing access rules.

## Access file

Supply a private JSON file via `--inference-access FILE`. Generate independent random bearer tokens outside the deployment document. Use the lowercase hexadecimal SHA-256 of each token's UTF-8 bytes as its identifier. Replace the placeholders before startup. This example reserves enough room for the sample document and multiple test revisions.

```json
{
  "operators": ["<digest of operator token>"],
  "clients": {"<digest of client token>": ["FastCode"]},
  "capacity": 16
}
```

Capacity limits each of the program and mode revision tables, admitted streams and the total number of completed summaries kept in memory. Size it for the deployment. A revision remains resident until explicitly removed or the process exits. The oldest completed summary is displaced when the next would exceed capacity. The access file is read on startup. A client grant covers all published revisions of the named mode. Only operators can install code, invoke inline compositions, warm modes, unload definitions or receive detailed GPU statistics. Both roles can inspect only their own retained results.

```sh
lunatic-local serve ./qwen4 --draft ./draft --host 127.0.0.1 --port 18764 \
  --ctx 204800 --slots 1 --inference-access private/access.json
```

The optional Unix control socket remains available for process-wide operator hooks. A mode cannot supersede an existing exclusive selector. Activation edits also require the existing activation policy.

## Function tools in programmable chat

Send OpenAI function descriptions in `tools`. The Qwen4 template and stream parser are shared with chat completions. During generation, each `tool.delta` carries `call_id`, `first` and a decoded UTF-8 `text` fragment of Qwen's tool body. Start a new display buffer on `first: true`. The text can split a function name, parameter name, or source line. It can also end mid-parameter at the generation limit. Treat it as untrusted display text. The server drains pending program events between fragments.

A complete call arrives as a `tool.call` record with `call_id`, `name` and an `arguments` object. The engine does not run these calls. A caller can check the completed stream, apply its own permission rules, then append the assistant's `tool_calls` array and one `role: tool` message per result with the matching `tool_call_id`. Use the exact same mode reference for every invocation in a tool loop. The final `inference.complete` includes `finish_reason` and usage.

For an interactive implementation see [the Relay workbench](workbench/README.md).

## Compile and run

From this directory install the pinned Node dependencies and initialize the compiler-toolkit submodule as described in [PROGRAMS.md](PROGRAMS.md). Compile on the authoring machine. Only the client needs the document. The server receives checked-format JSON and verifies every submitted artifact independently.

```sh
node inference.mjs programs/code.inference > code.json
```

```python
import json
from getpass import getpass
from pathlib import Path
from infer import Client

url = "http://127.0.0.1:18764"
owner = Client(url, getpass("Operator token "))
document = json.loads(Path("code.json").read_text())
pins = owner.install(document)
client = Client(url, getpass("Client token "))
for e in client.infer(mode=pins["FastCode"], input="Implement a Rust stack.",
                      parameters={"max_tokens": 64, "temperature": 0.6}):
    if e["type"] == "text.delta":
        print(e["text"], end="", flush=True)
    elif e["type"] in ("program.event", "program.result"):
        print(e["program"], e["value"])
    elif e["type"] == "inference.complete":
        summary = client.invocation(e["id"])
        print(summary["complete"]["usage"])
```

Use `mode="FastCode"` to select the latest published revision. Use the returned reference to preserve a deployment across subsequent publications in this server process. For a one-off experiment an operator can use `owner.infer(programs=document["programs"], input="...")` instead of a mode, or pass a list of installed program references. Each install publishes new entries sequentially. It returns exact references but is not an atomic deployment transaction.

## Compiling a logit transform to CUDA

A `transform_logit` handler changes each finite FP32 score in the target model's
output. It runs after projection and before the programmed sampler applies
masks, biases, grammar restrictions and sampling controls. It covers the first
draw, ordinary decode and every projected verification row. The draft model
is unchanged. The single-device, single-slot Qwen4 HF CUDA path was tested on
GB10. The GPU host needs a discoverable NVRTC library supporting the target
architecture when a map is first used. Other programs do not load NVRTC.

```text
program Scale {
  param k: f32 = 0.5
  on transform_logit(s) { return s.value * k }
}
mode Scaled { use Scale output text stream }
```

Use a chain of multiplications by finite `f32` literals or parameters with
magnitude at most one and calls to `clamp(expression, low, high)` with finite
ordered bounds. Include at least one operation. Multiplication rounds in
source order. The shared instruction budget is 256 per program. A mode can
have one map owner alongside a `before_sample` owner and observers. This hook
is available through the inference catalog, including inline operator programs.
It has no event, state, shadow or raw-score export facility.

Save the example as `scale.inference`, compile with `node inference.mjs
scale.inference > scale.json` and use the operator client from above.

```python
pins = owner.install(json.loads(Path("scale.json").read_text()))
for call in (owner.warmup, owner.infer):
    for e in call(mode=pins["Scaled"], input="Count from 100 to 200.",
                  max_tokens=32, temperature=0.7, seed=42):
        if e["type"] == "inference.complete":
            print(e["execution"]["logit_map"])
```

The first request for a configuration compiles synchronously on the worker.
The two most recent configurations retain their functions together with any
captured graphs. Changing only a publication revision can reuse compiled code.
Operators can inspect `execution.logit_map` in the completion record or Relay's
Metrics → Results view.

| Fields | Meaning for this invocation |
|---|---|
| `revision`, `reused` | Exact program revision and whether the execution configuration was resident |
| `compile_us`, `load_us`, `cubin_bytes` | Code generation and compilation, module load and lookup, binary size. Hits report zero setup time and retain the binary size |
| `capture_instantiate_us`, `upload_sync_us` | Whole verification graph setup and upload through stream synchronization. A resident function can still need a new graph shape |
| `heads`, `rows` | Completed target projections and total projected score rows, including positions discarded by verification |

For a clamp example compile `programs/logits.inference`. Half and Quarter are
arithmetic test cases. Clipping at ±2 can collapse many high scores into a
tie and produce repeated tokens. Use an unclamped scale for a first chat
experiment. Scaling alone can also change sampling probabilities at positive
temperature.

## HTTP and SDK reference

All calls send `Authorization: Bearer <token>`. POST bodies are JSON. The client accepts an optional socket timeout. The wire protocol uses a single-line JSON data field per SSE record. Consume the iterator to completion or close it explicitly to cancel.

| SDK method | HTTP operation |
|---|---|
| `register(definition)`, `programs()` | POST or GET /v1/programs |
| `publish(name, programs)`, `modes()` | POST or GET /v1/modes |
| `unload(table, exact_ref)` | DELETE /v1/{programs or modes}/{name@revision} |
| `infer(**request)` | POST /v1/infer |
| `warmup(mode, **request)` | POST /v1/modes/{name or exact ref}/warmup |
| `invocation(id)` | GET /v1/invocations/{id} |

The body selects one mode or operator program list and one text input or text or function-tool `messages` list. Optional model names are `default`, `qwen4` and the loaded model name. Generation runs with thinking disabled. Set `temperature`, `top_p`, `top_k`, `min_p`, `seed` and `max_tokens` directly or inside `parameters`. The server limits generation to the remaining context. Warmup executes a real generation. Use a representative prompt, sampling parameters and output budget to exercise the intended graph variants.

Each record has `type`, `id` and consecutive `seq` starting at zero. `inference.start` identifies the selected mode, references and model. Text arrives in `text.delta.text`. A `program.event` has program, channel, hook, value and its own program sequence. Events are drained during token delivery and at completion. Their transport order across hooks is not a global execution timestamp. Each `program.result` reports a value object, lost events, dropped statistic updates and saturation. The SDK raises on `inference.error` or interrupted streams. `inference.complete` contains usage and queue and service times in microseconds. Retained summaries contain the program results and completion record, without text or intermediate events.

### Target score margins

`programs/margins.inference` provides the `ScoreMargins` mode for the single-slot Qwen4 HF CUDA runner. Its `ProjectScores` program keeps temperature unchanged and selects the materialized target head even for greedy generation. Use the same program in a control mode to measure observation overhead. A native fused greedy head does not produce the FP32 rows needed for observation.

A mode can contain one `on logits` probe. The `inference.start.probes` array carries its program, pinned revision, site, units, observation map, counter name, optional histogram name and ordered edges, and optional channel and threshold. The matching `program.result.probe` repeats this descriptor so that a retained invocation remains interpretable after publication changes. Python's `Client.infer` yields both records unchanged.

- Each projected row increments `value.rows` in this example. Speculative verification evaluates positions that may never be delivered.
- The map `value.gap` contains counts for string indices `"0"`, `"1"` and `"2"`. They cover margins below 0.25, from 0.25 up to 1, and at least 1 in score units. A margin belongs to the higher bin on equality.
- The `closeChoice` event reports a zero-based head, zero-based row and margin below 0.25. It exposes neither scores for individual candidates nor token IDs.
- `probe_complete` requires finalized, unsaturated device totals and agreement between row count and bin sum. `device_lost` counts omitted page details, `lost` counts host queue losses and `dropped` counts rejected host statistic updates. These counters are independent. A call with no terminal record remains incomplete.

The catalog reserves the row counter and every bin before host handlers run. A histogram with N boundaries uses N + 2 of the program's 256 statistic slots including the row counter. Device result names must be distinct from host destinations. A mode grant covers future publications under that name, so grant access to probes explicitly.


Remove obsolete modes before their component versions. For example, call `owner.unload("modes", pins["FastCode"])` and then unload exact program references from the retired mode that no other published mode needs. Already admitted calls retain their pins.
