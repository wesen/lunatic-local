# Changelog

## 2026-12-14

- Initial workspace created

## 2026-12-14

Reproduced multi-row index overlap, added a8f2e73 and changed the allocation and pool addressing in 4c71f2f. Device controls queued.

## 2026-12-14

Isolated test failed at byte 64 on the previous code, then passed with every Qwen4 test and sanitizer. Record the unexpected split between ordinary and pointer-table access.

## 2026-12-14

The original single- and two-slot transitions mismatched 1,273 and 1,272,502 bytes at 4,099 tokens. Both corrected layouts matched all 2,026,700 reference bytes across the three inputs. Vault report 71d767b9b.
