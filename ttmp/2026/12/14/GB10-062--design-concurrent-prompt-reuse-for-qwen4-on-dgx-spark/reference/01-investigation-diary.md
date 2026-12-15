---
Title: Investigation diary
Ticket: GB10-062
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Follow the investigation, proposed policy experiment and reading review."
LastUpdated: 2026-12-14T20:39:48.061162509-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Check the existing state transitions and quantify a missed opportunity

I traced a native Qwen4 request from the HTTP handler through the batch scheduler and into CUDA. A new reader needs to understand three different lengths before reading the code. The common token count, the saved position and the current decode position can all differ. I wrote a small experiment to show why each number matters.

### Prompt Context

**User prompts (verbatim)**

> can we do concurrent prompt reuse? how would that work?

> Ok, create a new docmgr ticket amd Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.
>
> be very detailed, and reread the document using a pi deepseek agent (I think there's a playbook or a skill, maybe in ~/code/wesen/go-go-golems/go-go-parc/Research/playbooks)

> nah it should check the draft ot make sure it's understandable by a new intern new to the project, and that things are properly defined first, in pedagogical order

> ask them to do a full review really, of all the things they would like to know and all that. then after that first draft, allow them repository access and find out where they can look to answer questions

**Assistant interpretation** — Deliver a design guide with a fully independent first reading and a subsequent source-assisted review. Leave implementation and deployment for their own tickets.

**Inferred user intent** — Give a new team member the prerequisites, reasoning, evidence and concrete starting points to build the feature.

### What I did

Created GB10-062, inspected the runner and service at f5cb7a4 and compared a local lookup with access to another slot's saved state. The Python 3.11.3 probe loaded pathlib and found the HTTP source. I read the Pi handbook and the provider instructions under Research/playbooks.

### Why

The last saved chunk may already include private suffix tokens. An earlier checkpoint is useful only when the forward pass still has the right state.

### What worked

The model in scripts/01-checkpoints.py confirmed 40,848 first-wave rows at chunk 4,096 and 34,704 at 2,048 for the proposed policy. All 24 orders agreed on these first-wave totals.

### What didn't work

`pi --no-extensions --list-models deepseek` hit `EROFS: read-only file system, mkdir '/home/manuel/.pi/agent/trust.json.lock'`. Running outside the filesystem sandbox with explicit extension `-e /home/manuel/.pi/agent/npm/node_modules/@lunaroute/pi-extension` registered lunaroute/deepseek-4.1-flash. The basic two-checkpoint scheme also saved zero first-wave rows on this workload.

### What I learned

A cache descriptor is useful only while its referenced rows still belong to the same history. Identity alone cannot prove availability.

### What was tricky to build

Multi-slot generation takes a separate code path. It resets each destination before prompt lookup and the isolated greedy path can reset all draft rings.

### What warrants a second pair of eyes

Review the exact replay hidden row, destination ownership, the incomplete index pool and how the first visible token obtains its usage count.

### What should be done in the future

Use the no-tools first reading to identify reader questions, then allow read-only lookup and reconcile actual code before rendering.

### Code review instructions

Start at enqueue_prepared, drain_generation_queue and Qwen4Cuda::prefill_ragged_slots. Run `python3 scripts/01-checkpoints.py` from the ticket.

### Technical details

Checkpoint selection operates on synthetic byte values representing token IDs. No timing, device buffers, edits to the runtime or production requests are involved.

## Step 2: Let a first-time reader identify gaps before looking at the code

I froze the teaching draft in `7def246` after the baseline notes and simulator in `53ee63a`. I gave Pi DeepSeek the complete text without tools and then resumed the same review with repository reads enabled. The second reading addressed every question raised by the first. The revised guide incorporates the answers and marks what still requires a hardware test.

### Prompt Context

See the verbatim requests in Step 1. The user wanted the reviewer to raise all the questions an intern would ask, including definitions and the order in which concepts appear. Repository access belonged to the second reading.

### What I did

I supplied the full draft with `scripts/02-reader.txt` and saved the first answer before providing `03-source.txt`. I audited tool counts, pinned the cited code and reviewed the actual reset, clone, prefill, eligibility and sampling paths. I added a frontend-to-runner walkthrough, a request timeline, a memory calculation, a worked scratch-offset counterexample, setup instructions and a test plan. The experiment log maps Q01 through Q30 to the final text.

### Why

A first pass with tools could fill missing definitions from code and understate the difficulty for a new reader. The second pass had to say which questions have answers in this checkout and where to find them.

### What worked

The first pass used zero tools. The second used 90 read-only calls. The two saved reviews contain 5,987 and 6,301 words respectively. I checked all linked source ranges and verified the target and draft dimensions against the Spark.

### What didn't work

The original draft underexplained who reserves a slot and when a second leader can read the first one's work. It also left a reader to infer the difference between a reusable hidden row and the last row of the old chunk. A one-row tail hides the offset error. The ten-ID example exposes it.

### What I learned

The duplicate prefill path can reuse the first token when both requests are greedy. Its return value cannot describe a separate hit for each request. A change in accounting must preserve first-token behavior and the client's own settings.

### What was tricky to build

Determining whether a draft ring is current after an ordinary step requires following worker and runner branches together. I found no commit in the ordinary batched path corresponding to the speculative commit. I kept this as a testable hypothesis. The guide includes a two-greedy, one-sampled transition.

### What warrants a second pair of eyes

Review the pack order and draft slice sizes, the release of the free list borrow, and the interpretation of the mixed batch. Check the proposed limits of one trust domain and one target device before using this in a deployment.

### What should be done in the future

Start a separate implementation ticket with the metadata-only planner and matched cold tests. Treat cross-slot copies and workload evaluation as later milestones. No running service changed.

### Code review instructions

Start with the two answers in `scripts/06-reader.txt` and `scripts/08-source.txt`, then review P03 of the experiment record. Compare `7def246` with the revised guide. Run the article checks from the checkout root.

### Technical details

Both Pi passes exited zero. `scripts/05-verify.py` checked the matching question lists, 25 fenced blocks, 13 file paths, 16 pinned ranges, both examples, the retained simulation and layout results. P04 lists the read-only configuration probe. Raw session internals remain in the ignored directory.

## Step 3: Deliver the reviewed guide and confirm the desktop window

The revision in `ee1c0b6` is the published article. I uploaded just the guide to the tablet library, published the matching report in the project vault and opened the Markdown in the desktop viewer.

### Prompt Context

**User prompt (verbatim)**

> open the doc with md-view view when done

**Assistant interpretation** — Open the revised guide itself once the edits are complete.

**Inferred user intent** — Make the final result immediately readable on the workstation as well as in the vault and on reMarkable.

### What I did

Ran `remarquee upload bundle` with a two-level contents list for the guide. Verified the go-go-parc body, checked the staged path, committed the report and pushed it to main. Ran `md-view view` on the design document, then checked the process and matching visible title.

### Why

Readers need the finished article in the requested places. The raw independent critique, source review and reproducible tests stay together in the ticket.

### What worked

The cloud reported `OK: uploaded GB10-062 Concurrent Prompt Reuse for Qwen4.pdf -> /ai/2026/12/14/GB10-062`. The remote vault branch matched `f2fb10c93f48addfd448d3e87eab9bf3be3dd69d`. The desktop reported `md-view: Concurrent prompt reuse for Qwen4 on DGX Spark`.

### What didn't work

The initial sandbox shell stalled on a stale mount. A non-login Bash probe succeeded in the workspace, so normal script and source checks could proceed. The upload confirms cloud delivery only. I did not observe a physical tablet sync.

### What I learned

The desktop command exits after starting a background process. A window-title check separately verifies the document the user can open.

### What was tricky to build

The guide and project report have different metadata. I compared the body separately and parsed the vault file with Pandoc before pushing. Unrelated vault files stayed outside the commit.

### What warrants a second pair of eyes

The feature still needs implementation and GPU validation. Keep the unverified mode transition and the logical memory estimates distinct from measured service data.

### What should be done in the future

Use the guide's local milestone for the next ticket if implementation is requested.

### Code review instructions

Read the final guide, then the question table and the paired reviews. The reproducible checks are in P05. The closing commit contains delivery records only.

### Technical details

Vault path `Projects/2026/12/14/PROJECT REPORT - GB10-062 - Concurrent prompt reuse for Qwen4 on DGX Spark.md`. The checked Markdown body contained 11,816 whitespace-separated words. Only the final article went into the tablet bundle. The ticket retains the evidence, reviewer prompts and answers.
