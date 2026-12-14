<script setup lang="ts">
import { computed } from 'vue'
import type { Component } from 'vue'
import {
  Archive,
  ArrowDown,
  ArrowUp,
  BriefcaseBusiness,
  CalendarDays,
  ChartColumn,
  ArchiveRestore,
  Check,
  ChevronDown,
  ChevronUp,
  ChevronLeft,
  ChevronRight,
  ChevronsUpDown,
  CircleAlert,
  CodeXml,
  Copy,
  Download,
  Ellipsis,
  FolderKanban,
  Info,
  KeyRound,
  Keyboard,
  Layers,
  LogOut,
  Menu,
  Minus,
  Monitor,
  Moon,
  PanelLeft,
  Pencil,
  Play,
  Printer,
  Plus,
  Search,
  Scissors,
  Settings,
  Sheet,
  ZoomIn,
  ZoomOut,
  Square,
  Tag,
  Tags,
  Sun,
  Timer,
  Trash2,
  Users,
  X,
} from '@lucide/vue'

/**
 * The only place that knows which icon set is used. Screens ask for a name;
 * listing the imports here lets the bundler drop every other icon.
 */
const ICONS = {
  archive: Archive,
  calendar: CalendarDays,
  unarchive: ArchiveRestore,
  check: Check,
  code: CodeXml,
  'chevron-down': ChevronDown,
  'chevron-up': ChevronUp,
  'chevron-left': ChevronLeft,
  'chevron-right': ChevronRight,
  'arrow-up': ArrowUp,
  'arrow-down': ArrowDown,
  'chevrons-up-down': ChevronsUpDown,
  alert: CircleAlert,
  copy: Copy,
  download: Download,
  more: Ellipsis,
  minus: Minus,
  projects: FolderKanban,
  reports: ChartColumn,
  clients: BriefcaseBusiness,
  tag: Tag,
  tags: Tags,
  info: Info,
  keyboard: Keyboard,
  key: KeyRound,
  'sign-out': LogOut,
  menu: Menu,
  'theme-auto': Monitor,
  'theme-dark': Moon,
  'theme-light': Sun,
  sidebar: PanelLeft,
  workspace: Layers,
  edit: Pencil,
  scissors: Scissors,
  play: Play,
  print: Printer,
  plus: Plus,
  search: Search,
  settings: Settings,
  timesheet: Sheet,
  'zoom-in': ZoomIn,
  'zoom-out': ZoomOut,
  stop: Square,
  timer: Timer,
  members: Users,
  trash: Trash2,
  close: X,
} satisfies Record<string, Component>

export type IconName = keyof typeof ICONS

/** Play and stop read as buttons of a recorder, so they are drawn solid. */
const FILLED = new Set<IconName>(['play', 'stop'])

const props = withDefaults(defineProps<{ name: IconName; size?: number }>(), { size: 18 })

const icon = computed(() => ICONS[props.name])
</script>

<template>
  <component
    :is="icon"
    :size="props.size"
    :stroke-width="1.75"
    :fill="FILLED.has(props.name) ? 'currentColor' : 'none'"
    aria-hidden="true"
    focusable="false"
  />
</template>
