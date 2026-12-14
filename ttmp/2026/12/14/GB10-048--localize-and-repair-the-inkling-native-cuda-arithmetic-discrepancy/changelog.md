# Changelog

## 2026-12-14

- Initial workspace created

## 2026-12-14

Fix the learned scale and clipping order in cd83701. Pass 45 GPU tests and 3 sanitizer checks. Replay both histories.

## 2026-12-14

Confirmed the correction against 860 distinct prefixes with live final-row external controls.

## 2026-12-14

The scale-before-clip correction in 6771267 raised default agreement from 752 to 816 of 860 fixed histories. It changed one answer and gave 47.477466 vs 47.480300 steps/s in the matched release control. Vault report 86c7344a4.
