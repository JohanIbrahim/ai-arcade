// What the Mansion's notebook and evidence board say (Decision 129). Pure functions of the PUBLIC game view (the
// same JSON the API returns) and the page's local choices, so they are easy to test and can never show a secret:
// the view has no solution in it. scene/surface.ts draws the result.
import { HELP } from './help'
import { INK, type SurfaceContent, type SurfaceLine } from './surfaces'

export type NotebookTab = 'interview' | 'evidence' | 'files' | 'clues' | 'help'
export const NOTEBOOK_TABS: { id: NotebookTab, label: string }[] = [
  { id: 'interview', label: 'Interview' }, { id: 'evidence', label: 'Present evidence' }, { id: 'files', label: 'Case files' },
  { id: 'clues', label: 'Clues' }, { id: 'help', label: 'How to play' },
]
/** Lettered clues (A, B, ...) and numbered statements (1, 2, ...), the same on the page and in the controls. */
export const clueLetter = (index: number) => String.fromCharCode(65 + index)

export function strikesTag(game: any) {
  const max = game?.max_strikes ?? 3
  const strikes = Math.min(max, game?.strikes ?? 0)
  return { text: `Strikes ${'✕ '.repeat(strikes)}${'○ '.repeat(max - strikes)}`.trim(), color: strikes ? INK.bad : undefined }
}

/** The question-and-answer pairs with one suspect (a detective line followed by that suspect's reply). */
export function exchangesWith(game: any, suspectName: string) {
  const history: { who: string, text: string }[] = game?.history ?? []
  const out: { q: string, a: string }[] = []
  for (let i = 0; i < history.length; i += 1) {
    const line = history[i]!
    if (line.who === suspectName && history[i - 1]?.who === 'detective') out.push({ q: history[i - 1]!.text, a: line.text })
  }
  return out
}

/** The ruling of the latest evidence presentation, as surface lines (empty if the last event was not evidence). */
export function evidenceResult(game: any): SurfaceLine[] {
  const event = game?.last_event
  if (!event || event.kind !== 'evidence') return []
  const history: { who: string, text: string }[] = game.history ?? []
  let from = history.length - 1
  while (from > 0 && !(history[from]!.who === 'detective' && history[from]!.text.startsWith('Evidence:'))) from -= 1
  const after = event.outcome === 'repeat' ? history.slice(-1) : history.slice(from + 1)
  const head: Record<string, SurfaceLine> = {
    relevant: { text: 'Contradiction proven!', color: INK.good, bold: true, size: 1.1 },
    inconclusive: { text: 'Inconclusive: no strike.', color: INK.warn, bold: true },
    irrelevant: { text: `Irrelevant: strike ${event.strikes} of ${game.max_strikes ?? 3}.`, color: INK.bad, bold: true },
    repeat: { text: 'Already shown: nothing changes.', color: INK.warn, bold: true },
  }
  return [head[event.outcome] ?? { text: '' }, ...after.map(line => ({ text: line.who === 'narrator' ? line.text : `${line.who}: ${line.text}`, size: 0.9 }))]
}

export interface NotebookInput {
  game: any
  tab: NotebookTab
  suspect: string
  streaming?: string
  streamingFor?: string
  pendingLabel?: string
  notice?: SurfaceLine | null
  /** "Present clue B against statement 3?" while the player confirms locally. */
  confirmPresent?: string
  page?: number
  /** True while the player inspects the notebook (room is kept at the bottom for the aligned controls). */
  controls?: boolean
}

export function notebookContent(input: NotebookInput): SurfaceContent {
  const { game, tab } = input
  const reserve = input.controls ? 0.26 : 0
  const lines: (string | SurfaceLine)[] = []
  if (input.notice) lines.push(input.notice)
  if (input.pendingLabel) lines.push({ text: `${input.pendingLabel}…`, color: INK.warn, size: 0.85 })
  const base = { page: input.page ?? 0, reserve }
  if (!game) return { title: 'Notebook', lines: ['Opening the case…'], ...base }

  if (tab === 'help') {
    return { title: `${game.title}: how to play`, ...base,
      lines: [...lines, { text: game.intro, size: 0.85, color: '#4c4136' },
        ...HELP.mystery.map(text => ({ text: `• ${text}`, size: 0.85 }))] }
  }
  if (tab === 'interview') {
    const suspect = game.suspects.find((s: any) => s.id === input.suspect)
    if (!suspect) {
      return { title: 'Interview', tag: { text: `Questions ${game.questions_left}` }, ...base,
        lines: [...lines, 'Choose a suspect below, or walk up to one and press E.',
          ...game.suspects.map((s: any) => ({ text: `• ${s.name}, ${s.role}`, size: 0.9 }))] }
    }
    lines.push({ text: `${suspect.role}. ${suspect.alibi}`, size: 0.82, color: '#4c4136' })
    for (const a of game.admissions ?? []) {
      if (a.suspect === suspect.id) lines.push({ text: `Admitted: ${a.text}`, size: 0.85, color: INK.good })
    }
    const pairs = exchangesWith(game, suspect.name)
    if (!pairs.length && input.streamingFor !== suspect.id) lines.push({ text: 'No questions asked yet.', color: '#4c4136' })
    for (const pair of pairs) {
      lines.push({ text: `Q: ${pair.q}`, bold: true, size: 0.88, gap: 0.6 })
      lines.push({ text: pair.a, size: 0.92 })
    }
    if (input.streamingFor === suspect.id) {
      lines.push({ text: input.streaming ? input.streaming : `${suspect.name} is thinking…`, size: 0.92, color: INK.warn, gap: 0.6 })
    }
    if (game.questions_left === 0) lines.push({ text: 'No questions left. You can still present evidence and accuse.', color: INK.warn, size: 0.85 })
    // Newest at the bottom: show the last page unless the player paged back.
    return { title: `Interview: ${suspect.name}`, tag: { text: `Questions ${game.questions_left}` }, lines, reserve, page: input.page ?? 999 }
  }
  if (tab === 'evidence') {
    if (input.confirmPresent) lines.push({ text: input.confirmPresent, bold: true, color: '#6b1d14' })
    lines.push(...evidenceResult(game))
    lines.push({ text: 'Recorded statements', bold: true, gap: 0.6 })
    const names = Object.fromEntries(game.suspects.map((s: any) => [s.id, s.name]))
    ;(game.statements ?? []).forEach((s: any, i: number) => lines.push({
      text: `${i + 1}. ${names[s.suspect] ?? s.suspect}: “${s.text}”${s.disproved ? '  ✓ disproved' : ''}`,
      size: 0.85, color: s.disproved ? INK.good : undefined }))
    lines.push({ text: 'Your clues', bold: true, gap: 0.6 })
    const clues = game.found_clues ?? []
    if (!clues.length) lines.push({ text: 'None yet: search the rooms first.', size: 0.85, color: '#4c4136' })
    clues.forEach((c: any, i: number) => lines.push({ text: `${clueLetter(i)}. ${c.text}`, size: 0.85 }))
    return { title: 'Present evidence', tag: strikesTag(game), lines, ...base }
  }
  if (tab === 'files') {
    const history: { who: string, text: string }[] = game.history ?? []
    const found: SurfaceLine[] = []
    for (let i = 1; i < history.length; i += 1) {
      if (history[i]!.who === 'files') found.push({ text: history[i - 1]!.text, bold: true, size: 0.85, gap: 0.5 }, { text: history[i]!.text, size: 0.88 })
    }
    return { title: 'Case files', ...base, page: input.page ?? 999,
      lines: [...lines, { text: "Police notes, the coroner's report and the ledger. Search them below.", size: 0.85, color: '#4c4136' },
        ...(found.length ? found : [{ text: 'Nothing consulted yet.', size: 0.85 }])] }
  }
  // clues
  lines.push({ text: 'Rooms', bold: true })
  for (const r of game.rooms) lines.push({ text: `${r.searched ? '✓' : '○'} ${r.name}${r.searched ? '' : ': not searched yet'}`, size: 0.88 })
  lines.push({ text: `Clues (${game.clues.length})`, bold: true, gap: 0.6 })
  if (!game.clues.length) lines.push({ text: 'None yet: search the rooms.', size: 0.88 })
  game.clues.forEach((c: string, i: number) => lines.push({ text: `${clueLetter(i)}. ${c}`, size: 0.88 }))
  if ((game.admissions ?? []).length) {
    lines.push({ text: 'Admissions', bold: true, gap: 0.6 })
    const names = Object.fromEntries(game.suspects.map((s: any) => [s.id, s.name]))
    for (const a of game.admissions) lines.push({ text: `${names[a.suspect] ?? ''}: ${a.text}`, size: 0.85, color: INK.good })
  }
  return { title: 'Clues and rooms', tag: strikesTag(game), lines, ...base }
}

export interface BoardInput { game: any, notice?: SurfaceLine | null, controls?: boolean, escaped?: boolean, page?: number }

export function boardContent(input: BoardInput): SurfaceContent {
  const { game } = input
  const reserve = input.controls ? 0.2 : 0
  const lines: (string | SurfaceLine)[] = []
  if (input.notice) lines.push(input.notice)
  if (!game) return { title: 'Evidence board', lines: ['Opening the case…'] }
  const tag = strikesTag(game)
  const names = Object.fromEntries(game.suspects.map((s: any) => [s.id, s.name]))
  const weapons = Object.fromEntries(game.weapons.map((w: any) => [w.id, w.name]))
  const last = game.history?.[game.history.length - 1]?.text ?? ''
  if (game.status === 'lost') {
    return { title: 'Evidence board', tag, big: { text: 'THE KILLER ESCAPED', color: INK.badLight }, reserve, page: input.page,
      lines: [...lines, { text: last, center: true }, { text: 'Start a new case below.', center: true, size: 0.85 }] }
  }
  if (game.status === 'won') {
    return { title: 'Evidence board', tag, big: { text: 'CASE SOLVED', color: INK.goodLight }, reserve, page: input.page,
      lines: [...lines, { text: last, center: true },
        { text: `Questions used: ${game.questions_used}. Strikes: ${game.strikes}. The result is on the leaderboard.`, center: true, size: 0.85 }] }
  }
  if (game.status === 'confirming' && game.pending) {
    return { title: 'Are you sure?', tag, reserve, lines: [...lines, { text: game.pending.question, size: 1.1, bold: true },
      { text: `A wrong accusation costs a strike (${game.strikes} of ${game.max_strikes} so far).`, size: 0.85 }] }
  }
  lines.push({ text: 'Who did it, and with what? Pick both, accuse, then confirm.', size: 0.95 })
  lines.push({ text: `A wrong accusation costs one strike. ${game.max_strikes} strikes and the killer escapes.`, size: 0.82 })
  const proven = (game.statements ?? []).filter((s: any) => s.disproved).length
  lines.push({ text: `Contradictions proven: ${proven}. Clues found: ${game.clues.length}.`, size: 0.85, gap: 0.5 })
  if ((game.accused ?? []).length) {
    lines.push({ text: 'Accusations that failed', bold: true, gap: 0.5 })
    for (const pair of game.accused) {
      const [s, w] = String(pair).split(':')
      lines.push({ text: `✕ ${names[s!] ?? s} with the ${weapons[w!] ?? w}`, color: INK.badLight, size: 0.9 })
    }
  }
  return { title: 'Evidence board', tag, lines, reserve, page: input.page }
}
