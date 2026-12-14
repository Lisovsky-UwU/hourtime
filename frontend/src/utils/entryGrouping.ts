import type { EntryGrouping, TimeEntry } from '@/types'

interface DayRow {
  key: string
  entries: TimeEntry[]
}

function signature(entry: TimeEntry): string {
  return JSON.stringify([
    entry.description,
    entry.project_id,
    entry.task_id,
    [...entry.tag_ids].sort(),
    entry.billable,
  ])
}

/** Fold alike finished entries in one day, already ordered newest first. */
export function foldAlike(items: TimeEntry[], mode: EntryGrouping): DayRow[] {
  const rows: DayRow[] = []
  const bySignature = new Map<string, DayRow>()
  let previousSignature: string | null = null

  for (const entry of items) {
    if (mode === 'off' || entry.stopped_at === null) {
      rows.push({ key: entry.id, entries: [entry] })
      previousSignature = null
      continue
    }

    const alike = signature(entry)
    const existing = mode === 'all'
      ? bySignature.get(alike)
      : alike === previousSignature ? rows.at(-1) : undefined
    if (existing) {
      existing.entries.push(entry)
      // The oldest part keeps its ID on split, so an expanded run stays open.
      if (mode === 'consecutive') existing.key = `run:${entry.id}`
    } else {
      const row = { key: mode === 'all' ? `all:${alike}` : entry.id, entries: [entry] }
      rows.push(row)
      if (mode === 'all') bySignature.set(alike, row)
    }
    previousSignature = alike
  }
  return rows
}
