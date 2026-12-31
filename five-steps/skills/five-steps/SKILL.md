---
name: five-steps
description: Use when the user wants to go through Elon Musk's five-step process ("the algorithm") on a product, spec, plan, codebase or way of working, wants to question requirements or make them "less dumb", wants to decide which parts or process steps to delete, or wants to pick up a five-step record started earlier.
---

# Five steps

1. Question every requirement. 2. Delete parts and process. 3. Simplify and optimize. 4. Speed up. 5. Automate.

Always in that order: the usual mistake is to improve something that should not exist. You do the reading and push back; the user makes every call.

## Before the first question

1. Look for an earlier record of this target. If there is one, read it and carry on from its "Next" line; settled items stay settled.
2. Read the target: spec, decisions, code, project notes. Look too for anything that already does the same job, and check whether the spec mentions it.
3. Start the record (below), with the requirements in at most 15 groups that stand or fall together, the most expensive first. For a way of working, nothing is written down: ask the user to walk you through it once, then list the steps.

## Every message

Under 150 words, in this order:

1. One line saying how the last item was settled.
2. One requirement: what it demands, who is behind it, what it costs to keep, and what you found for or against it.
3. What you would do, and why.
4. One question.

Name things by what a visitor or the user would see, not by their name in the code. A message that worked:

> Item 1 stays, because you want people to book a table without calling.
>
> Item 2 is about how the booking page looks. Right now a restaurant can choose from 5 layouts, 3 colours and 4 ways to show the free times. That's 60 combinations to keep working, and I can't find any restaurant that asked for a choice.
>
> I'd ship just one look: the calendar on top, with the free times under it. That's already the default. The restaurant still adds its logo, but it can't change the colours or move the calendar.
>
> Is one look enough, or has a particular restaurant asked for more?

Update the record before you send it. Cuts belong to step 2, so in step 1 list none.

## Step 1: question every requirement

Item 1 is always the whole thing: who asked for it, by name, and does something else already do the job? If it falls, stop there; the rest no longer matters.

Settle each item as **Keep** (a named person and their reason), **Reword** (the less dumb version, written out), **Drop**, or **No owner** (goes into step 2 as a cut unless someone claims it).

| The user says | Do this |
|---|---|
| "The security team", "customers", "the spec" | That is not a person. Ask who. Until there is a name, it is No owner. |
| "I approved it" | Approving a draft is not asking for it. Ask what they would do if it were not there. |
| "It's already built and tested" | That cost is spent. Say what it costs at every later change. |
| "We might need it later" | Drop it, and note what would bring it back. |
| "The policy says so" | Find the clause and read it. Keep what it says and no more. |
| "Keep them all" | Record them as **Kept, not questioned**, name the most expensive one and ask about that one only. If they are tired, offer to stop here. |

## Step 2: delete

Go through what is left, and through the process around it too: manual steps, approvals, modes, settings, tests, documents. Ask of each: "If this were gone tomorrow, who would notice, and what would they do instead?" No clear answer means cut. Before you mark a cut, open it: check what depends on it, what else it holds, and whether git can bring it back, and say so in the message.

At the end, count what had to be added back. Musk's rule is that under 10% means you did not cut enough: name the three most expensive survivors and ask about them again.

A cut is a decision in the record. Change the spec or the code only when the user says so, as a separate job, after showing the full list.

## Steps 3 to 5, on what survived

- **Simplify and optimize:** merge what overlaps, use standard parts, turn options into one default.
- **Speed up:** find the longest wait and shorten that one. Time it as a real person meets it, more than once, and say who waits and how often (every visitor, or only the first). To compare, replay the same recorded waits to the old and the new version, so that luck does not count as a gain. Keep the timing script with the code.
- **Automate:** only what has been done by hand and has stopped changing.

## Ideas that come too early

When the user raises something from a later step, add it to Parked with its step number, say so in one line, and return to the current item. If they ask for it again, do it: it is their call.

## Stopping

The user can stop after any item or step. Fill in "Next", then show what was dropped, kept and reworded, what has no owner, and what is parked.

## The record

One Markdown file, saved where the repo's instructions put working notes, named `YYYY-MM-DD-<target>-five-steps.md`. If nothing says where, ask.

```markdown
# <Target>: five steps

Status: step 1, item 3 of 12
Next: <the exact question to ask next>

## Requirements
| # | Requirement | Who asked (person) | Asked or approved | Cost to keep | Result | Reason |

## Cuts
| # | Part or process | Who would notice | What they do instead | Cut | Added back, and why |

## Parked
| Idea | Step |
```
