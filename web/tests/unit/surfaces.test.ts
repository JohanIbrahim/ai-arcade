// In-world text (Decision 129): what the notebook, boards and screens say is built from PUBLIC state only.
import { describe, expect, test } from 'vitest'
import { surfaceText } from '../../app/utils/surfaces'
import { boardContent, evidenceResult, exchangesWith, notebookContent, strikesTag } from '../../app/utils/mansionBoards'
import { chalkboardContent, clockText, recipeContent, starsContent } from '../../app/utils/kitchenBoards'
import { championLine, podiumContent, screenContent } from '../../app/utils/quizBoards'

const mansion = (extra: any = {}) => ({
  id: 'g1', title: 'The Case', intro: 'A storm.', status: 'active', strikes: 0, max_strikes: 3, questions_left: 5, questions_used: 0,
  suspects: [{ id: 's1', name: 'Ada', role: 'Cook', alibi: 'Kitchen' }, { id: 's2', name: 'Bo', role: 'Butler', alibi: 'Hall' }],
  rooms: [{ id: 'r1', name: 'Study', searched: true }], weapons: [{ id: 'w1', name: 'Candlestick' }],
  clues: ['A torn glove.'], found_clues: [{ id: 'c1', text: 'A torn glove.' }],
  statements: [{ id: 't1', suspect: 's2', text: 'I never left the hall.', disproved: false }],
  admissions: [], presented: [], accused: [], history: [], last_event: null, ...extra,
})

describe('surfaceText (the screen-reader mirror)', () => {
  test('reads title, tag, big text, stars, lines and footer in order', () => {
    expect(surfaceText({ title: 'T', tag: { text: 'tag' }, big: { text: 'BIG' }, stars: { lit: 3, total: 10 },
      lines: ['one', { text: 'two' }], footer: 'end' })).toEqual(['T', 'tag', 'BIG', '3 of 10 stars', 'one', 'two', 'end'])
    expect(surfaceText(null)).toEqual([])
  })
})

describe('Mansion notebook and board', () => {
  test('never shows anything that is not in the public view', () => {
    const game = mansion({ solution: 'CANARY-SOLUTION' })
    for (const tab of ['interview', 'evidence', 'files', 'clues', 'help'] as const) {
      expect(JSON.stringify(notebookContent({ game, tab, suspect: 's1' }))).not.toContain('CANARY')
    }
    expect(JSON.stringify(boardContent({ game }))).not.toContain('CANARY')
  })
  test('strikes are drawn from the server count', () => {
    expect(strikesTag(mansion({ strikes: 2 })).text).toBe('Strikes ✕ ✕ ○')
  })
  test('the interview pairs each question with that suspect\'s reply', () => {
    const game = mansion({ history: [{ who: 'detective', text: 'Where were you?' }, { who: 'Ada', text: 'Baking.' },
      { who: 'detective', text: 'And you?' }, { who: 'Bo', text: 'Polishing.' }] })
    expect(exchangesWith(game, 'Ada')).toEqual([{ q: 'Where were you?', a: 'Baking.' }])
    const text = surfaceText(notebookContent({ game, tab: 'interview', suspect: 's1' })).join(' ')
    expect(text).toContain('Baking.')
    expect(text).not.toContain('Polishing.')
  })
  test('evidence rulings come from the server event', () => {
    const history = [{ who: 'detective', text: 'Evidence: glove' }, { who: 'narrator', text: 'Inconclusive. No strike.' }]
    expect(evidenceResult(mansion({ history, last_event: { kind: 'evidence', outcome: 'inconclusive', strikes: 0 } }))[0]!.text)
      .toContain('Inconclusive')
    expect(evidenceResult(mansion({ history, last_event: { kind: 'evidence', outcome: 'irrelevant', strikes: 2 } }))[0]!.text)
      .toBe('Irrelevant: strike 2 of 3.')
    expect(evidenceResult(mansion({ last_event: { kind: 'accusation', outcome: 'wrong' } }))).toEqual([])
  })
  test('the board shows the escape after three strikes and the confirmation question', () => {
    expect(boardContent({ game: mansion({ status: 'lost', strikes: 3, ended_by: 'strikes' }) }).big?.text).toBe('THE KILLER ESCAPED')
    const asking = boardContent({ game: mansion({ status: 'confirming', pending: { question: 'Accuse Bo?' } }) })
    expect(asking.title).toBe('Are you sure?')
    expect(surfaceText(asking)).toContain('Accuse Bo?')
  })
})

describe('Kitchen chalkboard, recipe card and star board', () => {
  const round = { id: 'r', theme: 'Comfort food', status: 'selecting', urgent_seconds: 10, select_seconds: 60 }
  test('the countdown turns urgent in the last ten seconds and says TIME! at zero', () => {
    expect(clockText(65)).toBe('1:05')
    expect(chalkboardContent({ round, order: null, secondsLeft: 30, items: [] }).big?.color).toBeUndefined()
    expect(chalkboardContent({ round, order: null, secondsLeft: 9, items: [] }).big?.color).toBeDefined()
    expect(chalkboardContent({ round, order: null, secondsLeft: 0, items: [] }).big?.text).toBe('TIME!')
  })
  test('an empty round explains itself on the chalkboard', () => {
    const board = chalkboardContent({ round: { ...round, status: 'empty', reason: 'The basket was empty.' }, order: null, secondsLeft: 0, items: [] })
    expect(board.big?.text).toBe('NO DISH')
    expect(surfaceText(board)).toContain('The basket was empty.')
  })
  test('the guide never hides a running timer', () => {
    expect(chalkboardContent({ round, order: null, secondsLeft: 42, items: [], help: true }).tag?.text).toBe('0:42')
  })
  test('stars light up to the server score; the comment waits for the end of the reveal', () => {
    const order = { status: 'served', served: { verdict: { score: 8, comment: 'Bold and bright.' }, recipe: { title: 'Soup' } } }
    const during = starsContent({ order, lit: 3, revealing: true })
    expect(during.stars).toEqual({ lit: 3, total: 10 })
    expect(JSON.stringify(during)).not.toContain('Bold and bright')
    const after = starsContent({ order, lit: 8, revealing: false })
    expect(after.tag?.text).toBe('8/10')
    expect(surfaceText(after).join(' ')).toContain('Bold and bright')
    expect(starsContent({ order: { status: 'refused', reason: 'Contains peanut.' }, lit: 0, revealing: false }).big?.text).toBe('NOT SERVED')
  })
  test('the recipe card lists the basket and allergies while choosing', () => {
    const text = surfaceText(recipeContent({ round, order: null, items: ['egg'], allergies: ['tree_nut'], servings: 3 })).join(' ')
    expect(text).toContain('egg')
    expect(text).toContain('tree nut')
    expect(text).toContain('3 servings')
  })
})

describe('Quiz screen and podiums', () => {
  const profiles = { rookie: { think_ms: 1200, style: 'impulsive' }, professor: { think_ms: 4200, style: 'careful' } }
  const base = { id: 'q', round: 2, rounds: 5, status: 'active', scores: { player: 20, rookie: 10, professor: 30 }, profiles, history: [] }
  test('the suspense beat holds the answer back', () => {
    const game = { ...base, phase: 'ready', history: [{ round: 2, options: ['a', 'b', 'c', 'd'], correct: 2, player_choice: 1, contestants: {} }] }
    const held = screenContent({ game, secondsLeft: 0, wagerSecondsLeft: 0, suspense: true })
    expect(held.big?.text).toBe('And the answer is…')
    expect(JSON.stringify(held)).not.toContain('C: c')
    expect(surfaceText(screenContent({ game, secondsLeft: 0, wagerSecondsLeft: 0, suspense: false })).join(' ')).toContain('C: c')
  })
  test('contestants think for their profile time, then buzz in', () => {
    const game = { ...base, phase: 'asking', question: { question: 'Q?', options: ['a', 'b', 'c', 'd'] } }
    expect(surfaceText(podiumContent({ game, name: 'professor', suspense: false, thinkingMs: 2000 }))).toContain('Thinking…')
    expect(surfaceText(podiumContent({ game, name: 'rookie', suspense: false, thinkingMs: 2000 }))).toContain('Buzzed in!')
  })
  test('bets stay hidden until every bet is locked', () => {
    const hidden = { ...base, phase: 'wager', wager: { max: 20, locked: false, wagers: null } }
    expect(surfaceText(podiumContent({ game: hidden, name: 'rookie', suspense: false, thinkingMs: 0 }))).toContain('Bet hidden')
    const shown = { ...base, phase: 'wager', wager: { max: 20, locked: true, player: 5, wagers: { player: 5, rookie: 10 } } }
    expect(surfaceText(podiumContent({ game: shown, name: 'rookie', suspense: false, thinkingMs: 0 }))).toContain('Bet 10')
  })
  test('a tie at the top makes joint champions', () => {
    expect(championLine({ champions: ['player', 'joker'] })).toBe('Joint champions: You and Joker!')
    expect(championLine({ champions: ['player'] })).toBe('You are the champion!')
  })
})
