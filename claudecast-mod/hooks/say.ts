export const MOODS = [
  'urgent', 'concerned', 'direct', 'confident', 'thinking', 'curious', 'doubtful', 'calm', 'gentle',
  'pleased', 'excited', 'proud', 'relieved', 'surprised', 'apologetic', 'frustrated', 'playful', 'dry', 'tired',
] as const
export const PRIORITIES = ['urgent', 'normal', 'low'] as const

export type Line = { text: string; mood: string; priority: string; essential?: boolean }

// The model over-reaches for urgent; only these topics keep it.
const URGENT_TOPICS =
  /secur|vulnerab|inject|xss|csrf|exploit|leak|credential|secret|password|breach|deploy\w* (failed|broke)|fail\w* (to )?deploy|rollback|data loss|lost data|deleted|outage|production is down/i
const LOW_ATTENTION = new Set(['calm', 'gentle', 'tired', 'relieved', 'proud', 'pleased', 'dry', 'playful'])

export function capMood(line: Line): Line {
  let { mood, priority } = line
  if (!(MOODS as readonly string[]).includes(mood)) mood = 'direct'
  if (!(PRIORITIES as readonly string[]).includes(priority)) priority = 'normal'
  if (!URGENT_TOPICS.test(line.text)) {
    if (mood === 'urgent') mood = 'direct'
    if (priority === 'urgent') priority = 'normal'
  }
  if (line.text.trim().endsWith('?')) {
    if (LOW_ATTENTION.has(mood)) mood = 'direct'
    if (priority === 'low') priority = 'normal'
  }
  return { ...line, mood, priority }
}

export function spoken(text: string): string {
  return text.replace(/[*_`#>|]/g, '').replace(/\s+/g, ' ').trim()
}

const CLOSE = '</say>'
const ATTR = /(\w+)\s*=\s*"([^"]*)"/g
// Only a tag that carries a mood or priority is a say block: prose that names the tag stays prose.
const TAG = /^<say\s[^>]*\b(?:mood|priority)\s*=[^>]*>/
const TAG_START = /^<(?:s(?:a(?:y(?:\s[^>]*)?)?)?)?$/
const TAG_MAX = 200

/** Length of the longest tail of `text` that could still grow into `tag`. */
function partialTail(text: string, tag: string): number {
  for (let n = Math.min(tag.length - 1, text.length); n > 0; n--) {
    if (tag.startsWith(text.slice(-n))) return n
  }
  return 0
}

/**
 * Takes streamed text, hands back what to show with each say block removed, and reports each say
 * block once it closes: the voice model starts every line cold, so whole blocks sound better.
 * A say block is the spoken version of the reply, so showing it too would say everything twice;
 * with no voice to hear it, `showSpeech` keeps its text on screen instead. A tag inside inline
 * code or a code block is an example, not speech.
 */
export class SayParser {
  private buf = ''
  private inSay = false
  private speech = ''
  private mood = 'direct'
  private priority = 'normal'
  private fence = false
  private tick = false

  constructor(
    private readonly emit: (line: Line) => void,
    private readonly showSpeech = false,
  ) {}

  feed(text: string): string {
    this.buf += text
    let shown = ''
    for (;;) {
      if (!this.inSay) {
        const { at, hold } = this.findTag()
        if (at < 0) {
          shown += this.buf.slice(0, this.buf.length - hold)
          this.buf = this.buf.slice(this.buf.length - hold)
          return shown
        }
        const tag = TAG.exec(this.buf.slice(at))![0]
        shown += this.buf.slice(0, at)
        const attrs = Object.fromEntries([...tag.matchAll(ATTR)].map((m) => [m[1], m[2]]))
        this.mood = attrs.mood ?? 'direct'
        this.priority = attrs.priority ?? 'normal'
        this.inSay = true
        this.buf = this.buf.slice(at + tag.length)
        continue
      }
      const at = this.buf.indexOf(CLOSE)
      if (at < 0) {
        const hold = partialTail(this.buf, CLOSE)
        const content = this.buf.slice(0, this.buf.length - hold)
        if (this.showSpeech) shown += content
        this.speak(content, false)
        this.buf = this.buf.slice(this.buf.length - hold)
        return shown
      }
      if (this.showSpeech) shown += this.buf.slice(0, at)
      this.speak(this.buf.slice(0, at), true)
      this.inSay = false
      this.buf = this.buf.slice(at + CLOSE.length)
    }
  }

  // The first say tag outside code, or how much of the end to hold back because it may become one
  // (a tag still streaming, or backticks that may grow into a fence). Code state moves past what
  // is handed back, so it is only advanced over text that leaves the buffer.
  private findTag(): { at: number; hold: number } {
    const buf = this.buf
    let i = 0
    while (i < buf.length) {
      if (buf[i] === '`') {
        let run = 1
        while (buf[i + run] === '`') run++
        if (i + run === buf.length && run < 3) return { at: -1, hold: buf.length - i }
        if (run >= 3) this.fence = !this.fence
        else if (!this.fence) this.tick = !this.tick
        i += run
        continue
      }
      if (buf[i] === '\n') this.tick = false
      if (buf[i] === '<' && !this.fence && !this.tick) {
        const rest = buf.slice(i)
        if (TAG.test(rest)) return { at: i, hold: 0 }
        if (TAG_START.test(rest) && rest.length < TAG_MAX) return { at: -1, hold: rest.length }
      }
      i++
    }
    return { at: -1, hold: 0 }
  }

  /** Ends the block: returns held-back text, or speaks an unclosed say block. */
  flush(): string {
    const rest = this.inSay && !this.showSpeech ? '' : this.buf
    if (this.inSay) this.speak(this.buf, true)
    this.buf = ''
    this.inSay = false
    return rest
  }

  private speak(content: string, final: boolean): void {
    this.speech += content
    if (!final) return
    const text = spoken(this.speech)
    this.speech = ''
    if (text) this.emit({ text, mood: this.mood, priority: this.priority })
  }
}

/** The stored answer, cut by the same rules as the stream. */
export function stripSay(text: string, keepSpeech = false): string {
  const parser = new SayParser(() => {}, keepSpeech)
  return parser.feed(text) + parser.flush()
}
