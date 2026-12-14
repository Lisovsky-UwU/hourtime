<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import type { SplitPartPatch } from '@/api/timeEntries'
import AutoTextarea from '@/components/AutoTextarea.vue'
import ProjectTaskPicker from '@/components/ProjectTaskPicker.vue'
import TagPicker from '@/components/TagPicker.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiDatePicker from '@/components/ui/UiDatePicker.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import UiField from '@/components/ui/UiField.vue'
import UiIconButton from '@/components/ui/UiIconButton.vue'
import UiInput from '@/components/ui/UiInput.vue'
import { useAsyncAction } from '@/composables/useApiError'
import { useEntriesStore } from '@/stores/entries'
import { usePreferencesStore } from '@/stores/preferences'
import type { TimeEntry } from '@/types'
import { formatDuration } from '@/utils/duration'
import { formatTimeOfDay, splitOffset, toDateInput, toTimeOfDay } from '@/utils/timeOfDay'

const props = defineProps<{ entry: TimeEntry }>()
const emit = defineEmits<{ close: []; saved: [TimeEntry[]] }>()
const { t, locale } = useI18n()
const entries = useEntriesStore()
const preferences = usePreferencesStore()
const { busy, error, run } = useAsyncAction()

const original = props.entry
const duration = original.duration_seconds ?? 0
const total = showDuration(duration)
const stop = original.stopped_at ?? original.started_at
const startDate = toDateInput(original.started_at)
const withDate = toDateInput(stop) !== startDate
const maxParts = 101
const startSecond = Math.floor(Date.parse(original.started_at) / 1000)

interface Boundary {
  date: string
  time: string
}

interface DraftPart {
  id: number
  end: Boundary
  description: string
  projectId: string | null
  taskId: string | null
  tagIds: string[]
}

const initial = {
  description: original.description,
  projectId: original.project_id,
  taskId: original.task_id,
  tagIds: original.tag_ids,
}
let nextId = 0
function part(end: Boundary, from = initial): DraftPart {
  return { ...from, id: nextId++, end: { ...end }, tagIds: [...from.tagIds] }
}

function boundaryAt(iso: string): Boundary {
  return {
    date: toDateInput(iso),
    time: formatTimeOfDay(toTimeOfDay(iso), preferences.hourCycle, true),
  }
}

function cutAt(offset: number): Boundary {
  return boundaryAt(new Date((startSecond + offset) * 1000).toISOString())
}

const parts = ref(duration >= 2 ? [part(cutAt(Math.floor(duration / 2))), part(boundaryAt(stop))] : [])
const offsets = computed(() => [
  0,
  ...parts.value.slice(0, -1).map(({ end }) =>
    splitOffset(withDate ? `${end.date}T${end.time}` : end.time, original.started_at, withDate),
  ),
  duration,
])

function stamp(boundary: Boundary | undefined): string {
  if (!boundary?.time || (withDate && !boundary.date)) return '–'
  if (!withDate) return boundary.time
  const date = new Date(`${boundary.date}T00:00:00`)
  return `${new Intl.DateTimeFormat(locale.value).format(date)} · ${boundary.time}`
}
const attempted = ref(false)

function span(index: number): number {
  const start = offsets.value[index]
  const end = offsets.value[index + 1]
  return start != null && end != null && start >= 0 && end <= duration ? end - start : 0
}

function addBoundary(index: number, draft: DraftPart) {
  const start = offsets.value[index]
  const length = span(index)
  if (start == null || length < 2 || parts.value.length >= maxParts) return
  parts.value.splice(index + 1, 0, part(draft.end, draft))
  draft.end = cutAt(start + Math.floor(length / 2))
  error.value = null
}

function removeBoundary(index: number, draft: DraftPart) {
  const next = parts.value[index + 1]
  if (!next) return
  draft.end = next.end
  parts.value.splice(index + 1, 1)
  error.value = null
}

function showDuration(seconds: number): string {
  return formatDuration(seconds, 'improved', locale.value)
}

function patch(draft: DraftPart): SplitPartPatch {
  const changed: SplitPartPatch = {}
  if (draft.description !== initial.description) changed.description = draft.description
  if (draft.projectId !== initial.projectId) changed.project_id = draft.projectId
  if (draft.taskId !== initial.taskId) changed.task_id = draft.taskId
  if (draft.tagIds.length !== initial.tagIds.length || draft.tagIds.some((id) => !initial.tagIds.includes(id))) {
    changed.tag_ids = draft.tagIds
  }
  return changed
}

const hasInvalidTime = computed(() => parts.value.some((_, index) => span(index) < 1))

function close() {
  if (!busy.value) emit('close')
}

async function submit() {
  if (busy.value || parts.value.length < 2) return
  attempted.value = true
  error.value = null
  if (hasInvalidTime.value) return
  const cuts = offsets.value.slice(1, -1).filter((value): value is number => value !== null)
  const saved = await run(() => entries.split(original, cuts, parts.value.map(patch)))
  if (saved) emit('saved', saved)
}
</script>

<template>
  <UiDialog
    :open="true"
    :title="t('entrySplit.title')"
    :description="t(duration < 2 ? 'entrySplit.tooShort' : 'entrySplit.hint', { total })"
    content-class="split-entry-dialog"
    @update:open="close"
  >
    <fieldset
      v-for="(draft, index) in parts"
      :key="draft.id"
      class="part"
      :aria-label="t('entrySplit.part', { number: index + 1 })"
      :disabled="busy"
    >
      <div class="part-head">
        <h3>{{ t('entrySplit.part', { number: index + 1 }) }}</h3>
        <span v-if="span(index) > 0" class="duration num">{{ showDuration(span(index)) }}</span>
      </div>

      <div class="time-grid" :data-with-date="withDate ? '' : undefined">
        <UiField :label="t('entries.edit.startedAt')" group>
          <span class="time-value num">{{ stamp(index ? parts[index - 1]?.end : boundaryAt(original.started_at)) }}</span>
        </UiField>
        <UiField v-if="index === parts.length - 1" :label="t('entries.edit.stoppedAt')" group>
          <span class="time-value num">{{ stamp(draft.end) }}</span>
        </UiField>
        <UiField v-else :label="t('entrySplit.boundary')" :group="withDate">
          <div class="boundary">
            <UiDatePicker
              v-if="withDate"
              v-model="draft.end.date"
              :label="t('entries.edit.date')"
              :min="startDate"
              portal
              @change="error = null"
            />
            <UiInput
              v-model="draft.end.time"
              :aria-label="t('entrySplit.boundaryFor', { number: index + 1 })"
              :inputmode="preferences.hourCycle === '12' ? 'text' : 'numeric'"
              autocomplete="off"
              class="num"
              :invalid="attempted && (span(index) < 1 || span(index + 1) < 1)"
              @input="error = null"
            />
          </div>
        </UiField>
      </div>

      <UiField :label="t('entries.edit.description')">
        <AutoTextarea
          v-model="draft.description"
          class="part-description"
          :placeholder="t('entries.edit.descriptionPlaceholder')"
          maxlength="1000"
        />
      </UiField>

      <div class="assignment">
        <UiField :label="t('timer.projectTask')" group class="part-project">
          <ProjectTaskPicker v-model:project-id="draft.projectId" v-model:task-id="draft.taskId" />
        </UiField>
        <UiField :label="t('tags.label')" group>
          <TagPicker v-model="draft.tagIds" form-field />
        </UiField>
      </div>

      <div class="part-actions">
        <UiIconButton
          v-if="index < parts.length - 1"
          icon="minus"
          :label="t('entrySplit.removeBoundary')"
          size="sm"
          @click="removeBoundary(index, draft)"
        />
        <UiButton
          icon="plus"
          variant="ghost"
          size="sm"
          :disabled="span(index) < 2 || parts.length >= maxParts"
          @click="addBoundary(index, draft)"
        >
          {{ t('entrySplit.addBoundary') }}
        </UiButton>
      </div>
    </fieldset>

    <template #footer>
      <p v-if="(attempted && hasInvalidTime) || error" class="alert" role="alert">
        {{ error ?? t('entrySplit.invalid') }}
      </p>
      <div class="save-actions">
        <UiButton :disabled="busy" @click="close">{{ t('common.cancel') }}</UiButton>
        <UiButton
          icon="scissors"
          variant="primary"
          :disabled="busy || parts.length < 2"
          @click="submit"
        >
          {{ busy ? t('common.saving') : t('entrySplit.action') }}
        </UiButton>
      </div>
    </template>
  </UiDialog>
</template>

<style scoped>
:global(.split-entry-dialog.ui-dialog) {
  width: min(520px, calc(100vw - 32px));
  overflow: hidden;
}

:global(.split-entry-dialog .ui-dialog-body) {
  min-height: 0;
  overflow-y: auto;
  padding: 2px;
  overscroll-behavior: contain;
}

:global(.split-entry-dialog .ui-dialog-footer) {
  flex-direction: column;
}

.save-actions,
.part-head,
.part-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.save-actions,
.part-actions {
  justify-content: flex-end;
}

.part {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 12px;
  min-inline-size: 0;
  margin: 0;
  padding: 0;
  border: 0;
}

.part + .part {
  padding-top: 14px;
  border-top: 1px solid var(--border);
}

.part-head {
  justify-content: space-between;
}

.part-head h3 {
  font-size: var(--text-md);
}

.duration {
  color: var(--text-muted);
  font-size: var(--text-xs);
}

.time-grid,
.assignment {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.time-grid[data-with-date] {
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 10rem), 1fr));
}

.time-value {
  display: flex;
  align-items: center;
  min-height: var(--control-h);
  padding: 0 10px;
  border-radius: var(--radius);
  background: var(--surface-muted);
  color: var(--text-muted);
}

.boundary {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  min-width: 0;
}

.boundary > * {
  flex: 1 1 100%;
  min-width: 0;
}

.boundary :deep(.ui-date-field) {
  min-height: var(--control-h);
}

.part-description {
  min-height: var(--control-h);
  max-height: 5em;
  overflow-y: auto;
  padding-inline: 10px;
  border-color: var(--control-border);
}

.part-project :deep(.ui-combobox-trigger) {
  width: 100%;
  border-color: var(--control-border);
  background: var(--surface);
}

.part-project :deep(.ui-combobox-trigger > svg) {
  margin-left: auto;
}

.part-project :deep(.ui-combobox-trigger:is(:hover, [data-state='open']):not(:disabled)) {
  border-color: var(--text-muted);
}

@media (width < 480px) {
  :global(.split-entry-dialog.ui-dialog) {
    padding: 14px;
  }

  .time-value {
    padding-inline: 6px;
  }

  .assignment {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
