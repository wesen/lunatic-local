# Changelog

## 2026-12-13

- Initial workspace created

## 2026-12-13

Verified the models and target baseline. Uploaded the implementation guide to /ai/2026/12/13/GB10-002 and opened GB10-003.

## 2026-12-13

Completed GB10-003. Native support landed in 327d51a. Native and triple tests passed and two runs reproduced the original 3/5 behavior. Report pushed at go-go-parc 984f1e6.

## 2026-12-13

Completed GB10-004. Preserve the original greedy reference and all 24 continuations. Verify 36 release responses and sanitizer checks. Changes 98eb5b4, 1017fb0 and 5f0628a. Vault 7f6a4f5 pushed and verified.

## 2026-12-13

Completed GB10-005. Engine 1d37473. Native DFlash2 reached 124.93 tok/s on tg128 and 72.3961 over the live HTTP mix. All 36 outputs matched. Report pushed at go-go-parc 5547764.

## 2026-12-13

Completed GB10-006. Verified 120 streams and recalculated five throughput measures in b01efbe. Published the full study to go-go-parc a036bf10.

## 2026-12-13

Completed GB10-007. Measured 86106 nodes in 113 graphs and traced 1081 proposal positions per precision in ce5e840. Retained the adaptive policy and published go-go-parc f10a4660.

## 2026-12-13

Completed GB10-008. Validated the compact head from 08d119c on the 36 stream release control and 40 questions per mode at cfc2380. Vault report 13edb0664.

## 2026-12-13

Completed GB10-009. Matched all 3870 prompt IDs in forty questions. Local compact and plain agree 49/49. Forcing the alternate coding answer saved 21 passes with the same proposer. Vault report 474bf7750.

## 2026-12-13

Completed GB10-010. Warm controller time fell to 521.03 microseconds from 938.89, with 36/36 stream matches but no repeatable overall gain. Vault report 0726044de.

## 2026-12-13

Completed GB10-014. Selected the tied quantized vocabulary projection in a9b2bdd. Both layouts passed CPU and single-GPU TP2 simulation. The real GGUF passed prefix and retrieval tests. Vault report d52be78e0.

## 2026-12-13

Completed GB10-012. Corrected full pp8192 measured 3257.88 tokens/s. Both 128-token follow-ups matched after visible transcript reconstruction in c1e77d6 and 1c9b8e8. Vault report ee57fd01f.

## 2026-12-13

Completed GB10-018. 9243e64 restored single-slot Inkling DFlash2. Paired follow-up latency fell from 2414.166 to 528.174 ms. All 14 responses matched across four runs. Vault report e1abbda73.

## 2026-12-13

Completed GB10-019. 90ad14b corrected screened logits under graph replay and forwarded the actual cache hit. Release reproduced all 19 corrected development requests. Greedy 72.298662 tokens/s. Vault report 555cbcb15.

## 2026-12-13

Completed GB10-020. Corrected native Qwen4 verification in c815ce8 and direct dispatch in 5c35f80. All six original answers retained and 8192 IDs matched on JSONL. Vault report a4fbea6a2.

## 2026-12-14

Completed GB10-016. Implemented routed GGUF inference in 84a2c47 and 7774301. Paired medians 73.152319 versus 65.340641 tokens/s on one GB10, single slot. Extra reasoning marker under investigation. Vault report 45745a033.

## 2026-12-14

Completed GB10-028. Matched 1,133 graphs in two traces, evaluated a narrow-width control and retained the routed weight estimates in f618999. Vault report cdfa2f14f.

## 2026-12-14

Completed GB10-029. Shipped 0caab80, retained 7dfbdec and plotted a 686.714 to 48.453 microsecond kernel reduction and the 198.36 to 226.15 service pair. Vault report ce2e81154.

## 2026-12-14

Completed GB10-027. Fixed single-request boundary selection in b575051, documented all 8191 hidden rows equal in 4096ac0 and checked both 8192-token target outputs. Vault report 52eee4b26.

## 2026-12-14

Completed GB10-030. Implemented d57cf0b and recorded 888fea3 and 461be83. Verified JSONL 225.94 to 323.90 tokens/s, same answer, heterogeneous pooled control +0.28%. Vault report b51c7f1f3.

## 2026-12-14

Completed GB10-026. Repaired global maximum and cutoff selection in d439739 and c0c10d9. Measured 155.974 to 90.009 microseconds for 16 top-20 rows. Device checks clean. Vault report 3120c095d.

## 2026-12-14

Completed GB10-024. Enabled seeded target-draw verification in e2c5832 and ordinary context tails in 71ef538. Both long controls match with b575051. Vault report d0f3b6c83.

## 2026-12-14

Completed GB10-025. Native Qwen4 positive-temperature presence in f0225f3. Five exact service comparisons and 24.832 to 25.408 microsecond kernel medians. Vault report 90db141b1.

## 2026-12-14

Completed GB10-021. Stable prefill checkpoints in b44b49f recovered 6144 cached tokens, matched the fixed controls and reduced median complete follow-up time 5.43x dense and 5.60x routed. Vault report 53aebfc7c.

## 2026-12-14

Completed GB10-023. Separate Spark memory_for_slots reader in db46631. Confirmed 2048, 32768, 2048 controlled admissions and four successful service launches. Vault report fa4842a6b.

## 2026-12-14

Completed GB10-013. Same-file dense HTTP 72.326 versus 62.306 tokens per second. Prompt medians favor llama.cpp. Existing Q6KP improved generation 4.632 percent in a separate toggle. Vault report 99abd417f.

## 2026-12-14

Completed GB10-001. Original survey and all six tasks are complete. Verified the published go-go-parc report ddd19a1 is in origin/main.

## 2026-12-14

Reconciled B03 through B08 with the feature records and registered the Inco attention transfer in GB10-036.

## 2026-12-14

Completed GB10-022. Evidence in 148533c and scripts in c35cf04. Measured 109.5405 intervals/s and nine valid math answers in the 75-request public replay. Vault report c51b711f9.

## 2026-12-14

Completed GB10-015. Native FP8 projection parity restored with GB10-020. Baseline single-stream medians 58.55 and 132.21. Four additional server runs matched all 84 responses in c61c07d. Vault report 13246135c.

## 2026-12-14

Completed GB10-035. Flint reasoning separation f93ca08 passed 20 CUDA gateway tests and 12 live responses, with offline results a49a30e. Vault report 9d701ff34.

## 2026-12-14

Completed GB10-044. Explained 143.4563 intervals/s from 3.63262 intervals/step and 25.32216 ms including overhead. Compared 22,640 local group counts to the routing feature. Vault report 4ff3b69d0.

## 2026-12-14

Completed GB10-037. GB10-037 fixed CUDA seed conversion in 62c176a. The two engines retained 28/28 supplied seeds and matched all reversed pairs. Single-row Qwen4 still differs in GB10-031. Vault report 3d1683c96.

## 2026-12-14

Completed GB10-047. GB10-047 verified 240 answers. Both vLLM modes passed all forty with seven full ID matches. Native corrected direct and draft agreed on forty lists and missed the same interval sum. Data in 1f2783d. Vault report 7990e645e.

## 2026-12-14

Completed GB10-046. Measured 752 to 816 corrected FP32 top choices out of 860. Last-row vLLM scored 823 and optional conversions disabled scored 828. Vault report 3be36138d.

## 2026-12-14

Completed GB10-036. Retain paired Inco on GB10. Corrected 8K and 31,744-token follow-up rates improved 8.05 and 5.59 percent. All 196 HTTP checks passed. Vault report 90aa45f9d.

## 2026-12-14

Completed GB10-049. All 768 histories in both vLLM workers and all native conditions measured. Repaired default 0.015030 KL versus last-row 0.011357, exploratory mask 12 cost 27.75 percent. Vault report 46db06eff.

## 2026-12-14

Completed GB10-048. The scale-before-clip correction in 6771267 raised default agreement from 752 to 816 of 860 fixed histories. It changed one answer and gave 47.477466 vs 47.480300 steps/s in the matched release control. Vault report 86c7344a4.

## 2026-12-14

Completed GB10-051. At 82f1cf0 the duplicated arithmetic response fell from nine to three generated tokens. C03 covers both checkpoints, 48 requests and all 24 transport pairs. Vault report 451a25071.

## 2026-12-14

Completed GB10-050. Replayed 148 commits onto 2f366c8, verified the fork archives and published the review and complete histories. Measured 154.49 vs 152.90 tok/s after controlled Qwen4 read-ahead. The CUDA waits restored all 88 comparisons with serialized inference. Vault report 8f5334fdd.

## 2026-12-14

Completed GB10-032. The original single- and two-slot transitions mismatched 1,273 and 1,272,502 bytes at 4,099 tokens. Both corrected layouts matched all 2,026,700 reference bytes across the three inputs. Vault report 71d767b9b.

## 2026-12-14

Completed GB10-055. 43ed07d restored dependency order on the default backend. The same live test failed on unmodified 9ce565e, then passed within the 22-case suite after the fix. Vault report b57391847.

## 2026-12-14

Completed GB10-033. Both release comparisons preserved complete output IDs. The larger populated vocabulary plus feedback improved 15 short cases by 12.53% and two 16,384-token math cases by 9.13%. Vault report 6df3eeace.

## 2026-12-14

Completed GB10-056. Verified the 64-token branch on Iris Xe after 6b04f76. Nine Qwen4 tests and the corrected Vulkan information test passed. Vault report a886f2fb1.

## 2026-12-14

Completed GB10-057. The packed-offset repair ce1b6c3 restored all 140 intermediate comparisons and 10 paired decisions. Both the kernel and the four-model tests passed. Vault report 33c87bb2f.

## 2026-12-14

Completed GB10-038. Retained the SM121a 4×2 verification projection at eight and sixteen rows with 9769984 exact partial checks. Both full-service pairs improved. Vault report 8ca301144.

## 2026-12-14

Completed GB10-045. Both external controls reproduced the scoring results. The reference changed its own answers, and the independent correction raised native FP32 top-choice agreement from 752 to 816 of 860 histories. Vault report 864430471.

## 2026-12-14

Completed GB10-039. 9bc8650 verified on 68 exact GPU cases. AIME-15 at 16384 improved 10.18% at equal IDs. Reversing the JSONL run reduced the pooled change to +0.35%. Vault report 7c0cc1dea.

## 2026-12-14

Completed GB10-043. 3a33c26 across 4352 verification rows and 2026 matching returned IDs at the default chunk. Two slots save 1736935680 verification bytes. Vault report 1dd443e40.

## 2026-12-14

Completed GB10-052. 7459eb3 eliminates 5947 wrong scalar outputs out of 30720. Seventeen native QSC tests and all 88 serialized-reference checks passed. D07 records separate prefill limits. Vault report d40d7b94c.

## 2026-12-14

Completed GB10-058. Joint prefill and batch reduction 1336786 restored all 8,646 default-position comparisons plus 34 boundary IDs. Public code c7f0b78, research 810f983. Vault report ecdc7b0c4.

## 2026-12-14

Completed GB10-061. Verified all five profile replays and restarted q4 on the LAN with 159392e. Vault report da71e55b8.

## 2026-12-14

Completed GB10-062. Delivered the concurrent Qwen4 design, two Pi DeepSeek reviews, the reMarkable PDF and vault report f2fb10c. Confirmed the md-view window. No serving changes.
