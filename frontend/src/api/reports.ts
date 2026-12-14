import { download, inWorkspace, request } from '@/api/client'
import type { DetailedReport, SummaryReport, WeeklyReport } from '@/types'

export type SummaryGrouping = 'project' | 'client' | 'tag' | 'description' | 'user' | 'task'
export type DetailedSort = 'started_at' | 'duration' | 'description' | 'project' | 'task'

/**
 * Filters shared by every report. A list and its "without" flag are joined by
 * OR: projects A and B plus "without project" keeps all three kinds of entry.
 * Exclusions subtract matches from the resulting set, even without an include list.
 */
export interface ReportFilters {
  /** `YYYY-MM-DD`, both or neither; dates are days in the profile time zone. */
  start_date?: string
  end_date?: string
  project_ids?: string[]
  without_project?: boolean
  task_ids?: string[]
  without_task?: boolean
  client_ids?: string[]
  without_client?: boolean
  tag_ids?: string[]
  without_tags?: boolean
  billable?: boolean
  description?: string
  /** Members to report on; none means everyone. */
  user_ids?: string[]
  exclude_project_ids?: string[]
  exclude_without_project?: boolean
  exclude_task_ids?: string[]
  exclude_without_task?: boolean
  exclude_client_ids?: string[]
  exclude_without_client?: boolean
  exclude_tag_ids?: string[]
  exclude_without_tags?: boolean
  exclude_user_ids?: string[]
}

export function summary(
  filters: ReportFilters,
  groupBy: SummaryGrouping,
  subgroupBy: SummaryGrouping | null,
): Promise<SummaryReport> {
  return request<SummaryReport>(inWorkspace('/reports/summary'), {
    query: { ...filters, group_by: groupBy, subgroup_by: subgroupBy },
  })
}

export function detailed(
  filters: ReportFilters,
  sort: DetailedSort,
  order: 'asc' | 'desc',
  limit: number,
  offset: number,
): Promise<DetailedReport> {
  return request<DetailedReport>(inWorkspace('/reports/detailed'), {
    query: { ...filters, sort, order, limit, offset },
  })
}

export function summaryCsv(
  filters: ReportFilters,
  groupBy: SummaryGrouping,
  subgroupBy: SummaryGrouping | null,
): Promise<void> {
  return download(inWorkspace('/reports/summary.csv'), {
    query: { ...filters, group_by: groupBy, subgroup_by: subgroupBy },
  })
}

/** Every entry the filters let through, not just the loaded pages. */
export function detailedCsv(
  filters: ReportFilters,
  sort: DetailedSort,
  order: 'asc' | 'desc',
): Promise<void> {
  return download(inWorkspace('/reports/detailed.csv'), { query: { ...filters, sort, order } })
}

/** At most 7 days; the caller aligns them to the profile's first day of the week. */
export function weekly(
  filters: ReportFilters,
  groupBy: 'project' | 'client' | 'task',
): Promise<WeeklyReport> {
  return request<WeeklyReport>(inWorkspace('/reports/weekly'), {
    query: { ...filters, group_by: groupBy },
  })
}
