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

For coding sessions, start the Qwen4 server with `--ctx 204800` on hardware with enough memory. The composer defaults to 8,192 generated tokens per invocation. The engine subtracts the prompt and one reserved token from the context window before applying this limit. Each additional tool result increases the next prompt.

## Try a real coding turn

1. Select **Trace** and **Ask**. Ask “Read sum.py, fix the subtraction bug using edit_file, run python3 -m unittest, then summarize in one sentence.”
2. Inspect the proposed file diff and approve each action individually. While waiting, change e.g. `elapsed: r.elapsed_us` to `duration: r.elapsed_us` in `trace.inference`. Save externally or use Publish (Ctrl/Cmd+S). The next selection advances. Check the existing answer's revision in **Results**.
3. Click the live badge to pin a published revision for subsequent submissions. Click again to follow disk changes. Only the active and previous deployments and unfinished turns retain references. A manual selection that has been retired needs reselection. Compiler errors show the last working deployment. **Restore** writes its source back. On a healthy document Restore selects the previous source.
4. Start a **Read-only** chat. Try “Use show_widget to produce a stats widget titled Test cases with label Passed and value 2.” Select **TraceFour**, regenerate and compare. Click Metrics under an answer to inspect its measurements. Branch to continue from an earlier turn. Neither operation restores project files.

The Relay workspace saves its dock, conversations, per-answer execution records, documents, artifacts and widget states in browser IndexedDB, keyed by the project path digest. The earlier DC-022 local-storage transcript is separate. Each turn sends the selected text history and workspace inventory. Within a turn the model also receives tool results. Avoid concurrent writers to the same project from one browser profile.

## Watch a tool call

Select **Trace** and **Ask**, then send “make a little sudoku game”. The **writing** card displays escaped source as the function input arrives. Scroll up inside the card to inspect an earlier line or return to the bottom to follow new code. The server only proposes a parsed call. In Ask mode the artifact runs after you approve it. Truncation leaves a readable incomplete card. The example took 5,367 output tokens before approval, so the workbench starts with the engine's usual 8,192-token response budget. Saved chat settings still apply.

Open **Events** for the most recent 3,000 chat events, including tool fragments. **Metrics → Overview** plots width in solid blue and matched positions in dashed rust. The chart shows at most the last 500 points. **Metrics → Results** expands each call's program output and usage as highlighted YAML. Event delivery and statistic updates have independent limits. For example, a long trace can deliver every round while the 256 distinct counter and histogram entries fill up. Treat histogram estimates as incomplete if the program reports dropped updates.

## Workspace and export

The tab strip and gutters use Relay's dock. Drag a tab onto an edge for a split or the center to group it with other tabs. Use **Layout** to reorganize views. Open **Programs** for source or project files and **Metrics** for receipts from the current answer. **Settings** in a chat changes temperature, seed and the output limit. The Spark served the requested 204,800 positions and processed a 36,206-token prompt in the validation run. The full window has not been benchmarked.

- Choose **Build an artifact** or ask for an HTML app. Approve **create_artifact**. Then request a change. The model can use **read_artifact** followed by **update_artifact**. Preview, Code, Diff and the version buttons operate on the saved object. Check the tool receipt and version number to confirm a change.
- Click **↗ tile** on an inline widget, measurement panel or JavaScript result. An instrumentation tile captures the selected data at that time. Use the Metrics panel to follow incoming events.
- Right-click an object tab or use its menu. **HTML** includes the interactive viewer and referenced objects, including artifact versions. **HTML, no scripts** produces a static view where available. The chat also has an **Export…** button. Review project excerpts and tool results before sending exported files to others.

### Export measurements

Choose **Metrics** under an answer. Keep **All calls** or select one invocation, then click **Export…** in the Metrics toolbar or right-click the Metrics tab.

- **HTML** saves a standalone, interactive Relay report. Hover over graphs, sort tables, or expand a call to read its program events, highlighted YAML results, and GPU usage. The report carries the loss warnings and the captured status. A running answer can have unfinished calls.
- **HTML with chat turn** also includes the prompt, the selected response and displayed tool inputs. It omits other branches, earlier messages, tool outputs and project diffs. For older multi-call chats, choose **All calls** to include paragraphs saved without a call ID. Restored tool inputs can be shortened by Relay's storage limits.
- **Choose panels…** puts the checked panels together in one HTML file. It includes their underlying display data and scope, without the raw invocation records.
- **JSON** saves the summary, settings, loss notices and the scoped invocation records. **Events CSV** provides one row per program event, with separate columns for each event field.
- Each panel has its own **Export…** next to **↗ tile**. A chart can be saved as HTML, CSV, SVG, PNG, Markdown or PDF. Tables and generation statistics also support CSV. The static HTML option embeds no script.

The snapshot uses the measurements available when you opened the export menu. A graph export uses all recorded points in the selected scope, even when the live caption says **last 500**. Plain HTML omits the chat transcript. Review custom program output before sharing, since a program can put sensitive information into a measurement.

### Capture exact output IDs

For private test prompts, select **TraceTokens** before sending. This mode records reconstructible output token IDs in the workspace and full HTML, JSON and event CSV exports. Use **Trace** if you only want verification statistics. Choose **HTML with chat turn** to see the response next to the measurements. Expand **Delivered token IDs** under each model call.

The delivery hook records each sent output token's zero-based index. The round hook records the first callback index as the original generation allowance minus the remaining allowance, plus the callback count. The first generated token precedes verification. A stop callback can end a round without delivering an ID. The report joins by the actual output index and leaves gaps if records are missing. It reports neither prompt token IDs nor rejected draft candidates. Saved Trace sessions cannot acquire IDs retroactively.

### JavaScript

Choose **eval()** and press **Ctrl+Enter**, or ask the assistant to call **run_js**. Both run an async function body in a disposable worker with Relay's ten-second deadline. The worker receives a copy of the workspace. Return a value and use `console.log` for diagnostics. The operator can turn a returned widget spec into a new tile.

```js
const rows = env.inference.events("round")
console.log(rows.length, "rounds")
return {
  kind: "chart", title: "Verification",
  props: { rows, x: "step", ys: ["width", "matched"] }
}
```

Run the example after a **Trace** or **TraceFour** turn with round events. The API also includes the following operations.

| Operations | Data |
| --- | --- |
| `env.inference.list()` | IDs, mode references, statuses and summary fields |
| `env.inference.current()`, `env.inference.get(id)` | Summary, rows grouped by channel, latest results by program, histogram and call table for a selected answer |
| `env.artifacts.list()`, `env.artifacts.get(idOrTitle)` | Inventory or latest code |
| `env.docs.list()`, `env.docs.get(idOrTitle)` | Inventory or sections and Markdown |
| `env.chats.list()`, `env.images.list()`, `env.widgets.list()` | Object metadata |

Model tools and operator JavaScript have distinct permissions. The worker cannot invoke the file, publication or approval APIs. Programs continue to be authored separately. Self-editing and Slop account-based sharing are outside this build.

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
| `$probes.0` | First selected probe group, including `plan`, `calls`, `rows`, `bins`, `details` and pending or excluded call IDs |
| `$calls` | Rows of invocation ID, prompt, cache hits in tokens, output and worker milliseconds |

Restore defaults and apply to recover the built-in dashboard. Live widgets use Relay's row limits. Events and Results retain the received records, including loss counters. A chart plots sample order. It does not measure the time between emissions.

### Inspect projected score margins

Select the **ScoreMargins** mode from `../programs/margins.inference` on a single-slot Qwen4 HF CUDA runner. Open Metrics and choose a call or the entire turn. Each observed revision gets an evaluated-row count, distribution and table of matching details. Row counts include speculative positions. The table contains only margins passing the predicate. An interrupted call retains its detail and stays pending. Only completed calls with reconciled bins contribute counts.

These panels appear alongside the saved dashboard. A chart with `bars: true` requires a single nonnegative series. Bin widths on screen are categorical. Hover over a bar for its count. The panel caption retains the site, units, calls, ordered boundaries and losses in detached tiles and offline HTML. Per-panel HTML excludes other calls' raw records and chat. Full reports include chat only via the separate **HTML with chat turn** option.

## Scope and trust

Use an isolated, trusted project containing only data appropriate for the model. Do not expose this service on a network or share the host with untrusted local users. The service holds an operator credential and accepts same-origin loopback edits. It assumes there is no concurrent hostile filesystem process. Tool replies, source excerpts and transcripts can contain project data. Hidden paths, symlinks, multiply linked files, selected build directories and known credential suffixes are excluded. The filter cannot identify arbitrary secrets inside normal files.

- **Ask** requests consent for every call. **Read-only** blocks commands and writes. **Auto** permits real edits and isolated commands without further prompts.
- `edit_file` requires an exact unique passage and rechecks the original before writing. `create_file` creates a new file in an existing directory. A file may contain up to 64 KiB. A turn may make up to eight generations. Project tool results are clipped at 4,096 characters. Browser tools use Relay's 16,000-character read budget or the individual tool's smaller limit.
- `run_command` executes in a disposable copy of eligible files, with a private network namespace, clean environment and resource limits. The copy excludes local installed dependencies. Use small projects runnable from system tools. Files created by a command disappear. Only the file tools persist changes.
- A mode must be declared in a watched `.inference` file with its local dependencies. A chat provides its own prompts, tools and settings. It uses the compiled mode from the document and does not invoke a named `inference` function.
- After an engine restart, restart the workbench to republish its catalog. Revisions are local to one engine process. A new deployment can reuse numeric IDs.

## Relay source and implementation

The source is `/home/manuel/code/wesen/slop-computer/apps/relay` at `7d1ce04c`. The original classic scripts live in `public/js`. The live client and offline export share `core.js`, `ui.js`, `chat.js`, `views.js` and `images.js`. `export.js` packages the viewer, and `public/vendor` includes the upstream jsPDF distribution and license. `agent.js` uses Relay's original run lifecycle and the local stream. `tools.js` uses all 16 Relay page tools. Image inputs supply pixel statistics to this text-only endpoint.

`src/main.tsx` mounts the React editor, instrumentation, comparison and JavaScript views. `src/workspace.ts` manages local persistence and a turn's browser actions. `server/turn.ts` waits for `POST /api/page-result` before the next invocation. `server/tools.ts` owns the separate project tools. `server/main.ts` confines worker evaluation and artifact previews to dedicated sandboxed frame pages.

See [DC-022](../../../ttmp/2026/12/20/DC-022--relay-workbench-for-programmable-inference/index.md) for the original design and [DC-023](../../../ttmp/2026/12/20/DC-023--relay-workspace-and-javascript-for-inference/index.md) for the Relay integration and verification scripts.
