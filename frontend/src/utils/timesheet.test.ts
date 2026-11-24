// Run with `npm test` (Node's own runner; Node strips the types).
import assert from 'node:assert/strict'
import { test } from 'node:test'

import { newCellEntry, parseDuration, planCellChange, timesheetRow } from './timesheet.ts'

test('task rows separate task IDs and keep entries without a task apart by project', () => {
  const row = (projectId: string | null, taskId: string | null, description = '') =>
    timesheetRow('task', projectId, taskId, description)
  const keys = [
    row('p1', 't1').key,
    row('p1', 't2').key,
    row('p1', null).key,
    row('p2', null).key,
    row(null, null).key,
  ]
  assert.equal(new Set(keys).size, keys.length)
  assert.deepEqual(row('p1', 't1', 'another description'), row('p1', 't1'))
})

test('project, description and client rows do not split mixed tasks', () => {
  for (const group of ['project', 'description', 'client'] as const) {
    const row = (taskId: string | null) => timesheetRow(group, 'p1', taskId, 'same work', 'c1')
    assert.deepEqual(row('t1'), row('t2'))
    assert.deepEqual(row('t1'), row(null))
    assert.equal(row('t1').taskId, null)
  }
  assert.notEqual(
    timesheetRow('description', 'p1', 't1', 'first').key,
    timesheetRow('description', 'p1', 't1', 'second').key,
  )
})

test('new time gets the row task only when grouped by task', () => {
  const started_at = '2026-10-12T09:00:00.000Z'
  const stopped_at = '2026-10-12T10:00:00.000Z'
  const [change] = planCellChange([], 3600, {
    dayStart: Date.parse('2026-10-12T00:00:00Z'),
    dayEnd: Date.parse('2026-10-13T00:00:00Z'),
    lastEnd: null,
    now: Date.parse('2026-10-13T00:00:00Z'),
  }) ?? []
  assert.ok(change?.kind === 'create')
  for (const [group, task, expectedTask, description] of [
    ['task', 't1', 't1', ''],
    ['task', null, null, ''],
    ['project', 't1', null, ''],
    ['description', 't1', null, 'work'],
  ] as const) {
    const row = timesheetRow(group, 'p1', task, 'work')
    assert.deepEqual(newCellEntry(row, change), {
      started_at,
      stopped_at,
      project_id: 'p1',
      task_id: expectedTask,
      description,
    })
  }
})

test('parseDuration', () => {
  assert.equal(parseDuration(''), 0)
  assert.equal(parseDuration('1:30'), 5400)
  assert.equal(parseDuration('1:30:15'), 5415)
  assert.equal(parseDuration('1,5'), 5400)
  assert.equal(parseDuration('2'), 7200)
  assert.equal(parseDuration('0:75'), null)
  assert.equal(parseDuration('25'), null)
  assert.equal(parseDuration('abc'), null)
})

test('planCellChange', () => {
  const H = 3_600_000
  const day0 = Date.parse('2026-10-12T00:00:00Z')
  const iso = (ms: number) => new Date(ms).toISOString()
  const e = (id: string, from: number, to: number) => ({
    id,
    started_at: iso(day0 + from * H),
    stopped_at: iso(day0 + to * H),
  })
  const far = day0 + 100 * H

  // empty day -> 09:00
  assert.deepEqual(
    planCellChange([], 2 * 3600, {
      dayStart: day0,
      dayEnd: day0 + 24 * H,
      lastEnd: null,
      now: far,
    }),
    [{ kind: 'create', startedAt: day0 + 9 * H, stoppedAt: day0 + 11 * H }],
  )
  // after last end
  assert.deepEqual(
    planCellChange([e('a', 9, 10)], 3 * 3600, {
      dayStart: day0,
      dayEnd: day0 + 24 * H,
      lastEnd: day0 + 12 * H,
      now: far,
    }),
    [{ kind: 'create', startedAt: day0 + 12 * H, stoppedAt: day0 + 14 * H }],
  )
  // would end in future -> ends now
  assert.deepEqual(
    planCellChange([], 3600, {
      dayStart: day0,
      dayEnd: day0 + 24 * H,
      lastEnd: day0 + 9 * H,
      now: day0 + 9.5 * H,
    }),
    [{ kind: 'create', startedAt: day0 + 8.5 * H, stoppedAt: day0 + 9.5 * H }],
  )
  // last entry ran past midnight -> ends at midnight
  assert.deepEqual(
    planCellChange([], 3600, {
      dayStart: day0,
      dayEnd: day0 + 24 * H,
      lastEnd: day0 + 25 * H,
      now: far,
    }),
    [{ kind: 'create', startedAt: day0 + 23 * H, stoppedAt: day0 + 24 * H }],
  )
  // no room
  assert.equal(
    planCellChange([], 3 * 3600, {
      dayStart: day0,
      dayEnd: day0 + 24 * H,
      lastEnd: null,
      now: day0 + 2 * H,
    }),
    null,
  )
  // unchanged
  assert.deepEqual(
    planCellChange([e('a', 9, 10)], 3600, {
      dayStart: day0,
      dayEnd: day0 + 24 * H,
      lastEnd: null,
      now: far,
    }),
    [],
  )
  // shorten latest
  assert.deepEqual(
    planCellChange([e('a', 9, 10), e('b', 11, 13)], 2 * 3600, {
      dayStart: day0,
      dayEnd: day0 + 24 * H,
      lastEnd: null,
      now: far,
    }),
    [{ kind: 'shorten', id: 'b', stoppedAt: day0 + 12 * H }],
  )
  // delete latest + shorten previous
  assert.deepEqual(
    planCellChange([e('b', 11, 12), e('a', 9, 11)], 1800, {
      dayStart: day0,
      dayEnd: day0 + 24 * H,
      lastEnd: null,
      now: far,
    }),
    [
      { kind: 'delete', id: 'b' },
      { kind: 'shorten', id: 'a', stoppedAt: day0 + 9.5 * H },
    ],
  )
  // exact delete
  assert.deepEqual(
    planCellChange([e('a', 9, 10), e('b', 11, 12)], 3600, {
      dayStart: day0,
      dayEnd: day0 + 24 * H,
      lastEnd: null,
      now: far,
    }),
    [{ kind: 'delete', id: 'b' }],
  )
  // zero deletes all
  assert.deepEqual(
    planCellChange([e('a', 9, 10), e('b', 11, 12)], 0, {
      dayStart: day0,
      dayEnd: day0 + 24 * H,
      lastEnd: null,
      now: far,
    }),
    [
      { kind: 'delete', id: 'b' },
      { kind: 'delete', id: 'a' },
    ],
  )
})
