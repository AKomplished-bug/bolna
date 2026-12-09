# One interrupted turn: before vs after (Meera, web call, headphones)

Bolna's call transcript is the `messages` list in the call record, the same list the LLM reads as history, so "history kept" and "transcript shows" are one row.

## Before: master (call 9 Dec 18:52 IST, log `backchannel-before-master-1852.log`)

Caller said "mhmm okay" 2s into the overview. On master that is 2 words, so it counts as a barge-in.

| | Text |
|---|---|
| LLM wrote | The Acme Family Shield covers four members with a sum insured of Rs 10 lakh, and the annual premium is Rs 18,600. It's designed to help cover eligible family health expenses under the policy. Would you like me to explain the waiting periods next? |
| Sent to voice, played | "The Acme Family " |
| Sent to voice, cleared | "Shield covers four members with a sum insured of Rs 10 lakh, and the annual premium is Rs 18,600." / "It's designed to help cover…" / "Would you like me to explain the waiting periods next?" |
| History / transcript kept | **The whole reply** (all 3 sentences). Log: `response_heard len=0 … came from blind fallback; skipping trim` |

The caller heard 3 words. The LLM and the transcript both believe the full overview was delivered, so the next reply went straight to waiting periods.

## After: feat/backchannel-resume (call 10 Dec 00:32 IST, log `backchannel-after.log`)

The caller cut in with "okay… I said is it cashless" during waiting periods. That's a real question, so a real interruption.

| | Text |
|---|---|
| LLM wrote | There's a 30-day waiting period for illnesses. Listed conditions such as cataract and hernia have a two-year waiting period. Pre-existing diseases have a three-year waiting period. These waiting periods apply before cover is available for those conditions. Shall I go on to how claims work? |
| Sent to voice, played | "There's a 30-day waiting period for illnesses." |
| Sent to voice, cleared | "Listed conditions such as cataract and hernia have a two-year waiting period." / "Pre-existing diseases have a three-year waiting period." / "These waiting periods apply…" / "Shall I go on to how claims work?" |
| History / transcript kept | **"There's a 30-day waiting period for illnesses."** only. Log: `response_heard len=46`, `heard aligned to 46/290 chars`, `materializing assistant turn from heard audio` |
| One-shot note to the LLM (not stored) | `[Note: the caller spoke over your last reply. They heard: "There's a 30-day waiting period for illnesses." Not heard: "Listed conditions such as cataract…"]` |

History and transcript now match what the caller actually heard. The unheard rest goes to the next LLM call once and isn't written anywhere.

In the same call, "okay mhmm", "okay okay okay", "okay" and "mhmm okay" while Meera was talking were all ignored as backchannels, with no cut. On master, the 2- and 3-word ones would each have cut her off.
