import assert from 'node:assert/strict'
import test from 'node:test'

import {
  categoryFilters,
  cycleOption,
  NONE,
  optionState,
  readSelection,
  selectionQuery,
} from './reportFilters.ts'

test('categorical options cycle independently, including Without', () => {
  const neutral = { include: ['work'], exclude: ['personal'] }
  const included = cycleOption(neutral, NONE)
  const excluded = cycleOption(included, NONE)
  assert.equal(optionState(neutral, NONE), 'neutral')
  assert.equal(optionState(included, NONE), 'included')
  assert.equal(optionState(excluded, NONE), 'excluded')
  assert.deepEqual(included, { include: ['work', NONE], exclude: ['personal'] })
  assert.deepEqual(excluded, { include: ['work'], exclude: ['personal', NONE] })
  assert.deepEqual(cycleOption(excluded, NONE), neutral)
})

test('legacy URL keys still include, and exclusion keys round-trip independently', () => {
  assert.deepEqual(readSelection({ project: ['work', NONE] }, 'project'), {
    include: ['work', NONE], exclude: [],
  })
  const selection = { include: ['work'], exclude: ['work', NONE] }
  const query = selectionQuery('project', selection)
  assert.deepEqual(query, { project: ['work'], exclude_project: ['work', NONE] })
  assert.deepEqual(readSelection(query, 'project'), selection)
})

test('all categorical selections map to API IDs and separate missing-value flags', () => {
  const filters = categoryFilters({
    project: { include: ['p', NONE], exclude: ['p2'] },
    task: { include: [], exclude: [NONE] },
    client: { include: [], exclude: ['c', NONE] },
    tag: { include: [NONE], exclude: ['t', NONE] },
    member: { include: ['u'], exclude: ['v'] },
  })
  assert.deepEqual(Object.fromEntries(Object.entries(filters).filter(([, value]) => value !== undefined)), {
    project_ids: ['p'],
    without_project: true,
    exclude_project_ids: ['p2'],
    exclude_without_task: true,
    exclude_client_ids: ['c'],
    exclude_without_client: true,
    without_tags: true,
    exclude_tag_ids: ['t'],
    exclude_without_tags: true,
    user_ids: ['u'],
    exclude_user_ids: ['v'],
  })
})
