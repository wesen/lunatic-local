---
Title: Localize and repair the Inkling native CUDA arithmetic discrepancy
Ticket: GB10-048
Status: complete
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Investigate the 752 of 860 native agreement result in GB10-046 using matching operator inputs and controlled interventions.
LastUpdated: 2026-12-14T16:50:36.267806235-05:00
WhatFor: ""
WhenToUse: ""
---

# Localize and repair the Inkling native CUDA arithmetic discrepancy

The native fast and reduced-conversion configurations disagree with an independent full-precision expansion substantially more often than the external scorer. Trace the actual operations under the same fixed prefixes. Separate expected precision loss from an implementation error and keep the original evidence available.
