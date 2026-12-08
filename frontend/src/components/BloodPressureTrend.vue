<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  bloodPressureTypeShort,
  type BloodPressurePoint
} from '@/domain/patientSummary'

const props = defineProps<{
  points: BloodPressurePoint[]
}>()

const WIDTH = 680
const HEIGHT = 250
const MARGIN = { top: 18, right: 52, bottom: 30, left: 46 }
const PLOT_WIDTH = WIDTH - MARGIN.left - MARGIN.right
const PLOT_HEIGHT = HEIGHT - MARGIN.top - MARGIN.bottom

const hoverIndex = ref<number | null>(null)
const showTable = ref(false)

const points = computed(() => props.points)
const dateGroups = computed(() => {
  const groups = new Map<string, BloodPressurePoint[]>()
  for (const point of points.value) {
    const date = dateKey(point)
    const group = groups.get(date) ?? []
    group.push(point)
    groups.set(date, group)
  }
  return groups
})
const isSingleDay = computed(
  () => dateGroups.value.size <= 1 && points.value.length > 1
)
const isSingleDayMultiType = computed(
  () =>
    isSingleDay.value &&
    new Set(points.value.map((point) => point.measurementType)).size > 1
)
const hasMultipleTypesPerDay = computed(() =>
  [...dateGroups.value.values()].some((group) => group.length > 1)
)
const chartPoints = computed(() => {
  if (isSingleDay.value) {
    return points.value
  }
  return [...dateGroups.value.values()].map(preferredPoint)
})
const count = computed(() => chartPoints.value.length)

const yDomain = computed(() => {
  const values = chartPoints.value.flatMap((point) => [
    point.systolic,
    point.diastolic
  ])
  if (!values.length) {
    return { min: 40, max: 200, ticks: [40, 80, 120, 160, 200] }
  }
  let min = Math.min(...values)
  let max = Math.max(...values)
  min = Math.max(0, Math.floor((min - 10) / 10) * 10)
  max = Math.ceil((max + 10) / 10) * 10
  if (max - min < 40) {
    const middle = (min + max) / 2
    min = Math.max(0, Math.floor((middle - 20) / 10) * 10)
    max = Math.ceil((middle + 20) / 10) * 10
  }
  const ticks = niceTicks(min, max, 4)
  return {
    min: ticks[0],
    max: ticks[ticks.length - 1],
    ticks
  }
})

const yTicks = computed(() => {
  const domain = yDomain.value
  return domain.ticks.map((value) => ({
    value,
    y: yAt(value)
  }))
})

const systolicLine = computed(() => linePoints('systolic'))
const diastolicLine = computed(() => linePoints('diastolic'))

const xLabels = computed(() => {
  if (!count.value) {
    return []
  }
  const indexes = isSingleDay.value
    ? Array.from({ length: count.value }, (_, index) => index)
    : count.value <= 3
      ? Array.from({ length: count.value }, (_, index) => index)
      : [0, Math.floor((count.value - 1) / 2), count.value - 1]
  return indexes.map((index) => ({
    index,
    x: xAt(index),
    text: axisLabel(chartPoints.value[index])
  }))
})

const hoverPoint = computed(() =>
  hoverIndex.value === null ? null : chartPoints.value[hoverIndex.value] ?? null
)

const tooltipStyle = computed(() => {
  if (hoverIndex.value === null) {
    return {}
  }
  const left = Math.min(85, Math.max(15, (xAt(hoverIndex.value) / WIDTH) * 100))
  return { left: `${left}%` }
})

const showAllMarkers = computed(() => count.value <= 20)

const chartLabel = computed(() => {
  if (isSingleDay.value) {
    return `同日血压对比图，共 ${count.value} 条记录。展示同一次动态血压监测的全天、日间和夜间平均值。`
  }
  return `血压趋势图，共 ${count.value} 个日期。收缩压和舒张压按检测日期排列。`
})

function niceTicks(min: number, max: number, targetCount: number): number[] {
  const rawStep = (max - min) / targetCount
  const magnitude = 10 ** Math.floor(Math.log10(rawStep))
  const normalized = rawStep / magnitude
  const step =
    magnitude *
    (normalized <= 1 ? 1 : normalized <= 2 ? 2 : normalized <= 5 ? 5 : 10)
  const start = Math.floor(min / step) * step
  const end = Math.ceil(max / step) * step
  const ticks: number[] = []
  for (let value = start; value <= end + step / 2; value += step) {
    ticks.push(Math.round(value))
  }
  return ticks
}

function xAt(index: number): number {
  if (count.value <= 1) {
    return MARGIN.left + PLOT_WIDTH / 2
  }
  return MARGIN.left + (PLOT_WIDTH * index) / (count.value - 1)
}

function yAt(value: number): number {
  const { min, max } = yDomain.value
  return MARGIN.top + PLOT_HEIGHT * (1 - (value - min) / (max - min))
}

function linePoints(key: 'systolic' | 'diastolic'): string {
  return chartPoints.value
    .map((point, index) => `${xAt(index)},${yAt(point[key])}`)
    .join(' ')
}

function preferredPoint(group: BloodPressurePoint[]): BloodPressurePoint {
  return (
    group.find((point) => point.measurementType.includes('全天')) ??
    group.find((point) => point.measurementType.includes('动态')) ??
    group.find((point) => point.measurementType.includes('日间')) ??
    group[0]
  )
}

function shortDate(label: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(label)
  return match ? `${match[2]}-${match[3]}` : label
}

function dateKey(point: BloodPressurePoint): string {
  return (point.time || point.timeLabel).slice(0, 10)
}

function axisLabel(point: BloodPressurePoint): string {
  if (isSingleDay.value) {
    return bloodPressureTypeShort(point.measurementType)
  }
  return shortDate(point.timeLabel)
}

function typeTagType(
  value: string
): '' | 'primary' | 'success' | 'warning' | 'info' {
  if (value.includes('全天')) {
    return 'primary'
  }
  if (value.includes('日间')) {
    return 'warning'
  }
  if (value.includes('夜间')) {
    return 'info'
  }
  return ''
}

function handlePointer(event: PointerEvent): void {
  if (!count.value) {
    return
  }
  const target = event.currentTarget as SVGRectElement
  const rect = target.getBoundingClientRect()
  if (!rect.width) {
    return
  }
  const ratio = (event.clientX - rect.left) / rect.width
  const index = Math.round(ratio * (count.value - 1))
  hoverIndex.value = Math.max(0, Math.min(count.value - 1, index))
}

function moveHover(step: number): void {
  if (!count.value) {
    return
  }
  const current = hoverIndex.value ?? count.value - 1
  hoverIndex.value = Math.max(0, Math.min(count.value - 1, current + step))
}

function clearHover(): void {
  hoverIndex.value = null
}
</script>

<template>
  <div
    v-if="!points.length"
    class="bp-trend bp-trend-empty"
  >
    <el-empty description="暂无血压记录" :image-size="60" />
  </div>
  <div
    v-else
    class="bp-trend"
    tabindex="0"
    :aria-label="chartLabel"
    @keydown.left.prevent="moveHover(-1)"
    @keydown.right.prevent="moveHover(1)"
    @focus="hoverIndex = hoverIndex ?? count - 1"
    @blur="clearHover"
  >
    <div class="bp-legend" aria-hidden="true">
      <span class="legend-item">
        <i class="line-key systolic" />
        收缩压
      </span>
      <span class="legend-item">
        <i class="line-key diastolic" />
        舒张压
      </span>
      <span class="bp-subtitle">
        {{ isSingleDay ? `同日 ${count} 类平均值` : `共 ${count} 个日期` }}
      </span>
    </div>
    <p v-if="isSingleDayMultiType" class="bp-note">
      同一天的全天 / 日间 / 夜间平均值来自同一次动态血压监测，不是重复识别，也不是按时间先后测量。
    </p>
    <p v-else-if="hasMultipleTypesPerDay" class="bp-note">
      趋势图按日期展示；同一天有多个动态血压平均值时只取全天平均值，其余记录见数据表。
    </p>

    <div class="bp-chart-wrap">
      <svg
        class="bp-chart"
        :viewBox="`0 0 ${WIDTH} ${HEIGHT}`"
        role="img"
        :aria-label="chartLabel"
      >
        <title>{{ isSingleDay ? '同日血压对比' : '血压趋势' }}</title>
        <desc>{{ chartLabel }}</desc>

        <text
          class="axis-text axis-unit"
          :x="WIDTH - MARGIN.right"
          :y="MARGIN.top - 6"
          text-anchor="end"
        >
          mmHg
        </text>

        <g class="grid">
          <line
            v-for="tick in yTicks"
            :key="`grid-${tick.value}`"
            class="grid-line"
            :x1="MARGIN.left"
            :x2="WIDTH - MARGIN.right"
            :y1="tick.y"
            :y2="tick.y"
          />
        </g>

        <g class="axis">
          <line
            class="axis-line"
            :x1="MARGIN.left"
            :x2="MARGIN.left"
            :y1="MARGIN.top"
            :y2="HEIGHT - MARGIN.bottom"
          />
          <line
            class="axis-line"
            :x1="MARGIN.left"
            :x2="WIDTH - MARGIN.right"
            :y1="HEIGHT - MARGIN.bottom"
            :y2="HEIGHT - MARGIN.bottom"
          />
          <text
            v-for="tick in yTicks"
            :key="`tick-${tick.value}`"
            class="axis-text"
            :x="MARGIN.left - 8"
            :y="tick.y + 4"
            text-anchor="end"
          >
            {{ tick.value }}
          </text>
          <text
            v-for="label in xLabels"
            :key="`x-${label.index}`"
            class="axis-text"
            :x="label.x"
            :y="HEIGHT - MARGIN.bottom + 18"
            text-anchor="middle"
          >
            {{ label.text }}
          </text>
        </g>

        <template v-if="!isSingleDay">
          <polyline
            class="series-line series-1"
            :points="systolicLine"
          />
          <polyline
            class="series-line series-2"
            :points="diastolicLine"
          />
        </template>

        <g v-if="showAllMarkers">
          <circle
            v-for="(point, index) in chartPoints"
            :key="`s-${index}`"
            class="series-dot series-1"
            :cx="xAt(index)"
            :cy="yAt(point.systolic)"
            :r="4"
          />
          <circle
            v-for="(point, index) in chartPoints"
            :key="`d-${index}`"
            class="series-dot series-2"
            :cx="xAt(index)"
            :cy="yAt(point.diastolic)"
            :r="4"
          />
        </g>

        <g v-if="hoverIndex !== null && hoverPoint">
          <line
            class="hover-line"
            :x1="xAt(hoverIndex)"
            :x2="xAt(hoverIndex)"
            :y1="MARGIN.top"
            :y2="HEIGHT - MARGIN.bottom"
          />
          <circle
            class="hover-dot series-1"
            :cx="xAt(hoverIndex)"
            :cy="yAt(hoverPoint.systolic)"
            :r="6"
          />
          <circle
            class="hover-dot series-2"
            :cx="xAt(hoverIndex)"
            :cy="yAt(hoverPoint.diastolic)"
            :r="6"
          />
        </g>

        <g v-if="count">
          <text
            class="end-label"
            :x="xAt(count - 1) - 8"
            :y="yAt(chartPoints[count - 1].systolic) - 10"
            text-anchor="end"
          >
            {{ chartPoints[count - 1].systolic }}
          </text>
          <text
            class="end-label"
            :x="xAt(count - 1) - 8"
            :y="yAt(chartPoints[count - 1].diastolic) + 18"
            text-anchor="end"
          >
            {{ chartPoints[count - 1].diastolic }}
          </text>
        </g>

        <rect
          class="hover-layer"
          :x="MARGIN.left"
          :y="MARGIN.top"
          :width="PLOT_WIDTH"
          :height="PLOT_HEIGHT"
          @pointermove="handlePointer"
          @pointerleave="clearHover"
        />
      </svg>

      <div
        v-if="hoverPoint"
        class="bp-tooltip"
        :style="tooltipStyle"
      >
        <div class="tooltip-time">{{ hoverPoint.timeLabel }}</div>
        <span class="tooltip-type">
          {{ hoverPoint.measurementType || '测量类型未标注' }}
        </span>
        <div class="tooltip-row">
          <i class="line-key systolic" />
          <strong>{{ hoverPoint.systolic }}</strong>
          <span>收缩压</span>
        </div>
        <div class="tooltip-row">
          <i class="line-key diastolic" />
          <strong>{{ hoverPoint.diastolic }}</strong>
          <span>舒张压</span>
        </div>
        <div
          v-if="hoverPoint.abnormalLevel || hoverPoint.reviewStatus"
          class="tooltip-meta"
        >
          {{ hoverPoint.abnormalLevel || '—' }}
          <template v-if="hoverPoint.reviewStatus">
            · {{ hoverPoint.reviewStatus }}
          </template>
        </div>
      </div>
    </div>

    <el-button
      class="table-toggle"
      text
      type="primary"
      size="small"
      @click="showTable = !showTable"
    >
      {{ showTable ? '收起数据表' : '查看数据表' }}
    </el-button>

    <el-table
      v-if="showTable"
      :data="points"
      size="small"
      border
      max-height="260"
    >
      <el-table-column prop="timeLabel" label="检测时间" width="150" />
      <el-table-column label="测量类型" width="150">
        <template #default="{ row }">
          <el-tag
            size="small"
            :type="typeTagType(row.measurementType)"
          >
            {{ row.measurementType || '未标注' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="systolic" label="收缩压" width="90" />
      <el-table-column prop="diastolic" label="舒张压" width="90" />
      <el-table-column prop="abnormalLevel" label="异常等级" width="100">
        <template #default="{ row }">
          {{ row.abnormalLevel || '—' }}
        </template>
      </el-table-column>
      <el-table-column prop="reviewStatus" label="复核状态">
        <template #default="{ row }">
          {{ row.reviewStatus || '—' }}
        </template>
      </el-table-column>
    </el-table>
  </div>
</template>

<style scoped>
.bp-trend {
  --viz-surface: #ffffff;
  --viz-series-1: #257de0;
  --viz-series-2: #f47230;
  --viz-text-primary: #191919;
  --viz-text-secondary: #666666;
  --viz-grid: #e7e7e7;
  --viz-axis: #c2c2c2;

  outline: none;
}

.bp-trend:focus-visible {
  outline: 2px solid var(--el-color-primary);
  outline-offset: 4px;
  border-radius: 8px;
}

.bp-trend-empty {
  padding: 8px 0;
}

.bp-legend {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 16px;
  margin-bottom: 4px;
  color: var(--viz-text-secondary);
  font-size: 12px;
}

.legend-item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.line-key {
  display: inline-block;
  width: 16px;
  height: 2px;
  border-radius: 1px;
}

.line-key.systolic {
  background: var(--viz-series-1);
}

.line-key.diastolic {
  background: var(--viz-series-2);
}

.bp-subtitle {
  margin-left: auto;
  color: var(--viz-text-secondary);
  font-size: 12px;
}

.bp-note {
  margin: 2px 0 6px;
  color: var(--viz-text-secondary);
  font-size: 12px;
  line-height: 1.5;
}

.bp-chart-wrap {
  position: relative;
}

.bp-chart {
  display: block;
  width: 100%;
  height: auto;
  overflow: visible;
}

.axis-text {
  fill: var(--viz-text-secondary);
  font-size: 11px;
  font-variant-numeric: tabular-nums;
}

.axis-unit {
  font-size: 10px;
}

.grid-line {
  stroke: var(--viz-grid);
  stroke-width: 1;
}

.axis-line {
  stroke: var(--viz-axis);
  stroke-width: 1;
}

.series-line {
  fill: none;
  stroke-width: 2;
  stroke-linejoin: round;
  stroke-linecap: round;
}

.series-line.series-1,
.hover-dot.series-1 {
  stroke: var(--viz-series-1);
}

.series-line.series-2,
.hover-dot.series-2 {
  stroke: var(--viz-series-2);
}

.series-dot {
  stroke: var(--viz-surface);
  stroke-width: 2;
}

.series-dot.series-1 {
  fill: var(--viz-series-1);
}

.series-dot.series-2 {
  fill: var(--viz-series-2);
}

.hover-line {
  stroke: var(--viz-axis);
  stroke-width: 1;
  pointer-events: none;
}

.hover-dot {
  fill: var(--viz-surface);
  stroke-width: 2;
  pointer-events: none;
}

.end-label {
  fill: var(--viz-text-primary);
  font-size: 12px;
  font-weight: 600;
  pointer-events: none;
}

.hover-layer {
  fill: transparent;
  cursor: crosshair;
}

.bp-tooltip {
  position: absolute;
  top: 0;
  z-index: 2;
  min-width: 132px;
  padding: 8px 10px;
  border: 1px solid var(--app-border, #e5eaf2);
  border-radius: 8px;
  background: var(--viz-surface);
  box-shadow: 0 8px 24px rgba(15, 35, 70, 0.12);
  transform: translate(-50%, 0);
  pointer-events: none;
}

.tooltip-time {
  margin-bottom: 4px;
  color: var(--viz-text-secondary);
  font-size: 11px;
}

.tooltip-type {
  display: inline-block;
  margin-bottom: 4px;
  padding: 1px 6px;
  border-radius: 4px;
  background: #eef4ff;
  color: #257de0;
  font-size: 11px;
}

.tooltip-row {
  display: flex;
  align-items: baseline;
  gap: 6px;
  margin-top: 3px;
  color: var(--viz-text-secondary);
  font-size: 12px;
}

.tooltip-row strong {
  color: var(--viz-text-primary);
  font-size: 15px;
  font-variant-numeric: tabular-nums;
}

.tooltip-meta {
  margin-top: 6px;
  padding-top: 5px;
  border-top: 1px solid var(--viz-grid);
  color: var(--viz-text-secondary);
  font-size: 11px;
}

.table-toggle {
  margin-top: 4px;
}
</style>
