---
Title: Loading verified inference programs in a running server
Ticket: DC-004
Status: active
Topics:
    - architecture
    - intern-guide
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/main.rs
      Note: Program command and server startup
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Request lifecycle and RoundTrace
    - Path: repo://crates/serve/src/lib.rs
      Note: Engine ownership and queue
    - Path: repo://tools/decoding-compiler/compile.mjs
      Note: CTK lowering and generation
    - Path: repo://tools/decoding-compiler/package.json
      Note: Compiler runtime and dependencies
ExternalSources: []
Summary: "Compile and attach a bounded observer to a running Qwen4 server, with admission checks and request-scoped revisions."
LastUpdated: 2026-12-19T20:52:27.941191766-05:00
WhatFor: "A local operator loads and replaces a width counter while a request stays on its original revision. All 303 fixture observations are accounted for."
WhenToUse: "Build on DC-002. This ticket supplies the shared runtime for DC-005 through DC-008."
---

# DC-004 / Loading verified inference programs in a running server

A server operator wants a count of the verification widths Qwen4 actually ran. Today a developer can add a field to a benchmark, compile Rust, load the model and run a controlled workload. The operator has a different requirement. A model is already serving requests. Attach a counter, read it while requests complete, replace it with a more selective counter and detach it. The same process should keep serving the same model throughout.

A **hook** is a point at which the engine supplies a defined set of facts to a program. A **program revision** identifies an immutable version of the instructions and the maps allocated for them. An **attachment** associates one accepted program with that point. The first hook, `round_end`, runs after a speculative decoding round has resolved. In a speculative round a smaller model proposes tokens. A target model checks several input positions together. The number of input positions, including the previously emitted token used as the first input, is the verification width. If four rows ran, this program adds one to bucket four.

```ts
// Proposed source in widths.ts
const counts = counterMap("widths", "width")

on("round_end", r => {
    counts[r.width].add(1)
})
```

The source resembles TypeScript. The server receives a checked sequence of operations. The distinction matters because ordinary TypeScript permits file access, dynamic imports and unbounded computation. None is needed to increment a counter. This chapter defines the smaller language, its execution limits and the interface by which a running engine can admit replacements.

## Start with a measured example

All source references use `lunatic-local` at `0a3d1c4`. Start in the repository root. Initialize the pinned Compiler Toolkit submodule if necessary. The compiler requires Node 22.18 or newer. This exercise uses the existing executable meaning of toolkit operations and needs no model.

```sh
git submodule update --init tools/compiler-toolkit
node ttmp/2026/12/19/DC-004*/scripts/01-count-widths.mjs
```

The script constructs two operations, loads a row field and increments a map. It runs on the archived DC-002 qualification records. The following are actual counts, including deliberately forced tests.

```text
Executed width     1    2    3    4    8   12   16
Rounds            10   10   42   20   93   46   82
```

There are 303 observations. A first attempt with keys 4, 8, 12 and 16 silently loses 62 observations. The controller requests those four widths, but `verify_span` may shorten a block where the attention algorithm changes. A requested 16 at position 2,045 with boundary 2,048 runs three rows. This is why the map above uses the domain of **executed** widths. Its keys run from one to the backend's maximum width inclusive.

The script is a measurement of present-day toolkit behavior. Loading bytecode into the server is the work of this ticket. The proposal in *Compiling the Decoding Round*, sections 4.1 and 4.6, motivates separate checks for what may execute and what information it may observe.

## Where to read the existing code

Follow the call chain once before adding an abstraction. Most of the relevant CUDA implementation lives in `crates/cuda/src/qwen4_runner.rs`.

- `crates/cli/src/main.rs`, function `main`, dispatches the command and starts serving. Add the operator command here. Keep model-independent inspection usable without allocating GPU memory.
- `crates/serve/src/lib.rs` defines `SharedEngine`, `CudaGraph::Qwen4Hf`, `run_generation` and `drain_generation_queue`. The service owns the model and request queue. A control operation should not wait for the mutex protecting a long generation.
- `Qwen4Cuda::chat_stream_with_prediction` passes no study to `generate_inner`. `study_rounds` supplies a `RoundStudy` with an accumulating vector, a policy and optional injected drafts. The benchmark needs those controls. A production observer only needs a borrowed record.
- In `generate_inner`, find the code updating `self.slots[0].pos`, the callback loop and the subsequent `RoundTrace` construction. This is where the number of callbacks is known. Extract the shared record construction here. Keep forced draft IDs private to the benchmark.
- `tools/decoding-compiler/compile.mjs` uses `tk.ir`, `tk.pass`, `tk.lower` and `tk.std.verifySSA` to generate fixed Rust width decisions. Its source trees are constructed by trusted code. Accepting an uploaded artifact introduces a second trust boundary.

The initial serving domain is a local operator and a single-slot, single-device Qwen4 CUDA server using DFlash2. DC-005 expands the observations. DC-006 adds a different kind of hook that can return a choice. DC-007 and DC-008 require explicitly granted sampling and device operations. A width counter has no such grants.

## The two places where a program is checked

The authoring tool should diagnose mistakes using source locations. The server must establish the execution bounds itself because a client can submit an artifact without using the authoring tool. The compiler and loader share an instruction specification. The server uses only the latter's validated result.

```text
operator process                       inference process

widths.ts
    | parse, never import
    v
typed operations in CTK
    | check effects and lower
    v
portable instruction file ----socket----> bounded decoder
                                               |
                                          admission check
                                               |
                                       immutable attachment
                                               |
request starts -----------------------> take a reference
                                               |
round completes ----------------------> update counts[3]
```

Here CTK stands for Compiler Toolkit. Its intermediate representation is a collection of typed operations and the values they consume. Static single assignment, or SSA, gives each computed value one definition. That property lets a verifier determine that a map key came from the correct field before the map instruction runs. SSA alone says nothing about whether this hook may read that field.

### Proposed source and artifact

Add `typescript` to `tools/decoding-compiler/package.json` and lock it there. The checkout currently lacks that dependency. A separate parser test with TypeScript 5.9.3 parsed the example call as a call expression with an arrow-function argument and zero syntax diagnostics. Use `createSourceFile` to parse syntax. Never import a submitted source file into Node. Reuse the submodule at `tools/compiler-toolkit` for IR construction, operations, diagnostics and lowering.

Start with named map declarations, one named hook per file, immutable local bindings, field reads, literals, comparisons, arithmetic, conditionals and calls to declared helpers. Add iteration only over collections whose maximum size the schema supplies, such as a legal action menu. Represent optional measurements by a presence test and a value available in the present branch. A missing confidence measurement and a confidence of zero have different meanings.

Use a versioned instruction array with explicit operands. A JSON encoding through the workspace's `serde` and `serde_json` dependencies makes the initial portable bytecode easy to inspect. Use fixed-width integer operands, encode single-precision constants by their bit patterns and preserve source spans in a side table. A binary container could reduce load traffic, but parsing occurs at attachment time. Measure that cost before adding a second encoding.

```text
artifact       widths, hook round_end, schema revision R
map 0          persistent counter keyed by width
instruction 0  READ width -> r0
instruction 1  ADD_COUNTER map0, r0, 1
instruction 2  RETURN
```

To implement the three instructions, read a checked field index from the round view into a temporary register, use the register as a key into the declared map and end the invocation. A register here is a slot in the interpreter's temporary value array. Size that array once at admission. The cost of the example is independent of how many rounds have already been observed.

A **capability** is permission to read a field, call a helper or produce a particular result. The server derives capabilities from its backend and the selected hook. It grants this example a bounded width and access to its own counter map. No instruction takes an address supplied by the author.

### Admission algorithm

Use one declarative list of field IDs, helper signatures, allowed effects and result types. Have the compiler read it and the Rust loader validate against it. Put the runtime in a proposed `crates/inference-programs` workspace member because both `serve` and the backend need it. It depends on neither. Compiler Toolkit supplies language construction in TypeScript. The missing component is an admission checker and executor for externally supplied programs in Rust.

```text
admit(file, hook, limits):
    decode within the operator's byte and nesting limits
    match schema, hook and requested capabilities
    verify field types and helper signatures
    verify definitions on every incoming control path
    require forward branches and a return on every path
    expand bounded scans in cost accounting
    compute peak live storage and maximum executed work
    charge map capacity and per-request copies
    accept only when all charges fit the server budgets
    return immutable checked program
```

Use checked arithmetic for size calculations. On a branch, charge the more expensive alternative. A scan of a menu with at most N entries contributes N times its body bound. Charge variable-cost helpers by the maximum number of inputs they visit. Limit total work across simultaneous attachments. Otherwise several individually affordable programs can consume the entire interval between rounds. Set budgets from measured dispatch time, allocated memory and the deployment's request concurrency. A program cannot raise a limit by changing its manifest.

For an unknown field the compiler can report `round_end has no field score`. For an artifact containing a backward jump the loader can report `unbounded branch at instruction 2`. Report the source location if present. Tests must submit edited artifacts directly to the loader.

## Rust API and ownership

The following signatures are a proposed implementation outline. A snapshot here means the immutable set of attachments for a request. A round view contains borrowed scalar values for a single invocation. Programs cannot retain that borrow.

```rust
fn admit(bytes: &[u8], caps: &Capabilities,
         limits: &Limits) -> Result<CheckedProgram>

Registry::attach(name, checked) -> Revision
Registry::replace(name, expected, checked) -> Revision
Registry::snapshot() -> Arc<AttachmentSet>
Registry::detach(name, expected)
RequestPrograms::observe(&mut self, row: RoundEnd<'_>)
Registry::inspect(name, revision) -> MapSnapshot
```

Use a short read lock to clone the current `Arc<AttachmentSet>` at request admission. An `Arc` keeps an immutable object alive while references exist. Construct the replacement before taking a write lock. Under that lock compare the expected revision and install the new set. The lock is released before running an inference program. A local Rust probe using a Unix socket pair and `RwLock<Arc<_>>` retained revision one while a later reader acquired revision two.

```text
time       request A        registry        request B
 t0        acquire v1          v1
 t1        round on v1      publish v2
 t2        round on v1         v2           acquire v2
 t3        release v1          v2           round on v2
```

Give every revision its own persistent maps, alive across requests until retirement. Keep request-local fields in `RequestPrograms` and discard them at completion. A replacement starts a new map generation. Identify samples by name and revision so an operator cannot accidentally combine different bucket definitions. Count widths with fixed storage indexed by the checked domain. Keep counters monotonic with saturating increments and expose saturation. A live read can sample counters independently. For an exact total, wait for the observed requests to finish.

Place the new schema and loader beside the interpreter in `crates/inference-programs/src/`. Add path dependencies from `crates/cli/Cargo.toml`, `crates/serve/Cargo.toml` and `crates/cuda/Cargo.toml`. Keep the common types independent of CUDA features. The workspace already includes `crates/*`. Put the source parser and bytecode lowering in `tools/decoding-compiler/` so they can reuse the existing CTK import and pinned revision.

Use a local Unix socket in an operator-owned private directory and check the connecting principal. Read framed requests with size checks before allocation. The control worker holds the registry handle independently of the model lock. There is no loader on the public inference endpoint. A generic plug-in loaded as native code would get process privileges that a counter never needs.

## Build and acceptance sequence

1. **Prove the field contract.** Extract a borrowed round view, preserve the existing study output and use the fixture above. Compare all buckets, including width three. Run the native path with zero attachments and confirm that it allocates no trace vector.
2. **Build the front end and loader.** Implement the example, then conditionals and state. Verify the checked program against handwritten malformed operands, unbounded scans and wrong helper effects. Run its Rust interpreter on the same fixture. The CTK exercise establishes the expected behavior.
3. **Connect the control worker.** Add the CLI and socket protocol. Test a replacement during an active request, an attempted stale replacement, detachment and a second client reading counters. Include a case in which the first request finishes after the second.
4. **Exercise serving.** On the warmed Spark repeat the same fixed-seed inputs with the observer absent and present. Compare tokens, selected widths, callback counts, timing and memory retained after detach. Report wall time and the time spent interpreting probes separately.

The proposed operator session is the acceptance demonstration. These commands do not exist at the reference revision.

```sh
lunatic-local programs attach widths.ts
lunatic-local programs list
lunatic-local programs inspect widths
lunatic-local programs replace widths filtered.ts
lunatic-local programs detach widths
```

Here `widths` is the attachment name derived from the original file. The CLI resolves the currently displayed revision for replacement or detachment and submits that expected version. The replacement keeps the attachment name. A command should display the selected revision so that a watcher can correlate a sample with the correct program.

The operator should be able to explain why a three-row event appears even though the policy never requested three. That explanation connects the source program, the runtime field definition and the engine's actual work.

## Later

- Remote management requires a separate deployment and authorization design.
- Cross-restart maps require persistence and migration semantics. Live counters only require process lifetime.
- Native code generation for loaded programs needs evidence that interpreter time limits useful applications.
