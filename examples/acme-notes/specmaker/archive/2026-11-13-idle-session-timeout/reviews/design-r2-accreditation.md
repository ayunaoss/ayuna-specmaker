# Accreditation: idle-session-timeout

Written by the script from the reviews and the ledger. Preset: quick.

| Round | Reviewer | Verdict |
|---|---|---|
| 2 | comprehension | PASS-WITH-NOTES |
| 2 | consistency | PASS-WITH-NOTES |
| 2 | readiness | PASS |
| 2 | security | PASS |

| Finding | Severity | Title | Settled |
|---|---|---|---|
| accredit-r2-comprehension#G1 | Major | Order of the two expiry checks is in no scenario | declined (L-005): Precedence (lifetime before idle) stays only in the flow "Validating a token": both reasons trigger the same client action (sign in again). Revisit if a client ever branches on the code. |
| accredit-r2-consistency#G1 | Major | Precedence of lifetime over idle expiry is hidden behaviour | declined (L-006): The same finding as accredit-r2-comprehension#G1, with the same reason (L-005). |
