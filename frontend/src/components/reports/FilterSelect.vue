<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  ListboxContent,
  ListboxFilter,
  ListboxGroup,
  ListboxGroupLabel,
  ListboxItem,
  ListboxItemIndicator,
  ListboxRoot,
  PopoverContent,
  PopoverPortal,
  PopoverRoot,
  PopoverTrigger,
} from 'reka-ui'

import AppIcon from '@/components/AppIcon.vue'
import type { ComboboxItem } from '@/components/ui/UiCombobox.vue'
import type { FilterSelection } from '@/utils/reportFilters'
import { cycleOption, NONE, optionState } from '@/utils/reportFilters'

// Apply the draft on close so cycling through options only reloads the report once.
const model = defineModel<FilterSelection>({ required: true })

const props = withDefaults(
  defineProps<{
    label: string
    items: ComboboxItem[]
    /** An extra first item meaning "without one", stored as NONE. */
    noneLabel?: string
    /** One value at most; picking the current one again clears the filter. */
    single?: boolean
  }>(),
  { noneLabel: undefined, single: false },
)

const { t } = useI18n()

const open = ref(false)
const query = ref('')
const draft = ref<FilterSelection>({ include: [], exclude: [] })

watch(open, (value) => {
  if (value) {
    draft.value = model.value
    return
  }
  query.value = ''
  const changed = (['include', 'exclude'] as const).some((key) => {
    const before = model.value[key]
    const after = draft.value[key]
    return before.length !== after.length || after.some((id) => !before.includes(id))
  })
  if (changed) model.value = draft.value
})

const searchable = computed(() => props.items.length > 7)
const normalizedQuery = computed(() => query.value.trim().toLocaleLowerCase())

const sections = computed(() => {
  const items =
    props.noneLabel === undefined
      ? props.items
      : [{ value: NONE, label: props.noneLabel }, ...props.items]
  const matches = items.filter((item) => item.label.toLocaleLowerCase().includes(normalizedQuery.value))
  const groups = new Map<string, ComboboxItem[]>()
  for (const item of matches) {
    const key = item.group ?? ''
    groups.set(key, [...(groups.get(key) ?? []), item])
  }
  return [...groups.entries()]
    .sort(([a], [b]) => (a === '' ? -1 : b === '' ? 1 : 0))
    .map(([label, items]) => ({ label, items }))
})

function selectSingle(value: unknown) {
  if (!props.single) return
  draft.value = { include: typeof value === 'string' ? [value] : [], exclude: [] }
  open.value = false
}

function selectOption(event: Event, id: string) {
  if (props.single) return
  event.preventDefault()
  draft.value = cycleOption(draft.value, id)
}

const selected = computed(() =>
  props.single ? draft.value.include[0] : [...draft.value.include, ...draft.value.exclude],
)

const activeCount = computed(() => model.value.include.length + model.value.exclude.length)
const summary = computed(() => {
  if (activeCount.value !== 1) return props.label
  const value = model.value.include[0] ?? model.value.exclude[0]
  if (value === NONE) return props.noneLabel ?? props.label
  return props.items.find((item) => item.value === value)?.label ?? props.label
})

const accessibleName = computed(() => {
  const { include, exclude } = model.value
  if (!activeCount.value) return props.label
  if (props.single) return `${props.label}: ${summary.value}`
  const counts = [
    include.length ? t('reports.filters.includedCount', include.length) : '',
    exclude.length ? t('reports.filters.excludedCount', exclude.length) : '',
  ]
    .filter(Boolean)
    .join(', ')
  const name = summary.value === props.label ? props.label : `${props.label}: ${summary.value}`
  return `${name}, ${counts}`
})
</script>

<template>
  <PopoverRoot v-model:open="open">
    <PopoverTrigger as-child>
      <button
        type="button"
        class="filter-trigger"
        :data-active="activeCount ? '' : undefined"
        :aria-label="accessibleName"
      >
        <span class="filter-value">{{ summary }}</span>
        <span
          v-if="activeCount > 1 && model.include.length"
          class="filter-count num"
          aria-hidden="true"
        >
          {{ model.include.length }}
        </span>
        <span v-if="model.exclude.length" class="filter-count num excluded" aria-hidden="true">
          <AppIcon name="minus" :size="12" />
          <template v-if="activeCount > 1">{{ model.exclude.length }}</template>
        </span>
        <AppIcon name="chevron-down" :size="14" />
      </button>
    </PopoverTrigger>

    <PopoverPortal>
      <PopoverContent
        class="ui-floating ui-combobox"
        align="start"
        :side-offset="6"
        :collision-padding="8"
      >
        <ListboxRoot
          :model-value="selected"
          :multiple="!single"
          selection-behavior="toggle"
          highlight-on-hover
          @update:model-value="selectSingle"
        >
          <div v-if="searchable" class="ui-combobox-search">
            <AppIcon name="search" :size="16" />
            <ListboxFilter
              v-model="query"
              auto-focus
              class="ui-combobox-input"
              :placeholder="t('ui.search')"
              :aria-label="t('ui.search')"
            />
          </div>

          <p v-if="!single" class="filter-hint">{{ t('reports.filters.cycleHint') }}</p>

          <ListboxContent class="ui-combobox-list" :aria-label="label">
            <ListboxGroup
              v-for="section in sections"
              :key="section.label"
              class="ui-combobox-group"
            >
              <ListboxGroupLabel v-if="section.label" class="ui-combobox-group-label">
                {{ section.label }}
              </ListboxGroupLabel>
              <ListboxItem
                v-for="item in section.items"
                :key="item.value"
                :value="item.value"
                class="ui-menu-item"
                :data-filter-state="optionState(draft, item.value)"
                :aria-label="single ? undefined : `${item.label}: ${t(`reports.filters.${optionState(draft, item.value)}`)}`"
                @select="selectOption($event, item.value)"
              >
                <span class="box" aria-hidden="true">
                  <ListboxItemIndicator class="box-check">
                    <AppIcon
                      :name="optionState(draft, item.value) === 'excluded' ? 'minus' : 'check'"
                      :size="14"
                    />
                  </ListboxItemIndicator>
                </span>
                <span
                  v-if="item.color"
                  class="ui-combobox-dot"
                  :style="{ background: item.color }"
                />
                <span class="ui-combobox-label" :class="{ muted: item.value === NONE }">
                  {{ item.label }}
                </span>
              </ListboxItem>
            </ListboxGroup>

            <p v-if="!sections.length" class="ui-combobox-empty">
              {{ t('ui.noResults') }}
            </p>
          </ListboxContent>
        </ListboxRoot>
      </PopoverContent>
    </PopoverPortal>
  </PopoverRoot>
</template>

<style scoped>
.filter-trigger {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  max-width: 220px;
  height: var(--control-h);
  padding: 0 8px 0 12px;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: transparent;
  color: var(--text-muted);
  font: inherit;
  cursor: pointer;
  transition:
    background-color var(--dur) var(--ease),
    border-color var(--dur) var(--ease);
}

.filter-trigger:hover,
.filter-trigger[data-state='open'] {
  background: var(--surface-muted);
}

/* On: ink on the sheet color with the field border, so the bar shows at a
   glance which filters narrow the report. */
.filter-trigger[data-active] {
  border-color: var(--control-border);
  background: var(--surface);
  color: var(--text);
  font-weight: 500;
}

.filter-trigger > svg {
  flex: 0 0 auto;
  color: var(--text-muted);
}

.filter-value {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.filter-count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 18px;
  padding: 0 5px;
  border-radius: var(--radius-full);
  background: var(--accent-soft);
  color: var(--accent);
  font-size: var(--text-xs);
  font-weight: 600;
}

.filter-count.excluded,
.ui-combobox [data-filter-state='excluded'] > .box {
  border-color: var(--danger);
  background: var(--danger-soft);
  color: var(--danger);
}

.filter-hint {
  padding: 4px 8px;
  color: var(--text-muted);
  font-size: var(--text-xs);
}
</style>
