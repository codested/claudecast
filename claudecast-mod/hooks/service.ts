import type { EngineInterface } from 'claude-code'

const TTSD = 'http://127.0.0.1:7789'
const SERVICE = 'dev.codested.claudecast-ttsd'

export async function daemonVersion($: EngineInterface): Promise<string | null> {
  try {
    const { ok, text } = await $.http.fetch(TTSD + '/status')
    return ok ? ((JSON.parse(text) as { version?: string }).version ?? '') : null
  } catch {
    return null
  }
}

export async function restartDaemon($: EngineInterface): Promise<boolean> {
  return startDaemon($, (await $.env.get('HOME')) ?? '', true)
}

// Started through the service manager, so the daemon runs exactly as setup installed it.
export async function startDaemon($: EngineInterface, home: string, restart = false): Promise<boolean> {
  const plist = `${home}/Library/LaunchAgents/${SERVICE}.plist`
  const unit = `${home}/.config/systemd/user/claudecast-ttsd.service`
  try {
    if (await $.fs.exists(plist)) {
      const domain = 'gui/' + (await $.process.run(['id', '-u'], { timeoutMs: 3000 })).stdout.trim()
      // kickstart needs a loaded service; one taken out with bootout has to be loaded again.
      const kick = await $.process.run(['launchctl', 'kickstart', ...(restart ? ['-k'] : []), `${domain}/${SERVICE}`], { timeoutMs: 5000 })
      if (kick.exitCode === 0) return true
      return (await $.process.run(['launchctl', 'bootstrap', domain, plist], { timeoutMs: 5000 })).exitCode === 0
    }
    if (await $.fs.exists(unit)) {
      const run = await $.process.run(['systemctl', '--user', restart ? 'restart' : 'start', 'claudecast-ttsd.service'], { timeoutMs: 5000 })
      return run.exitCode === 0
    }
  } catch {
    // No launchctl or systemctl to call: reported as not starting.
  }
  return false
}

