# The guide spec

`<guide-dir>/guide-spec.cjs` is a CommonJS module. `capture.cjs` and `build.cjs` both read it.

```js
module.exports = { base, site, roles, rolesNote, diagrams, signIn, viewport, style, publicBase, tabs, flows };
```

## Page

| Field | What |
|---|---|
| `base` | The app's address, when `BASE` is not set. |
| `site.title` | Browser tab title. |
| `site.heading` | The page's `h1` (defaults to the title). |
| `site.label`, `site.date` | The eyebrow above the heading: product name and date. |
| `site.meta` | One line under the heading, such as "Sample data only. Every account is made up." |
| `site.footer` | Footer line. |
| `site.signInNote` | Added after "Sample account: X." on each tab, such as "Sign in at /sign-in." |
| `roles` | The Start tab's table: `[role, sample account, what they do in a few words]`. Include "no role" when the app has it. |
| `rolesNote` | One line under that table: the rules that cut across roles. |
| `diagrams` | `{ name: "caption" }`. The caption is a plain title: "An order, from draft to delivered". |
| `c4` | `{ context: "<name>", containers: "<name>" }`, or `{ context, noContainers: "<reason>" }`. Names from `diagrams`; shown on the first tab under "How does it fit together?". Each needs `diagrams/<name>.svg` and its `.d2` with `# SOURCE:` lines. See C4 below. |
| `c4Note` | Optional: one line under the C4 diagrams, such as what is not drawn. |
| `viewport` | Capture size, default `{ width: 1280, height: 860 }`. |
| `style` | Optional: a CSS file in the guide folder, such as `"my-style.css"`, put after the plain style. Set your own colours there on the names at the top of `assets/page.css`, light and dark. |
| `publicBase` | The address API calls are shown with, such as `https://<app_host>`, so the demo's address never appears. No space in it, or the line can break there. Calls are still sent to `BASE`. |
| `contextOptions` | Extra Playwright browser-context options, such as `{ ignoreHTTPSErrors: true }` for a local site with a self-signed certificate. |
| `setup(page)` | Runs once on each new page, before any shot: hide a development overlay, set a cookie. |
| `reset({ base, page, flow })` | Runs before each flow: put the sample data back, so a flow that creates things repeats. |

## Signing in

`signIn(page, { base, who, path })` is called before each shot that has `who`. It must leave the page signed in as
`who` and showing `path`. Two common shapes:

```js
// A mock sign-in that takes the account in the address
const signIn = (p, { base, who, path }) =>
  p.goto(`${base}/sign-in?as=${who}&next=${encodeURIComponent(path)}`, { waitUntil: "networkidle" });

// A form: sign in once per flow (the browser keeps the session), then go to the page
const ACCOUNTS = { admin: "first.admin@example.invalid", operator: "operator.one@example.invalid" };
async function signIn(p, { base, who, path }) {
  if (p.__who !== who) {
    await p.context().clearCookies();
    await p.goto(`${base}/sign-in`, { waitUntil: "networkidle" });
    await p.getByLabel("Email").fill(ACCOUNTS[who]);
    await p.getByRole("button", { name: "Sign in" }).click();
    await p.waitForLoadState("networkidle");
    p.__who = who;
  }
  await p.goto(base + path, { waitUntil: "networkidle" });
}
```

`signIn` is called again whenever the next shot's `who` differs from `page.__who`; a sign-in done any other way (in
an `after`, for example) must set `page.__who` itself. Never put a real password in the spec. Use the app's demo or
test accounts.

## C4

```js
diagrams: { "c4-context": "Who uses it, and what it uses", "c4-containers": "What runs inside it", /* flows... */ },
c4: { context: "c4-context", containers: "c4-containers" },
```

Start from `assets/c4/c4-context.template.d2` and `c4-containers.template.d2`, copied with `c4-classes.d2`,
`actor.svg` and `actor-cap.svg` into `<guide-dir>/diagrams/`. The classes: `person` (an icon), `system` (the app on
the context diagram), `container` and `store` (its parts), `external` (what it uses but does not own), `boundary` (the
app's box on the container diagram). The context diagram's people are the roles table's roles; the container
diagram's parts are what the deployment files run. A C4 diagram does not count as a flow's diagram, and a flow's
diagram does not count as C4.

## Tabs

```js
{ id: "approver", label: "Approver", who: "Robin Lee",
  lead: "Decide on orders. Set the limits.",              // one line
  can: [["Approve, send back or reject, with a reason", "Orders"],    // [action, where: the menu path]
        ["Add, rename, retire suppliers", "Settings > Suppliers"]],
  rules: ["You never decide on your own order."],        // optional: the role's hard rules, a banner
  tables: [{ title: "What do the errors mean?", head: ["Status", "error", "When", "What to do"],
             rows: [["401", "invalid_client", "A wrong client ID or secret.", "Check them."]] }],  // optional
  diagrams: ["approve", "limits"] }                        // names from `diagrams`, shown in this order
```

The first tab also shows the `roles` table. Give the Start tab the flows everyone shares: sign in, home, moving
around, signing out.

## Flows and shots

A flow runs in its own fresh browser, top to bottom, so a shot can rely on what earlier shots in the flow did
(the `after` of one shot opens the page the next one shows). Shot ids pick whole flows on the command line.

```js
{ name: "approver", diagram: "approve", shots: [
  { id: "decide", tab: "approver", title: "Decide on an order", who: "robin", path: "/orders/38",
    act: async (p) => { await p.getByLabel("Reason").fill("Within this month's limit."); },
    marks: [(p) => p.getByRole("radio", { name: "Whole order" }),
            (p) => [p.getByRole("button", { name: "Approve" }), p.getByRole("button", { name: "Reject" })]],
    steps: ["Pick what you decide on.", "Approve, send back or reject."],
    after: async (p) => { await p.getByRole("button", { name: "Approve" }).click(); } },
]}
```

| Shot field | What |
|---|---|
| `id` | File name of the picture; unique. |
| `tab` | The tab it shows on. |
| `title` | The card's heading: what the reader does here, in a few words. |
| `who`, `path` | Sign in as `who` and open `path`. Without `who`, `path` is opened as is (a public page, or the next page in the flow); a full `http(s)://` address is opened as given. With neither, the shot uses the page the last `after` left. |
| `act(page)` | Steps before the picture: open a menu, fill a field, pick a filter. Wait after anything that animates. |
| `marks` | One function per ring, returning a locator; an array of locators makes one ring round all of them. Ring the thing the step names, not its whole section, unless the step is about the section. |
| `steps` | One short sentence per mark, in the same order. `build.cjs` refuses a count that differs. |
| `top: true` | Crop from the top of the page (for the header and menu). |
| `pad` | `{ top, bottom }` extra space round the rings, default 150 px. |
| `settle` | Wait after loading, default 700 ms. |
| `badges` | Sides to try first for this shot's badges, such as `["above", "right"]` (left, above, right, below, below-left). |
| `after(page)` | Steps after the picture, to reach the next shot's state. |

Flow fields: `diagram: "<name>"` (shown on at least one of the flow's tabs) or `noDiagram: "<reason>"`; `base`, the
app's address for this flow when it differs from `BASE`.

## Marks that work

- Prefer role and label locators (`getByRole`, `getByLabel`); they survive a restyle and read like the step.
- A design-system component (a web component, a menu) often draws its parts in a shadow root: Playwright's CSS
  locators pierce open shadow roots, so `p.locator("my-nav a", { hasText: "Orders" })` works.
- To show a dropdown open, click its toggle in `act`, wait for it, and ring the item. The capture keeps it open.
- In a modal dialog, ring the dialog's controls as usual: the rings are drawn inside the dialog, above its shade.
  Scope locators to the dialog (`p.locator("dialog[open]").last()`) so a button of the same name behind it is not
  picked.
- Text a role cannot see is a finding for the coverage reviewer, not a mark to force.

## API calls

A tab for a system that calls the app (named for the caller, such as "Partner backend") holds `call` items instead
of screenshots. They sit in a flow like shots, share its `vars`, and need its `diagram` like any flow.

```js
{ name: "partner-api", diagram: "token-answers",
  // Runs once before the flow's items; returns the values its calls use as {{NAME}}.
  // Get the credential the way a real caller does: here an admin creates it in the app.
  vars: async ({ base, page, signIn }) => {
    await signIn("admin", "/settings/api-clients");
    // ... click Create, read the client ID and secret from the dialog ...
    return { CLIENT_ID, CLIENT_SECRET };
  },
  shots: [
    { id: "api-token", tab: "api", title: "Fetch a token",
      call: { method: "POST", path: "/oauth/token", basic: ["{{CLIENT_ID}}", "{{CLIENT_SECRET}}"],
              form: { grant_type: "client_credentials" }, expect: 200,
              save: (json, vars) => { vars.TOKEN = json.access_token; } },
      marks: ["request:-u", "request:grant_type", "answer:access_token"],
      steps: ["Send the client ID and secret as Basic auth.", "Send grant_type=client_credentials.", "Keep access_token."] },
    { id: "api-wrong", tab: "api", title: "A wrong secret",
      call: { method: "POST", path: "/oauth/token", basic: ["{{CLIENT_ID}}", "wrong-secret"],
              form: { grant_type: "client_credentials" }, expect: 401 },
      marks: ["answer:invalid_client"], steps: ["invalid_client: check the ID and secret."] },
  ] }
```

| `call` field | What |
|---|---|
| `method`, `path` | The request. `path` may hold `{{NAME}}`. |
| `basic: [id, secret]` | Basic auth; curl shows it as `-u`. |
| `bearer` | `Authorization: Bearer <value>`. |
| `headers` | Any other headers, `{ name: value }`. |
| `form`, `json`, `body` | The body: form-urlencoded, JSON, or raw text. One of them. |
| `expect` | The status the call must get. Capture fails on any other, so a guide never shows an answer the app no longer gives. |
| `save(json, vars, res)` | After the call: keep a value for later calls, such as `vars.TOKEN = json.access_token`. |
| `showHeaders` | Answer headers to show; default `content-type`, `cache-control`, `retry-after`, `www-authenticate`, `location`. |

- **Marks** on a call are strings, not locators: `"request:<text>"` or `"answer:<text>"` puts the next number on
  the first line of the request (shown as curl) or the answer that holds that text. `build.cjs` refuses a mark that
  matches no line. One mark per step, as for shots.
- **Secrets.** `{{NAME}}` is filled when the call is sent and shown as `$NAME` in curl (`<NAME>` inside a JSON
  body), so the spec and the page never hold the value. In the answer, a JSON field named like a token, secret,
  password or key, and any variable named with SECRET, TOKEN, PASSWORD or KEY, is cut to six characters and "…".
  Capture fails if a full value would still show. Name variables so the rule catches them.
- Calls use plain `fetch`, with no browser cookie, as a real caller does. Order a flow's calls so that a refusal
  cannot block a later call (a wrong secret counts toward a lockout: send it after the call that works).
- Put an errors table on the tab (`tables`) from the handler's own status codes, not the README's, and a diagram of
  what each answer means. Show the most common refusal as a real call; the table covers the rest. One row per
  status, its "When" cell the common case in one line; the full list of cases stays in the app's own docs.

