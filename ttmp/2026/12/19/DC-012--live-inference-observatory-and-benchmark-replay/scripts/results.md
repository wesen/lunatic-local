# Replaying DC-012 on the Spark

The filtered observer retained every row in three measured requests. A full expert stream exhausted the revision queue even with a concurrent reader. These results establish which questions an operator can answer from each capture.

## Read the evidence

Run the following commands at the repository root. The reader, collector and tests use the Python standard library. The offline commands do not need a model.

```bash
tool=tools/decoding-compiler
ticket=$(echo ttmp/2026/12/19/DC-012*/scripts)
logs=$ticket/captures
python3 -B "$tool/observatory.py" timeline "$logs/feedback.jsonl"
python3 -B "$tool/observatory.py" compare "$logs/native.jsonl" "$logs/feedback.jsonl"
python3 -B "$tool/observatory.py" compare "$logs/native.jsonl" "$logs/four.jsonl"
python3 -B "$tool/observatory.py" panel ttmp/2026/12/19/DC-011*/scripts/pilot.jsonl
python3 -B "$tool/observatory.py" panel ttmp/2026/12/19/DC-011*/scripts/paired.jsonl
python3 -B "$ticket/reduce_overhead.py"
(cd "$tool" && python3 -B -m unittest test_observatory)
```

The independent panel reducer groups by workload and phase and retains measured rows regardless of output. The tests compare the per-arm and per-category results to the independent DC-011 reports. Both panels contain 156 measured rows. All six arms have equal cached lengths within zero of the 26 original pairs and all 26 immediately primed pairs. The original pooled baseline and loaded-native rates differ by 10.29 percent. The controlled comparison differs by −0.01 percent.

## Explain the first different action

Read [native](captures/native.jsonl), [feedback](captures/feedback.jsonl) and [four](captures/four.jsonl) with the timeline command. These are one measured execution each of the same 36-token prompt with complete cache reuse. Every execution generated 64 tokens with the same content digest and length finish.

| Controller | Events drained | Rows observed at layer 0 | Expert assignments | Server send gap p95 |
| --- | ---: | ---: | ---: | ---: |
| Native | 373 | 124 | 992 | 28.347 ms |
| Feedback | 373 | 124 | 992 | 28.301 ms |
| Fixed four | 364 | 76 | 608 | 24.558 ms |

The replay checked all 18 feedback decisions. At position 61 feedback requested four after a round with no match. Native already chose four. Their proposals differed and the applied sequences agreed throughout. Fixed four changed execution immediately at position 36. The launch processed four rows where the native path processed eight. The measured fixed-width request took 461.7 ms and native took 491.5 ms. One paired prompt cannot establish a speedup. No route aggregate identifies the cost of a specific round.

## Account for full-stream pressure

The [measured requests](captures/overhead.jsonl) cover a forward and reverse traversal of the four modes, with a fresh prime immediately before each measurement. Every arm returned the same content digest and token count. The uninstrumented arm uses the same compiled server with no active attachments. Time is measured from HTTP submission to completion of streaming. The client p95 is the nearest-rank interval between nonempty text chunks. Interpreter time covers the revision's handler execution including statistics lock acquisition. It excludes the CUDA reduction, the reader and the surrounding service.

| Mode | Mean request ms | Mean of client p95 ms | Mean interpreter ms | Lost rows in the two runs |
| --- | ---: | ---: | ---: | --- |
| Detached | 490.866 | 28.668 | 0 | 0, 0 |
| Counters | 489.489 | 28.461 | 0.292 | 0, 0 |
| Undrained until completion | 490.201 | 28.449 | 0.195 | 4310, 4310 |
| Continuously drained | 490.485 | 28.613 | 0.272 | 4310, 4278 |

The GPU publishes request-level route totals in a burst at completion. Each full trace attempted 4,566 rows. In the final continuous trial the reader freed one 32-row page during publication, increasing retained rows from 256 to 288. [The accounting script](reduce_overhead.py) checks each queue difference and the event counts. Files prefixed `count-`, `saturated-` and `continuous-` are the raw operator pages for this accounting task. The flood fixture emits only layer, expert, hits and groups. Those files lack the other timeline events. Use the three named policy captures for replay. Timings come from two observations per mode and are insufficient to resolve a small difference in speed.

## Reproduce the live workload

Use a dedicated Qwen4 server with DFlash2, a single slot, context 4096, chunk 512, port 18764 and socket `private/operator12b.sock`. The private directory must belong to the operator. Leave the registry empty before the experiment. At the repository root with `./lunatic-local` available, compile the five programs and stage their files in the isolated Spark working directory. The working directory needs `crates/inference-programs/schema.json`, the two Python modules, [live12.py](live12.py) and `identities.txt`. Regenerate identities with the same `sha256sum` command as DC-013 for the actual checkpoint. The capture records binary and configuration fingerprints. The identities cover tokenizer and checkpoint metadata, excluding the full weights.

```bash
for p in observatory feedback four expert-count expert-flood
do
  node "$tool/programs.mjs" "$tool/programs/$p.ts" > "dc-$p.json"
done
# In the isolated directory containing the files above
python3 -B live12.py new-run
```

See the collector commands in [PROGRAMS.md](../../../../../../tools/decoding-compiler/PROGRAMS.md) for an interactive request with a supplied JSON body. A reader must own the event queue exclusively. An interrupted recording remains incomplete. A second reader would remove pages required by the first reader.
