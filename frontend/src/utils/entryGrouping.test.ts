import assert from 'node:assert/strict'
import test from 'node:test'

import type { TimeEntry } from '../types.ts'
import { foldAlike } from './entryGrouping.ts'

function entry(id: string, description = 'A', hour = 8): TimeEntry {
  const startedAt = `2026-11-24T${String(hour).padStart(2, '0')}:00:00Z`
  return {
    id,
    workspace_id: 'workspace',
    project_id: 'project',
    task_id: 'task',
    tag_ids: ['tag1', 'tag2'],
    description,
    billable: false,
    started_at: startedAt,
    stopped_at: startedAt.replace(':00:00Z', ':30:00Z'),
    duration_seconds: 1800,
    created_at: startedAt,
    updated_at: startedAt,
  }
}

const ids = (rows: ReturnType<typeof foldAlike>) => rows.map((row) => row.entries.map(({ id }) => id))

test('all matching, consecutive runs (regardless of time gaps), and off', () => {
  const items = [entry('a1', 'A', 16), entry('a2', 'A', 13), entry('b', 'B', 12), entry('a3'), entry('a4', 'A', 7)]
  assert.deepEqual(ids(foldAlike(items, 'all')), [['a1', 'a2', 'a3', 'a4'], ['b']])
  const runs = foldAlike(items, 'consecutive')
  assert.deepEqual(ids(runs), [['a1', 'a2'], ['b'], ['a3', 'a4']])
  assert.equal(new Set(runs.map(({ key }) => key)).size, runs.length)
  assert.deepEqual(ids(foldAlike(items, 'off')), [['a1'], ['a2'], ['b'], ['a3'], ['a4']])
})

test('running entries stay separate and break consecutive runs', () => {
  const items = [entry('a1', 'A', 12), { ...entry('running', 'A', 11), stopped_at: null }, entry('a2')]
  assert.deepEqual(ids(foldAlike(items, 'all')), [['a1', 'a2'], ['running']])
  assert.deepEqual(ids(foldAlike(items, 'consecutive')), [['a1'], ['running'], ['a2']])
})

test('matching uses the project, task, set of tags and billable flag', () => {
  const sample = entry('a')
  const items = [
    sample,
    { ...sample, id: 'same', tag_ids: ['tag2', 'tag1'] },
    { ...sample, id: 'project', project_id: 'other' },
    { ...sample, id: 'task', task_id: null },
    { ...sample, id: 'tag', tag_ids: ['tag1'] },
    { ...sample, id: 'billable', billable: true },
  ]
  assert.deepEqual(ids(foldAlike(items, 'all')), [['a', 'same'], ['project'], ['task'], ['tag'], ['billable']])
})
