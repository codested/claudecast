import { describe, expect, test } from 'claude-code/testing'
import { SayParser, capMood, stripSay, type Line } from './say'

function run(chunks: string[]) {
  const lines: Line[] = []
  const parser = new SayParser((l) => lines.push(l))
  const shown = chunks.map((c) => parser.feed(c)).join('') + parser.flush()
  return { shown, lines }
}

describe('SayParser', () => {
  test('hides the block and speaks its content', () => {
    const { shown, lines } = run(['Hi. <say mood="pleased" priority="low">All done. Tests pass.</say> Bye.'])
    expect(shown).toBe('Hi.  Bye.')
    expect(lines).toEqual([{ text: 'All done. Tests pass.', mood: 'pleased', priority: 'low' }])
  })

  test('handles tags split across chunks', () => {
    const { shown, lines } = run(['a <s', 'ay mood="thin', 'king">Hmm. Two op', 'tions?</s', 'ay> b'])
    expect(shown).toBe('a  b')
    expect(lines.map((l) => l.text)).toEqual(['Hmm. Two options?'])
    expect(lines[0]?.mood).toBe('thinking')
  })

  test('speaks a block only once it closes', () => {
    const lines: Line[] = []
    const parser = new SayParser((l) => lines.push(l))
    parser.feed('<say mood="calm">First one. Sec')
    expect(lines).toEqual([])
    parser.feed('ond one.</say>')
    expect(lines.map((l) => l.text)).toEqual(['First one. Second one.'])
  })

  test('hides an unclosed block and still speaks it', () => {
    const { shown, lines } = run(['Done. <say mood="calm">All good, mostly'])
    expect(shown).toBe('Done. ')
    expect(lines.map((l) => l.text)).toEqual(['All good, mostly'])
  })

  test('keeps the text on screen when asked to', () => {
    const parser = new SayParser(() => {}, true)
    expect(parser.feed('Hi. <say mood="calm">Done.</say> Bye.') + parser.flush()).toBe('Hi. Done. Bye.')
  })

  test('shows a tag named in prose or code and speaks nothing', () => {
    const prose = 'The mod turns `<say>` blocks into speech. Then step 2: run tests. Done.'
    expect(run([prose])).toEqual({ shown: prose, lines: [] })
    const bare = 'A bare <say>tag</say> is prose too.'
    expect(run([bare]).shown).toBe(bare)
    const fenced = 'Example:\n```\n<say mood="calm">Hi</say>\n```\nEnd.'
    expect(run(['Example:\n`', '``\n<say mood="calm">Hi</s', 'ay>\n```\nEnd.']).shown).toBe(fenced)
    expect(run(['Use `<say mood="calm">` like this. <say mood="pleased">Real.</say>'])).toEqual({
      shown: 'Use `<say mood="calm">` like this. ',
      lines: [{ text: 'Real.', mood: 'pleased', priority: 'normal' }],
    })
  })

  test('leaves other angle brackets alone', () => {
    expect(run(['if a < b and <saying> x']).shown).toBe('if a < b and <saying> x')
  })
})

describe('stripSay', () => {
  test('removes say blocks and keeps look-alikes, as the parser does', () => {
    expect(stripSay('Hi. <say mood="calm">Done.</say> and <saying> <sayHello>')).toBe('Hi.  and <saying> <sayHello>')
  })

  test('keeps the text when asked to', () => {
    expect(stripSay('<say mood="calm">Done.</say> ok', true)).toBe('Done. ok')
  })

  test('removes an unclosed say block', () => {
    expect(stripSay('Done. <say mood="calm">All good')).toBe('Done. ')
  })
})

describe('capMood', () => {
  test('urgent without a security topic drops to direct', () => {
    expect(capMood({ text: 'Font is ugly.', mood: 'urgent', priority: 'urgent' })).toEqual({
      text: 'Font is ugly.', mood: 'direct', priority: 'normal',
    })
  })

  test('urgent stays for an injection', () => {
    expect(capMood({ text: 'Found an SQL injection.', mood: 'urgent', priority: 'urgent' }).mood).toBe('urgent')
  })

  test('a question is at least direct', () => {
    expect(capMood({ text: 'Ship it?', mood: 'calm', priority: 'low' })).toEqual({
      text: 'Ship it?', mood: 'direct', priority: 'normal',
    })
  })
})
