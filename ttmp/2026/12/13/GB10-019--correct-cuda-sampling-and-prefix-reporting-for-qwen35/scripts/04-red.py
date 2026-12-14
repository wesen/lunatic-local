#!/usr/bin/env python3
"""Rebuild the failing fixture on stdout from the exact GB10-019 version, omitting later stats assertions."""
from pathlib import Path
from hashlib import sha256
import sys
s=Path(sys.argv[1]).read_text()
s=s.replace('''    let (cached_tp1, stats) = eng_tp1_plain.chat_stream(&turn2, 8, None, &mut |_| true)?;
    assert_eq!(stats.cached_tokens, prompt.len());
''','').replace('''    assert_eq!(cached_tp1, cold_out, "TP1 chat restore vs cold mismatch");
    let (_, miss) = eng_tp1_plain.chat_stream(&prompt, 1, None, &mut |_| true)?;
    assert_eq!(miss.cached_tokens, 0);
''','')
assert sha256(s.encode()).hexdigest()=="f1d8c71192acef9ccd4ed8e7aab2a1200c20b4d585c91c5aced48fbc4f457861"
sys.stdout.write(s)
