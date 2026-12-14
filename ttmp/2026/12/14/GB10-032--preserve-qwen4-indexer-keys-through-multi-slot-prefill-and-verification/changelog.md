# Changelog

## 2026-12-14

- Initial workspace created

## 2026-12-14

Reproduced multi-row index overlap, added a8f2e73 and changed the allocation and pool addressing in 4c71f2f. Device controls queued.

## 2026-12-14

Isolated test failed at byte 64 on the previous code, then passed with every Qwen4 test and sanitizer. Record the unexpected split between ordinary and pointer-table access.
