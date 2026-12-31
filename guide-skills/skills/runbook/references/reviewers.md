# Reviewers

Send reviewers 1 to 4 in one message so they run at once, each as a fresh `Explore` agent (read-only; say "do not
edit files" in the brief, and check `git status` after). Give each only what its brief lists: never your reasoning
or the spec's comments. A reviewer that is told what you think tends to agree with it.

Fill the angle-bracket parts. Each returns findings ranked by harm, with the evidence (file and line, or the card
and line). Before fixing one, open what it cites and confirm it.

## 1. Commands against code

> You are checking a runbook against the code of the systems it starts. The runbook's text is in
> `<runbook-dir>/guide.src.html`: each command card shows the folder (`cd`), the command, and the output it gave.
> The files its steps run are in `<runbook-dir>/demo/`. The repos are `<repos, with the branch each is on>`. Do
> not edit any file.
>
> For each command, find what decides whether it works: the package script, the settings module (every setting the
> process reads, which are required, their defaults), the port it binds, the address the runbook says to open, the
> branch the code needs. Report every command the code contradicts, every setting a process needs that no step
> gives it, every port or address that differs, every version on the install table that differs from what the repos
> pin (engines, `.python-version`, `requires-python`, Docker image tags), and every step that could only have worked
> because of something no earlier step does. Rank by how surely a reader would get stuck.

## 2. Screens against steps

Role-guide's reviewer 2 (`<role-guide>/references/reviewers.md`), unchanged: every picture in `<runbook-dir>/img/`.

## 3. A newcomer's read

> You know nothing about the systems in this runbook, their domain or their tools. Read
> `<runbook-dir>/guide.src.html` from the top, as someone who must follow it alone. Do not run anything and do not
> edit any file.
>
> List every point where you would be stuck or unsure: a word or name used before it is explained; a tool you are
> told to use but not told to install; a variable or folder you are not told how to set; a step that does not say
> which window or folder to type it in; a step that does not say what you should see after it; a part of the system
> the page never says the purpose of; a setup that does not say how to stop it. Quote the runbook's words for each,
> with the tab and step. Then say, in one line each: what the system is for, what each process it starts does, and
> what proves each setup works, in your own words from the page alone. Where you cannot, say so.

## 4. Diagrams

As role-guide's reviewer 4: one agent per diagram (up to three small ones per agent), with the `d2-diagram` skill's
reviewer brief, the rendered PNG and the label text, the `# SOURCE:` lines, and no `.d2`. For the C4 diagrams add:
"Check each box's bracketed type, and that every process the runbook starts is drawn, with its port."

## 5. The final trace (after the fixes)

Role-guide's brief 5, with `<runbook-dir>` for the guide folder and the repos for the app.
