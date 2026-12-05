// What the kitchen's chalkboard, recipe card and the judge's star board say (Decision 129). Pure functions of the
// public round and order views (the API's JSON) and local choices, so they are testable and never decide anything:
// the score, pass or refuse and allergies all come from the service.
import { HELP } from './help'
import { INK, type SurfaceContent, type SurfaceLine } from './surfaces'

export const clockText = (seconds: number) => `${Math.floor(seconds / 60)}:${String(Math.max(0, seconds) % 60).padStart(2, '0')}`
const STAGE: Record<string, string> = { queued: 'The crew is getting ready', inspecting: 'Checking your ingredients',
  cooking: 'The chef is cooking', judging: 'The judge is tasting' }

export interface ChalkInput {
  round: any
  order: any
  secondsLeft: number
  items: string[]
  message?: string
  notice?: SurfaceLine | null
  help?: boolean
  controls?: boolean
}

export function chalkboardContent(input: ChalkInput): SurfaceContent {
  const { round, order } = input
  const lines: (string | SurfaceLine)[] = []
  if (input.notice) lines.push(input.notice)
  if (input.message) lines.push({ text: input.message, color: INK.gold, bold: true })
  const reserve = input.controls ? 0.24 : 0
  if (input.help) {
    // The guide never hides a running timer: it stays in the corner.
    const tag = round?.status === 'selecting' ? { text: clockText(input.secondsLeft), color: INK.gold } : undefined
    return { title: 'How to play', tag, lines: [...lines, ...HELP.kitchen.map(t => ({ text: `• ${t}`, size: 0.8 }))], reserve }
  }
  if (!round) return { title: 'Fridge Wars', lines: [...lines, 'Opening the kitchen…'] }
  const title = `Theme: ${round.theme}`
  if (round.status === 'waiting') {
    return { title, big: { text: clockText(round.select_seconds ?? 60) }, reserve,
      lines: [...lines, { text: 'Get ready: the timer starts as soon as the kitchen is ready.', center: true }] }
  }
  if (round.status === 'selecting') {
    const urgent = input.secondsLeft <= (round.urgent_seconds ?? 10)
    const big = input.secondsLeft > 0 ? clockText(input.secondsLeft) : 'TIME!'
    return { title, big: { text: big, color: urgent ? INK.badLight : undefined }, reserve,
      lines: [...lines,
        { text: input.items.length ? `Basket: ${input.items.join(', ')}` : 'Basket: empty. Open the fridge and pick food.', size: 0.9 },
        { text: 'Serve at the prep counter, or the basket goes to the chef when time is up.', size: 0.8, color: '#d6e6d6' }] }
  }
  if (round.status === 'empty') {
    return { title, big: { text: 'NO DISH', color: INK.badLight }, reserve,
      lines: [...lines, { text: round.reason || 'The basket was empty, so nothing was cooked.', center: true },
        { text: 'Start a new round to try again.', center: true, size: 0.85 }] }
  }
  // submitted: follow the real job
  if (!order) return { title, big: { text: 'SENT' }, lines: [...lines, { text: 'The order is on its way to the crew.', center: true }] }
  if (order.status === 'served') {
    return { title, big: { text: 'SERVED', color: INK.goodLight }, reserve,
      lines: [...lines, { text: order.served?.recipe?.title ?? '', center: true }, { text: 'See the star board and the recipe card.', center: true, size: 0.8 }] }
  }
  if (order.status === 'refused' || order.status === 'failed') {
    return { title, big: { text: order.status === 'refused' ? 'NOT SERVED' : 'FAILED', color: INK.badLight }, reserve,
      lines: [...lines, { text: order.reason || '', center: true }] }
  }
  const sent = round.submitted_by === 'timer' ? 'Time! The basket went to the chef.' : 'Order sent from the counter.'
  return { title, big: { text: order.stage === 'judging' ? 'TASTING' : 'COOKING' },
    lines: [...lines, { text: sent, center: true, size: 0.85 },
      { text: `${STAGE[order.stage] ?? 'Working'}${order.attempt > 1 ? ` · attempt ${order.attempt}` : ''}`, center: true }] }
}

export interface RecipeInput { round: any, order: any, items: string[], allergies: string[], servings: number, page?: number, controls?: boolean }

export function recipeContent(input: RecipeInput): SurfaceContent {
  const { order } = input
  const reserve = input.controls ? 0.3 : 0
  const served = order?.status === 'served' ? order.served : null
  if (served) {
    const lines: (string | SurfaceLine)[] = [{ text: 'Ingredients', bold: true }]
    for (const item of served.recipe?.ingredients ?? []) lines.push({ text: `• ${item}`, size: 0.85 })
    lines.push({ text: 'Steps', bold: true, gap: 0.5 })
    ;(served.recipe?.steps ?? []).forEach((step: string, i: number) => lines.push({ text: `${i + 1}. ${step}`, size: 0.85 }))
    if (served.nutrition) lines.push({ text: `${served.nutrition.calories_per_serving} kcal per serving. ${served.nutrition.tip ?? ''}`, size: 0.8, gap: 0.5 })
    lines.push(...attempts(order))
    return { title: served.recipe?.title ?? 'Recipe', tag: { text: `${order.request?.servings ?? ''} servings` }, lines, reserve, page: input.page }
  }
  if (order && ['refused', 'failed'].includes(order.status)) {
    return { title: order.status === 'refused' ? 'Not served' : 'The order failed', reserve, page: input.page,
      lines: [{ text: order.reason ?? '', color: INK.bad }, { text: `Asked for: ${(order.request?.ingredients ?? []).join(', ')}`, size: 0.85, gap: 0.5 },
        ...attempts(order)] }
  }
  const lines: (string | SurfaceLine)[] = []
  if (input.round?.theme) lines.push({ text: `Theme: ${input.round.theme}`, bold: true })
  lines.push({ text: 'In the basket', bold: true, gap: 0.4 })
  if (input.items.length) input.items.forEach(item => lines.push({ text: `• ${item}`, size: 0.9 }))
  else lines.push({ text: 'Nothing yet: pick food at the fridge or add it below.', size: 0.85 })
  lines.push({ text: `Allergies: ${input.allergies.length ? input.allergies.map(a => a.replace('_', ' ')).join(', ') : 'none'}`, gap: 0.5, size: 0.9 })
  lines.push({ text: 'Allergies always win over the theme.', size: 0.78, color: '#3f4750' })
  if (order) lines.push({ text: 'The order is cooking.', color: INK.warn, gap: 0.5 })
  return { title: 'Recipe card', tag: { text: `${input.servings} servings` }, lines, reserve, page: input.page }
}

function attempts(order: any): SurfaceLine[] {
  const rounds = order?.rounds ?? []
  if (rounds.length < 2) return []
  return [{ text: 'Attempts', bold: true, gap: 0.5 }, ...rounds.map((r: any) => ({ size: 0.8,
    text: `${r.attempt}. ${r.recipe?.title ?? ''}: ${r.allergy?.length ? `refused, contains ${r.allergy.join(', ')}` : `${r.verdict?.score ?? '–'}/10`}` }))]
}

export interface StarsInput { order: any, round?: any, lit: number, revealing: boolean, controls?: boolean }

export function starsContent(input: StarsInput): SurfaceContent {
  const { order } = input
  const reserve = input.controls ? 0.24 : 0
  const theme = input.round?.theme ?? order?.request?.theme
  if (order?.status === 'served') {
    const verdict = order.served?.verdict ?? {}
    const lines: (string | SurfaceLine)[] = []
    if (!input.revealing) {
      lines.push({ text: `“${verdict.comment ?? ''}”`, center: true, size: 0.7 })
      if (theme) lines.push({ text: `Theme: ${theme}`, center: true, size: 0.6, color: '#cdd3e6' })
    } else lines.push({ text: 'The judge is counting…', center: true })
    return { title: 'The judge', tag: { text: input.revealing ? '' : `${verdict.score}/10`, color: INK.gold },
      stars: { lit: input.lit, total: 10 }, lines, reserve }
  }
  if (order?.status === 'refused' || order?.status === 'failed') {
    return { title: 'The judge', big: { text: 'NOT SERVED', color: INK.badLight }, reserve,
      lines: [{ text: order.reason ?? '', center: true, size: 0.85 }] }
  }
  return { title: 'The judge', stars: { lit: 0, total: 10 }, reserve,
    lines: [{ text: order ? 'Waiting for the dish…' : 'Every dish is scored out of 10. Seven or more is served.', center: true, size: 0.9 }] }
}
