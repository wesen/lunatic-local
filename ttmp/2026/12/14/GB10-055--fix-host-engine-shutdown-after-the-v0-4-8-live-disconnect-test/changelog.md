# Changelog

## 2026-12-14

- Initial workspace created

## 2026-12-14

43ed07d fixed graph teardown. Unmodified upstream reproduced signal 11. Both command buffers now release before the device and all 22 HTTP tests pass.

## 2026-12-14

43ed07d restored dependency order on the default backend. The same live test failed on unmodified 9ce565e, then passed within the 22-case suite after the fix. Vault report b57391847.
