# Backlog

Checks and helpers a script could do, which the skill now leaves to the agent.

## `build.cjs --single-file`

Write a second copy of the page with every picture and diagram embedded as a data URI, for sending to a person.
`index.html` links `img/` and `diagrams/` by relative path, so the page sent alone arrives with no pictures.

Done when: `build.cjs <dir> --single-file` writes `<dir>/<name>-single.html`, refuses if any `img/` or `diagrams/`
reference is left, and the self-test opens it and finds no broken image.
