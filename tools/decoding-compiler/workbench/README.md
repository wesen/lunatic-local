# Relay inference workbench

Use the same local coding project to exercise different resident Qwen4 inference modes. An operator edits the inference sources in CodeMirror or with another editor. The assistant can request tools for the separate coding project. It cannot author its own inference programs.

## Run locally

Use a private, single-user Linux workstation with Node 24 (tested with 24.18), pnpm 10 and Bubblewrap with unprivileged user namespaces. The isolated command runner also uses `prlimit` and the workstation's `/usr`. Use the single-slot Qwen4 CUDA server with DFlash2 and an operator access file as described in [INFERENCE.md](../INFERENCE.md). Keep the bearer in a separate file readable only by its owner. If the server is on the Spark, forward its loopback port from the workstation.

```sh
tmux new-session -d -s relay-tunnel 'ssh -N -L 127.0.0.1:18765:127.0.0.1:18764 bling'
```

From the checkout root, initialize the existing compiler-toolkit dependency and build the application. The parent directory provides the source compiler. Skip the parent install if its dependencies are already set up.

```sh
git submodule update --init tools/compiler-toolkit
cd tools/decoding-compiler
npm ci --ignore-scripts
cd workbench
pnpm install --frozen-lockfile --ignore-scripts
pnpm test
pnpm run build
cp -R example /tmp/relay-demo-project
tmux new-session -d -s relay-workbench 'node server/main.ts --token-file /path/to/operator-token --project /tmp/relay-demo-project'
```

Use a fresh demo directory. Open [127.0.0.1:4174](http://127.0.0.1:4174). For a workstation-local engine pass `--engine http://127.0.0.1:18764`. The remaining flags are `--port` and `--programs`. The latter defaults to `../programs` from this directory. Publish writes to that directory, including unsuccessful compilations. To experiment outside the checkout, copy `../programs` to a separate directory and point `--programs` there. Stop with `tmux send-keys -t relay-workbench C-c` so the publisher can retire its revisions. Stop the tunnel after shutting down the publisher.

For coding sessions, start the Qwen4 server with `--ctx 32768` on hardware with enough memory. The composer defaults to 4,096 generated tokens per invocation. The engine subtracts the prompt and one reserved token from the context window before applying this limit. Each additional tool result increases the next prompt.

## Try a real coding turn

1. Select **Trace** and **Ask before tools**. Ask “Read sum.py, fix the subtraction bug using edit_file, run python3 -m unittest, then summarize in one sentence.”
2. Inspect the proposed file diff and approve each action individually. While waiting, change e.g. `elapsed: r.elapsed_us` to `duration: r.elapsed_us` in `trace.inference`. Save externally or use Publish (Ctrl/Cmd+S). The next selection advances. Check the existing answer's revision in **Results**.
3. Click the live badge to pin a published revision for subsequent submissions. Click again to follow disk changes. Only the active and previous deployments and unfinished turns retain references. A manual selection that has been retired needs reselection. Compiler errors show the last working deployment. **Restore** writes its source back. On a healthy document Restore selects the previous source.
4. Start a **Read-only** chat. Try “Use show_widget to produce a stats widget titled Test cases with label Passed and value 2.” Select **TraceFour**, regenerate and compare. Click the desired answer heading to inspect its measurements. Branch to continue from an earlier turn. Neither operation restores project files.

Completed conversations and per-answer execution records are in browser local storage, keyed by the project path digest. History for subsequent turns includes selected user and assistant text. Tool results are available to the model within their originating turn. Storage is limited by browser quota. Delete unneeded conversations using the trash control. Do not run two writers in the same browser profile on the same project.

## Use Relay widgets for instrumentation

In the inspector, click the sliders next to the call selector. For example, replace the JSON array with the following definition and apply it to a Trace turn.

```json
[
  {
    "kind": "table",
    "title": "Round measurements",
    "when": "events.round",
    "props": {
      "columns": ["step", "invocation", "width", "matched"],
      "rows": "$events.round"
    }
  }
]
```

The definition uses the same `kind`, `title` and `props` as the assistant's `show_widget`. The operator dashboard can additionally bind a whole string beginning with a dollar sign to a data path. `when` names a nonempty collection. The scope is either one selected call or the answer's calls in order.

| Binding | Contents |
| --- | --- |
| `$events.NAME` | Channel records with step, program and invocation |
| `$results.PROGRAM.FIELD` | Most recent selected result for this program |
| `$summary.tokens`, `$summary.rate`, `$summary.queue` | Completion count, aggregate tokens per worker second, total queue milliseconds |
| `$summary.accepted`, `$summary.evaluated` | Sum of the example programs' paired counters |
| `$histogram` | Rows of width, sample count, median and maximum duration in microseconds for `latency` or `latency_by_width` |
| `$calls` | Rows of invocation ID, prompt, cache hits in tokens, output and worker milliseconds |

Restore defaults and apply to recover the built-in dashboard. Live widgets use Relay's row limits. Events and Results retain the received records, including loss counters. A chart plots sample order. It does not measure the time between emissions.

## Scope and trust

Use an isolated, trusted project containing only data appropriate for the model. Do not expose this service on a network or share the host with untrusted local users. The service holds an operator credential and accepts same-origin loopback edits. It assumes there is no concurrent hostile filesystem process. Tool replies, source excerpts and transcripts can contain project data. Hidden paths, symlinks, multiply linked files, selected build directories and known credential suffixes are excluded. The filter cannot identify arbitrary secrets inside normal files.

- **Ask** requests consent for every call. **Read-only** blocks commands and writes. **Auto** permits real edits and isolated commands without further prompts.
- `edit_file` requires an exact unique passage and rechecks the original before writing. `create_file` creates a new file in an existing directory. A file may contain up to 64 KiB. A turn may make up to eight generations. Tool results in the model prompt are clipped at 4,096 characters.
- `run_command` executes in a disposable copy of eligible files, with a private network namespace, clean environment and resource limits. The copy excludes local installed dependencies. Use small projects runnable from system tools. Files created by a command disappear. Only the file tools persist changes.
- A mode must be declared in a watched `.inference` file with its local dependencies. A chat provides its own prompts, tools and settings. It uses the compiled mode from the document and does not invoke a named `inference` function.
- After an engine restart, restart the workbench to republish its catalog. Revisions are local to one engine process. A new deployment can reuse numeric IDs.

## Relay source and implementation

The source is `/home/manuel/code/wesen/slop-computer/apps/relay` at `7d1ce04c`. `src/relay/core.js` includes Relay's run reducer, text extraction, line differences, widget tool schema and normalizers. `src/relay/views.js` and `widgets.css` contain the six widget renderers, DOM helpers and styles. The chart uses a shared legend to avoid overlapping end labels. The browser and server import the same normalizers. The Slop-specific database, model selector and execution transport depend on its host. This standalone application uses RTK Query, the local service and the existing Rust inference catalog.

See `server/catalog.ts` for revision management, `server/turn.ts` for tool history, `server/tools.ts` for filesystem operations, `src/run.ts` for Relay event reduction and `src/metrics.ts` for dashboard data. The [DC-022 ticket](../../../ttmp/2026/12/20/DC-022--relay-workbench-for-programmable-inference/index.md) includes the detailed guide, live browser exercise and screenshots.
