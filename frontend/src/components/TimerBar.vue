<script setup lang="ts">
import { nextTick, onUnmounted, ref, useId, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import AppIcon from '@/components/AppIcon.vue'
import BillableToggle from '@/components/BillableToggle.vue'
import DescriptionInput from '@/components/DescriptionInput.vue'
import ProjectTaskPicker from '@/components/ProjectTaskPicker.vue'
import TagPicker from '@/components/TagPicker.vue'
import TimeField from '@/components/TimeField.vue'
import { toast } from '@/components/ui/toast'
import { useAsyncAction } from '@/composables/useApiError'
import { useDuration } from '@/composables/useDuration'
import { useHotkeys } from '@/composables/useHotkeys'
import { useEntriesStore } from '@/stores/entries'
import { useProjectsStore } from '@/stores/projects'
import { useTasksStore } from '@/stores/tasks'
import { useTimerStore } from '@/stores/timer'
import type { TimeEntrySuggestion } from '@/types'
import { serverNow, serverNowIso } from '@/utils/serverTime'
import type { TimeOfDay } from '@/utils/timeOfDay'
import { combine, toDateInput, toTimeOfDay } from '@/utils/timeOfDay'

const props = defineProps<{ desktopOnly?: boolean }>()
const phone = window.matchMedia('(width < 768px)')
const detailsId = useId()
const expanded = ref(false)
const { t } = useI18n()
const timer = useTimerStore()
const showDuration = useDuration()
// Every timer write returns the saved entry, so the list is folded in directly
// rather than refetched.
const entries = useEntriesStore()
const projects = useProjectsStore()
const tasks = useTasksStore()
const { busy, error, run } = useAsyncAction()

// The bar is sticky and sits on top of the list; a banner inside it would push
// the list around, so failures go to a toast.
watch(error, (message) => {
  if (message) toast.error(message)
})

const description = ref('')
const projectId = ref<string | null>(null)
const taskId = ref<string | null>(null)
const tagIds = ref<string[]>([])
const billable = ref(false)
const startTime = ref<TimeOfDay>(toTimeOfDay(serverNowIso()))
const startControl = ref<HTMLElement | null>(null)
const startPinned = ref(false)

const clock = window.setInterval(() => {
  // The field only commits on blur; a tick must not overwrite the text in progress.
  if (!timer.isRunning && !startPinned.value && !startControl.value?.matches(':focus-within')) {
    startTime.value = toTimeOfDay(serverNowIso())
  }
}, 1000)
onUnmounted(() => window.clearInterval(clock))

// The server owns the running entry: whenever it is replaced — start, stop, or
// a resync from another device — mirror it into the fields.
function mirror() {
  const entry = timer.entry
  description.value = entry?.description ?? ''
  projectId.value = entry?.project_id ?? null
  taskId.value = entry?.task_id ?? null
  // Tags picked while idle wait for the next start; a stopped timer clears them.
  tagIds.value = entry?.tag_ids ?? []
  billable.value = entry?.billable ?? false
  startTime.value = toTimeOfDay(entry?.started_at ?? serverNowIso())
  startPinned.value = false
}

watch(() => timer.entry, mirror, { immediate: true })

/** The instant a fresh timer should start from, given only a time of day. */
function resolveStart(): string | null {
  const iso = combine(toDateInput(serverNowIso()), startTime.value)
  if (!iso) return null
  // A time later than now means yesterday — you cannot start in the future.
  const at = Date.parse(iso)
  return at > serverNow() ? new Date(at - 24 * 60 * 60 * 1000).toISOString() : iso
}

async function toggle() {
  if (timer.isRunning) {
    await run(async () => {
      const stopped = await timer.stop()
      if (stopped) entries.upsert(stopped)
    })
    return
  }

  const startedAt = startPinned.value ? resolveStart() : null
  await run(async () => {
    const started = await timer.start({
      description: description.value,
      project_id: projectId.value,
      task_id: chosenTask(),
      tag_ids: tagIds.value,
      billable: billable.value,
      ...(startedAt ? { started_at: startedAt } : {}),
    })
    entries.upsert(started)
  })
}

/**
 * The task worth tracking: an id the store does not know yet may still be valid
 * (just picked from a suggestion), so only a known mismatch is dropped.
 */
function chosenTask(): string | null {
  const task = tasks.find(taskId.value)
  if (task && (task.completed || task.project_id !== projectId.value)) return null
  return taskId.value
}

async function amend(patch: Parameters<typeof timer.amend>[0]) {
  await run(async () => {
    const updated = await timer.amend(patch)
    if (updated) entries.upsert(updated)
  })
  // The server refused the change: snap the fields back to what it holds.
  // The error itself stays for the toast watcher above.
  if (error.value) mirror()
}

function commitDescription() {
  if (!timer.entry || timer.entry.description === description.value) return
  void amend({ description: description.value })
}

// An idle project brings its billable default, as the server does for a running
// entry when its project changes.
watch(projectId, (value) => {
  if (timer.entry) return
  billable.value = projects.find(value)?.billable ?? false
})

// The picker changes the project and its task together, so they go in one
// request: a new project never meets the old task, even for a moment.
watch([projectId, taskId], ([nextProject, nextTask]) => {
  const running = timer.entry
  if (!running) return
  if (nextProject === running.project_id && nextTask === running.task_id) return
  void amend({ project_id: nextProject, task_id: nextTask })
})

watch(billable, (value) => {
  if (!timer.entry || timer.entry.billable === value) return
  void amend({ billable: value })
})

watch(tagIds, (value) => {
  if (!timer.entry || sameSet(timer.entry.tag_ids, value)) return
  void amend({ tag_ids: value })
})

function sameSet(a: readonly string[], b: readonly string[]): boolean {
  return a.length === b.length && a.every((id) => b.includes(id))
}

function pickSuggestion(suggestion: TimeEntrySuggestion) {
  // Archived since the list was fetched: assigning it would be rejected.
  const project = projects.find(suggestion.project_id)
  const nextProject = project?.archived ? null : suggestion.project_id
  // The task goes with its project; a completed one cannot be assigned again.
  const task = tasks.find(suggestion.task_id)
  const nextTask = nextProject && !task?.completed ? suggestion.task_id : null
  if (timer.entry) {
    // One request for all three; the fields follow once the saved entry comes back.
    void amend({ description: suggestion.description, project_id: nextProject, task_id: nextTask })
    return
  }
  description.value = suggestion.description
  projectId.value = nextProject
  taskId.value = nextTask
}

const descriptionField = ref<InstanceType<typeof DescriptionInput> | null>(null)

useHotkeys({
  n: async () => {
    if (phone.matches && props.desktopOnly) return
    expanded.value = true
    await nextTick()
    descriptionField.value?.focus()
  },
  s: () => {
    if (!busy.value && !(phone.matches && props.desktopOnly)) void toggle()
  },
})

async function toggleDetails(event: MouseEvent) {
  expanded.value = !expanded.value
  if (expanded.value && event.detail === 0) {
    await nextTick()
    descriptionField.value?.focus()
  }
}

let touchStart: number | undefined

function swipeEnd(event: TouchEvent) {
  const end = event.changedTouches[0]?.clientY
  const start = touchStart
  touchStart = undefined
  if (start === undefined || end === undefined || Math.abs(end - start) < 30) return
  // A swipe must not also generate a click on the disclosure button.
  event.preventDefault()
  expanded.value = end < start
}

function commitStart() {
  const running = timer.entry
  if (!running) {
    // Nothing to save yet; the value is simply where the next timer begins.
    startPinned.value = true
    return
  }
  const startedAt = combine(toDateInput(running.started_at), startTime.value)
  if (!startedAt || Date.parse(startedAt) === Date.parse(running.started_at)) return
  void amend({ started_at: startedAt })
}
</script>

<template>
  <section
    class="timer-bar"
    :data-running="timer.isRunning ? '' : undefined"
    :data-desktop-only="desktopOnly ? '' : undefined"
    :data-expanded="expanded ? '' : undefined"
  >
    <div :id="detailsId" class="details">
      <DescriptionInput
        ref="descriptionField"
        v-model="description"
        class="description"
        :placeholder="t('timer.descriptionPlaceholder')"
        :label="t('timer.descriptionPlaceholder')"
        @commit="commitDescription"
        @pick="pickSuggestion"
      />
      <span class="project">
        <ProjectTaskPicker v-model:project-id="projectId" v-model:task-id="taskId" />
      </span>

      <span class="tags"><TagPicker v-model="tagIds" /></span>

      <span class="billable"><BillableToggle v-model="billable" /></span>

      <span ref="startControl" class="start">
        <span class="start-label">{{ t('timer.startTime') }}</span>
        <TimeField v-model="startTime" :aria-label="t('timer.startTime')" @commit="commitStart" />
      </span>
    </div>

    <div class="summary">
      <button
        type="button"
        class="disclosure"
        :aria-controls="detailsId"
        :aria-expanded="expanded"
        :aria-label="t('timer.details')"
        @click="toggleDetails"
        @touchstart.passive="touchStart = $event.touches[0]?.clientY"
        @touchcancel="touchStart = undefined"
        @touchend="swipeEnd"
      >
        <AppIcon :name="expanded ? 'chevron-down' : 'chevron-up'" :size="16" />
        <span>{{ (!expanded && description.trim()) || t('timer.details') }}</span>
      </button>
      <span class="clock num" role="timer">
        {{ showDuration(timer.elapsed) }}
      </span>

      <button
        type="button"
        class="action"
        :disabled="busy"
        :aria-label="timer.isRunning ? t('timer.stop') : t('timer.start')"
        :title="`${timer.isRunning ? t('timer.stop') : t('timer.start')} (S)`"
        aria-keyshortcuts="S"
        @click="toggle"
      >
        <AppIcon :name="timer.isRunning ? 'stop' : 'play'" :size="20" />
      </button>
    </div>
  </section>
</template>

<style scoped>
.timer-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 10px 10px 14px;
  border: 1px solid var(--border);
  border-radius: var(--radius-sheet);
  background: var(--surface);
  transition: border-color var(--dur) var(--ease);
}

.timer-bar[data-running] {
  border-color: color-mix(in srgb, var(--live) 45%, var(--border));
}

.description {
  /* Basis 0: the textarea is width 100%, and an auto basis would squeeze the
     controls instead of taking what is left after them. */
  flex: 1 1 0;
  min-width: 0;
  font-size: var(--text-md);
}

.details,
.summary {
  display: contents;
}

.disclosure {
  display: none;
}

/* Gives way first when space runs out; the name ends in an ellipsis. */
.project {
  display: flex;
  flex: 0 1 auto;
  min-width: 0;
  max-width: 360px;
}

.tags,
.billable {
  display: flex;
  flex: 0 0 auto;
}

.start {
  display: flex;
  align-items: center;
  gap: 2px;
  color: var(--text-muted);
  white-space: nowrap;
}

.start-label {
  font-size: var(--text-xs);
}

.clock {
  min-width: 5.2ch;
  padding: 0 6px;
  font-size: var(--text-clock);
  font-weight: 600;
  line-height: 1;
  letter-spacing: -0.02em;
  text-align: right;
  color: var(--text-muted);
  transition: color var(--dur) var(--ease);
}

.timer-bar[data-running] .clock {
  color: var(--text);
}

.action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  width: 52px;
  height: 52px;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: var(--accent);
  color: var(--accent-contrast);
  cursor: pointer;
  transition:
    background-color var(--dur) var(--ease),
    scale var(--dur) var(--ease);
}

.action:hover:not(:disabled) {
  background: var(--accent-hover);
}

.action:active:not(:disabled) {
  scale: 0.95;
}

.timer-bar[data-running] .action {
  background: var(--live);
  color: var(--live-contrast);
}

.timer-bar[data-running] .action:hover:not(:disabled) {
  background: color-mix(in srgb, var(--live) 88%, var(--text));
}

.action:disabled {
  opacity: 0.6;
  cursor: progress;
}

@media (768px <= width < 1000px) {
  .timer-bar {
    flex-wrap: wrap;
    gap: 6px 8px;
  }

  .description {
    flex-basis: 100%;
  }

  .project {
    flex: 1 1 0;
    max-width: none;
  }

  .clock {
    font-size: var(--text-xl);
  }
}

@media (width < 768px) {
  .timer-bar[data-desktop-only] {
    display: none;
  }

  .timer-bar {
    position: fixed;
    z-index: 15;
    inset: auto 0 0;
    display: block;
    padding: 8px 12px calc(8px + env(safe-area-inset-bottom));
    border-width: 1px 0 0;
    border-radius: var(--radius-sheet) var(--radius-sheet) 0 0;
    box-shadow: var(--shadow-float);
  }

  .timer-bar[data-running] {
    border-top: 2px solid var(--live);
    background: color-mix(in srgb, var(--live) 6%, var(--surface));
    padding-top: 7px;
  }

  .details {
    display: none;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
    padding-bottom: 8px;
    margin-bottom: 6px;
    border-bottom: 1px solid var(--border);
  }

  .timer-bar[data-expanded] .details {
    display: flex;
  }

  .description {
    flex-basis: 100%;
  }

  /* The suggestion list has room above the dock, not below the field. */
  .description :deep(.suggestions) {
    inset: auto 0 calc(100% + 6px);
    max-height: min(320px, 30dvh);
  }

  .project {
    flex: 1 1 0;
    max-width: none;
  }

  .start-label {
    display: none;
  }

  .summary {
    display: flex;
    align-items: center;
    gap: 8px;
  }

  .disclosure {
    display: flex;
    align-items: center;
    flex: 1 1 auto;
    gap: 6px;
    min-width: 0;
    min-height: 44px;
    padding: 0 4px;
    border: 0;
    background: none;
    color: var(--text-muted);
    font: inherit;
    text-align: left;
    cursor: pointer;
    touch-action: none;
    user-select: none;
    -webkit-tap-highlight-color: transparent;
  }

  .disclosure svg {
    flex: 0 0 auto;
  }

  .disclosure span {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .clock {
    flex-shrink: 0;
    padding: 0;
    font-size: var(--text-xl);
  }

  .action {
    width: 44px;
    height: 44px;
  }
}
</style>
