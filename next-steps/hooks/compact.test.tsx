import { expect, test } from 'claude-code/testing'
import type { Engine, TestBody } from 'claude-code/testing'

// [-] folds the band into one line of short names; [+] opens it again. The choice is kept in the store.

const SUGGESTIONS = [
  { label: 'run the tests you just wrote', short: 'run tests', prompt: 'run the tests you just wrote' },
  { label: 'do the settings page', short: 'settings page', prompt: 'do the same for the settings page' },
  { label: 'update the README options table', short: 'update README', prompt: 'update the README options table' },
]
const SAVED = [
  { label: 'commit the fix', prompt: 'commit the next-steps fix' },
  { label: 'clear test', prompt: 'add a test for /clear' },
]
const ANSWER = 'An answer long enough (over the 80-character minimum) that the mod asks for next steps after it.'
const USAGE = { input_tokens: 0, output_tokens: 0, cache_read_input_tokens: 0, cache_creation_input_tokens: 0 }
const SURFACES = ['terminal', 'desktop'] as const

type Fake = { suggestions?: object[]; storeFails?: boolean; forkNeverAnswers?: boolean }

function engine(on: Parameters<TestBody>[1], seed: Record<string, unknown> = {}, fake: Fake = {}) {
  const store = new Map<string, unknown>(Object.entries(seed))
  const filled: string[] = []
  const asked: string[] = []
  on('store.get', (_, e) => (fake.storeFails ? { deny: 'locked' } : { value: store.get(e.key) }))
  on('store.set', (_, e) => (fake.storeFails ? { deny: 'locked' } : (store.set(e.key, e.value), { value: undefined })))
  on('session.root', () => ({ value: '/proj' }))
  on('command.list', () => ({ value: [] }))
  on('model.fork', (_, e) => {
    asked.push(e.prompt)
    if (fake.forkNeverAnswers) return new Promise<never>(() => undefined)
    return { value: { isAnswered: true as const, text: JSON.stringify(fake.suggestions ?? SUGGESTIONS), usage: USAGE } }
  })
  on('prompt.suggest', () => ({ isShown: true }))
  on('prompt.fill', (_, e) => (filled.push(e.text), { isFilled: true, text: e.text, cursor: e.text.length }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('turn.complete', () => ({ text: ANSWER }))
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)
    return <Text>engine</Text>
  })
  return { store, filled, asked }
}

async function begin($: Engine) {
  await $.session.start({ cwd: '/proj', surface: 'terminal', isInteractive: true })
  await $.turn.complete({ reason: 'answer', answer: ANSWER, durationMs: 1, isAborted: false, turnId: 't1' })
}

const mount = ($: Engine, surface: (typeof SURFACES)[number] = 'terminal', bodyColumns = 81) =>
  $.ui.mount({
    plugin: 'next-steps',
    component: 'AbovePrompt',
    surface,
    props: { hasSurvey: false, isCollapsed: false, isWorking: false, maxRows: 20, bodyColumns, scroll: { offset: 0, bodyRows: 20 }, view: {} },
  })

/** The names on keys 1-3, as drawn. */
async function names(ui: Awaited<ReturnType<typeof mount>>) {
  const out: (string | undefined)[] = []
  for (const i of [0, 1, 2]) out.push((await ui.find({ key: `next-${i}` }))?.text)
  return out
}

for (const surface of SURFACES) {
  test(`[-] folds to one line of short names, [+] opens it again (${surface})`, async ($, on) => {
    const fake = engine(on, { 'saved:/proj': SAVED })
    await begin($)
    const ui = await mount($, surface)
    expect(await names(ui)).toEqual(SUGGESTIONS.map(s => s.label))
    await ui.press({ key: 'fold' })
    expect(fake.store.get('compact')).toBe(true)
    expect(await names(ui)).toEqual(['run tests', 'settings page', 'update README'])
    expect((await ui.find({ key: 'next-2' }))?.props.hotkey).toBe('3')
    expect(await ui.find({ type: 'Text', text: '☆2' })).toBeDefined()
    for (const key of ['col-next', 'col-saved-0', 'saved-0', 'star-0', 'hide', 'fold']) expect(await ui.find({ key }), key).toBeUndefined()
    await ui.press({ key: 'expand' })
    expect(fake.store.get('compact')).toBe(false)
    expect(await ui.find({ key: 'saved-0' })).toBeDefined()
    expect(await ui.find({ key: 'compact' })).toBeUndefined()
    await ui.unmount()
  })
}

test('a compact name puts the full prompt in the box', async ($, on) => {
  const fake = engine(on, { compact: true })
  await begin($)
  const ui = await mount($)
  await ui.press({ key: 'next-1' })
  expect(fake.filled).toEqual(['do the same for the settings page'])
  await ui.unmount()
})

test('a session after a fold starts compact, and shows only the count when there are no suggestions', async ($, on) => {
  engine(on, { compact: true, 'saved:/proj': SAVED })
  await $.session.start({ cwd: '/proj', surface: 'terminal', isInteractive: true })
  const ui = await mount($)
  expect((await ui.find({ key: 'compact' }))?.text).toBe('☆2[+]')
  await ui.unmount()
})

test('compact while the suggestions load', async ($, on) => {
  engine(on, { compact: true }, { forkNeverAnswers: true })
  await begin($)
  const ui = await mount($)
  expect((await ui.find({ key: 'compact' }))?.text).toBe('next…[+]')
  await ui.unmount()
})

test('0: hide and [-] sit on the title line; with saved steps alone, [-] is on theirs', async ($, on) => {
  engine(on, { 'saved:/proj': SAVED })
  await begin($)
  const ui = await mount($)
  const title = await ui.find({ key: 'title' })
  expect(title?.text).toContain('next')
  expect(title?.text).toContain('hide')
  expect(title?.text).toContain('[-]')
  await ui.press({ key: 'hide' })
  expect(await ui.find({ key: 'title' })).toBeUndefined()
  expect(await ui.find({ key: 'fold' })).toBeDefined()
  await ui.unmount()
})

test('the suggester is asked for a short name; without one the label is cut to the room left', async ($, on) => {
  const long = 'x'.repeat(48)
  const fake = engine(on, { compact: true, 'saved:/proj': SAVED }, {
    suggestions: [{ label: long, prompt: 'a' }, { label: 'run it', prompt: 'b' }, { label: long, prompt: 'c' }],
  })
  await begin($)
  for (const columns of [60, 81, 120]) {
    const ui = await mount($, 'terminal', columns)
    const got = await names(ui)
    expect(got[1]).toBe('run it')
    // "1: " before each name, 2 cells between the five items, "☆2" and "[+]".
    const used = got.reduce((n, s) => n + [...(s ?? '')].length + 3, 0) + 4 * 2 + 2 + 3
    expect(used, `${columns} columns`).toBeLessThanOrEqual(columns)
    expect(used, `${columns} columns`).toBeGreaterThan(columns - 3)
    await ui.unmount()
  }
  expect(fake.asked[0]).toContain('"short"')
})

test('saving a suggestion stores its label and prompt alone', async ($, on) => {
  const fake = engine(on)
  await begin($)
  const ui = await mount($)
  await ui.press({ key: 'star-0' })
  expect(fake.store.get('saved:/proj')).toEqual([{ label: SUGGESTIONS[0]?.label, prompt: SUGGESTIONS[0]?.prompt }])
  await ui.unmount()
})

test('a store that refuses: the buttons still work in this session', async ($, on) => {
  engine(on, {}, { storeFails: true })
  await begin($)
  const ui = await mount($)
  await ui.press({ key: 'fold' })
  expect(await ui.find({ key: 'compact' })).toBeDefined()
  await ui.press({ key: 'expand' })
  expect(await ui.find({ key: 'compact' })).toBeUndefined()
  await ui.unmount()
})
