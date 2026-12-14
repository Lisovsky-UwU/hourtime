import type { LocationQuery, LocationQueryValue } from 'vue-router'

import type { ReportFilters } from '@/api/reports'

/** A special option in project, task, client and tag filters, never a real id. */
export const NONE = 'none'
export const reportCategories = ['project', 'task', 'client', 'tag', 'member'] as const
export type ReportCategory = (typeof reportCategories)[number]

export interface FilterSelection {
  include: string[]
  exclude: string[]
}

export function optionState(selection: FilterSelection, id: string) {
  if (selection.exclude.includes(id)) return 'excluded'
  if (selection.include.includes(id)) return 'included'
  return 'neutral'
}

export function cycleOption(selection: FilterSelection, id: string): FilterSelection {
  const state = optionState(selection, id)
  const include = selection.include.filter((value) => value !== id)
  const exclude = selection.exclude.filter((value) => value !== id)
  if (state === 'neutral') include.push(id)
  if (state === 'included') exclude.push(id)
  return { include, exclude }
}

function list(value: LocationQueryValue | LocationQueryValue[] | undefined): string[] {
  const items = Array.isArray(value) ? value : [value]
  return [...new Set(items.filter((item): item is string => typeof item === 'string' && item !== ''))]
}

export function readSelection(query: LocationQuery, category: ReportCategory): FilterSelection {
  return { include: list(query[category]), exclude: list(query[`exclude_${category}`]) }
}

export function selectionQuery(category: ReportCategory, selection: FilterSelection) {
  return { [category]: selection.include, [`exclude_${category}`]: selection.exclude }
}

/** Split the NONE marker from the ids, for include and exclude alike. */
function split(items: string[]): [string[] | undefined, true | undefined] {
  const ids = items.filter((item) => item !== NONE)
  return [ids.length ? ids : undefined, items.includes(NONE) || undefined]
}

export function categoryFilters(selections: Record<ReportCategory, FilterSelection>): ReportFilters {
  const [project_ids, without_project] = split(selections.project.include)
  const [exclude_project_ids, exclude_without_project] = split(selections.project.exclude)
  const [task_ids, without_task] = split(selections.task.include)
  const [exclude_task_ids, exclude_without_task] = split(selections.task.exclude)
  const [client_ids, without_client] = split(selections.client.include)
  const [exclude_client_ids, exclude_without_client] = split(selections.client.exclude)
  const [tag_ids, without_tags] = split(selections.tag.include)
  const [exclude_tag_ids, exclude_without_tags] = split(selections.tag.exclude)
  const { include, exclude } = selections.member
  return {
    project_ids,
    without_project,
    exclude_project_ids,
    exclude_without_project,
    task_ids,
    without_task,
    exclude_task_ids,
    exclude_without_task,
    client_ids,
    without_client,
    exclude_client_ids,
    exclude_without_client,
    tag_ids,
    without_tags,
    exclude_tag_ids,
    exclude_without_tags,
    user_ids: include.length ? include : undefined,
    exclude_user_ids: exclude.length ? exclude : undefined,
  }
}
