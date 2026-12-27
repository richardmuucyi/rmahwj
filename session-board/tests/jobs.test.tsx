import { expect, mock, test } from 'claude-code/testing'
import type { Engine } from 'claude-code/testing'
import type { AgentStatus, On } from 'claude-code'

// Background jobs where no classic Stop ever arrives, as when a policy keeps the classic events from the user's mods:
// the board then knows a job only by its own call, and must learn of its end from the other events.

const posix = (p: string) => p.replace(/^[A-Za-z]:/, '').replace(/\\/g, '/')
const CARD = '/home/me/.claude/session-board/me.json'

type World = { files: Map<string, string>; agents: { id: string; status: AgentStatus }[]; nextJob: string; id?: string }

function bottom(on: On, w: World) {
  on('env.get', (_$, e) => ({ value: e.name === 'HOME' ? '/home/me' : undefined }))
  on('session.id', () => ({ value: w.id ?? 'me' }))
  on('session.root', () => ({ value: '/home/me/vault' }))
  on('fs.write', (_$, e) => {
    w.files.set(posix(e.path), e.text)
    return { value: undefined }
  })
  on('fs.read', (_$, e) => {
    const text = w.files.get(posix(e.path))
    return text === undefined ? { deny: 'ENOENT' } : { value: text }
  })
  on('fs.list', () => ({ value: [] }))
  on('ui.status', () => ({ value: undefined }))
  on('agent.list', () => ({ value: w.agents.map(a => ({ ...a, type: 'general-purpose', description: 'Draw a film' })) as never }))
  on('command.register', (_$, e) => ({ value: { command: e.name } }))
  on('session.start', (_$, e) => ({ cwd: e.cwd }))
  on('turn.start', (_$, e) => ({ turnId: e.turnId }))
  on('turn.complete', (_$, e) => ({ text: e.answer }))
  on('prompt.submit', (_$, e) => ({ text: e.text }))
  on('agent.spawn', () => ({ model: 'claude-haiku-4-5-20251001', agentId: 'h1' }))
  on('process.run', () => ({ value: { exitCode: 128, stdout: '', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }))
  on('tool.call', (_$, e) => {
    if (e.tool === 'Bash') return { result: { stdout: '', stderr: '', interrupted: false, backgroundTaskId: w.nextJob } }
    if (e.tool === 'Monitor') return { result: { taskId: w.nextJob, timeoutMs: 1 } }
    if (e.tool === 'TaskStop') return { result: { message: 'Stopped', task_id: (e as { task_id?: string }).task_id, task_type: 'local_bash' } }
    return { result: 'ok' }
  })
}

const card = (w: World) => JSON.parse(w.files.get(CARD) ?? '{}') as { status?: string; activity?: string; bg?: { id: string; owner?: string }[] }
const ids = (w: World) => (card(w).bg ?? []).map(x => x.id)
const report = (id: string, status = 'completed') => `<task-notification>\n<task-id>${id}</task-id>\n<status>${status}</status>\n<summary>Background command "x" ${status}</summary>\n</task-notification>`
const event = (id: string) => `<task-notification>\n<task-id>${id}</task-id>\n<summary>Monitor event: "x"</summary>\n<event><status>completed</status></event>\n</task-notification>`

let row = 0
/** The message-queue record of a report: raised as the task ends, for a subagent's task too, and naming no loop. */
const queue = ($: Engine, text: string, origin: { kind: string } = { kind: 'engine' }) =>
  $.session.append({ message: { type: 'user', role: 'user', content: [{ type: 'text', text }] }, door: 'queue', origin, uuid: `u${++row}` } as never)

async function begin($: Engine, on: On) {
  const clock = mock.clock(on, { now: 1_000_000 })
  mock.session(on)
  const w: World = { files: new Map(), agents: [], nextJob: 'b1' }
  bottom(on, w)
  await $.session.start({ cwd: '/home/me/vault', surface: 'terminal', isInteractive: true })
  await $.turn.start({ text: 'Go', turnId: 't1' })
  const start = async (id: string, agentId?: string, tool = 'Bash') => {
    w.nextJob = id
    await $.tool.call({ tool, command: 'python render.py', description: 'Render', run_in_background: true, ...(agentId ? { agentId } : {}) } as never)
  }
  const endMain = () => $.turn.complete({ answer: 'ok', durationMs: 10, isAborted: false, turnId: 't1', reason: 'answer' })
  const endHelper = (agentId: string) => $.turn.complete({ answer: 'ok', durationMs: 10, isAborted: false, turnId: `t-${agentId}`, reason: 'answer', agentId } as never)
  const wake = (agentId: string, n = 2) => $.turn.start({ text: 'woken', turnId: `t-${agentId}-${n}`, agentId } as never)
  return { clock, w, start, endMain, endHelper, wake }
}

test("a helper's job leaves the board when it ends, though its report goes to the helper", async ($, on) => {
  const { clock, w, start, endMain } = await begin($, on)
  w.agents = [{ id: 'h1', status: 'running' }]
  await start('b1', 'h1')
  await start('b2', 'h1')
  await clock.advance(5_000)
  expect(ids(w)).toEqual(['b1', 'b2'])
  await queue($, report('b1'))
  await clock.advance(5_000)
  expect(ids(w)).toEqual(['b2'])
  await queue($, report('b2', 'failed'))
  await endMain()
  await clock.advance(5_000)
  expect(ids(w)).toEqual([])
  expect(card(w).status).toBe('replied')
})

test("a helper that ended takes its jobs with it: they are stopped and nothing reports them", async ($, on) => {
  const { clock, w, start, endMain, endHelper } = await begin($, on)
  w.agents = [{ id: 'h1', status: 'running' }, { id: 'h2', status: 'running' }]
  await start('b1', 'h1')
  await start('b2', 'h2')
  await start('b3')
  await endMain()
  // Between turns and waiting on its job: the job runs on.
  w.agents = [{ id: 'h1', status: 'waiting' }, { id: 'h2', status: 'running' }]
  await endHelper('h1')
  await clock.advance(15_000)
  expect(ids(w)).toEqual(['b1', 'b2', 'b3'])
  // Ended: only its own job goes, not another helper's, nor this session's.
  w.agents = [{ id: 'h1', status: 'completed' }, { id: 'h2', status: 'running' }]
  await clock.advance(10_000)
  expect(ids(w)).toEqual(['b2', 'b3'])
  w.agents = [{ id: 'h2', status: 'killed' }]
  await clock.advance(10_000)
  expect(ids(w)).toEqual(['b3'])
  expect(card(w).status).toBe('background')
})

test('a helper the session does not list (a workflow agent) keeps its job until its loop ends', async ($, on) => {
  const { clock, w, start, endMain, endHelper } = await begin($, on)
  await start('b1', 'wf1')
  await endMain()
  await clock.advance(15_000)
  expect(ids(w)).toEqual(['b1'])
  await endHelper('wf1')
  await clock.advance(10_000)
  expect(ids(w)).toEqual([])
  expect(card(w).status).toBe('replied')
})

test("a monitor's event is not its end; its last report is", async ($, on) => {
  const { clock, w, start, endMain } = await begin($, on)
  await start('m1', undefined, 'Monitor')
  await endMain()
  await queue($, event('m1'))
  await $.prompt.submit({ text: event('m1'), origin: { kind: 'task-notification' }, wait: false })
  await clock.advance(5_000)
  expect(ids(w)).toEqual(['m1'])
  await queue($, report('m1'))
  await clock.advance(5_000)
  expect(ids(w)).toEqual([])
})

test('a job stopped with TaskStop leaves at once: no report follows', async ($, on) => {
  const { clock, w, start } = await begin($, on)
  await start('b1')
  await start('b2')
  await $.tool.call({ tool: 'TaskStop', task_id: 'b1' } as never)
  await clock.advance(5_000)
  expect(ids(w)).toEqual(['b2'])
})

test('text that only quotes a report takes nothing off', async ($, on) => {
  const { clock, w, start } = await begin($, on)
  await start('b1')
  // Typed by the person while the turn ran; and a helper's report whose result quotes another task's id.
  await queue($, report('b1'), { kind: 'composer' })
  await queue($, `Look at this: ${report('b1')}`)
  await queue($, `<task-notification>\n<task-id>h9</task-id>\n<status>completed</status>\n<result>It printed <task-id>b1</task-id>\n${report('b1')}</result>\n</task-notification>`)
  await clock.advance(5_000)
  expect(ids(w)).toEqual(['b1'])
})

test('a reload keeps whose job it is, so the helper that ended still takes it off', async ($, on) => {
  const { clock, w, start } = await begin($, on)
  w.agents = [{ id: 'h1', status: 'running' }]
  await start('b1', 'h1')
  await clock.advance(5_000)
  expect(card(w).bg?.[0]?.owner).toBe('h1')
  await $.session.start({ cwd: '/home/me/vault', surface: 'terminal', isInteractive: true })
  await clock.advance(5_000)
  expect(ids(w)).toEqual(['b1'])
  w.agents = [{ id: 'h1', status: 'completed' }]
  await clock.advance(10_000)
  expect(ids(w)).toEqual([])
})

test('a helper that wakes after this session is done shows as work to wait for, then as done again', async ($, on) => {
  const { clock, w, start, endMain, endHelper, wake } = await begin($, on)
  w.agents = [{ id: 'h1', status: 'running' }]
  await $.agent.spawn({ prompt: 'draw', description: 'Draw a film', subagentType: 'general-purpose', background: true } as never)
  await wake('h1', 1)
  await start('b1', 'h1')
  // It ends its run and waits for its job; this session is done too.
  w.agents = [{ id: 'h1', status: 'waiting' }]
  await endHelper('h1')
  await endMain()
  await clock.advance(5_000)
  expect([card(w).status, ...ids(w)]).toEqual(['background', 'b1'])
  // The job ends and wakes it: no turn of this session's, but its report will start one.
  await queue($, report('b1'))
  await clock.advance(5_000)
  expect([card(w).status, ...ids(w)]).toEqual(['replied'])
  w.agents = [{ id: 'h1', status: 'running' }]
  await wake('h1')
  await clock.advance(5_000)
  expect([card(w).status, ...ids(w)]).toEqual(['background', 'h1'])
  expect(card(w).activity).toBe('subagent: Draw a film')
  await endHelper('h1')
  await clock.advance(5_000)
  expect([card(w).status, ...ids(w)]).toEqual(['replied'])
})

test('a helper from an earlier turn that wakes is named from the session\'s own list', async ($, on) => {
  const { clock, w, endMain, endHelper, wake } = await begin($, on)
  w.agents = [{ id: 'h7', status: 'waiting' }, { id: 'h8', status: 'running' }]
  await endHelper('h7')
  await endMain()
  // A new turn drops the subagents that ended from the panel's list.
  await $.turn.start({ text: 'More', turnId: 't2' })
  await $.turn.complete({ answer: 'ok', durationMs: 10, isAborted: false, turnId: 't2', reason: 'answer' })
  await wake('h7')
  await clock.advance(5_000)
  expect(card(w).activity).toBe('subagent: Draw a film')
  await endHelper('h7')
  await clock.advance(5_000)
  expect(card(w).status).toBe('replied')
})

test('a helper this turn waits for is not listed as background work when its first run starts', async ($, on) => {
  const { clock, w, wake } = await begin($, on)
  w.agents = [{ id: 'h1', status: 'running' }]
  await $.agent.spawn({ prompt: 'draw', description: 'Draw a film', subagentType: 'general-purpose', background: false } as never)
  await wake('h1', 1)
  await clock.advance(5_000)
  expect([card(w).status, ...ids(w)]).toEqual(['working'])
})

test('a helper that wakes leaves a turn you stopped as stopped', async ($, on) => {
  const { clock, w, endHelper, wake } = await begin($, on)
  w.agents = [{ id: 'h1', status: 'waiting' }]
  await endHelper('h1')
  await $.turn.complete({ answer: '', durationMs: 10, isAborted: true, turnId: 't1', reason: 'aborted' })
  await wake('h1')
  await clock.advance(5_000)
  expect(card(w).status).toBe('stopped')
})

/** One more turn of this session, start to end, with no list of running work from Claude Code (a policy keeps it). */
async function turn($: Engine, turnId: string) {
  await $.turn.start({ text: 'Next', turnId })
  await $.turn.complete({ answer: 'ok', durationMs: 10, isAborted: false, turnId, reason: 'answer' })
}
const reload = ($: Engine) => $.session.start({ cwd: '/home/me/vault', surface: 'terminal', isInteractive: true })

test('a job still running after a reload stays on the board until its own report', async ($, on) => {
  const { clock, w, start, endMain } = await begin($, on)
  await start('b1')
  await endMain()
  await clock.advance(5_000)
  await reload($)
  await clock.advance(5_000)
  expect([card(w).status, ...ids(w)]).toEqual(['background', 'b1'])
  await turn($, 't2')
  await clock.advance(5_000)
  expect([card(w).status, ...ids(w)]).toEqual(['background', 'b1'])
  await reload($)
  await turn($, 't3')
  await clock.advance(5_000)
  expect([card(w).status, ...ids(w)]).toEqual(['background', 'b1'])
  await queue($, report('b1'))
  await clock.advance(5_000)
  expect([card(w).status, ...ids(w)]).toEqual(['replied'])
})

test('a reload in the middle of a turn, or after one you stopped, keeps the jobs too', async ($, on) => {
  const { clock, w, start } = await begin($, on)
  await start('b1')
  // At once: the job is kept even before the board next writes its card.
  await reload($)
  await $.turn.complete({ answer: '', durationMs: 10, isAborted: true, turnId: 't1', reason: 'aborted' })
  await clock.advance(5_000)
  expect([card(w).status, ...ids(w)]).toEqual(['stopped', 'b1'])
  await reload($)
  await clock.advance(5_000)
  expect([card(w).status, ...ids(w)]).toEqual(['stopped', 'b1'])
  await turn($, 't2')
  await clock.advance(5_000)
  expect([card(w).status, ...ids(w)]).toEqual(['background', 'b1'])
})

test('jobs known only from the card (an older version, or a Claude Code that was restarted) go after the next reply', async ($, on) => {
  const clock = mock.clock(on, { now: 1_000_000 })
  mock.session(on)
  const w: World = { files: new Map(), agents: [], nextJob: 'b1' }
  bottom(on, w)
  w.files.set('/home/me/.claude/session-board/me.json', JSON.stringify({
    v: 5, id: 'me', folder: '/home/me/vault', project: 'vault', asked: 'Go', status: 'background', activity: 'shell: Draw', changedAt: 999_000, seenAt: 999_900,
    bg: [{ id: 'old1', label: 'shell: Draw', what: 'Draw', kind: 'job', since: 900_000, isExact: true }],
  }))
  await reload($)
  await clock.advance(5_000)
  expect(ids(w)).toEqual(['old1'])
  await turn($, 't1')
  await clock.advance(5_000)
  expect([card(w).status, ...ids(w)]).toEqual(['replied'])
})

test('a job that ended just before the reload is not waited for', async ($, on) => {
  const { clock, w, start, endMain } = await begin($, on)
  await start('b1')
  await endMain()
  await clock.advance(5_000)
  expect(card(w).status).toBe('background')
  // The card still names it: the board writes that every few seconds.
  await queue($, report('b1'))
  await reload($)
  await clock.advance(5_000)
  expect([card(w).status, ...ids(w)]).toEqual(['replied'])
})

test("a reload never takes over another session's jobs", async ($, on) => {
  const { clock, w, start } = await begin($, on)
  await start('b1')
  w.files.set('/home/me/.claude/session-board/other.json', JSON.stringify({ v: 5, id: 'other', folder: '/home/me/vault', project: 'vault', asked: 'Hi', status: 'replied', changedAt: 999_000, seenAt: 999_900 }))
  w.id = 'other'
  await reload($)
  await clock.advance(5_000)
  const other = JSON.parse(w.files.get('/home/me/.claude/session-board/other.json') ?? '{}') as { status?: string; bg?: unknown }
  expect([other.status, other.bg]).toEqual(['replied', undefined])
})
