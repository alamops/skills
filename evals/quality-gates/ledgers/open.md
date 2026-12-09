# Ledgers with rows still open

## Finding ledger

| ID | Severity | Mechanism | Path and scenario | Proof | Read by | State |
| --- | --- | --- | --- | --- | --- | --- |
| W2-1a | must-fix | invoice retry | card: a timeout \| retry charges twice | `retry.test.ts` "card", red before | wave reviewer | fixed |
| W2-1b | must-fix | invoice retry | bank debit: a timeout charges twice | | | partial: card only |
| W2-2 | note | copy | "Recieve" on the button | – | – | accepted: coordinator, the copy changes in T9 |
| W2-3 | must-fix | login | a reset link works twice | `reset.test.ts` | | fixed |
| W2-4 | must-fix | login | a locked account can sign in by email | – | wave reviewer | fixed |
| W2-5 | security | login | a blank password is accepted | | | accepted: later |
| **R1-M1** | must-fix | invoice retry | a refund during a retry charges again | `refund.test.ts` | second reader | fixed |
| R1-M2 | must-fix | search | empty query lists every tenant | | | |
| R1-M3 | must-fix | search | slow on 10 rows | | | not a defect: 2 ms when measured |
| R1-S4 | should-fix | text spacing | a space lands between two Japanese sentences | `spacing.test.ts` "ja", red before | second reader | fixed |
| R2-S5 | should-fix | text spacing | words are glued after a hashtag | `spacing.test.ts` "hashtag", red before | second reader | fixed |

```markdown
| ID | Severity | Mechanism | Path and scenario | Proof | Read by | State |
| --- | --- | --- | --- | --- | --- | --- |
| EXAMPLE | must-fix | x | y | | | open |
```

## Decision ledger

| Decision | Task | Built at | Test |
| --- | --- | --- | --- |
| D1 free delivery over 40 | T3 | `cap.ts:1` | `cap.test.ts` "39.99 pays for delivery" |
| D2 receipt in the buyer's language | T4 | not built | |
| D3 stock is never negative | T4 | gone.ts:3 | `stock.test.ts` |
| D4 three gift cards at most | T5 | cap.ts:99 | `cap.test.ts` |

## Case ledger

| Case | Task | Test name or live result — starts as "not done" |
| --- | --- | --- |
| sign in | T1 | e2e/sign-in.spec.ts |
| sign in, then out | T1 | not done |

## Completeness ledger

| Item | Disposition | Task ID / reason / who deferred |
| --- | --- | --- |
| old callers | in this run | T6 |
