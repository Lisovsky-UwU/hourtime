import assert from 'node:assert/strict'
import { test } from 'node:test'

import { clockInput, splitOffset } from './timeOfDay.ts'

test('split boundaries use local wall time, preserving second offsets from a fractional start', () => {
  const start = new Date(2026, 11, 14, 9, 0, 0, 850).toISOString()
  assert.equal(clockInput(start, false), '09:00:00')
  assert.equal(splitOffset('09:15', start, false), 900)
  assert.equal(splitOffset('09:15:01', start, false), 901)
  assert.equal(splitOffset('091501', start, false), 901)
  assert.equal(splitOffset('9:15:01 AM', start, false), 901)
  assert.equal(splitOffset('', start, false), null)
})

test('split boundaries can name an exact date when an entry crosses midnight', () => {
  const start = new Date(2026, 11, 14, 23, 55).toISOString()
  const cut = new Date(2026, 11, 15, 0, 5, 1).toISOString()
  assert.equal(clockInput(cut, true), '2026-12-15T00:05:01')
  assert.equal(splitOffset(clockInput(cut, true), start, true), 601)
  assert.equal(splitOffset('2026-11-31T00:00:00', start, true), null)
})
