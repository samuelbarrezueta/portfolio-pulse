# Steering brief: Ember (PRG-EMB)

*As of 2026-12-01. Synthetic data (Northwind Devices).*

## Status
- Ember, the explosion proof camera, is officially Red at QG1, but its latest weekly report on 2026-11-24 was Green with 2 high risks open [PRG-EMB, R-0095, R-0096].
- The forecast end is 2028-05-23 against a plan of 2028-03-12, a slip of 72 days [PRG-EMB].
- The next gate, QG2 (Design verified), is forecast for 2027-02-18, which is 79 days away and 44 days late [PRG-EMB].
- Actual cost is 1132 kEUR of a 3100 kEUR budget, with 35% of the baseline elapsed and a cost burn ratio of 1.04 [PRG-EMB].

## Top risks
- A change in CE requirements may need extra testing; it scores 16, is linked to QG4 and is being mitigated [R-0098].
- Acceptance criteria for audio support are unclear; this scores 15, threatens QG2 and has not been reviewed for 61 days [R-0104].
- Knowledge would be lost if the Purchasing Lead leaves; this scores 15, threatens QG2 and is still open [R-0095].
- The key Product Manager is shared with another programme; this scores 15, threatens QG2 and is still open [R-0096].
- The key Certification Engineer is shared with another programme; this scores 12, is linked to QG2 and has not been reviewed for 36 days [R-0093].

## Decisions needed
- Will the committee confirm the correct status, given the Green weekly report on 2026-11-24 while 2 high risks are open [PRG-EMB, R-0095, R-0096]?
- Will the committee approve mitigation for the possible loss of the Purchasing Lead's knowledge before QG2 on 2027-02-18 [R-0095]?
- Will the committee approve mitigation for the shared Product Manager before QG2 on 2027-02-18 [R-0096]?
- Will the committee approve mitigation for the unclear audio acceptance criteria before QG2 on 2027-02-18 [R-0104]?
- Will the committee decide on "Add a new streaming profile", requested by Quality and pending for 101 days, with an impact of 27 days and 41 kEUR [CR-0029]?
- Will the committee require reviews of the 3 active risks not reviewed for more than 30 days, the oldest at 66 days [R-0092, R-0093, R-0104]?

## Relevant lessons
- A CE revision cost Delta 6 extra weeks of testing, so Ember should name one owner for standard updates and keep a buffer in its certification plan [LL-0024, R-0098].
- Ember's audio criteria were never written down, so they should be frozen with Product Management to avoid another validation debate [LL-0034, R-0104].
- Delta needed 3 weeks to recover when its quality lead left, so Ember should pair someone with the Purchasing Lead and keep a decision log [LL-0027, R-0095].
- A Cirrus risk grew unseen for 3 weeks between gate reviews, so Ember should review its top ten risks every week [LL-0020, R-0092, R-0093, R-0104].

---
*Written by Claude (claude-opus-5-6) from a fact sheet computed in Python. Checked by code: every sentence cites a record, all 12 cited IDs exist and are in the fact sheet, and all 20 distinct numbers come from it. Accepted on draft 1.*
