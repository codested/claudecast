import type { RenderSurface } from 'claude-code'
import { expect, test, type TestBody } from 'claude-code/testing'
import { VERSION } from './register'

const BAND = {
  plugin: 'claudecast',
  component: 'AbovePrompt',
  requestId: 'above-prompt',
  props: { hasSurvey: false, isWorking: false, maxRows: 4, bodyColumns: 80, scroll: { offset: 0, bodyRows: 4 }, view: {} },
} as const

const SPEAKING = { speaking: true, busy: true, paused: false, muted: false, last_age: 3, version: VERSION }

// ttsd stands behind $.http.fetch; every route answers as a running daemon would.
function daemon(on: Parameters<TestBody>[1], posted: string[], surfaces: RenderSurface[]) {
  on('http.fetch', (_, e) => {
    const url = String((e as { url: string }).url)
    if (url.includes('/player')) return { value: { ok: true, status: 200, headers: {}, text: JSON.stringify(SPEAKING) } }
    if (url.includes('/tab?')) return { value: { ok: true, status: 200, headers: {}, text: '{"tab":null}' } }
    posted.push(url.replace(/^.*7789/, ''))
    return { value: { ok: true, status: 200, headers: {}, text: '{"ok":true}' } }
  })
  on('env.get', () => ({ value: undefined }))
  on('session.id', () => ({ value: 's1' }))
  on('session.surfaces', () => ({ value: surfaces }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.attach', (_, e) => ({ clientId: e.clientId }))
  on('clock.every', () => ({ value: undefined }))
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)
    return <Text>engine</Text>
  })
}

test('a desktop session gets its own tab, a held focus and the card', async ($, on) => {
  const posted: string[] = []
  daemon(on, posted, ['desktop'])
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })
  await $.session.attach({ surface: 'desktop', clientId: 'desktop:default' })
  expect(posted).toContain('/focus')

  const ui = await $.ui.mount({ ...BAND, surface: 'desktop' })
  expect(await ui.find({ type: 'Text', text: /daemon/ })).toBeFalsy()
  expect(await ui.find({ type: 'Button', key: 'Pause' })).toBeTruthy()
  expect(await ui.find({ type: 'Button', key: 'Mute' })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /\u2502/ })).toBeTruthy()
  await ui.press({ key: 'Pause' })
  expect(posted).toContain('/pause')
  await ui.unmount()
})

test('a terminal session without claudecast-pty stays silent', async ($, on) => {
  const posted: string[] = []
  daemon(on, posted, ['terminal'])
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await ui.find({ type: 'Button' })).toBeFalsy()
  expect(posted).not.toContain('/focus')
  await ui.unmount()
})

test('a session with no tab still hides say tags and speaks nothing', async ($, on) => {
  const posted: string[] = []
  daemon(on, posted, ['terminal'])
  on('turn.step', async function* () {
    yield { kind: 'text' as const, index: 0, text: 'Done. <say mood="calm" priority="low">All ' }
    yield { kind: 'text' as const, index: 0, text: 'good.</say>' }
    return { turnId: 't1', index: 0, answer: 'Done. <say mood="calm">All good.</say>', toolUses: [], stopReason: 'end_turn' as const, usage: null }
  })
  on('turn.start', () => ({ turnId: 't1' }))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await $.turn.start({ turnId: 't1' } as never)

  const stream = $.turn.step({ turnId: 't1', index: 0, model: 'opus', messageCount: 1 })
  let shown = ''
  let item = await stream.next()
  for (; !item.done; item = await stream.next()) if (item.value.kind === 'text') shown += item.value.text
  expect(shown).toBe('Done. All good.')
  expect(item.value.answer).toBe('Done. All good.')
  expect(posted).not.toContain('/say')
})
