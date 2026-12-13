import { atom, read, update } from 'claude-code'
import type { ElementTable, EngineInterface, Register } from 'claude-code'
import type { Player } from '../types'
import { menuHooks, openMenu } from './menu'
import { daemonVersion, startDaemon } from './service'
import { MOODS, SayParser, capMood, spoken, stripSay, type Line } from './say'

const TTSD = 'http://127.0.0.1:7789'
// Same as plugin.json and ttsd's pyproject.toml; `mise run bump` sets all three.
export const VERSION = '0.9.0'
const REMIND_EVERY = 20
const POLL_MS = 1000
// Not a ttsd route: a press on it opens the settings menu.
const MENU_PATH = 'menu'
const START_WAIT_MS = 180000
const START_CHECK_MS = 5000
const SETUP_OFFER = `claudecast, the voice for this session, does not work: PROBLEM. Before the user's
request, ask them once with AskUserQuestion whether to run /claudecast:setup now. On yes, follow
the claudecast:setup skill, then carry on with their request; on no, just carry on.`
// A tint of the dark theme's navy and its lavender accent, so the buttons sit in the terminal.
const ICON_BG = '#34314f'
const ICON_HOVER = '#4a4670'
const ICON_FG = '#c8c2ff'
const ICON_OFF_BG = '#2a2840'
const ICON_OFF_FG = '#5a5680'
const OFFLINE: Player = { speaking: false, busy: false, paused: false, muted: false, last_age: null, offline: true }

const player = atom({ plugin: 'claudecast', key: 'player' } as const, null)

const INSTRUCTIONS = `# Speaking to the user

The user hears you through a text-to-speech voice and often is not looking at this session.
Add a spoken version of what they must hear in <say mood="..." priority="...">...</say>: a
question for them, a decision they need to make, a finished result, a warning. The say block is
heard, never shown: the written reply stays complete without it, and the say block is a shorter
retelling of it, not a second copy on screen. Most turns need one short say block; many need none
until the work is done.

- mood: ${MOODS.join(', ')}. Pick the one a person would use saying it aloud.
- priority: urgent (security findings, failed deploys, data loss only), normal, low (routine
  progress the user can hear later).
- Write spoken language, not written: no code, no paths unless short, no lists, no markdown.
  Write a slash command as typed (/reload-plugins): the voice reads it as "slash reload plugins".
  Natural fillers ("hmm", "okay so") are welcome where a person would pause.
- Start a new say block where the tone changes, e.g.
  <say mood="pleased" priority="low">Done with the refactor.</say>
  <say mood="urgent" priority="urgent">But I found an SQL injection in the login form.</say>
- The user often reads only what they hear. Every action they must take, every warning and
  every risk goes into a say block; the unspoken text is proof for checking, never news.`

const SUMMARY_PROMPT = `Condense the assistant message below into one short spoken sentence for the
user: what they need to know or decide. Keep the message's own words and phrases: shorten by
leaving words out, never by rewording, so the user can answer in the words they read. No code,
no paths, no markdown. Answer exactly as
"<mood>|<sentence>", the mood one of: ${MOODS.join(', ')}. When nothing in it matters to the
user, answer "none".

Message:
`

const TOPIC_PROMPT = `Name what this coding session is about in two to five plain words, as a
lowercase noun phrase a person would say aloud, e.g. "the login timeout fix". When the request
names no task (a greeting, a test), answer "none".

Request:
`

const GAP_PROMPT = `The user heard only the SPOKEN part of the assistant message below and may never
read the WRITTEN part. Name anything in WRITTEN that the user must do or must know (an action, a
warning, a risk, a failure) and SPOKEN leaves out, as one short spoken sentence starting with
"Also". Work already done, confirmations and status the user need not act on are not gaps.
Keep WRITTEN's own words and phrases; shorten by leaving words out, never by rewording.
No code, no paths, no markdown. When SPOKEN covers it all, answer "none".

`

const session = {
  tab: undefined as string | undefined,
  label: '',
  topic: '',
  spokeThisTurn: false,
  spokenText: '',
  speaking: false,
  prompts: 0,
  bound: false,
  id: '',
  // What keeps the voice from working, until Claude has been told to offer setup.
  setupNote: '',
  // The tab is the session's own: it runs in an app panel (Claude desktop, an IDE), not a pty.
  app: false,
}

// Surfaces that draw a session in an app's own panel, where no claudecast-pty runs.
const APP_SURFACES = new Set<string>(['desktop', 'vscode'])

async function post($: EngineInterface, path: string, body: object): Promise<void> {
  try {
    await $.http.fetch(TTSD + path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ tab: session.tab, session: session.id, topic: session.topic, ...body }),
    })
  } catch {
    // ttsd not running: the session stays silent.
  }
}

function say($: EngineInterface, line: Line): void {
  session.spokeThisTurn = true
  session.spokenText += line.text + ' '
  session.speaking = true
  void post($, '/say', { label: session.label, ...capMood(line) })
}

// The remote's name, not the folder's: a clone can sit in a folder named differently.
async function projectName($: EngineInterface, cwd: string): Promise<string> {
  const folder = cwd.split('/').filter(Boolean).pop() ?? ''
  try {
    const { exitCode, stdout } = await $.process.run(['git', 'remote', 'get-url', 'origin'], { cwd, timeoutMs: 3000 })
    const remote =
      exitCode === 0
        ? stdout
            .trim()
            .replace(/\.git$/, '')
            .split(/[/:]/)
            .pop()
        : undefined
    return remote || folder
  } catch {
    return folder
  }
}

async function nameTopic($: EngineInterface, request: string): Promise<void> {
  const reply = await $.model.complete({
    model: 'haiku',
    prompt: TOPIC_PROMPT + request.slice(0, 4000),
    maxTokens: 30,
    effort: 'low',
    timeoutMs: 15000,
  })
  const topic = reply.isAnswered ? spoken(reply.text).replace(/^"|"$|\.$/g, '') : ''
  if (topic && topic.toLowerCase() !== 'none' && !session.topic) session.topic = topic
}

// Claude Code runs a session in a background process that never sees the terminal's
// CLAUDECAST_TAB. Whichever process has it binds the session id in ttsd; the other looks it up.
// Read on every prompt too: re-attaching from another tab changes it.
async function refreshTab($: EngineInterface): Promise<void> {
  const own = (await $.env.get('CLAUDECAST_TAB')) || undefined
  const id = await $.session.id()
  session.id = id
  try {
    if (own) {
      session.tab = own
      await $.http.fetch(TTSD + '/bind', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ session: id, tab: own }),
      })
    } else {
      const { ok, text } = await $.http.fetch(TTSD + '/tab?session=' + encodeURIComponent(id))
      session.tab = ok ? ((JSON.parse(text) as { tab?: string | null }).tab ?? undefined) : undefined
    }
  } catch {
    // ttsd not running: keep what we had; post() stays silent anyway.
  }
  // No terminal tab, but an app draws the session: the session itself is the tab.
  session.app = false
  if (!own && !session.tab && (await $.session.surfaces()).some((s) => APP_SURFACES.has(s))) {
    session.tab = 'app:' + id
    session.app = true
  }
}

// An app panel reports no focus: being used is the signal, held while that app stays in front.
async function focusApp($: EngineInterface): Promise<void> {
  if (session.app) await post($, '/focus', { hold: true })
}

// Muted or no daemon: nothing would be spoken, so no Haiku call is made for it. A tab learned
// this turn has no player state yet, so ask ttsd rather than read that as silence.
async function silent($: EngineInterface): Promise<boolean> {
  let state = await read($, player)
  if (!state && session.tab) {
    await poll($)
    state = await read($, player)
  }
  return !!state && (state.muted || !!state.offline)
}

async function poll($: EngineInterface): Promise<void> {
  let state: Player | null = null
  if (session.tab) {
    try {
      const { ok, text } = await $.http.fetch(TTSD + '/player?tab=' + encodeURIComponent(session.tab))
      state = ok ? (JSON.parse(text) as Player) : OFFLINE
    } catch {
      state = OFFLINE
    }
  }
  const before = await read($, player)
  if (JSON.stringify(before) !== JSON.stringify(state)) await update($, player, () => state)
}

function age(seconds: number): string {
  if (seconds < 60) return 'just now'
  if (seconds < 3600) return `${Math.round(seconds / 60)}m ago`
  return `${Math.round(seconds / 3600)}h ago`
}

function statusText(state: Player): string {
  if (state.offline) return 'voice daemon not running: /claudecast:setup'
  if (state.version !== VERSION) return `daemon ${state.version ?? 'old'}, plugin ${VERSION}: /claudecast:setup`
  if (state.muted) return 'muted in every tab'
  if (state.paused) return 'paused'
  if (state.speaking) return 'speaking'
  if (state.busy) return 'another tab speaking'
  if (state.last_age === null) return 'nothing to replay yet'
  return `last message ${age(state.last_age)}`
}

// The logo: a speech bubble in Claude orange. Its bars talk while this session's line plays,
// rest as dots otherwise; paused it holds a pause sign, muted a cross, offline it goes grey.
const ORANGE = '#D97757'
const GREY = '#8a8799'
const BUBBLE = 'M7 2h34a5 5 0 0 1 5 5v14a5 5 0 0 1-5 5H17l-7 6 1.6-6H7a5 5 0 0 1-5-5V7a5 5 0 0 1 5-5z'
const PEAKS = [5, 10, 15, 9, 12, 6]

function bars(live: boolean, color: string): string {
  const rects = PEAKS.map((peak, i) => {
    const x = 9.4 + i * 5
    const h = live ? peak : 2.4
    const y = 14 - h / 2
    if (!live) return `<rect x="${x}" y="${y}" width="2.4" height="${h}" rx="1.2"/>`
    const low = Math.max(2.4, peak * 0.3)
    const dur = (0.5 + ((i * 37) % 5) * 0.09).toFixed(2)
    return (
      `<rect x="${x}" y="${y}" width="2.4" height="${h}" rx="1.2">` +
      `<animate attributeName="height" values="${peak};${low};${peak}" dur="${dur}s" repeatCount="indefinite"/>` +
      `<animate attributeName="y" values="${y};${14 - low / 2};${y}" dur="${dur}s" repeatCount="indefinite"/></rect>`
    )
  })
  return `<g fill="${color}" opacity="${live ? 1 : 0.7}">${rects.join('')}</g>`
}

function logo(state: Player): string {
  const color = state.offline ? GREY : ORANGE
  let inner: string
  if (state.muted && !state.offline) {
    inner = `<path d="M19 9l10 10M29 9L19 19" stroke="${color}" stroke-width="2.6" stroke-linecap="round"/>`
  } else if (state.paused && !state.offline) {
    inner = `<g fill="${color}"><rect x="18.5" y="8" width="3.6" height="12" rx="1.2"/><rect x="25.9" y="8" width="3.6" height="12" rx="1.2"/></g>`
  } else {
    inner = bars(state.speaking && !state.offline, color)
  }
  return (
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 34" width="48" height="34">` +
    `<path d="${BUBBLE}" fill="${color}" fill-opacity="0.12" stroke="${color}" stroke-width="2" stroke-linejoin="round" opacity="${state.offline ? 0.5 : 1}"/>` +
    `${inner}</svg>`
  )
}

// What the card says only when something needs fixing; the waveform and buttons show the rest.
function problem(state: Player): string | undefined {
  if (state.offline || state.version !== VERSION) return statusText(state)
  return undefined
}

// The desktop and IDE panels draw native buttons, so the card shows only what can act now.
function card(
  { Box, Button, Svg, Text }: ElementTable<'desktop' | 'vscode' | 'mobile'>,
  state: Player,
  status: string,
  press: (path: string, body?: object) => (p: { surface: string }) => Promise<void>,
) {
  // Icon buttons, keyed by the word. U+FE0E asks for a glyph's text
  // form; speaker icons exist only as emoji, the one pair with a real "off" form.
  const buttons: [string, string, string, object?][] = []
  if (state.paused) buttons.push(['Resume', '\u25B6\uFE0E', '/resume'])
  else if (state.busy) buttons.push(['Pause', '\u23F8\uFE0E', '/pause'])
  if (state.busy) buttons.push(['Stop', '\u25A0\uFE0E', '/stop', { tab: '', session: '' }])
  if (state.last_age !== null && !state.muted && !state.offline) buttons.push(['Replay', '\u21BB\uFE0E', '/replay'])
  if (!state.offline) buttons.push(state.muted ? ['Unmute', '\u{1F507}', '/unmute'] : ['Mute', '\u{1F50A}', '/mute'])
  // Kept while offline: the menu says what is wrong, and a failed model switch is undone from there.
  buttons.push(['Settings', '\u2699\uFE0E', MENU_PATH])
  return (
    <Box
      key="claudecast"
      flexDirection="row"
      alignItems="center"
      gap="md"
      paddingX="md"
      paddingY="xs"
      borderStyle="round"
      borderColor={state.speaking && !state.paused ? 'claude' : 'promptBorder'}
    >
      <Svg source={logo(state)} alt={`claudecast: ${status}`} width={48} height={34} isInteractive={state.speaking && !state.paused ? true : undefined} />
      <Box flexDirection="column" flexGrow={1}>
        {problem(state) ? (
          <Text color="warning" wrap="truncate">
            {problem(state)}
          </Text>
        ) : null}
      </Box>
      <Box flexDirection="row" gap="xs">
        {buttons.map(([name, glyph, path, body]) => [
          // Playback controls and the global mute are set apart, when there are controls to set apart from.
          path === '/mute' || path === '/unmute'
            ? buttons.length > 2
              ? <Text key="separator" dimColor>{'\u2502'}</Text>
              : null
            : null,
          // The desktop draws a native button from its label alone, so the glyph is the label.
          <Button key={name} label={glyph} variant={path === '/resume' ? 'primary' : 'secondary'} onPress={press(path, body)} />,
        ])}
      </Box>
    </Box>
  )
}

// Shown at once and raised by Claude on the next prompt, since a toast is easy to miss.
function needsSetup($: EngineInterface, problem: string): void {
  session.setupNote = problem
  $.ui.toast(`claudecast: ${problem}. Run /claudecast:setup`, { timeoutMs: 10000 })
}

async function checkInstall($: EngineInterface): Promise<void> {
  const version = await daemonVersion($)
  if (version !== null) {
    if (version !== VERSION) needsSetup($, `the voice daemon is ${version || 'older'}, the plugin ${VERSION}`)
    return
  }
  const home = (await $.env.get('HOME')) ?? ''
  if (!(await $.fs.exists(`${home}/.local/bin/claudecast`))) return needsSetup($, 'the voice daemon is not installed')
  if (!(await startDaemon($, home))) return needsSetup($, 'the voice daemon is installed but does not start')
  const deadline = (await $.clock.now()) + START_WAIT_MS
  $.clock.after(START_CHECK_MS, () => waitForStart($, deadline))
}

// The daemon loads its voice model before it answers; from a cold disk that can take minutes.
async function waitForStart($: EngineInterface, deadline: number): Promise<void> {
  if ((await daemonVersion($)) !== null) return
  if ((await $.clock.now()) >= deadline) return needsSetup($, 'the voice daemon is installed but does not start')
  $.clock.after(START_CHECK_MS, () => waitForStart($, deadline))
}

export const register: Register = (on) => {
  menuHooks(on)
  on('session.start', async ($, e, next) => {
    const result = await next(e)
    await refreshTab($)
    session.label = (await projectName($, e.cwd)).replace(/[-_]+/g, ' ')
    $.clock.every(POLL_MS, () => poll($))
    if (e.isInteractive) $.clock.after(0, () => checkInstall($))
    return result
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const state = await read($, player)
    // Only sessions with a tab (a claudecast-pty terminal or an app panel) get the row.
    if (e.props.hasSurvey || !state) return next(e)
    // Pause and stop act on whatever plays, a background tab's line too; replay is this tab's.
    // A press from a phone says nothing about which app is in front on the computer.
    const press = (path: string, body: object = {}) => async (p: { surface: string }) => {
      if (APP_SURFACES.has(p.surface)) await focusApp($)
      if (path === MENU_PATH) return openMenu($)
      await post($, path, body)
      await poll($)
    }
    const status = statusText(state)
    if (e.surface !== 'terminal') return card($.ui.resolve(e), state, status, press)
    const { Box, Button, Text } = $.ui.resolve(e)
    // A padded glyph on a filled background reads as an icon button; the pointer inverts it.
    // Every button keeps its place; one that cannot act now is drawn dim and does nothing.
    const icon = (label: string, glyph: string, enabled: boolean, path: string, body: object = {}) =>
      enabled ? (
        <Button key={label} label={label} plain onPress={press(path, body)} hover={{ scope: `voice-${label}`, backgroundColor: ICON_HOVER }}>
          <Text backgroundColor={ICON_BG} color={ICON_FG} bold>{`  ${glyph}  `}</Text>
        </Button>
      ) : (
        <Text key={label} backgroundColor={ICON_OFF_BG} color={ICON_OFF_FG}>{`  ${glyph}  `}</Text>
      )
    return (
      <Box flexDirection="column">
        <Text dimColor wrap="truncate">
          {'\u2504'.repeat(e.props.bodyColumns)}
        </Text>
        <Box gap={1} alignItems="center">
          {state.paused ? icon('Resume', '\u25B6', true, '/resume') : icon('Pause', '\u23F8', state.busy, '/pause')}
          {icon('Stop', '\u23F9', state.busy, '/stop', { tab: '', session: '' })}
          {/* A replay asked for while muted would wait in the queue and play on unmute. */}
          {icon('Replay', '\u21BB', state.last_age !== null && !state.muted, '/replay')}
          {/* The glyph shows the state, like a speaker icon in a menu bar; pressing flips it. */}
          {state.muted ? icon('Unmute', '\u{1F507}', true, '/unmute') : icon('Mute', '\u{1F50A}', !state.offline, '/mute')}
          {icon('Settings', '\u2699', true, MENU_PATH)}
          <Text dimColor>{status}</Text>
        </Box>
      </Box>
    )
  })

  on('session.attach', async ($, e, next) => {
    const result = await next(e)
    if (APP_SURFACES.has(e.surface)) {
      await refreshTab($)
      await focusApp($)
      await poll($)
    }
    return result
  })

  on('session.detach', async ($, e, next) => {
    if (session.app && APP_SURFACES.has(e.surface)) void post($, '/blur', {})
    return next(e)
  })

  // Hidden context on the prompt: managed settings seat a security plugin that passes
  // prompt.compose and prompt.context on past user plugins. Context stays in the history,
  // so a reminder every REMIND_EVERY prompts is enough to keep the habit.
  on('prompt.submit', async ($, e, next) => {
    const before = session.tab
    await refreshTab($)
    if (session.tab !== before) session.prompts = 0
    if (e.command || e.isMeta) return next(e)
    if (session.setupNote) {
      const note = SETUP_OFFER.replace('PROBLEM', session.setupNote)
      session.setupNote = ''
      e = { ...e, context: [...(e.context ?? []), note] }
    }
    if (!session.tab) return next(e)
    await focusApp($)
    if (!session.topic && e.text.trim() && !(await silent($))) {
      const request = e.text
      $.clock.after(0, () => nameTopic($, request))
    }
    const remind = session.prompts++ % REMIND_EVERY === 0
    return next(remind ? { ...e, context: [...(e.context ?? []), INSTRUCTIONS] } : e)
  })

  on('turn.start', async ($, e, next) => {
    if (e.agentId === undefined) {
      session.spokeThisTurn = false
      session.spokenText = ''
      await refreshTab($)
    }
    return next(e)
  })

  on('turn.step', async function* ($, e, next) {
    if (e.agentId !== undefined) return yield* next(e)
    // Tags come out even with no tab to speak to: the model keeps writing them once told to.
    // Without a tab nothing is heard, so the say text stays on screen.
    const speak = (line: Line) => {
      if (session.tab) say($, line)
    }
    const parsers = new Map<number, SayParser>()
    const stream = next(e)
    for (;;) {
      const item = await stream.next()
      if (item.done) {
        for (const [index, parser] of parsers) {
          const rest = parser.flush()
          if (rest) yield { kind: 'text' as const, index, text: rest }
        }
        return { ...item.value, answer: stripSay(item.value.answer, !session.tab) }
      }
      const chunk = item.value
      if (chunk.kind === 'text') {
        let parser = parsers.get(chunk.index)
        if (!parser) parsers.set(chunk.index, (parser = new SayParser(speak, !session.tab)))
        yield { ...chunk, text: parser.feed(chunk.text) }
        continue
      }
      // Anything else may close a text block, so text held back for a split tag goes out first.
      for (const [index, parser] of parsers) {
        const rest = parser.flush()
        if (rest) yield { kind: 'text' as const, index, text: rest }
      }
      yield chunk
    }
  })

  on('tool.call', { tool: 'AskUserQuestion' }, async ($, e, next) => {
    if (session.tab && e.agentId === undefined) {
      const first = spoken(e.questions[0]?.question ?? '')
      if (first) say($, { text: first, mood: 'direct', priority: 'normal' })
    }
    return next(e)
  })

  on('tool.call', { tool: 'ExitPlanMode' }, async ($, e, next) => {
    if (session.tab && e.agentId === undefined) {
      say($, { text: 'The plan is ready for your review.', mood: 'direct', priority: 'normal' })
    }
    return next(e)
  })

  on('turn.complete', async ($, e, next) => {
    const result = await next(e)
    if (e.agentId === undefined && !session.tab) await refreshTab($)
    if (!session.tab || e.agentId !== undefined || e.isAborted || !e.answer.trim()) return result
    if (await silent($)) return result
    // Off the turn's own dispatch, so the prompt comes back while Haiku condenses.
    const answer = stripSay(e.answer).slice(0, 12000)
    if (session.spokeThisTurn) {
      const heard = session.spokenText
      $.clock.after(0, async () => {
        const reply = await $.model.complete({
          model: 'haiku',
          prompt: `${GAP_PROMPT}SPOKEN:\n${heard}\n\nWRITTEN:\n${answer}`,
          maxTokens: 120,
          effort: 'low',
          timeoutMs: 15000,
        })
        const gap = reply.isAnswered ? spoken(reply.text) : ''
        if (gap && !/^none\b/i.test(gap)) say($, { text: gap, mood: 'direct', priority: 'normal', essential: true })
      })
      return result
    }
    $.clock.after(0, async () => {
      const reply = await $.model.complete({
        model: 'haiku',
        prompt: SUMMARY_PROMPT + answer,
        maxTokens: 120,
        effort: 'low',
        timeoutMs: 15000,
      })
      if (!reply.isAnswered) return
      const text = reply.text.trim()
      const cut = text.indexOf('|')
      const [mood, sentence] = cut < 0 ? [text, ''] : [text.slice(0, cut), text.slice(cut + 1)]
      if (mood && sentence?.trim()) say($, { text: spoken(sentence), mood: mood.trim(), priority: 'low' })
    })
    return result
  })

  // Typing runs in the terminal-side process, the one that sees CLAUDECAST_TAB, so the first
  // edit after a load binds this session for the background process.
  on('prompt.edit', async ($, e, next) => {
    if (!session.bound) {
      session.bound = true
      await refreshTab($)
    }
    if (session.tab && session.speaking) {
      session.speaking = false
      void post($, '/stop', { tab: session.tab })
    }
    return next(e)
  })
}
