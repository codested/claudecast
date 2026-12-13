import { expect, mock, test, type TestBody } from 'claude-code/testing'
import { VERSION } from './register'

type World = { status: string | null; files: string[]; started?: () => void }

// A machine as the session-start check sees it: what ttsd answers on /status and which files exist.
function machine(on: Parameters<TestBody>[1], world: World) {
  const toasts: string[] = []
  const runs: string[][] = []
  const clock = mock.clock(on)
  on('http.fetch', (_, e) => {
    const url = String((e as { url: string }).url)
    if (url.endsWith('/status')) {
      if (world.status === null) throw new Error('connection refused')
      return { value: { ok: true, status: 200, headers: {}, text: JSON.stringify({ version: world.status }) } }
    }
    throw new Error('connection refused')
  })
  on('env.get', (_, e) => ({ value: (e as { name: string }).name === 'HOME' ? '/home/u' : undefined }))
  on('fs.exists', (_, e) => ({ value: world.files.includes((e as { path: string }).path) }))
  on('process.run', (_, e) => {
    const argv = [...(e as { argv: string[] }).argv]
    runs.push(argv)
    if (argv[0] === 'id') return { value: { exitCode: 0, stdout: '501\n', stderr: '' } }
    if (argv[0] === 'launchctl' || argv[0] === 'systemctl') world.started?.()
    return { value: { exitCode: argv[0] === 'git' ? 1 : 0, stdout: '', stderr: '' } }
  })
  on('ui.toast', (_, e) => {
    toasts.push((e as { text: string }).text)
    return { value: undefined }
  })
  on('session.id', () => ({ value: 's1' }))
  on('session.surfaces', () => ({ value: ['terminal'] }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('prompt.submit', (_, e) => ({ text: e.text, context: e.context }) as never)
  return { toasts, runs, clock }
}

async function firstPromptContext($: Parameters<TestBody>[0]): Promise<string> {
  const result = (await $.prompt.submit({ text: 'hi' } as never)) as { context?: string[] }
  return (result.context ?? []).join('\n')
}

test('a running daemon of the same version is left alone', async ($, on) => {
  const { toasts, clock } = machine(on, { status: VERSION, files: [] })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await clock.settle()
  expect(toasts).toEqual([])
  expect(await firstPromptContext($)).not.toContain('claudecast:setup')
})

test('a missing install shows a toast and has Claude offer setup once', async ($, on) => {
  const { toasts, clock } = machine(on, { status: null, files: [] })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await clock.settle()
  expect(toasts.join()).toContain('not installed')
  expect(await firstPromptContext($)).toContain('/claudecast:setup')
  expect(await firstPromptContext($)).not.toContain('/claudecast:setup')
})

test('an older daemon asks for setup', async ($, on) => {
  const { toasts, clock } = machine(on, { status: '0.1.0', files: [] })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await clock.settle()
  expect(toasts.join()).toContain('0.1.0')
})

test('a stopped daemon is started quietly', async ($, on) => {
  const world: World = {
    status: null,
    files: ['/home/u/.local/bin/claudecast', '/home/u/Library/LaunchAgents/dev.codested.claudecast-ttsd.plist'],
  }
  world.started = () => (world.status = VERSION)
  const { toasts, runs, clock } = machine(on, world)
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await clock.advance(200000)
  expect(runs).toContainEqual(['launchctl', 'kickstart', 'gui/501/dev.codested.claudecast-ttsd'])
  expect(toasts).toEqual([])
})

test('a daemon that will not start is reported once the wait is over', async ($, on) => {
  const { toasts, clock } = machine(on, {
    status: null,
    files: ['/home/u/.local/bin/claudecast', '/home/u/.config/systemd/user/claudecast-ttsd.service'],
  })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await clock.settle()
  expect(toasts).toEqual([])
  await clock.advance(200000)
  expect(toasts.join()).toContain('does not start')
})

test('a run without a person checks nothing', async ($, on) => {
  const { toasts, clock } = machine(on, { status: null, files: [] })
  await $.session.start({ cwd: '/', surface: null, isInteractive: false })
  await clock.settle()
  expect(toasts).toEqual([])
})
