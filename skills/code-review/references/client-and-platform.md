# Client apps and platform rules

The pass for code that runs on someone's device: mobile and desktop apps, single-page web apps, background and headless tasks. Two kinds of bug live here. The platform refuses something the code assumes it can do, and the failure only shows on a real device, in the background, or on a cold start. Or UI state gets out of step with the state it mirrors, and the user sees the wrong dialog, the wrong screen or the last user's data.

Neither shows up in a unit test on a laptop, and both are cheap to find by reading. Start by listing the **execution contexts** the change runs in: the foreground UI, a background task, a headless JS task, a notification or push handler, a service worker, and a cold start from a deep link. For each one, note what state it has. A headless context has no in-memory store and often runs before persisted state is rehydrated.

## Lead-ins

When the change runs on a device or in a browser, list the contexts it runs in (foreground, background, headless task, push handler, cold start from a link) and what state each has. Then check:

- **OS rules on lifecycle calls.** A platform API called on background, boot, a headless task or wake that the platform refuses there. Android 12+ won't start a foreground service from the background. Cite the native source or platform docs.
- **Permission states and shared dialogs.** Walk "allow once", undetermined with and without `canAskAgain`, and revoked-while-away against the app's own consent flags. Every screen using a shared gate calls its actions, and every dialog transition is handled.
- **Sign-out and unreached paths.** New module-level caches are cleared on sign-out. Code behind a build flag, or device-only, has a test that simulates the platform's failure.

## Contents
- Lead-ins
- Platform restrictions on lifecycle calls
- Execution contexts and missing state
- Permissions
- Shared hooks, gates and dialogs
- Session state and sign-out
- Caches, throttles and remounts
- Lists, pages and typed input
- Accessibility
- Navigation and deep links
- Code no local run reaches

## Platform restrictions on lifecycle calls

Calls made on a lifecycle change are where the OS says no: going to the background, boot, waking from a push, a headless task, a geofence or alarm firing.

- **Android 12+ (API 31) won't start a foreground service from the background.** `startForegroundService` throws `ForegroundServiceStartNotAllowedException` outside a short list of exemptions. Libraries that wrap a foreground service (background location, media, uploads) inherit this. For example, `expo-location`'s `startLocationUpdatesAsync` with a foreground service throws when called from the background. Scenario: the app starts background location "when the app goes to the background", so the call runs from an `AppState` change to `background` and throws, and background sharing never runs. Fix: start it while the app is in the foreground (or from an exempt trigger), and handle the refusal.
- **Android 14+ requires a declared foreground service type** and the matching permission, or the start throws.
- **iOS suspends the JS runtime** shortly after backgrounding, unless a background mode keeps it alive. Timers, sockets and `setInterval` loops stop. Work that has to continue needs an OS-managed task (background location, background fetch, `BGTaskScheduler`), and those run on the OS's schedule.
- **Browsers throttle background tabs** (timers clamped to once a minute or slower), freeze or discard them, and drop WebSocket heartbeats. A presence or "last seen" loop in a hidden tab stalls.
- **Check the runtime rule, not the install flags.** A library's config plugin or manifest flags say how it's installed. They say nothing about what the OS lets it do at runtime. When the change calls a platform API on a lifecycle event, find the restriction in the library's native source or the platform docs for the pinned version, and cite it in the finding.

## Execution contexts and missing state

- **Headless tasks read an empty store.** A background or headless task that reads the UI's in-memory store (Redux, Zustand, React Query cache) gets nothing. A task that reads persisted state may run before rehydration. Scenario: the task asks "is today a trip day?" from a store that's empty in this context, gets "no", and stops itself for the rest of the day.
- **A failed or missing lookup is "unknown", not "no".** Any decision that depends on a lookup has three outcomes. When failure or missing data falls into the "no" branch, and that branch stops a task, deletes data, revokes access or signs the user out, a network blip does it for real. Fix: treat unknown separately (retry, keep the last confirmed answer, or fail visibly), and test it.
- **Cold start differs from warm.** A deep link or notification tap that cold-starts the app runs before auth is restored and before stores load. Code that reads the session or a store at that point needs to wait for it.

## Permissions

- **More than granted and denied.** Location, notifications, camera and contacts have undetermined, denied with `canAskAgain` false, "allow once" (iOS: granted for this session, undetermined at the next launch), "while using" vs "always", and limited or approximate variants. Check each state the code branches on.
- **The app's own consent is a separate input.** Many features keep an in-app consent ("sharing on") alongside the OS permission. When an earlier rule tests consent and returns, a later rule about the OS permission never runs. Scenario: the user picked "allow once", consent says sharing is on, and at the next launch the permission is undetermined again. A rule order that checks consent first returns "don't show the explainer", so the app never asks again and sharing silently stops. Walk the decision table row by row: each consent value against each permission state.
- **Permissions change while the app is away.** The user revokes them in Settings, or the OS resets them for unused apps. Re-read on return to the foreground, rather than trusting the value from before.
- **Tests that can't see the bug.** A test for the "allow once" row that sets consent off can't catch a rule order that only goes wrong when consent is on. Check that each row's fixture sets the other inputs so the wrong rule would fire.

## Shared hooks, gates and dialogs

- **Each consumer calls the gate's actions.** When several screens use one hook or gate (a permission gate, a feature toggle, a checkout flow), check each screen's handlers. A screen that does part of an action itself, such as closing the dialog instead of calling `gate.turnOn()`, diverges from the others the first time the action changes. That's the sibling-path bug from blast radius, on the client.
- **No local copy of the gate's state.** A screen that keeps its own `showDialog` flag next to the gate's own dialog state has two writers. When the gate's state changes by itself (the permission was granted in Settings, so the gate closes its dialog), the local flag stays set, and the next unrelated action opens the wrong dialog. Scenario: the user turns sharing off later, and "Turn on sharing" pops up.
- **Map every transition of a dialog.** Opening it, each button, closing by itself because the underlying state changed, back from Settings, a remount while it's open, sign-out while it's open. Check each one in the code. A review that checks the one transition a finding named misses the rest, and the fix round changes the state the rest run in.

## Session state and sign-out

- **Module-level state outlives the user.** Module-level caches, singletons, memoized lookups and persisted keys survive sign-out unless something clears them. Scenario: user A signs out, user B signs in on the same device, and B sees A's names, routes or "already shown" flags. Check that every new module-level variable holding user data is registered with the sign-out and account-switch reset, and that sign-out actually calls the reset.
- **Realtime subscriptions and background tasks** started for user A must stop on sign-out, or B's session receives A's events.

## Caches, throttles and remounts

- **Per-instance state resets on remount.** A reuse window, throttle or cache kept in a hook's `useRef` or component state starts over every time the component remounts: a tab switch, a list recycle, navigating back. If it's meant to save requests across screens, it has to live at module or store scope, keyed by the resource.
- **Stale closures.** A callback captured at mount reads the props and state from that render. A long-lived listener (an AppState handler, a realtime callback) that reads them later acts on old values.

## Lists, pages and typed input

- **A write that misses a cache.** Grep every query key and store that can hold the record (filters, sorts, pages, counts, search, detail views), and check each create, edit, delete and reorder against all of them. Scenario: an order is deleted from the open list and still shows in search.
- **A read that lands after the write.** A refetch or a next-page load that started first puts the old rows back. Check in the library's source what loading a page writes: many write back every page they started from.
- **Offsets after a delete or insert.** The next page skips a row or repeats one. A write that changes the sort field leaves the row in the wrong place.
- **Typed text kept twice.** A field holds its own draft while the form or its saver holds another. Walk every way out of every editable field: blur, Escape, Return, a click elsewhere, the page hidden, the container closing, a newer copy arriving, sign-out. The small fields are where text gets lost.

## Accessibility

- **Keyboard and focus.** Everything a pointer can do works from the keyboard, focus is visible, and it has a stated destination when a layer closes or the focused element goes away.
- **Names, contrast and announcements.** Accessible names contain the visible text, contrast holds in every state and theme, scrolling regions take focus, and toasts and save errors are announced.
- **Each open layer.** A scan or screenshot of every screen never opens the dialogs, menus and pickers. Ask for a case per layer.

## Navigation and deep links

- **Every parameter in every state.** A link or push that opens `?tab=map` on an item whose state has no map tab must land somewhere stated, not silently fall back to the first tab. Walk each parameter against each state the screen can be in, on a warm and a cold start.
- **Back navigation and history.** A flow that replaces instead of pushing, or pushes twice, leaves the back button going somewhere unexpected.
- **Every channel needs auth first.** When the app has a rule such as "authenticate the realtime client before joining a channel", check every join site the change adds or moves, including code ported from an older screen.

## Code no local run reaches

- **Behind a build flag or only on a device.** A path that no unit or e2e run turns on can't fail in CI. Ask for a unit test that makes the mocked platform call fail the way the platform does (throw when the app state is `background`), and for a line in the device QA list. When the change claims the path works, that claim is unbacked until one of those exists.
- **Web stand-ins.** An e2e suite that runs a mobile app on web exercises the web shims (a web map, a web storage adapter), not the native modules. Findings about native behavior can't be closed by a green web e2e run.
