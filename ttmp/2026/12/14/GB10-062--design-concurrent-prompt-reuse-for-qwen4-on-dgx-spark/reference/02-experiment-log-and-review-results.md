---
Title: Experiment log and review results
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
LastUpdated: 2026-12-14T20:39:48.514164819-05:00
WhatFor: ""
WhenToUse: ""
---

## P01. Determine which common token positions are recoverable

At repository revision f5cb7a4, run `python3 scripts/01-checkpoints.py` from the ticket using Python 3.11.3. The raw result is [01-results.txt](../scripts/01-results.txt). Each byte stands for one invented token. The toy case checks a two-member wave at a four-token chunk and the reversed follow-up. For the larger case, four requests share 20,000 IDs, then 2,000, 3,000, 1,000 and 4,000 distinct suffix IDs. A second wave in reverse order appends one ID to each original request. No active request finishes during a wave.

Cold start always replays the entire prompt. Local reads only available destinations. Last also reads other slots' last full chunk or an identical prompt end. Fork adds one earlier aligned point selected using the remaining requests. The first three conditions all require 90,000 initial rows at both sizes. Fork requires 40,848 at 4,096 and 34,704 at 2,048. The repeated local, last and fork treatments each require 8,084 and 3,988 rows respectively. The inputs are synthetic. The simulator never sends an HTTP request or runs inference.

Changing position zero removed all sharing. A staggered request with a prior terminal state and no earlier shared checkpoint also missed. The script verifies the first-wave totals over all 24 permutations at both chunk sizes. It assumes storage succeeds and omits GPU operations, exact duplicate grouping, sampling, eviction pressure and transport. The earlier single-slot HTTP comparison belongs to GB10-061, scripts/11-live.txt.

## P02. Freeze the reader draft and separate questions from lookups

Use the guide body in commit 7def246 (remove the front matter with `sed '1,/^---$/d'`). Its SHA256 including the leading blank line is `28f277a7a658526da5eca1188877331c53d66308bad163478eaf9c9226b09583`. The draft initially linked the 01-http.txt log without identifying the more useful 01-seeds.py driver. Do not substitute the final guide when reproducing this reading.

The local references are `Research/playbooks/pi-coding-subagents-handbook.md` and `Research/playbooks/PLAYBOOK - Briefing and Launching Coding Agents Without Over-Engineering.md` in go-go-parc. I adapted their isolated print-mode and explicit provider examples for qualitative teaching review. Only the Markdown body and the prompt from 02-reader.txt were supplied to Pi 1.8.0 in the first pass. The model was lunaroute/deepseek-4.1-flash at high thinking. I disabled all tools, MCP, automatic extensions, project files, skills, prompt templates and context files. In the second pass the same session can use read, grep, find and ls and receives 03-source.txt. The allowlist limits tool types. The reviewer was instructed to stay in the checkout.

From the checkout root, set `D` to this ticket path. In tmux run `bash "$D/scripts/04-review.sh" v1 reader` with output captured under `scripts/.external/v1`. Save its exit status in `reader.rc` there. After retaining the first answer run `bash "$D/scripts/04-review.sh" v1 source`. Pick a fresh tag on replay. Private session internals remain outside Git. Preserve the reviewer answers and prompts separately from the author's decisions.

### Author's reading notes before revision

- Orientation. The introduction distinguishes the runtime and the proposal, but a reader could still misread the first shared calculation as current. Mark the two diagrams explicitly and introduce the control path before the first mention of eligibility. Introduce the candidate snapshot terms and local/remote ownership before the algorithm.
- State. In sections 4 and 7, define what a head, slice, projection and working buffer mean before any sizing or indexing. Explain the hidden row used for exact sampling, especially why a one-token tail hides the stale-offset defect. Include an example with a two-token remainder.
- Integration. Section 5 assigns slots in an abstract routine. Section 7 has a second view of the free list. Make the handoff explicit. Show the proposed interface and real call sites, the moment an earlier leader becomes readable inside the same wave and the no-allocation path. Explain what records survive an exact replay versus a partial restore into a different slot.
- Navigation. Add project-root commands for readers without weights, the existing paired-client driver and specific tests where questions arise. Keep operational setup and estimates separate. Verify whether the proposed simpler path is correct after a mode switch and while a different request is cancelled.

## P03. Compare the two readings and resolve questions

Both runs finished with exit status zero on 2026-12-15 UTC, the evening of December 14 in New York. The first ran from 01:47:44 to 01:51:05. The second ran from 01:51:25 to 01:55:15. The first review was complete and saved before the second prompt arrived. Counting tool calls between the two user messages in the Pi session yielded zero. Counting after the second yielded 39 reads, 39 searches with grep, six directory listings and six file searches. The same model and session produced both answers.

- [First prompt](../scripts/02-reader.txt) and [independent first reading](../scripts/06-reader.txt) with 5,987 words by `wc -w`.
- [Follow-up prompt](../scripts/03-source.txt) and [repository answers](../scripts/08-source.txt) with 6,301 words. The reviewer used only read-only tools.
- [Replay script](../scripts/04-review.sh). The two saved answers preserve the original critiques with trailing whitespace removed. The review is qualitative. Repeating the prompts may produce different questions.

The following table is the author's disposition of each question. Read the two answers in parallel by question number for the original uncertainty and the reviewer's search results. The locations here refer to the revised guide. The code symbols are in `crates/cuda/src/qwen4_runner.rs` unless another file is named. Read the linked source ranges in section 11 against revision `159392efdc2f9d110ce442d092974adda6bf95f7`. I confirmed with `git diff --quiet f5cb7a4 159392e -- crates` that both code trees match.

| Question | Guide section | What to inspect and what changed |
|---|---|---|
| Q01 | 4, 7, 9 | `PromptCheckpoint` and `checkpoint_regions` distinguish owned bytes from rows that stay in a slot. |
| Q02 | 2, 6 | `serve/src/lib.rs`, `drain_generation_queue`. Define wave membership at queue unlock. Walk a late arrival. |
| Q03 | 2, 3, 8 | Follow `CudaGraph::Qwen4Hf` and compare single, isolated, mixed, image and scoring routes. |
| Q04 | 2 | Preserve the existing worker's strict capacity predicate. Calculate the largest accepted input and avoid guessing at the origin of the margin. |
| Q05 | 2 | `serve/src/http.rs` exposes usage. Restrict shared timing and counts to a single trust domain. |
| Q06 | 3, 8 | Search `cached_out` in the worker. Compare its single store to the missing batch store before dispatch. |
| Q07 | 7 | Trace `mixed_bf16` and `prefill_ragged_slots`. A two-row remainder separates a restored scratch offset from the old last row. |
| Q08 | 5 | `PromptCache::lookup` is destructive. Scope records to engine lifetime and compare IDs, operation and draft mode. |
| Q09 | 5, 7 | `free_slots` belongs to the worker. Lend it once to the planner and return assignments by request index. |
| Q10 | 7, 10 | `clone_seq_slot` and `cu/qwen4_qsa.cu` identify protected ranges. Active-donor safety needs the paired GPU test. |
| Q11 | 9 | Enumerate `checkpoint_regions` in byte order and slice each draft ring. See P04. |
| Q12 | 7 | `sample_logits_gpu` waits on the stream. Stage records privately and publish after completion, between distinct leaders. |
| Q13 | 5, 8 | `prefill_ragged_slots` handles identical requests. Distinguish existing greedy token reuse from proposed follower counters. |
| Q14 | 6 | Compare the `prefill_body` save condition with the proposed earlier save. Bound its lifetime and include the staggered miss. |
| Q15 | 6, 10 | Run `01-checkpoints.py` from the research checkout. Recompute both waves and compare with `01-results.txt`. |
| Q16 | 7 | `qwen4_dflash2.rs`, `reset` and `commit_context_batch`. Give a physical slot offset and require per-destination reset. |
| Q17 | 7 | `note_tokens_async` updates shared vocabulary state. Specify call order and a history-sensitive control. |
| Q18 | 7, 10 | `step_batched_slots` and `can_batched_spec`. Test the transition after one sampled request leaves two greedy requests active. |
| Q19 | 8 | `eval_logits` may reset shared state. Invalidate all records before a global write and only the destination for a local write. |
| Q20 | 8, 10 | `cli/src/main.rs` parses flags. The off, local and shared choices are proposals. Baseline uses no new flag. |
| Q21 | 4, 9 | Compare GB10-061 `11-live.txt` with P04. Label observed single-slot latency separately from estimated tensor sizes. |
| Q22 | 10 | `native_prompt_restore` distinguishes a matched cold control from earlier workload variation. No tolerance inferred from one difference. |
| Q23 | 10 | Inspect the early return in `tp2_qwen4_hf_parity.rs`. Require executed comparisons and propose a pre-sampling observer. |
| Q24 | 10 | Start alongside `native_qwen4_prefix_tracks_only_live_tokens` with fake metadata and real ID arrays. |
| Q25 | 10 | Match each cold reference to its destination slot. Exchange donor and receiver and vary batch shape separately. |
| Q26 | 10 | GB10-037 `01-seeds.py` is the client driver. `01-http.txt` is the trace. Compare actual arrival order and measured work. |
| Q27 | 10 | Build and launch on a dedicated test port. Use [09-chat.json](../scripts/09-chat.json) for the first request. |
| Q28 | 1–4 | Introduce names at first use, with a state table beside the buffer definitions. This avoids sending beginners to an isolated glossary. |
| Q29 | 3, 11 | Give a three-file orientation before the walkthrough. Retain a linked source map after the tests. |
| Q30 | Opening, 10 | Separate paper, host-only Python, Rust ownership and borrowing, and CUDA machine requirements. |

### Where the evidence stops

The first reader independently reconstructed the example but needed the point of publication, a precise data layout and a way to start. The second reader could trace the current single-slot cache and duplicate clone. Its interpretations of the CLI and scheduler required separate checks. The one-slot line in `crates/cli/src/lib.rs` names Inkling. Qwen4 passes `n_slots` into the draft loader. The code alone does not prove the requested configuration will run successfully. Likewise a missing visible draft commit on an ordinary step is reason to test speculative re-entry. Neither pass observed a corrupted answer. Draft validity, the active donor test, timing and high-water memory remain implementation work.

## P04. Check device geometry and reproduce logical allocations

From the repository root I ran the following read-only probe against the two staged configuration files on bling. It reads selected dimensions in `q4/config.json` and `draft/config.json`. The no-argument version uses the same dimensions as constants. It loads no weights.

```bash
ssh manuel@bling.local \
  'cd ~/data/lunatic-spark && python3 - .' \
  < "$D/scripts/07-layout.py"
python3 "$D/scripts/07-layout.py" | cmp - "$D/scripts/07-layout.txt"
```

The Spark printed `Selected dimensions match` and the values recorded in [07-layout.txt](../scripts/07-layout.txt). The [calculator](../scripts/07-layout.py) includes the hidden row in every packed copy. A single-slot configuration with 32,768 positions and chunks of 4,096 has 96,013,312 bytes per snapshot. The illustrative four-slot configuration has 262,144 positions each, chunks of 2,048 and a smaller recurrent element size. It uses 54,070,272 bytes per saved record. Twelve such logical buffers occupy 618.7852 MiB. The growing rows and pools total 10,645 MiB across those four slots. This excludes allocator rounding, weights, workspaces and other system usage. There was no live four-slot allocation.

## P05. Check the edited article

From the repository root run `python3 "$D/scripts/05-verify.py"` and `bash -n "$D/scripts/04-review.sh"`. The [article checks](../scripts/05-verify.py) parsed both JSON examples, matched the first with the request file, found 25 fenced blocks, checked 13 code paths, verified 16 linked source ranges against their pinned Git blobs, and matched the ordered set of 30 reader questions with the repository answers. The Python output matched both retained text files byte for byte. No server was launched, no feature code was built, and no GPU latency was measured in this ticket.
