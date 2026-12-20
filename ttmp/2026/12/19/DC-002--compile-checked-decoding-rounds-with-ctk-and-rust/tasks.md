# Tasks

- [x] Pin tools/compiler-toolkit at v0.2.0 (77ed3c7d), matching the companion archive.
- [ ] Port the archived finite examples and width policy. Check the fixed-proposal rewrite, invalid continuations and requests exceeding ready rows.
- [ ] Generate Rust and validate against CTK vectors and cuda::host::verify_span. Compare native and generated decisions in observation mode on DC-001 traces.
- [ ] Lower the checked round to run_df2_round with the existing eligibility, context and commit logic. Run DC-001 qualification before enabling it.
