#!/usr/bin/env python3
"""Emit the initial I01 implementation from the final I03 runner for source-exact reproduction."""
from pathlib import Path
import sys,hashlib

s=Path(sys.argv[1]).read_text()
start=s.index('        self.prefill_logits(ids)\n')
end=s.index('        Ok((logits, cached))',start)
s=s[:start]+'''        let cached = if ids.len() > 1 {
            self.prefill_with_stats(&ids[..ids.len() - 1], false)?.1
        } else {
            0
        };
        let (_, logits) = self.step_logits_inner(ids[ids.len() - 1], ids.len() - 1, false)?;
'''+s[end:]
s=s.replace('            let (logits, cached) = self.prefill_logits(ids)?;', '''            let cached = if ids.len() > 1 {
                self.prefill_with_stats(&ids[..ids.len() - 1], false)?.1
            } else {
                0
            };
            let pos = self.slot.pos;
            let (_, logits) = self.step_logits_inner(ids[ids.len() - 1], pos, false)?;''')
assert hashlib.sha256(s.encode()).hexdigest()=='e745a76ee7a820817376a8fed3297a5bb01eb917c4795124142bd16ab503b9f4'
sys.stdout.write(s)
