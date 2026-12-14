#!/usr/bin/env python3
"""Reconstruct the intermediate timing-only revision on stdout. Input is the GB10-012 final source."""
from pathlib import Path
from hashlib import sha256
import sys
s=Path(sys.argv[1]).read_text()
s=s.replace('''        if ans_ids.last() == Some(&200_010) {
            // render_chat_inkling terminates a completed assistant message with both markers.
            full_ids.push(eos);
        }
''','').replace('let default_ctx = (niah_len + 4096).max(32_768);','let default_ctx = if niah_len > 32_768 { niah_len + 4096 } else { 32_768 };')
assert sha256(s.encode()).hexdigest()=="5201fbcd893d76a3efd49b9ce2f7af2d8b492480acf0838f553cfb9652b54c29"
sys.stdout.write(s)
