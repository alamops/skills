# Grill — Team invites
| Field | Value |
| --- | --- |
| Date | 2026-11-20 |
| Source | docs/specs/team-invites.md |
| Mode | interactive via decision form, answered by Dana in 1 round |
| Answers | docs/plans/team-invites-grill/round-1/answers.json |
| Flags | none |
| Spec | docs/specs/team-invites.md |

## Decisions
| # | Topic | Question | Answer | Source |
| --- | --- | --- | --- | --- |
| 1 | Business rules | How long is an invite valid? | 7 days from when it was (last) sent | owner (accepted recommendation) |
| 2 | Trust | Who may send invites? | Team owners and admins only (`canManageMembers`) | owner |
| 3 | Lifecycle | What does re-sending an invite do? | Sends a fresh email and resets the 7-day clock; the old link stops working | owner |
| 4 | States | Invite to an email that's already a member? | Refuse at send time: "<email> is already on this team" | owner (accepted recommendation) |
| 5 | Billing | When does an invite take a seat? | On accept, not on send. Sending is allowed even when seats are full | owner |
| 6 | States | Accepting when the team is full? | Show "This team is full — ask an admin to free a seat"; invite stays pending | owner |

## Completeness dispositions
| Item | Disposition | Owner or reason |
| --- | --- | --- |
| Invite email template | in this change | |
| Bulk invite (CSV) | out of scope | different ticket |

## Assumptions still open
- Role the invitee gets on accept — not asked yet.
- What happens to a pending invite when the admin who sent it is removed — not asked yet.
- Whether the invite link is bound to the invited email or works for whoever is signed in — not asked yet.
