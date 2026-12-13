import { expect, mock, test, type TestBody } from 'claude-code/testing'
import { MENU } from './menu'
import { VERSION } from './register'

const SETTINGS = {
  speaker_current: 'sohee',
  speaker_background: 'eric',
  speed: 1.35,
  speed_background: 1.55,
  gain: 4,
  chime: true,
  background: true,
  speakers: ['sohee', 'eric', 'serena'],
  voice: 'qwen3-mlx',
  voices: ['qwen3-mlx', 'ming'],
}

function daemon(on: Parameters<TestBody>[1], sent: object[]) {
  on('http.fetch', (_, e) => {
    const { url, init } = e as { url: string; init?: { body?: string } }
    if (url.includes('/player')) return { value: { ok: true, status: 200, headers: {}, text: JSON.stringify({ speaking: false, busy: false, paused: false, muted: false, last_age: null, version: VERSION }) } }
    if (url.includes('/tab?')) return { value: { ok: true, status: 200, headers: {}, text: '{"tab":"t1"}' } }
    if (url.endsWith('/status')) return { value: { ok: true, status: 200, headers: {}, text: JSON.stringify({ settings: SETTINGS }) } }
    const body = JSON.parse(init?.body ?? '{}') as { key?: string; value?: unknown }
    sent.push({ path: url.replace(/^.*7789/, ''), ...body })
    if (body.key === 'voice') return { value: { ok: true, status: 200, headers: {}, text: JSON.stringify({ ok: true, restart: true, current: SETTINGS }) } }
    const reply = body.key === 'speed' && body.value === 2 ? { ok: false, error: 'speed: too fast' } : { ok: true }
    return { value: { ok: true, status: 200, headers: {}, text: JSON.stringify({ ...reply, current: { ...SETTINGS, ...(reply.ok && body.key ? { [body.key]: body.value } : {}) } }) } }
  })
  on('env.get', (_, e) => ({ value: (e as { name: string }).name === 'HOME' ? '/home/u' : undefined }))
  on('fs.exists', (_, e) => ({ value: /\.plist$|config\.toml$/.test((e as { path: string }).path) }))
  on('fs.read', () => ({ value: 'voice = "qwen3-mlx"\n' }))
  on('fs.write', (_, e) => {
    const { path, text } = e as { path: string; text: string }
    sent.push({ path: 'write', file: path, text })
    return { value: undefined }
  })
  on('process.run', (_, e) => {
    const argv = [...(e as { argv: string[] }).argv]
    if (argv[0] === 'launchctl') sent.push({ path: 'launchctl', argv })
    return { value: { exitCode: 0, stdout: argv[0] === 'id' ? '501' : '', stderr: '' } }
  })
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('session.id', () => ({ value: 's1' }))
  on('session.surfaces', () => ({ value: ['terminal'] }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)
    return <Text>engine</Text>
  })
}

for (const surface of ['terminal', 'desktop'] as const) {
  test(`the menu changes a voice and a speed on ${surface}`, async ($, on) => {
    const sent: object[] = []
    daemon(on, sent)
    const clock = mock.clock(on)
    await $.session.start({ cwd: '/', surface, isInteractive: false })
    await clock.advance(1000)
    const band = await $.ui.mount({
      plugin: 'claudecast',
      surface,
      component: 'AbovePrompt',
      requestId: 'above-prompt',
      props: { hasSurvey: false, isWorking: false, maxRows: 4, bodyColumns: 80, scroll: { offset: 0, bodyRows: 4 }, view: {} },
    })
    await band.press({ key: 'Settings' })
    await band.unmount()
    const ui = await $.ui.mount({ plugin: 'claudecast', surface, component: 'Pane', requestId: MENU, props: {} } as never)
    await ui.select({ key: 'speaker_background', value: 'serena' })
    expect(sent).toContainEqual({ path: '/set', key: 'speaker_background', value: 'serena' })
    await ui.press({ key: 'preview-current' })
    expect(sent).toContainEqual({ path: '/preview', speaker: 'sohee', speed: 1.35 })

    await ui.select({ key: 'page', value: 'speed' })
    await ui.select({ key: 'speed', value: '2' })
    expect(sent).toContainEqual({ path: '/set', key: 'speed', value: 2 })
    expect(await ui.find({ type: 'Text', text: /too fast/ })).toBeTruthy()

    await ui.select({ key: 'page', value: 'engine' })
    await ui.select({ key: 'voice', value: 'ming' })
    expect(sent).toContainEqual({ path: '/set', key: 'voice', value: 'ming' })
    expect(sent).toContainEqual({ path: 'launchctl', argv: ['launchctl', 'kickstart', '-k', 'gui/501/dev.codested.claudecast-ttsd'] })

    // The daemon keeps reporting the old model: the old config comes back and the daemon restarts.
    await clock.advance(200000)
    expect(sent).toContainEqual({ path: 'write', file: '/home/u/.config/claudecast/config.toml', text: 'voice = "qwen3-mlx"\n' })
    expect(await ui.find({ type: 'Text', text: /back to the previous voice model/ })).toBeTruthy()
    await ui.unmount()
  })
}
