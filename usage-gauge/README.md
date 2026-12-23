# usage-gauge

Two rows under the prompt:

- model and effort, session time, cost, output speed, and tokens in and out;
- context size, and your 5-hour and weekly limits as 10-cell bars with their reset times.

With an API key or a cloud provider there is no plan, so there are no limits to show: after the first turn, the second row
shows the context bar only. A plan with a weekly limit and no 5-hour one (some Team and Enterprise seats) shows no 5-hour
bar once a reply has reported the week.

The bars are drawn with █ and ░, which nearly every monospace font has.

It reads usage figures only and adds no tokens.

## Install

```
/plugin marketplace add richardmuucyi/rmahwj
/plugin install usage-gauge@rmahwj
/reload-plugins
```

## Tests

```
claude plugin test usage-gauge
```
