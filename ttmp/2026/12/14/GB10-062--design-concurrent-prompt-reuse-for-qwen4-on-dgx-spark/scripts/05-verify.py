"""Run from checkout root. Check article examples against source and captured counts."""
from pathlib import Path
import json
import re
import subprocess
import sys

d = Path(__file__).resolve().parent
article, = (d.parent / "design-doc").glob("01-*.md")
body = article.read_text().split("---\n", 2)[-1]
assert body.count("```") % 2 == 0
blocks = re.findall(r"^```(\w+)\n(.*?)^```$", body, re.M | re.S)
print("fenced blocks",len(blocks))
assert len(blocks) * 2 == body.count("```")
for lang, content in blocks:
    if lang == "json":
        json.loads(content)
    for line in content.splitlines():
        if len(line)>65:
            print("long line",len(line),line)
refs = set(re.findall(r"`(crates/[a-zA-Z0-9_./-]+\.(?:rs|cu))`", body))
assert refs
for path in sorted(refs):
    assert Path(path).is_file(),path
print("code files",len(refs))
for name, symbols in {
    "crates/serve/src/http.rs": "enqueue_prepared prepare_prompt chat_completions sse_openai",
    "crates/serve/src/lib.rs": "drain_generation_queue QueuedGenReq cached_out CudaSlotState",
    "crates/cuda/src/qwen4_runner.rs": "begin_prompt checkpoint_regions clone_seq_slot prefill_ragged_slots prefill_body step_batched_slots can_batched_spec",
    "crates/cuda/cu/qwen4_qsa.cu": "q4_qsa_prep_append q4_qsa_pool_update",
    "crates/cuda/src/qwen4_dflash2.rs": "note_tokens_async",
    "crates/cuda/tests/tp2_qwen4_hf_parity.rs": "native_prompt_restore"
}.items():
    src=Path(name).read_text()
    for symbol in symbols.split():
        assert symbol in src and symbol in body,(name,symbol)
out=subprocess.check_output([sys.executable,str(d/"01-checkpoints.py")])
assert out == (d/"01-results.txt").read_bytes()
for line in out.decode().splitlines():
    if "first hits" in line:
        a,b=map(int,re.findall(r"rows (\d+)",line))
        assert any(f"{a:,}" in row and f"{b:,}" in row for row in body.splitlines() if row.startswith("|")),line
assert f"{10*(16384*1032+4096*130):,}" in body
print("JSON, source symbols, checkpoint counts and transfer arithmetic checked")
assert json.loads((d/'09-chat.json').read_text()) == json.loads(next(content for lang,content in blocks if lang=="json"))
assert subprocess.check_output([sys.executable,str(d/"07-layout.py")]) == (d/"07-layout.txt").read_bytes()
revision = "159392efdc2f9d110ce442d092974adda6bf95f7"
anchors = re.findall(r"blob/([a-f0-9]+)/(crates/[\w./-]+)#L(\d+)-L(\d+)",body)
assert anchors
for sha, path, start, end in anchors:
    assert sha == revision
    data = Path(path).read_bytes()
    assert 1 <= int(start) <= int(end) <= len(data.splitlines()),path
    assert subprocess.check_output(["git","show",f"{sha}:{path}"]) == data,path
print("Source ranges checked against pinned baseline:",len(anchors))
reader = re.findall(r"^\*\*(Q\d+) ", (d/"06-reader.txt").read_text(),re.M)
followup = re.findall(r"^### (Q\d+) ", (d/"08-source.txt").read_text(),re.M)
assert reader == followup and len(reader) == len(set(reader)) and reader
print("Corresponding reader and source questions:",len(reader))
