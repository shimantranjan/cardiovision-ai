import { useMemo, type ReactNode } from 'react'
import {
  CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { formatAuc, percent, type Epoch, type Evaluation } from './api'
import { Empty, ErrorNotice, Panel, Waiting, useApi } from './ui'

type Point = { x: number; y: number; patients?: number; sensitivity?: number; specificity?: number }

const charts = {
  roc: {
    title: 'ROC curve', path: 'roc-curve', x: 'false_positive_rate', y: 'true_positive_rate',
    xLabel: 'False positive rate', yLabel: 'True positive rate', diagonal: 'Chance reference',
  },
  precision: {
    title: 'Precision–recall curve', path: 'precision-recall', x: 'recall', y: 'precision',
    xLabel: 'Recall', yLabel: 'Precision',
  },
  calibration: {
    title: 'Calibration curve', path: 'calibration-curve', x: 'predicted', y: 'observed',
    xLabel: 'Predicted probability', yLabel: 'Observed fraction', diagonal: 'Perfect calibration',
  },
  threshold: {
    title: 'Threshold performance', path: 'thresholds', x: 'threshold', y: 'f1',
    xLabel: 'Decision threshold', yLabel: 'Score',
  },
} as const

const series = {
  primary: 'var(--chart-primary)',
  secondary: 'var(--chart-secondary)',
  tertiary: 'var(--chart-tertiary)',
}

const percentTick = (value: number) => `${Math.round(value * 100)}%`

function numeric(value: unknown): number | undefined {
  return typeof value === 'number' && Number.isFinite(value) ? value : undefined
}

function pointsFrom(data: Evaluation['data'], x: string, y: string): Point[] {
  if (!data) return []
  const rows = Array.isArray(data) ? data : data.points ?? data.comparison
  if (Array.isArray(rows)) {
    const points = rows.flatMap(row => {
      if (!row || typeof row !== 'object') return []
      const point = row as Record<string, unknown>
      const xValue = numeric(point[x] ?? point.x)
      const yValue = numeric(point[y] ?? point.y)
      return xValue === undefined || yValue === undefined ? [] : [{
        x: xValue,
        y: yValue,
        patients: numeric(point.patients),
        sensitivity: numeric(point.sensitivity),
        specificity: numeric(point.specificity),
      }]
    })
    return x === 'threshold' ? points.sort((first, second) => first.x - second.x) : points
  }
  if (Array.isArray(data)) return []
  const xValues = data[x]
  const yValues = data[y]
  if (!Array.isArray(xValues) || !Array.isArray(yValues)) return []
  return xValues.flatMap((value, index) => numeric(value) !== undefined && numeric(yValues[index]) !== undefined ?
    [{ x: value, y: yValues[index] }] : [])
}

const tooltipStyle = {
  color: 'var(--foreground)', backgroundColor: 'var(--chart-tooltip, var(--surface))', borderColor: 'var(--line)',
}

function EvaluationChart({ kind, query, provenance }: {
  kind: keyof typeof charts
  query: string
  provenance: string
}) {
  const config = charts[kind]
  const result = useApi<Evaluation>(`/evaluation/${config.path}${query}`)
  const data = result.data?.data
  const points = useMemo(() => pointsFrom(data, config.x, config.y), [data, config.x, config.y])
  const threshold = kind === 'threshold'
  const selected = threshold && data && !Array.isArray(data) ? numeric(data.threshold) : undefined
  const reference = 'diagonal' in config ? config.diagonal : undefined
  const subtitle = threshold ? 'Validation cohort · ' + (result.data?.experiment_id ?? 'threshold selection') : provenance
  return <Panel title={config.title} description={subtitle} className="research-chart-panel">
    {result.error ? <ErrorNotice error={result.error} /> : result.isPending ? <Waiting /> :
      points.length ? <>
        <div className="research-chart-frame" role="img" aria-label={config.title}>
          <ResponsiveContainer width="100%" height="100%" minWidth={0}>
            <LineChart accessibilityLayer data={points} margin={{ top: 12, right: 15, bottom: threshold ? 18 : 22, left: 5 }}>
              <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 4" vertical={false} />
              <XAxis dataKey="x" type="number" domain={[0, 1]} ticks={[0, 0.25, 0.5, 0.75, 1]}
                tickFormatter={percentTick} axisLine={false} tickLine={false} tick={{ fill: 'var(--chart-axis)', fontSize: 11 }}
                tickMargin={7} label={{ value: config.xLabel, position: 'insideBottom', offset: threshold ? -7 : -10,
                  fill: 'var(--chart-axis)', fontSize: 11 }} />
              <YAxis type="number" domain={[0, 1]} ticks={[0, 0.25, 0.5, 0.75, 1]}
                tickFormatter={percentTick} axisLine={false} tickLine={false} tick={{ fill: 'var(--chart-axis)', fontSize: 11 }}
                width={51} tickMargin={7} />
              <Tooltip formatter={value => percent(numeric(value))} labelFormatter={value => `${config.xLabel} · ${percent(numeric(value))}`}
                contentStyle={tooltipStyle} labelStyle={{ color: 'var(--foreground)' }}
                itemStyle={{ color: 'var(--foreground)' }} />
              {reference && <ReferenceLine segment={[{ x: 0, y: 0 }, { x: 1, y: 1 }]}
                stroke="var(--chart-axis)" opacity={0.75} strokeDasharray="5 5" />}
              {selected !== undefined && <ReferenceLine x={selected} stroke="var(--chart-axis)" strokeDasharray="5 4" />}
              <Line type="linear" dataKey="y" name={threshold ? 'F1 score' : config.yLabel} stroke={series.primary}
                strokeWidth={2.4} dot={kind === 'calibration' ? { r: 3, fill: series.primary } : false}
                activeDot={{ r: 5, stroke: 'var(--surface)', strokeWidth: 2 }} isAnimationActive={false} />
              {threshold ? <>
                <Line type="linear" dataKey="sensitivity" name="Sensitivity" stroke={series.secondary}
                  strokeWidth={1.8} strokeDasharray="6 3" dot={false} isAnimationActive={false} />
                <Line type="linear" dataKey="specificity" name="Specificity" stroke={series.tertiary}
                  strokeWidth={1.8} strokeDasharray="2 3" dot={false} isAnimationActive={false} />
                <Legend verticalAlign="top" height={32} />
              </> : null}
            </LineChart>
          </ResponsiveContainer>
        </div>
        {(reference || selected !== undefined) && <p className="research-chart-caption">
          <span />{selected === undefined ? reference : `Selected validation threshold · ${percent(selected)}`}
        </p>}
      </> : <Empty>No curve is available for this evaluation.</Empty>}
  </Panel>
}

function LossChart({ epochs, provenance }: { epochs: Epoch[]; provenance: string }) {
  const records = epochs.filter(epoch => Number.isFinite(epoch.epoch) &&
    Number.isFinite(epoch.train_loss) && Number.isFinite(epoch.validation_loss))
  return <Panel title="Training and validation loss" description={provenance} className="research-chart-panel">
    {records.length ? <div className="research-chart-frame" role="img" aria-label="Training and validation loss by epoch">
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <LineChart accessibilityLayer data={records} margin={{ top: 12, right: 15, bottom: 18, left: 5 }}>
          <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 4" vertical={false} />
          <XAxis dataKey="epoch" allowDecimals={false} tick={{ fill: 'var(--chart-axis)', fontSize: 11 }} tickLine={false}
            axisLine={false} label={{ position: 'insideBottom', offset: -7, value: 'Epoch', fill: 'var(--chart-axis)', fontSize: 11 }} />
          <YAxis tick={{ fill: 'var(--chart-axis)', fontSize: 11 }} tickLine={false} axisLine={false}
            width={51} tickFormatter={formatAuc} />
          <Tooltip contentStyle={tooltipStyle} labelStyle={{ color: 'var(--foreground)' }}
            itemStyle={{ color: 'var(--foreground)' }} formatter={value => formatAuc(numeric(value))}
            labelFormatter={value => `Epoch ${value}`} />
          <Legend verticalAlign="top" height={32} />
          <Line type="linear" dataKey="train_loss" name="Training loss" stroke={series.primary} strokeWidth={2.4}
            dot={{ r: 3, fill: series.primary }} isAnimationActive={false} />
          <Line type="linear" dataKey="validation_loss" name="Validation loss" stroke={series.secondary} strokeWidth={2}
            strokeDasharray="6 3" dot={{ r: 3, fill: series.secondary }} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </div> : <Empty>No epoch-level losses were recorded for this experiment.</Empty>}
  </Panel>
}

export default function ResearchCharts({ query, provenance, epochs, matrix }: {
  query: string
  provenance: string
  epochs: Epoch[]
  matrix: ReactNode
}) {
  return <>
    <div className="research-columns">
      <EvaluationChart kind="roc" query={query} provenance={provenance} />
      <EvaluationChart kind="precision" query={query} provenance={provenance} />
    </div>
    <div className="research-columns">
      {matrix}
      <EvaluationChart kind="calibration" query={query} provenance={provenance} />
    </div>
    <div className="research-columns">
      <EvaluationChart kind="threshold" query={query} provenance={provenance} />
      <LossChart epochs={epochs} provenance={provenance.replace(/^(Validation|Held-out test) · /, '')} />
    </div>
  </>
}
