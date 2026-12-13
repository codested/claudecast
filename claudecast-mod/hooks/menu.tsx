import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'
import type { Menu, Settings } from '../types'
import { restartDaemon } from './service'

const TTSD = 'http://127.0.0.1:7789'
export const MENU = 'claudecast-settings'
const TITLE = 'claudecast settings'

const menu = atom({ plugin: 'claudecast', key: 'menu' } as const, { page: 'voices', settings: null, error: '' } as Menu, {
  shape: 'menu-1',
})

const PAGES = [
  { value: 'engine', label: 'Voice model' },
  { value: 'voices', label: 'Voices' },
  { value: 'speed', label: 'Speed' },
  { value: 'sound', label: 'Volume and chime' },
  { value: 'others', label: 'Other sessions' },
]

// Steps a person can hear apart; the current value joins them when it lies between.
function steps(values: number[], current: number, unit: string) {
  const all = [...new Set([...values, current])].sort((a, b) => a - b)
  return all.map((v) => ({ value: String(v), label: `${v}${unit}` }))
}
const ENGINES: Record<string, string> = {
  'qwen3-mlx': 'Qwen3 (many moods, 4.4 GB)',
  ming: 'Ming 3.0 (seven emotions, 1.5 GB)',
  kokoro: 'Kokoro (no moods, any CPU)',
}
const SPEEDS = [1, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 2]
const GAINS = [1, 2, 3, 4, 5, 6, 8]

async function call($: EngineInterface, method: 'GET' | 'POST', path: string, body?: object): Promise<Record<string, unknown> | null> {
  try {
    const { ok, text } = await $.http.fetch(TTSD + path, {
      method,
      headers: { 'Content-Type': 'application/json' },
      ...(body ? { body: JSON.stringify(body) } : {}),
    })
    return ok ? (JSON.parse(text) as Record<string, unknown>) : null
  } catch {
    return null
  }
}

async function load($: EngineInterface): Promise<void> {
  const status = await call($, 'GET', '/status')
  const settings = (status?.settings as Settings | undefined) ?? null
  const error = status ? (settings ? '' : 'this voice daemon is too old for the menu: /claudecast:setup') : 'voice daemon not running: /claudecast:setup'
  await update($, menu, (m) => ({ ...m, settings, error }))
}

export async function openMenu($: EngineInterface): Promise<void> {
  await load($)
  await $.ui.open({ id: MENU, title: TITLE })
}

async function set($: EngineInterface, key: string, value: unknown): Promise<void> {
  const reply = await call($, 'POST', '/set', { key, value })
  const settings = (reply?.current as Settings | undefined) ?? null
  const error = !reply ? 'voice daemon not running' : reply.ok ? '' : String(reply.error ?? Object.values((reply.rejected as object) ?? {}).join('; '))
  await update($, menu, (m) => ({ ...m, settings: settings ?? m.settings, error }))
}

async function preview($: EngineInterface, speaker: string, speed: number): Promise<void> {
  const reply = await call($, 'POST', '/preview', { speaker, speed })
  const error = !reply ? 'voice daemon not running' : reply.ok ? '' : String(reply.error ?? '')
  await update($, menu, (m) => ({ ...m, error }))
}

const CONFIG = '/.config/claudecast/config.toml'
const SWITCH_WAIT_MS = 180000
const SWITCH_CHECK_MS = 3000

async function say($: EngineInterface, error: string): Promise<void> {
  await update($, menu, (m) => ({ ...m, error }))
}

// The old config is kept as it was, so a model that does not start puts back every setting.
async function switchEngine($: EngineInterface, voice: string): Promise<void> {
  const path = ((await $.env.get('HOME')) ?? '') + CONFIG
  const before = (await $.fs.exists(path)) ? await $.fs.read(path) : ''
  const reply = await call($, 'POST', '/set', { key: 'voice', value: voice })
  if (!reply?.ok) return say($, reply ? String(reply.error ?? '') : 'voice daemon not running')
  await say($, `loading ${ENGINES[voice] ?? voice}…`)
  if (!(await restartDaemon($))) return rollBack($, path, before, 'could not restart the voice daemon')
  const deadline = (await $.clock.now()) + SWITCH_WAIT_MS
  $.clock.after(SWITCH_CHECK_MS, () => waitForVoice($, voice, path, before, deadline))
}

// The daemon answers only once the new model has loaded, and the old one may answer a moment longer.
async function waitForVoice($: EngineInterface, voice: string, path: string, before: string, deadline: number): Promise<void> {
  const status = await call($, 'GET', '/status')
  if ((status?.settings as Settings | undefined)?.voice === voice) {
    await load($)
    return say($, '')
  }
  if ((await $.clock.now()) >= deadline) return rollBack($, path, before, `${ENGINES[voice] ?? voice} did not start`)
  $.clock.after(SWITCH_CHECK_MS, () => waitForVoice($, voice, path, before, deadline))
}

async function rollBack($: EngineInterface, path: string, before: string, why: string): Promise<void> {
  await $.fs.write(path, before)
  await restartDaemon($)
  await say($, `${why}; back to the previous voice model`)
}

export const menuHooks = (on: Parameters<Register>[0]) => {
  on('ui.render', { component: 'Pane', requestId: MENU }, async ($, e) => {
    const { Box, Button, Select, Text } = $.ui.resolve(e)
    const { page, settings: s, error } = await read($, menu)
    const pick = (key: string, value: unknown) => () => void set($, key, value)
    const onOff = [
      { value: 'on', label: 'On' },
      { value: 'off', label: 'Off' },
    ]
    let body = null
    if (s && page === 'engine') {
      const installed = s.voices ?? [s.voice ?? '']
      body = s.voices ? (
        <Select
          key="voice"
          label="Voice model"
          options={installed.map((v) => ({ value: v, label: ENGINES[v] ?? v }))}
          value={s.voice}
          onSelect={(v) => void (v !== s.voice && switchEngine($, v))}
        />
      ) : (
        <Text dimColor>This voice daemon cannot switch models yet: /claudecast:setup</Text>
      )
    } else if (s && page === 'voices') {
      const speakers = s.speakers.map((v) => ({ value: v, label: v }))
      body = (
        <Box flexDirection="column" gap={1}>
          <Select key="speaker_current" label="This session" options={speakers} value={s.speaker_current} onSelect={(v) => pick('speaker_current', v)()} />
          <Button key="preview-current" label={`Hear ${s.speaker_current}`} onPress={() => void preview($, s.speaker_current, s.speed)} />
          <Select key="speaker_background" label="Other sessions" options={speakers} value={s.speaker_background} onSelect={(v) => pick('speaker_background', v)()} />
          <Button key="preview-background" label={`Hear ${s.speaker_background}`} onPress={() => void preview($, s.speaker_background, s.speed_background)} />
        </Box>
      )
    } else if (s && page === 'speed') {
      body = (
        <Box flexDirection="column" gap={1}>
          <Select key="speed" label="This session" options={steps(SPEEDS, s.speed, '×')} value={String(s.speed)} onSelect={(v) => pick('speed', Number(v))()} />
          <Select key="speed_background" label="Other sessions" options={steps(SPEEDS, s.speed_background, '×')} value={String(s.speed_background)} onSelect={(v) => pick('speed_background', Number(v))()} />
        </Box>
      )
    } else if (s && page === 'sound') {
      body = (
        <Box flexDirection="column" gap={1}>
          <Select key="gain" label="Volume" options={steps(GAINS, s.gain, '')} value={String(s.gain)} onSelect={(v) => pick('gain', Number(v))()} />
          <Select key="chime" label="Chime before a line" options={onOff} value={s.chime ? 'on' : 'off'} onSelect={(v) => pick('chime', v === 'on')()} />
        </Box>
      )
    } else if (s && page === 'others') {
      body = (
        <Select
          key="background"
          label="Sessions you are not looking at"
          options={[
            { value: 'on', label: 'Speak a short line' },
            { value: 'off', label: 'Stay quiet, except urgent' },
          ]}
          value={s.background ? 'on' : 'off'}
          onSelect={(v) => pick('background', v === 'on')()}
        />
      )
    }
    return (
      <Box flexDirection="column" gap={1}>
        <Select key="page" label="Settings" options={PAGES} value={page} autoFocus onSelect={(v) => void update($, menu, (m) => ({ ...m, page: v }))} />
        {body}
        {error ? <Text color="warning">{error}</Text> : null}
      </Box>
    )
  })
}
