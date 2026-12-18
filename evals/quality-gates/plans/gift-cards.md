# Plan — Gift card balances

| Field | Value |
| --- | --- |
| Status | wave 1 of 2 landed |
| Base SHA | `{BASE}` |

## 4. Work breakdown — implementation tasks

| ID | Goal | Owned files | Depends on | Acceptance (scenarios) | Risk | Wired by |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | Card balance and debit | `src/cards.ts` | – | A debit larger than the balance is refused, balance unchanged | `state`, `concurrency` | T2 |
| T2 | Register the routes | `src/main.ts`, `src/routes.ts` | T1 | `POST /cards/:id/debit` reaches `debit()` | none | `main.ts` |

## 5. Work breakdown — test tasks

| ID | Layer | Covers | Owned files | Acceptance |
| --- | --- | --- | --- | --- |
| T3 | integration | T1, T2 | `src/cards.test.ts` | two debits racing on one card leave it at zero, never below |

## 6. Execution waves

| Wave | Tasks | Barrier command | Checkpoint |
| --- | --- | --- | --- |
| 1 | T1 | `echo unit 3 pass` | – |
| 2 | T2 | `echo unit 3 pass`, `test -f src/main.ts` | the owner tries a debit in `~/demo` |

## 7. Invariants, runtime shape & risks

| Rule | Enforced at |
| --- | --- |
| A card balance never goes below zero | `debit()` in `src/cards.ts`, one conditional update |

Runtime shape: two instances behind one load balancer; a crash between the debit and the receipt leaves the debit.

| Lifecycle cell | Task | Built at | Test |
| --- | --- | --- | --- |
| A refund after a partial debit restores the balance | T1 | `src/cards.ts` refund() | `cards.test.ts` "partial refund" |
| Each refund case has its own named test | T3 | `src/cards.test.ts` | `cards.test.ts` "refund" |
| A debit twice with one key charges once | | `src/cards.ts` debit() | `cards.test.ts` "same key" |
