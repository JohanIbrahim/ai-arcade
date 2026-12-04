import { describe, expect, test } from 'vitest'
import { deadlineFrom, remainingSeconds } from '../../app/utils/timing'

describe('quiz countdown', () => {
  test('the deadline comes only from the server figure and the moment the reply arrived', () => {
    expect(deadlineFrom(30, 1000)).toBe(31000)
    expect(deadlineFrom(-5, 1000)).toBe(1000)
    expect(deadlineFrom(undefined, 1000)).toBe(1000)
  })
  test('counts down by elapsed time, rounds up, and stops at 0', () => {
    const deadline = deadlineFrom(30, 0)
    expect(remainingSeconds(deadline, 0)).toBe(30)
    expect(remainingSeconds(deadline, 100)).toBe(30)
    expect(remainingSeconds(deadline, 7100)).toBe(23) // e.g. after a hidden tab: elapsed time still counts
    expect(remainingSeconds(deadline, 30000)).toBe(0)
    expect(remainingSeconds(deadline, 99000)).toBe(0)
    expect(remainingSeconds(0, 5000)).toBe(0)
  })
})
