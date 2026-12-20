# Loading inference programs

Install the parser with `npm ci --ignore-scripts` in this directory and initialize
the compiler-toolkit submodule. From the repository root compile the example
on the authoring machine. The server needs only the resulting JSON.

```sh
node tools/decoding-compiler/programs.mjs tools/decoding-compiler/programs/widths.ts > widths.json
cargo run --locked -p inference-programs --example replay -- widths.json < ttmp/2026/12/19/DC-002*/scripts/compiled.log
```

Build the CUDA CLI as in README.md. Create a fresh, private directory with
`mkdir -m 700 private`. Start the single-slot Qwen4 CUDA server with
`--program-socket private/control.sock` in addition to its normal model and
draft arguments. No listener runs by default. The socket grants control to
local processes with access to that directory. Use a new socket name if a
previous process was terminated by a signal.

```sh
lunatic-local programs --socket private/control.sock attach widths.json
lunatic-local programs --socket private/control.sock list
lunatic-local programs --socket private/control.sock inspect widths
lunatic-local programs --socket private/control.sock replace widths tools/decoding-compiler/programs/first.ts
lunatic-local programs --socket private/control.sock detach widths
```

Run the TypeScript form only from a trusted checkout. The input is parsed,
never imported. The compiler accepts one on() handler, named counters, a
counterMap indexed by an event expression, and state("name") cells starting
at zero per request. State assignment uses the DSL's const binding as a cell.
Operators are +, -, *, ordered comparisons, ==, != and if/else. Numbers in
the artifact are rounded to f32. Scalar evaluation uses f64. Map keys and
increments must be nonnegative safe integers. Inspect dropped and saturated
before interpreting totals. Replacement starts new maps at the next request.

The loader caps a revision at 64 KiB, 256 forward-only instructions, 32
registers and 256 occupied counter keys. At most 16 live programs bound a
single event to 4096 instructions, 1 MiB of serialized input and 4096 live
counter keys plus the cost of revisions pinned by active requests. The
register array takes 256 bytes. These are conservative deployment budgets,
not latency guarantees. The admission tests cover rejected jumps, undefined
registers, field access, stale versions and full maps.
