# Reviewers

Send reviewers 1 to 4 in one message so they run at once, each as a fresh `Explore` agent (read-only; say "do not
edit files" in the brief, and check `git status` after). Give each only what its brief lists: never your reasoning,
your summary of the app or the spec's comments. A reviewer that is told what you think tends to agree with it.

Fill `<guide-dir>`, `<repo>` and the other angle-bracket parts. Each returns findings ranked by harm, each with the
evidence (file and line, or picture name and what is in it). Before fixing one, open the thing it cites and confirm
it.

## 1. Text against code

> You are checking a user guide against the code of the app it describes. The guide's text is in
> `<guide-dir>/guide.src.html` (tables "What can you do?", the banners, and the numbered steps under each picture).
> The app's code is in `<repo>`. Do not edit any file.
>
> For each claim in the guide (who can do what, where it is in the menu, what a button or field is called, what
> happens after an action, every rule in a banner), find the code that decides it: the route or page, the
> permission check, the component's label, the server action. Report every claim the code contradicts, every
> claim you cannot find code for, and every label that differs from the app's own wording. Give the guide's words,
> the code's file and line, and what the code actually does. Rank by how badly a new user would be misled.
>
> Some cards are API calls: a request shown as curl and the answer the app gave. For each, find the route handler
> and check the method and path, how the caller authenticates, the fields the request may and must send, the
> status and body of each answer, and every row of the tab's errors table (status, error code, when, headers such
> as Retry-After). Check the order the handler runs its checks against any diagram of the answers. Report a field
> or status the handler does not have, one it has that the tab leaves out, and any rule (limit, lockout, expiry)
> whose number differs from the code's default.

## 2. Screenshots against steps

> You are checking the screenshots of a user guide. Each picture is in `<guide-dir>/img/`, listed with its page in
> `<guide-dir>/shots.json`. In `<guide-dir>/guide.src.html`, each picture's card has numbered steps; the red rings
> and red numbered badges in the picture should match them. Open every picture. Do not edit any file.
>
> For each picture report: a ring that is not on the thing its step names; badges out of step order; a badge that
> covers text or another ring; a menu, dropdown or dialog the step says is open but that is closed; a crop that cuts
> off what the step needs or leaves no context; a picture showing what looks like a real person's name, email or
> secret rather than sample data; a step whose words do not match what the picture shows. Separately, list faults
> of the app itself that a picture shows (text or a table cut off, a field running out of its box): those are for
> the app's owner, not the guide. Name the picture and the step number. Say "fine" for pictures with nothing wrong,
> so the count is complete.

## 3. Coverage

> You are checking whether a user guide covers everything each role can do in an app. The guide's text is
> `<guide-dir>/guide.src.html`; `<guide-dir>/coverage.md` is the author's list of actions; the app is in `<repo>`.
> Do not edit any file. Do not trust coverage.md: build your own list from the code.
>
> 1. List every page or route and every action (button, form, server action) with the roles allowed to use it,
>    from the permission checks in the code.
> 2. Report each action no tab of the guide covers, and each one the guide gives to the wrong role.
> 3. From the menu or navigation code, work out which items each role sees. Report every page a role can use that
>    no menu item reaches for that role (only its address reaches it). This is a gap in the app.
> 4. Report each flow (a sequence of steps across pages, such as submit then approve then publish) that the guide's
>    diagrams do not show; the diagrams are listed in each tab's "How does it flow?" card.
> 5. List every route handler (API routes, form posts, webhooks) and say how a caller authenticates to it: a
>    signed-in session (internal: the app's own pages call it), or something else, such as a client credential, an
>    API key, a signature or nothing (outside: another system or a script calls it). Report each outside endpoint no
>    tab of the guide shows, and each one the guide shows that is internal.
> 6. The first tab's C4 diagrams (`<guide-dir>/diagrams/`, named in the spec's `c4`): from the deployment files
>    (compose, Dockerfile, manifests) and the code that opens connections, list every separately running part and
>    data store, and every outside system the app calls or is called by. Report each the container or context
>    diagram leaves out, and each it shows that does not exist.
> Give file and line for each.

## 4. Diagrams

One agent per diagram (or up to three small diagrams per agent when there are many), using the `d2-diagram` skill's reviewer brief (`agents/reviewer.md` in that skill): the
rendered PNG and the label text, the `# SOURCE:` lines, and no `.d2` and no reasoning. The two C4 diagrams go to the same reviewers: give each its genre ("C4 system context" or "C4 containers"), and add to the brief: "Check each box's bracketed type: a container is something that runs or stores data on its own; a person is a role, not a system."

## 5. The final trace (after the fixes)

> Below is a request, word for word, and the deliverable made for it. Do not edit any file.
>
> Request: "<the user's request, word for word, and any follow-up requests about the guide>"
>
> Deliverable: `<guide-dir>/index.html` (the same page as `guide.src.html`, which is easier to read), the pictures
> in `<guide-dir>/img/`, the diagrams in `<guide-dir>/diagrams/`. To judge "everything each role can do", compare
> with the app in `<repo>`.
>
> Write one row per distinct thing the request asks for, inside a fenced block labelled `trace`:
> `"<their words>" | <where the deliverable meets it, quoted or described from a file you opened> | present / partly / absent | person: no`
> Never mark present what you did not find yourself. Then at most six bullets: what is missing, wrong or wordy,
> most important first, with file and line or picture name.

Put the rows in the final reply as they come back. "person: no" stays until a person has read the guide.
