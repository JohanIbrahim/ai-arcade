// The request gate shared by the 3D stage and the HTML panel (app/utils/gate.ts).
import { describe, expect, test } from 'vitest'
import { createGate } from '../../app/utils/gate'

const later = <T>(value: T, ms = 5) => new Promise<T>(resolve => setTimeout(() => resolve(value), ms))

describe('createGate', () => {
  test('a second command while one is pending is refused, not sent', async () => {
    const gate = createGate()
    let sent = 0
    const applied: string[] = []
    const work = () => { sent += 1; return later('game') }
    const [first, second] = await Promise.all([
      gate.run('ask', work, v => applied.push(v)),
      gate.run('ask', work, v => applied.push(v)), // the same click arriving as pointer and keyboard
    ])
    expect([first, second]).toEqual(['done', 'busy'])
    expect(sent).toBe(1)
    expect(applied).toEqual(['game'])
    expect(gate.pending).toBeNull()
  })

  test('reports pending to the page and clears it afterwards', async () => {
    const seen: (string | null)[] = []
    const gate = createGate(value => seen.push(value))
    await gate.run('search', () => later(1), () => {})
    expect(seen).toEqual(['search', null])
  })

  test('a late answer after reset (new game, sign-out, page exit) is dropped', async () => {
    const gate = createGate()
    const applied: string[] = []
    const running = gate.run('ask', () => later('old game', 20), v => applied.push(v))
    gate.reset()
    expect(gate.pending).toBeNull()
    const next = await gate.run('start', () => later('new game'), v => applied.push(v))
    expect(await running).toBe('stale')
    expect(next).toBe('done')
    expect(applied).toEqual(['new game'])
  })

  test('a failure is passed to the caller and frees the gate; nothing is retried', async () => {
    const gate = createGate()
    let calls = 0
    await expect(gate.run('accuse', async () => { calls += 1; throw new Error('503') }, () => {})).rejects.toThrow('503')
    expect(calls).toBe(1)
    expect(gate.pending).toBeNull()
    expect(await gate.run('accuse', () => later('ok'), () => {})).toBe('done')
  })

  test('a failure from an old epoch is reported as stale, not thrown', async () => {
    const gate = createGate()
    const running = gate.run('ask', async () => { await later(0, 10); throw new Error('dropped') }, () => {})
    gate.reset()
    expect(await running).toBe('stale')
  })
})
