// The guide in one place: each tab's actions, its diagrams, and every screenshot with its rings and steps.
// Fields: references/spec.md in the role-guide skill.

// Locator helpers: change them to fit the app.
const btn = (p, name) => p.getByRole("button", { name }).first();
const link = (p, name) => p.getByRole("link", { name }).first();
const heading = (p, name) => p.getByRole("heading", { name }).first();
const wait = (p, ms = 600) => p.waitForTimeout(ms);

const site = {
  title: "<App>: a guide for each role",
  heading: "<App>: what each role does",
  label: "<App>",
  date: "<d Mon yyyy>",
  meta: "Sample data only. Every account is made up.",
  footer: "<App> guide, <d Mon yyyy>.",
  signInNote: "",
};

const roles = [
  // [role, sample account, what they do in a few words]
  ["<Role>", "<sample account>", "<Does this. Does that.>"],
];
const rolesNote = "";

const diagrams = {
  // The two C4 diagrams, shown on the first tab: start from assets/c4/ (SKILL.md step 6).
  "c4-context": "Who uses it, and what it uses",
  "c4-containers": "What runs inside it",
  // name: caption. One per flow; draw each with the d2-diagram skill into diagrams/<name>.d2 and .svg.
  "<flow-name>": "<What the diagram shows>",
};
// Or { context: "c4-context", noContainers: "<reason>" } for an app that is one process with no store of its own.
const c4 = { context: "c4-context", containers: "c4-containers" };

async function signIn(p, { base, who, path }) {
  // Leave the page signed in as `who`, showing `path`. Sample accounts only.
  await p.goto(`${base}${path}`, { waitUntil: "networkidle" });
}

const tabs = [
  { id: "start", label: "Start", lead: "Sign in, see your work, move around.",
    can: [["Sign in", "Sign in"]],
    diagrams: [] },
  { id: "<role>", label: "<Role>", who: "<sample account>", lead: "<One line.>",
    can: [["<Action>", "<Menu > Item>"]],
    rules: [],
    diagrams: ["<flow-name>"] },
];

const flows = [
  { name: "<flow-name>", diagram: "<flow-name>", shots: [
    { id: "<shot-id>", tab: "<role>", title: "<What you do here>", who: "<account key>", path: "/",
      marks: [(p) => heading(p, "<Heading>")],
      steps: ["<One short sentence.>"] },
  ]},
  // Only when another system calls the app: a flow of API calls for that caller's tab (references/spec.md, API calls).
  // { name: "<caller>-api", diagram: "<answers-diagram>",
  //   vars: async ({ base, page, signIn }) => ({ API_KEY: await makeOneInTheApp(page) }), // the way a real caller gets it
  //   shots: [
  //     { id: "<caller>-ok", tab: "<caller>", title: "<What the call does>",
  //       call: { method: "POST", path: "/<endpoint>", bearer: "{{API_KEY}}", json: { "<field>": "<value>" }, expect: 200 },
  //       marks: ["request:<field>", "answer:<field in the answer>"],
  //       steps: ["<Send this.>", "<Keep that.>"] },
  //   ] },
];

// Shown in place of the demo's address on every API call. Capture refuses a call without it.
const publicBase = "https://<app_host>";

module.exports = { site, roles, rolesNote, diagrams, c4, signIn, publicBase, tabs, flows };
