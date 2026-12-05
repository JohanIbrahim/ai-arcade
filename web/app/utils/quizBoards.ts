// What the quiz studio's main screen, the podium screens and the scoreboard say (Decision 129). Pure functions of
// the public game view and local presentation state (the 2 s suspense beat, how long the panel has been thinking).
// The answer key never reaches the page before the server's reveal, so nothing here can leak it; scores, wagers,
// settlement and champions all come from the server.
import { HELP } from './help'
import { INK, type SurfaceContent, type SurfaceLine } from './surfaces'

export const LETTERS = 'ABCD'
export const NAMES: Record<string, string> = { player: 'You', rookie: 'Rookie', professor: 'Professor', joker: 'Joker' }
const short = (text: string, max: number) => text.length > max ? `${text.slice(0, max - 1)}…` : text

export interface ScreenInput { game: any, secondsLeft: number, wagerSecondsLeft: number, suspense: boolean, help?: boolean,
  notice?: SurfaceLine | null, controls?: boolean }

export function lastEntry(game: any) { return game?.history?.[game.history.length - 1] }

export function standings(game: any): [string, number][] {
  return Object.entries((game?.scores ?? {}) as Record<string, number>).sort((a, b) => b[1] - a[1])
}

export function championLine(game: any) {
  const champions: string[] = game?.champions ?? []
  if (!champions.length) return ''
  if (champions.length > 1) return `Joint champions: ${champions.map(c => NAMES[c] ?? c).join(' and ')}!`
  return champions[0] === 'player' ? 'You are the champion!' : `${NAMES[champions[0]!] ?? champions[0]} is the champion!`
}

export function screenContent(input: ScreenInput): SurfaceContent {
  const { game } = input
  const reserve = input.controls ? 0.24 : 0
  const lines: (string | SurfaceLine)[] = []
  if (input.notice) lines.push(input.notice)
  if (input.help) return { title: 'How to play', reserve, lines: [...lines, ...HELP.quiz.map(t => ({ text: `• ${t}`, size: 0.85 }))] }
  if (!game) {
    return { title: 'Quiz Showdown', reserve, lines: [...lines, { text: 'Choose a topic below and press Start.', size: 1.2, center: true },
      { text: 'Five rounds against the Professor, the Rookie and the Joker. The last one is the Final Wager.', center: true, size: 0.9 }] }
  }
  const last = lastEntry(game)
  // The 2 s suspense beat after a reveal arrives (local presentation only: the result is already saved).
  if (input.suspense && last) return { title: `Round ${last.round ?? game.round}`, big: { text: 'And the answer is…', color: INK.gold }, lines }
  if (game.status === 'finished') {
    return { title: 'Final scoreboard', big: { text: championLine(game), color: INK.gold }, reserve,
      lines: [...lines, { text: standings(game).map(([name, points], i) => `${i + 1}. ${NAMES[name] ?? name} ${points}`).join('   ·   '),
        center: true, size: 1.05 }] }
  }
  if (game.phase === 'wager') {
    const w = game.wager ?? {}
    const all = !!w.wagers
    return { title: 'FINAL WAGER', tag: { text: all ? 'All in' : `${input.wagerSecondsLeft}s`, color: input.wagerSecondsLeft <= 5 ? INK.badLight : INK.gold },
      reserve, lines: [...lines,
        { text: `Bet from 0 to all your points (${w.max ?? 0}) on the last question.`, size: 1.15, center: true },
        { text: 'Right adds your bet, wrong takes it away. Bets stay hidden until everyone locks. No bet counts as 0.', center: true, size: 0.9 },
        { text: all ? 'Every bet is locked. Here comes the final question…' : w.locked ? 'Your bet is locked.' : 'Place your bet on your podium.',
          center: true, bold: true, color: INK.gold, gap: 0.6 }] }
  }
  if (game.phase === 'asking' && game.question) {
    const mine = game.answered ? game.player_choice : null
    const status = game.answered ? `Answer ${LETTERS[game.player_choice] ?? ''} locked in${game.late ? ' (too late: it scores 0)' : ''}.`
      : input.secondsLeft === 0 ? 'Time is up.' : 'Answer on your podium screen, the pads, or keys 1-4.'
    return { title: `${game.final_round ? 'FINAL QUESTION' : `Round ${game.round} of ${game.rounds}`}`, reserve,
      tag: { text: `${input.secondsLeft}s`, color: input.secondsLeft <= 5 ? INK.badLight : INK.gold },
      lines: [...lines, { text: game.question.question, size: 1.25, bold: true },
        ...game.question.options.map((option: string, i: number) => ({ text: `${LETTERS[i]}   ${short(option, 80)}`, size: 1.0,
          color: mine === i ? INK.gold : undefined, gap: i ? 0.15 : 0.5 })),
        { text: status, size: 0.85, color: '#d7def5', gap: 0.5 }] }
  }
  if (game.phase === 'ready' && last) {
    const you = last.player_choice === null || last.player_choice === undefined ? 'nothing' : LETTERS[last.player_choice]
    const right = last.player_choice === last.correct
    const out: (string | SurfaceLine)[] = [...lines,
      { text: `${LETTERS[last.correct]}: ${short(last.options[last.correct], 90)}`, size: 1.3, bold: true, color: INK.goodLight, center: true },
      { text: `“${last.host ?? ''}”`, size: 0.9, center: true },
      { text: `You chose ${you}${last.late ? ' (late)' : ''}: ${right ? 'right!' : 'not this time.'}`, center: true, color: right ? INK.goodLight : INK.badLight }]
    if (last.wagers) out.push({ text: 'Final wagers settled: see the podiums.', center: true, size: 0.85 })
    return { title: `Round ${game.round}: the answer`, reserve, lines: out }
  }
  return { title: game.topic ?? 'Quiz Showdown', reserve, lines: [...lines, { text: 'Get ready for the first question!', size: 1.2, center: true }] }
}

export interface PodiumInput { game: any, name: string, suspense: boolean, thinkingMs: number, controls?: boolean }

/** One podium's screen: who, points, and what they are doing now (thinking, buzzed in, the bet, the result). */
export function podiumContent(input: PodiumInput): SurfaceContent {
  const { game, name } = input
  const points = game?.scores?.[name] ?? 0
  const title = NAMES[name] ?? name
  const tag = { text: `${points}`, color: name === 'player' ? INK.gold : undefined }
  const reserve = input.controls ? 0.45 : 0
  const style = game?.profiles?.[name]?.style
  const line = (text: string, color?: string): SurfaceLine => ({ text, color, center: true, bold: true, size: 1.0, gap: 0 })
  if (!game) return { title, tag, lines: style ? [{ text: style, center: true, size: 0.9 }] : [] }
  const last = lastEntry(game)
  // The 2 s suspense beat after a reveal arrives (local presentation only: the result is already saved).
  if (input.suspense && last) return { title: `Round ${last.round ?? game.round}`, big: { text: 'And the answer is…', color: INK.gold }, lines }
  if (game.status === 'finished') {
    const champ = (game.champions ?? []).includes(name)
    const lines: SurfaceLine[] = [champ ? line('CHAMPION', INK.gold) : line(`${standings(game).findIndex(([n]) => n === name) + 1}. place`)]
    if (last?.wagers && !input.suspense) {
      const pick = name === 'player' ? last.player_choice : last.contestants?.[name]?.choice
      const right = pick !== null && pick !== undefined && pick === last.correct
      lines.push({ text: `Final: ${right ? '+' : '−'}${Number(last.wagers[name] ?? 0)}`, center: true, size: 0.9, color: right ? INK.goodLight : INK.badLight })
    }
    return { title, tag, lines }
  }
  if (game.phase === 'wager') {
    const w = game.wager ?? {}
    if (name === 'player') {
      return { title, tag, reserve, lines: [w.locked ? line(`Bet locked: ${w.player ?? 0}`, INK.gold) : line(`Bet 0 to ${w.max ?? 0}`)] }
    }
    return { title, tag, lines: [w.wagers ? line(`Bet ${w.wagers[name] ?? 0}`, INK.gold) : line('Bet hidden')] }
  }
  if (game.phase === 'asking') {
    if (name === 'player') return { title, tag, lines: [game.answered ? line('Locked in', INK.gold) : line('Your answer…')] }
    const think = game.profiles?.[name]?.think_ms ?? 2000
    return { title, tag, lines: [input.thinkingMs < think ? line('Thinking…') : line('Buzzed in!', INK.gold)] }
  }
  if (game.phase === 'ready' && last && !input.suspense) {
    const pick = name === 'player' ? last.player_choice : last.contestants?.[name]?.choice
    const has = pick !== null && pick !== undefined
    const right = has && pick === last.correct
    const lines: SurfaceLine[] = [line(has ? `${LETTERS[pick]} ${right ? '✓' : '✗'}` : 'No answer', right ? INK.goodLight : INK.badLight)]
    if (last.wagers && last.previous) {
      const stake = Number(last.wagers[name] ?? 0)
      lines.push({ text: `${right ? '+' : '−'}${stake}`, center: true, size: 0.95, color: right ? INK.goodLight : INK.badLight })
    }
    return { title, tag, lines }
  }
  return { title, tag, lines: style ? [{ text: style, center: true, size: 0.9 }] : [] }
}

export function scoreboardContent(game: any, reasonFor = ''): SurfaceContent {
  if (!game) return { title: 'Scoreboard', lines: [{ text: 'Waiting for the show to start.', center: true }] }
  const lines: (string | SurfaceLine)[] = standings(game).map(([name, points], i) => ({
    text: `${i + 1}. ${NAMES[name] ?? name}  ${points}`, size: 1.0, bold: name === 'player' || (game.champions ?? []).includes(name),
    color: (game.champions ?? []).includes(name) ? INK.gold : undefined }))
  const last = lastEntry(game)
  if (reasonFor && last && game.phase !== 'asking') {
    const pick = reasonFor === 'player' ? last.player_choice : last.contestants?.[reasonFor]?.choice
    const why = reasonFor === 'player' ? '' : last.contestants?.[reasonFor]?.reason ?? ''
    lines.push({ text: `${NAMES[reasonFor] ?? reasonFor} picked ${pick === null || pick === undefined ? 'nothing' : LETTERS[pick]}. ${why}`, size: 0.8, gap: 0.6 })
  }
  return { title: game.status === 'finished' ? 'Final standings' : 'Scoreboard',
    tag: { text: game.phase === 'wager' ? 'Final wager' : `Round ${game.round}/${game.rounds}` }, lines }
}
