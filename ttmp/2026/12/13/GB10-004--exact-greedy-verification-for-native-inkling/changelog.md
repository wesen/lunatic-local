# Changelog

## 2026-12-13

- Initial workspace created

## 2026-12-13

Located the first unequal tensor at visit 5. Compared the two global attention schedules against the original plain decoder and tested the native controller geometry.

## 2026-12-13

Global fix 98eb5b4 yielded 5/5 on short prompts and 15/24 in state probes. Assigning sliding windows per row restored all 24 continuations.

## 2026-12-13

Verify release digests across 36 responses and preserve both controls. Fix the extraneous dynamic memory request discovered by Compute Sanitizer. P09 to P11.
