import { expect, mock, test } from 'claude-code/testing'
import type { Engine } from 'claude-code/testing'
import type { On } from 'claude-code'

import { fakeRepo, stubGit } from './repo'
import type { Repo } from './repo'

// The [-] at the end of row 2 folds both rows into one, "[+]", the model, the effort, the weekly meter, the
// context's percent and git's non-zero counts; its [+] brings them back. The
// choice is kept in the mod's store, so a new session starts the way the last click left it.

const HINT = { isDraft: false, isWorking: false, hint: '? for shortcuts' }
const START = Date.parse('2026-12-23T10:00:00')

const WEEK = [{ kind: 'seven_day', percentUsed: 54, resetsAt: '2026-12-28T09:00:00' }]

/** The mod's store: what it holds, and whether it answers. */
type Store = { held: Record<string, unknown>; ok: boolean }

async function started($: Engine, on: On, held: Record<string, unknown> = {}, ok = true, rateLimits: object[] = WEEK, more: { context?: object; repo?: Repo } = {}): Promise<Store> {
  const store: Store = { held, ok }
  const clock = mock.clock(on, { now: START })
  if (more.repo) stubGit(on, more.repo)
  on('session.usage', () => ({ value: { startedAt: START, context: (more.context ?? { window: 200_000 }) as never, rateLimits: rateLimits as never } }))
  on('session.start', (_$, e) => ({ cwd: e.cwd }))
  on('session.model', () => ({ value: 'claude-opus-5-5' }))
  on('env.get', () => ({ value: undefined }))
  on('settings.read', () => ({ value: { effortLevel: 'medium' } }))
  on('store.get', (_$, e) => (store.ok ? { value: store.held[e.key] } : { deny: 'locked' }))
  on('store.set', (_$, e) => {
    if (!store.ok) return { deny: 'locked' }
    store.held[e.key] = e.value
    return { value: undefined }
  })
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)
    return <Text key="engine-own">? for shortcuts</Text>
  })
  await $.session.start({ cwd: '/v', surface: 'terminal', isInteractive: true })
  // Git is read in the background: let it settle.
  await clock.advance(0)
  return store
}

const mount = ($: Engine, columns?: number) =>
  $.ui.mount({ plugin: 'usage-gauge', surface: 'terminal', component: 'PromptHint', props: HINT, ...(columns ? { viewport: { columns, rows: 30 } } : {}) })

/** What is on screen: the rows, and the two buttons. */
async function seen($: Engine) {
  const band = await mount($)
  const has = async (key: string) => (await band.find({ key })) !== undefined
  const out = { rows: (await has('ug-row1')) && (await has('ug-row2')), fold: await has('ug-collapse'), unfold: await has('ug-expand') }
  await band.unmount()
  return out
}

async function click($: Engine, key: string) {
  const band = await mount($)
  await band.press({ key })
  await band.unmount()
}

const OPEN = { rows: true, fold: true, unfold: false }
const FOLDED = { rows: false, fold: false, unfold: true }

test('nothing kept: the rows are drawn, with the button that folds them', async ($, on) => {
  await started($, on)
  expect(await seen($)).toEqual(OPEN)
})

test('a click folds the rows and keeps the hint line; a click on [+] brings them back', async ($, on) => {
  const store = await started($, on)
  await click($, 'ug-collapse')
  expect(await seen($)).toEqual(FOLDED)
  expect(store.held).toEqual({ collapsed: true })
  await click($, 'ug-expand')
  expect(await seen($)).toEqual(OPEN)
  expect(store.held).toEqual({ collapsed: false })
})

test('a mounted gauge redraws on the click itself', async ($, on) => {
  await started($, on)
  const band = await mount($)
  await band.press({ key: 'ug-collapse' })
  expect(await band.find({ key: 'ug-row1' })).toBeUndefined()
  expect((await band.find({ key: 'ug-folded' }))?.text).toBe('[+]   opus-5-5  ◐ medium   wk █████░░░░░ 54%')
  // The hint line stays, beneath it.
  expect(await band.find({ type: 'Text', text: '? for shortcuts' })).toBeDefined()
  await band.unmount()
})

test('a session that starts after a fold starts folded', async ($, on) => {
  await started($, on, { collapsed: true })
  expect(await seen($)).toEqual(FOLDED)
})

test('a kept value that is not a yes or no is ignored', async ($, on) => {
  await started($, on, { collapsed: 'yes' })
  expect(await seen($)).toEqual(OPEN)
})

test('a store that refuses: the buttons still work in this session', async ($, on) => {
  await started($, on, {}, false)
  await click($, 'ug-collapse')
  expect(await seen($)).toEqual(FOLDED)
  await click($, 'ug-expand')
  expect(await seen($)).toEqual(OPEN)
})

test('folded before any weekly reading: the meter is a dash', async ($, on) => {
  await started($, on, { collapsed: true }, true, [])
  const band = await mount($)
  expect((await band.find({ key: 'ug-folded' }))?.text).toBe('[+]   opus-5-5  ◐ medium   wk ░░░░░░░░░░ –')
  await band.unmount()
})

test('folded with no plan (an API key): the model and effort alone', async ($, on) => {
  on('turn.complete', (_$, e) => ({ text: e.answer }))
  await started($, on, { collapsed: true }, true, [])
  await $.turn.complete({ answer: 'ok', durationMs: 1, isAborted: false, turnId: 't1', reason: 'answer' })
  const band = await mount($)
  expect((await band.find({ key: 'ug-folded' }))?.text).toBe('[+]   opus-5-5  ◐ medium ')
  await band.unmount()
})

const HEAD = '[+]   opus-5-5  ◐ medium   wk █████░░░░░ 54%'
const CTX = { tokens: 112_000, window: 200_000, percent: 56 }

async function folded($: Engine, columns?: number) {
  const band = await mount($, columns)
  const text = (await band.find({ key: 'ug-folded' }))?.text
  await band.unmount()
  return text
}

test('folded: the context percent, then only the git counts that are not zero', async ($, on) => {
  const repo = fakeRepo({ modified: 8, ahead: 2, untracked: 3 })
  await started($, on, { collapsed: true }, true, WEEK, { context: CTX, repo })
  expect(await folded($)).toBe(`${HEAD}  ctx 56%  ±8 ↑2`)
  // The pane runs short: git goes first, then the context. 44 cells, 9 for the context, 7 for git, 4 for the footer.
  expect(await folded($, 64)).toBe(`${HEAD}  ctx 56%  ±8 ↑2`)
  expect(await folded($, 63)).toBe(`${HEAD}  ctx 56%`)
  expect(await folded($, 57)).toBe(`${HEAD}  ctx 56%`)
  expect(await folded($, 56)).toBe(HEAD)
})

test('folded in a clean repository: no git at all', async ($, on) => {
  await started($, on, { collapsed: true }, true, WEEK, { context: CTX, repo: fakeRepo() })
  expect(await folded($)).toBe(`${HEAD}  ctx 56%`)
})

test('folded with the git slots off in /config: no git', { options: { showGit: false } }, async ($, on) => {
  await started($, on, { collapsed: true }, true, WEEK, { context: CTX, repo: fakeRepo({ modified: 8 }) })
  expect(await folded($)).toBe(`${HEAD}  ctx 56%`)
})

test('folded: the context turns to the warning colour from 70% and the error colour from 90%', async ($, on) => {
  const context = { ...CTX }
  await started($, on, { collapsed: true }, true, WEEK, { context })
  for (const [percent, color] of [[69, 'rate_limit_fill'], [70, 'warning'], [90, 'error']] as const) {
    context.percent = percent
    await $.session.start({ cwd: '/v', surface: 'terminal', isInteractive: true })
    const band = await mount($)
    const colors: (string | undefined)[] = []
    const walk = (n: unknown): void => {
      const el = n as { props?: { color?: string }; children?: unknown[] } | string | undefined
      if (el === undefined || typeof el === 'string') return
      if ((el.children ?? []).join('') === `${percent}%`) colors.push(el.props?.color)
      for (const c of el.children ?? []) walk(c)
    }
    walk(await band.find({ key: 'ug-folded' }))
    expect(colors, `${percent}%`).toEqual([color])
    await band.unmount()
  }
})
