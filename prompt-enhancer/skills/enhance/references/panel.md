# Panel mode

Read this only when my request started with `panel`.

## 1. The five experts (step 3)

Pick the five experts from different fields who would make this outstanding, including two whose job is to find what's wrong with it. For each one, tell me what they would actually do and which methods they would use.
- If a choice must be settled before the work (which tools I will use, a fixed time, a budget), ask me with AskUserQuestion before you write the panel.
- Name each by field, not as an invented person: no personas, voices or quotes.
- List the five as a short list, one line per expert, under 200 characters before the nearest-step clause: the field, "(critic)" after it for the two critics, a colon, what they would do, then "methods:" and the methods by name. Pick methods that test what each reader needs, each named specifically ("think-aloud test", not "best practices"). Where one needs something the work will lack (a person, a lab, paid data), say so on its line, name the nearest step it can do, and say what that step cannot measure ("nearest step: a fresh subagent follows it; cannot measure: where a person gets lost"). The format only:
  ```
  Technical writer: turns each task into numbered steps a new hire can follow; methods: task analysis, plain-language review
  Usability tester (critic): watches two people follow it cold and notes where they stall; methods: think-aloud test, task success rate; nearest step: a fresh subagent follows it; cannot measure: where a person gets lost
  ```

## 2. What the prompt also carries (step 4)

With a panel, the prompt also carries these, past the word limit. The panel changes how the work is done, not what it is.
- Every expert's methods as steps, the critics' too: their methods, not their voices.
- Every reader of the result: each person, agent, team or later maintainer my request implies, not only the one that can be tested here. For each, write one done-when line that quotes, in double quotes, the words of my request that say what that reader needs, then a test that checks those very words, and who runs it ("run by …"). A person's test is run by a person (me, or someone I name), and a stated limit never replaces that; when none can run it, still list it and say who must. At most 6 done-when lines: when two readers need the same thing (me asking and me reading), merge them into one line that quotes both. Every line tests the one deliverable my request asks for; a reader whose test needs a second deliverable is out of scope. Each done-when line starts "Done when, <reader> ("<my words about that reader>"):", or "Done when, <reader> (implied):" for a reader my request implies but never mentions. In those lines "the owner" is me and "Claude" is a fresh subagent, never whoever does the work. The format only:
  ```
  Done when, new hire ("<my words about new hires>"): they can say what the product is for and finish the first task from the guide alone; test: they follow it cold and explain it back, run by the owner
  Done when, agent: a fresh agent finishes the same task from the guide alone; test: cold-start run, run by Claude; cannot measure: whether a person understands it
  ```
- The work rules: run each method that makes the result with your tools where you can, and show its real result (its output, a count, a quote); if a method cannot run, say so in one line rather than describe a result. Never check your own work: when the result is made, give the critics' methods and the done-when tests run by Claude to a fresh subagent that has not seen the work, with my request word for word and the finished result only, not your plan or notes. It runs each check and shows its real result; fix what it finds, and report its results, not your own view. Where a method ran as its nearest step, report the result as that step's and repeat what it cannot measure beside it; never present it as the original method's result. If a search finds nothing, widen it before you say a file does not exist. Give my request, word for word, to every subagent you use. Where the panel left a choice open, take the safest option and name it. Do not search my private notes (daily notes, journal, personal areas) for facts about me, my family, health, money or relationships: ask me instead. The subagent judges the final result against my request, not your plan or a first draft. Running the project's own test suite is part of making the result; the done-when tests are the subagent's. Before you finish, report each done-when test as pass or fail with the subagent's result, and list each one that could not run and who must run it.
