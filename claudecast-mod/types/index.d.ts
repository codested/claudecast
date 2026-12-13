/** What ttsd's /player reports for this session's tab. */
export type Player = {
  speaking: boolean
  busy: boolean
  paused: boolean
  /** Global: ttsd drops every line, from every tab, until unmuted. */
  muted: boolean
  /** Seconds since this tab's last message; null before its first. */
  last_age: number | null
  /** ttsd's version; matches the plugin's when both come from one release. */
  version?: string
  /** Set by the mod when ttsd does not answer. */
  offline?: boolean
}

/** The live settings ttsd reports in /status and answers to /set. */
export type Settings = {
  speaker_current: string
  speaker_background: string
  speed: number
  speed_background: number
  gain: number
  chime: boolean
  background: boolean
  speakers: string[]
  /** The voice engine running now, and those this machine can load. */
  voice?: string
  voices?: string[]
}

/** The settings menu: which page is open, the settings shown, and the last refusal. */
export type Menu = {
  page: string
  settings: Settings | null
  error: string
}

declare module 'claude-code' {
  interface PluginState {
    claudecast: { player: Player | null; menu: Menu }
  }
}
