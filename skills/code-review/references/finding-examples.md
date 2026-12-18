# Finding examples

Two findings written the way `code-review` asks: one defect per ID, a mechanism, a concrete scenario, the siblings checked, and a fix that states the rule and the test.

```markdown
**B1. The export permission check reads the owner of any document in the folder, not the one being exported.**
`src/exports/authorize.ts:31-36`, `src/folders/attach.ts:88`

`select owner_id from documents where folder_id = $1 limit 1` has no filter on the
document being exported and no ordering, and any member can attach a document to a
shared folder. The export then runs with whichever owner the database returns first.

Scenario: a guest attaches their own document to a folder an admin owns; the admin
exports the folder; the guest's document is exported under the admin's permissions,
including fields the guest's role must never see.

Siblings checked: `print.ts:44` ✘ same lookup; `share.ts:70` ✔ filters by document id;
bulk export ✘ calls the same `authorize()`.

Fix: filter the lookup by the document under export, and make folder-wide actions
check each document's own permissions instead of inheriting the caller's. Add a test
where one folder holds documents from two owners with different roles.
```

```markdown
**M2. A whole batch of outbound webhook calls happens inside one database transaction.**
`src/notify/dispatch.ts:40-112`

Each row's HTTP call runs while the batch transaction holds row locks. Any later
error rolls back every `sent` mark, so the next tick re-sends them. Locks are held
across network latency, which blocks every other writer to those rows.

Scenario: the fourth row hits a lock timeout after the first three webhooks were
delivered; rollback; the next tick delivers those three again.

Siblings checked: `retry-dispatch.ts:22` ✘ same batch transaction; `digest.ts` n/a,
no external call.

Fix: one short transaction per row (claim → commit → call → record), stop at the
first failure within a sequence, and add a max-attempts dead state.
```
