import { inWorkspace, request } from '@/api/client'
import type { TimeEntry, TimeEntryPage, TimeEntrySuggestion } from '@/types'

export interface ListQuery {
  started_from?: string
  started_to?: string
  project_id?: string
  limit?: number
  offset?: number
}

export interface StartPayload {
  project_id?: string | null
  /** Only with the project's own task: the server rejects any other pair. */
  task_id?: string | null
  tag_ids?: string[]
  description?: string
  /** Omit to follow the project's default. */
  billable?: boolean
  /** Omit to start from the server's now. */
  started_at?: string
}

/**
 * Only the keys present are changed. `project_id: null` detaches the project,
 * which is why the type allows null explicitly.
 */
export interface EntryPatch {
  project_id?: string | null
  /**
   * A new project clears the task unless this arrives in the same patch, so
   * both fields are sent together when the project changes.
   */
  task_id?: string | null
  /** The whole new set; `[]` removes every tag. */
  tag_ids?: string[]
  description?: string
  /** Sent alongside a new project, wins over that project's default. */
  billable?: boolean
  started_at?: string
  stopped_at?: string
}

export function list(query: ListQuery = {}): Promise<TimeEntryPage> {
  return request<TimeEntryPage>(inWorkspace('/time-entries'), { query: { ...query } })
}

/** Past descriptions containing `q`, newest first; archived projects are left out. */
export function suggestions(q: string, limit = 8): Promise<TimeEntrySuggestion[]> {
  return request<TimeEntrySuggestion[]>(inWorkspace('/time-entries/suggestions'), {
    query: { q, limit },
  })
}

export function current(): Promise<TimeEntry | null> {
  return request<TimeEntry | null>('/me/time-entries/current')
}

export function start(payload: StartPayload = {}): Promise<TimeEntry> {
  return request<TimeEntry>(inWorkspace('/time-entries/start'), { method: 'POST', body: payload })
}

export function stop(id: string, stoppedAt?: string): Promise<TimeEntry> {
  return request<TimeEntry>(`/me/time-entries/${id}/stop`, {
    method: 'POST',
    body: stoppedAt ? { stopped_at: stoppedAt } : {},
  })
}

export function create(payload: {
  started_at: string
  stopped_at: string
  project_id?: string | null
  task_id?: string | null
  tag_ids?: string[]
  description?: string
  billable?: boolean
}): Promise<TimeEntry> {
  return request<TimeEntry>(inWorkspace('/time-entries'), { method: 'POST', body: payload })
}

/** `workspaceId` for an entry outside the open workspace: the running timer may be one. */
export function update(id: string, patch: EntryPatch, workspaceId?: string): Promise<TimeEntry> {
  const path = workspaceId
    ? `/workspaces/${workspaceId}/time-entries/${id}`
    : inWorkspace(`/time-entries/${id}`)
  return request<TimeEntry>(path, { method: 'PATCH', body: patch })
}

export type SplitPartPatch = Pick<
  EntryPatch, 'description' | 'project_id' | 'task_id' | 'tag_ids'
>

export function split(
  entry: TimeEntry,
  offsetsSeconds: number[],
  parts: SplitPartPatch[],
): Promise<TimeEntry[]> {
  return request<TimeEntry[]>(`/workspaces/${entry.workspace_id}/time-entries/${entry.id}/split`, {
    method: 'POST',
    body: {
      started_at: entry.started_at,
      stopped_at: entry.stopped_at,
      offsets_seconds: offsetsSeconds,
      parts,
    },
  })
}

export function remove(id: string): Promise<void> {
  return request<void>(inWorkspace(`/time-entries/${id}`), { method: 'DELETE' })
}
