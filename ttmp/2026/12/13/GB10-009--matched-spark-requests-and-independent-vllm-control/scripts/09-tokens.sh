#!/bin/bash
# Same overlay and command as R02, replacing only the clients. No published timing uses these IDs.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
root=$PWD
client=$here/../../GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/01-types.py
date -u
# Verify the Rust tokenizer on the same strings. Step R04 removed the response suffix.
python3 "$here/09-ids.py" "$client" >"$here/prompts.bin"
sha256sum "$here/03-vllm.sh" "$here/09-ids.py" "$here/prompts.bin"
(
    cd "$1"
    test -f .probe-root
    b=crates/cli/src/bin/perf_inkling.rs
    test ! -e "$b.gb9tok"
    cp "$b" "$b.gb9tok"
    trap 'mv "$b.gb9tok" "$b"; touch "$b"' EXIT
    python3 - "$b" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
s=p.read_text()
needle="    let t0 = std::time::Instant::now();\n    let want_mtp ="
assert s.count(needle)==1
s=s.replace(needle,'''    if let Some(path) = ppl_path {
        let data=std::fs::read_to_string(path)?;
        let mut items=data.split_terminator(char::from(0));
        while let Some(key)=items.next() {
            let text=items.next().unwrap().to_string();
            let s = serve::Engine::render_chat_inkling_effort(None, &[("user".into(),text)], Some("none"));
            let (input,_) = s.split_once("<|message_model|>").unwrap();
            println!("RUST_IDS {key} {:?}",tok.encode(input)?);
        }
        return Ok(());
    }
'''+needle)
p.write_text(s)
PY
    export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
    /home/manuel/.cargo/bin/cargo build --locked --no-default-features --features cuda --bin perf_inkling
    target/debug/perf_inkling --model /home/manuel/data/inkling/models/Inkling-2-Mini --no-draft --ppl "$here/prompts.bin"
)
# Always retain the original launch script, even on failure.
sed -e '/^cp "$here\/03-client.py"/a cp "$here/09-ids.py" "$bench/"' \
    -e '/^docker exec "$server" python3 -u \/bench\/03-client.py/,$d' "$here/03-vllm.sh" >"$here/tokens.sh"
echo 'docker exec "$server" python3 -u /bench/09-ids.py' >>"$here/tokens.sh"
grep -q '09-ids.py" "$bench/' "$here/tokens.sh"
grep -q '^trap cleanup_gb9 EXIT' "$here/tokens.sh"
bash "$here/tokens.sh" "$2"
date -u
