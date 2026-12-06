import { lazy, Suspense, type ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import appPackage from '../package.json'
import {
  Activity, AlertTriangle, ArrowDownToLine, ArrowRight, ArrowUpRight, Binary,
  ChartNoAxesCombined, CircleHelp, Cpu, Database, Eye, FileBarChart2, FileText,
  Fingerprint, FlaskConical, Gauge, GitBranch, HardDrive, Images, Layers3, ScanLine, Server,
  ShieldCheck, Workflow, type LucideIcon,
} from 'lucide-react'
import {
  displayCount, endpoint, formatAuc, formatDateTime, modelVersion, percent,
  type DatasetSummary, type Evaluation, type Experiment, type ModelStatus,
  type Prediction, type Results, type SystemStatus,
} from './api'
import { Button } from './components/ui/button'
import { Empty, ErrorNotice, Notice, PageTitle, Panel, Pill, useApi, Waiting } from './ui'
import './research.css'

const ResearchCharts = lazy(() => import('./research-charts'))
const splitNames = ['train', 'validation', 'test'] as const
const displayNames: Record<string, string> = {
  train: 'Training', validation: 'Validation', test: 'Held-out test',
  normal: 'Normal', abnormal: 'Abnormal', roc_auc: 'ROC-AUC', pr_auc: 'PR-AUC',
  f1: 'F1 score', macro_f1: 'Macro F1', ece: 'Expected calibration error',
  expected_calibration_error: 'Expected calibration error',
  efficientnet_b0: 'EfficientNet-B0', random_forest: 'Random forest', extra_trees: 'Extra trees',
  duplicate_image_bytes: 'Identical encoded file groups',
  duplicate_image_pixels: 'Identical decoded image groups',
  duplicate_with_conflicting_labels: 'Records with conflicting labels',
  redundant_duplicate_images: 'Redundant patient records',
}
export const displayName = (name: string) => displayNames[name] ?? name.replace(/_/g, ' ')

function getCount(data: DatasetSummary | undefined, ...keys: string[]) {
  return keys.map(key => data?.counts?.[key]).find(value => typeof value === 'number')
}

function classCounts(data?: DatasetSummary['class_counts']) {
  return [
    data?.Normal ?? data?.normal ?? data?.['0'],
    data?.Abnormal ?? data?.abnormal ?? data?.['1'],
  ] as const
}

function AuditStatus({ dataset }: { dataset?: DatasetSummary }) {
  if (dataset?.passed) return <Pill good>Audit passed</Pill>
  if (dataset?.status === 'failed') return <Pill tone="danger">Audit failed</Pill>
  if (dataset?.status === 'stale') return <Pill tone="warning">Audit stale</Pill>
  return <Pill>{dataset ? 'Audit unavailable' : 'Checking audit'}</Pill>
}

function DataCard({ label, value, detail, icon: Icon, status, loading = false }: {
  label: string
  value: string
  detail: string
  icon: LucideIcon
  status?: ReactNode
  loading?: boolean
}) {
  return <section className="research-kpi">
    <div className="research-kpi-top"><span className="research-icon"><Icon size={18} /></span>{status}</div>
    <span className="research-kpi-label">{label}</span>
    {loading ? <span className="research-skeleton" aria-label={'Loading ' + label} /> : <strong>{value}</strong>}
    <small>{detail}</small>
  </section>
}

function ClassDistribution({ data, detailed = false }: { data?: DatasetSummary; detailed?: boolean }) {
  const [normal, abnormal] = classCounts(data?.class_counts)
  if (normal === undefined || abnormal === undefined || normal + abnormal === 0) {
    return <Empty>Run the dataset audit to view the patient distribution.</Empty>
  }
  const total = normal + abnormal
  return <div className={detailed ? 'class-distribution class-distribution-full' : 'class-distribution'}>
    <div className="class-distribution-bar" aria-label={`${normal} Normal patients and ${abnormal} Abnormal patients`} role="img">
      <span style={{ flexGrow: normal }} /><span style={{ flexGrow: abnormal }} />
    </div>
    <div className="class-distribution-labels">
      {([['Normal', normal], ['Abnormal', abnormal]] as const).map(([label, count]) => <div key={label}>
        <span className={`class-legend-dot class-${label.toLowerCase()}`} />
        <span>{label}</span><strong>{displayCount(count)}</strong>
        {detailed && <small>{percent(count / total)} of patients</small>}
      </div>)}
    </div>
  </div>
}

function SplitTable({ data, showBar = false }: { data?: DatasetSummary['split_summary']; showBar?: boolean }) {
  if (!data) return <Empty>Split counts appear after the audit.</Empty>
  const splits = splitNames.flatMap(split => data[split] ? [{ name: split, ...data[split] }] : [])
  const totalAssigned = splits.reduce((total, row) => total + row.patients, 0)
  return <>
    {showBar && totalAssigned > 0 && <div className="split-visual">
      <div className="split-track" role="img"
        aria-label={splits.map(row => `${displayName(row.name)} ${displayCount(row.patients)} assigned`).join(', ')}>
        {splits.map(row => <div key={row.name} className={`split-${row.name}`} style={{ flexGrow: row.patients }} />)}
      </div>
      <p>Patient allocations across training, validation and held-out test cohorts.</p>
    </div>}
    <div className="table-wrap cohort-table"><table>
      <thead><tr><th scope="col">Cohort</th><th scope="col">Assigned patients</th><th scope="col">Eligible patients</th>
        {showBar && <th scope="col">Excluded</th>}</tr></thead>
      <tbody>{splits.map(row => <tr key={row.name}>
        <th scope="row"><span className={`cohort-dot split-${row.name}`} />{displayName(row.name)}</th>
        <td>{displayCount(row.patients)}</td><td>{displayCount(row.eligible_patients)}</td>
        {showBar && <td>{displayCount(row.patients - row.eligible_patients)}</td>}
      </tr>)}</tbody>
    </table></div>
  </>
}

function activeTestMetrics(result: Evaluation | undefined, active: string | undefined) {
  if (!active || result?.experiment_id !== active || !result.available || result.split !== 'test' ||
      !result.data || Array.isArray(result.data)) return
  return result.data
}

function performanceConcern(specificity: number | undefined, split: string) {
  if (specificity === undefined || !Number.isFinite(specificity) || specificity >= 0.2) return null
  return <div className="research-caution" role="status">
    <AlertTriangle size={17} aria-hidden="true" />
    <div><strong>Limited specificity on {split === 'test' ? 'held-out test' : 'validation'}</strong>
      <p>The model correctly classified {percent(specificity)} of Normal cases at this threshold.</p></div>
  </div>
}

function DatasetSnapshot({ data, error, pending }: { data?: DatasetSummary; error: Error | null; pending: boolean }) {
  return <Panel className="overview-dataset" title="Dataset health" description="Patient cohorts and image integrity"
    action={<AuditStatus dataset={data} />}>
    {error ? <ErrorNotice error={error} /> : pending ? <Waiting /> : <>
      <ClassDistribution data={data} />
      <SplitTable data={data?.split_summary} />
    </>}
    <Link className="panel-link" to="/dataset">View dataset audit <ArrowRight size={15} /></Link>
  </Panel>
}

function ModelSnapshot({ model, error, loading, latest, current, heldOut, device }: {
  model?: ModelStatus; error: Error | null; loading: boolean; latest?: Experiment; current?: Experiment;
  heldOut?: Record<string, unknown>; device?: string
}) {
  const architecture = model?.model?.architecture ?? model?.architecture
  const testRoc = finite(heldOut?.roc_auc)
  const validRoc = current?.validation?.roc_auc
  return <Panel className="overview-model" title="Model readiness" description="Active checkpoint and evaluation"
    action={<Pill good={model?.available}>{model?.available ? 'Checkpoint active' : loading ? 'Checking' : 'Checkpoint unavailable'}</Pill>}>
    {error ? <ErrorNotice error={error} /> : loading ? <Waiting /> : <>
      <div className="readiness-model">
        <span className="research-icon"><Layers3 size={21} /></span>
        <div><strong>{architecture ? displayName(architecture) : 'No active checkpoint'}</strong>
          <code>{modelVersion(model?.model)}</code></div>
        {device && <span className="readiness-device"><Cpu size={13} />{device.toUpperCase()}</span>}
      </div>
      <div className="readiness-metrics">
        <div><span>Validation ROC-AUC</span><strong>{formatAuc(validRoc)}</strong></div>
        <div><span>Held-out test ROC-AUC</span><strong>{formatAuc(testRoc)}</strong></div>
      </div>
      {performanceConcern(finite(heldOut?.specificity), 'test')}
      <div className="readiness-run"><span>Latest experiment</span>
        <strong>{latest ? experimentName(latest) : 'No completed experiments'}</strong></div>
    </>}
    <Link className="panel-link" to="/performance">Explore model performance <ArrowRight size={15} /></Link>
  </Panel>
}

function experimentKey(experiment?: Experiment) {
  return experiment?.experiment_id ?? experiment?.id
}

function experimentName(experiment: Experiment) {
  const architecture = displayName(experiment.architecture ?? experiment.model?.architecture ?? 'Research experiment')
  const frozen = experiment.training?.freeze_backbone
  if (frozen === true) return `${architecture} · Frozen backbone`
  if (frozen === false) return `${architecture} · Full backbone`
  const featureSet = experiment.model?.feature_set
  return typeof featureSet === 'string' ? `${architecture} · ${displayName(featureSet)}` : architecture
}

function ActivityRow({ icon: Icon, title, description, to, href, time }: {
  icon: LucideIcon; title: string; description: string; to?: string; href?: string; time?: string
}) {
  const contents = <><span className="research-icon"><Icon size={16} /></span>
    <span className="activity-copy"><strong>{title}</strong><small>{description}</small></span>
    {time && <time dateTime={time}>{formatDateTime(time)}</time>}
    {(to || href) && <ArrowUpRight size={14} className="activity-arrow" aria-hidden="true" />}</>
  return <li>{to ? <Link className="research-activity-row" to={to}>{contents}</Link> :
    href ? <a className="research-activity-row" href={href} target="_blank" rel="noreferrer">{contents}</a> :
      <div className="research-activity-row">{contents}</div>}</li>
}

export function Overview() {
  const dataset = useApi<DatasetSummary>('/dataset/summary')
  const model = useApi<ModelStatus>('/model/status')
  const system = useApi<SystemStatus>('/system/status', 15_000)
  const history = useApi<Results<Prediction>>('/predictions/history?limit=4')
  const experiments = useApi<Results<Experiment>>('/experiments')
  const metric = useApi<Evaluation>('/evaluation/metrics?split=test')
  const modelExperiment = model.data?.model?.experiment_id
  const active = experiments.data?.items.find(item => experimentKey(item) === modelExperiment)
  const heldOut = activeTestMetrics(metric.data, modelExperiment)
  const roc = finite(heldOut?.roc_auc) ?? active?.validation?.roc_auc
  const latest = experiments.data?.items[0]
  const latestPrediction = history.data?.items[0]
  const trainingActive = Boolean(system.data?.active_training_job)
  const evaluationLabel = finite(heldOut?.roc_auc) !== undefined ? 'Held-out test' : 'Validation'
  return <div className="research-page overview-page">
    <section className="overview-hero" aria-labelledby="research-heading">
      <div className="overview-hero-content">
        <span className="overview-hero-label"><FlaskConical size={14} aria-hidden="true" /> CIMT RESEARCH WORKSPACE</span>
        <h1 id="research-heading">Research overview</h1>
        <p>Explore retinal imaging, vascular features and CIMT-related research insights.</p>
        <div className="overview-hero-actions">
          <Button asChild><Link to="/analysis"><ScanLine size={17} /> New retinal analysis <ArrowUpRight size={16} /></Link></Button>
          <Link className="overview-hero-link" to="/dataset">Explore dataset <ArrowRight size={16} /></Link>
        </div>
      </div>
    </section>

    {system.error && <ErrorNotice error={system.error} />}
    <div className="research-kpis">
      <DataCard label="Dataset patients" icon={Database} value={displayCount(getCount(dataset.data, 'patient_records'))}
        detail="China-Fundus-CIMT audit" status={dataset.data?.passed && <span className="kpi-tag">Audited</span>} loading={dataset.isPending} />
      <DataCard label="Validated fundus images" icon={Images} value={displayCount(getCount(dataset.data, 'valid_images'))}
        detail="Verified dataset images" status={dataset.data?.passed && <span className="kpi-tag">Verified</span>} loading={dataset.isPending} />
      <DataCard label="Completed predictions" icon={Eye}
        value={displayCount(system.data?.completed_predictions ?? history.data?.total)}
        detail="Stored workspace analyses" loading={system.isPending && history.isPending} />
      <DataCard label="Active model ROC-AUC" icon={ChartNoAxesCombined} value={formatAuc(roc)}
        detail={roc === undefined ? 'No active evaluation recorded' : `${evaluationLabel} · ${modelVersion(model.data?.model)}`}
        loading={model.isPending || (metric.isPending && experiments.isPending)} />
    </div>

    <div className="research-columns overview-panels">
      <DatasetSnapshot data={dataset.data} pending={dataset.isPending} error={dataset.error} />
      <ModelSnapshot model={model.data} error={model.error} loading={model.isPending} latest={latest}
        current={active} heldOut={heldOut} device={system.data?.device} />
    </div>

    <div className="research-columns overview-panels">
      <Panel title="Research activity" description="Updates across this workspace">
        <ul className="research-activity">
          {history.data?.items.slice(0, 2).map(item => <ActivityRow key={item.id} icon={ScanLine}
            title={`${item.prediction.label} classification`} description={modelVersion(item.model)}
            time={item.created_at} to={`/history?id=${encodeURIComponent(item.id)}`} />)}
          {latest && <ActivityRow icon={FlaskConical} title={experimentName(latest)}
            description="Latest completed experiment" time={latest.completed_at} to="/training" />}
          {dataset.data?.passed && <ActivityRow icon={ShieldCheck} title="Dataset audit verified"
            description="Current manifest and patient allocations" to="/dataset" />}
          {latestPrediction && <ActivityRow icon={FileText} title="Latest research report" description="Print-ready analysis report"
            href={endpoint(`/predictions/${latestPrediction.id}/report`)} />}
          {trainingActive && <ActivityRow icon={Activity} title="Training is in progress"
            description="Open the live job workspace" to="/training" />}
        </ul>
        {history.isSuccess && !latestPrediction && <p className="activity-empty">
          No predictions yet. <Link to="/analysis">Start a retinal analysis <ArrowRight size={14} /></Link>
        </p>}
        {history.isPending && !latest && !dataset.data?.passed && <Waiting />}
        {history.error && <ErrorNotice error={history.error} />}
      </Panel>
      <Panel className="research-scope-panel" title="Research scope">
        <div className="research-scope-mark"><ShieldCheck size={25} aria-hidden="true" /></div>
        <p>CardioVision studies how retinal photographs and vessel measurements relate to a CIMT-derived dataset label.</p>
        <p>Scores and visualizations support exploratory research. Clinical use requires independent validation.</p>
      </Panel>
    </div>
  </div>
}

function downloadAudit(audit: DatasetSummary) {
  const file = new Blob([JSON.stringify(audit, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(file)
  const link = document.createElement('a')
  link.href = url
  link.download = 'cardiovision-aggregate-audit.json'
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 0)
}

function IntegrityFacts({ audit }: { audit: DatasetSummary }) {
  const outcomes = [
    { label: 'Missing images', count: getCount(audit, 'missing_images'), icon: Images },
    { label: 'Corrupt images', count: getCount(audit, 'corrupt_images'), icon: AlertTriangle },
    { label: 'Invalid images', count: getCount(audit, 'invalid_images'), icon: FileBarChart2 },
    { label: 'Unreferenced files', count: getCount(audit, 'unreferenced_images'), icon: FileText },
    { label: 'Duplicate groups', count: getCount(audit, 'duplicate_pixel_groups'), icon: Layers3 },
    { label: 'Excluded patients', count: getCount(audit, 'quarantined_patients'), icon: ShieldCheck },
  ]
  return <div className="integrity-grid">{outcomes.map(({ label, count, icon: Icon }) =>
    <div className="integrity-fact" key={label}>
      <span><Icon size={17} aria-hidden="true" />{label}</span><strong>{displayCount(count)}</strong>
    </div>)}</div>
}

function DatasetProvenance({ audit }: { audit: DatasetSummary }) {
  const fields = [...new Set(audit.metadata_schemas?.flatMap(schema => schema.fields))]
  const fingerprints = [
    ['Dataset fingerprint', audit.dataset_sha256],
    ['Manifest fingerprint', audit.manifest_sha256],
    ['Metadata fingerprint', audit.metadata_sha256],
  ] as const
  return <Panel title="Dataset structure" description="Image format, metadata fields and audited fingerprints">
    <dl className="system-values">
      <div><dt>Manifest status</dt><dd>{audit.passed && audit.manifest_sha256 ? 'Verified and available to the pipeline' :
        audit.manifest_sha256 ? 'Recorded, current audit unverified' : 'Unavailable'}</dd></div>
      {Object.entries(audit.image_sizes ?? {}).map(([size, count]) =>
        <div key={size}><dt>Image dimensions</dt><dd>{size.replace('x', ' × ')} · {displayCount(count)} images</dd></div>)}
      {Object.entries(audit.image_modes ?? {}).map(([mode, count]) =>
        <div key={mode}><dt>Color mode</dt><dd>{mode} · {displayCount(count)} images</dd></div>)}
    </dl>
    {fields.length > 0 && <div className="metadata-fields"><h3>Observed metadata fields</h3>
      <div>{fields.map(field => <code key={field}>{field}</code>)}</div></div>}
    {fingerprints.some(([, value]) => value) && <details className="research-details">
      <summary><Fingerprint size={16} /> Audit fingerprints</summary>
      {fingerprints.map(([label, value]) => value && <div className="fingerprint-row" key={label}>
          <span>{label}</span><code>{value}</code>
      </div>)}
    </details>}
  </Panel>
}

export function DatasetPage() {
  const audit = useApi<DatasetSummary>('/dataset/audit')
  const data = audit.data
  return <div className="research-page">
    <PageTitle title="Dataset intelligence" eyebrow="Dataset audit"
      description="Inspect image integrity, class balance and patient-level research cohorts."
      action={<Button type="button" variant="outline" disabled={!data?.available} onClick={() => data && downloadAudit(data)}>
        <ArrowDownToLine size={16} /> Download audit
      </Button>} />
    {audit.error ? <ErrorNotice error={audit.error} /> : audit.isPending ? <Waiting /> : data && <>
      {data.message && <Notice>{data.message}</Notice>}
      <div className="research-kpis">
        <DataCard label="Patient records" icon={Database} value={displayCount(getCount(data, 'patient_records'))} detail="Metadata entries in the audit" />
        <DataCard label="Discovered images" icon={Images} value={displayCount(getCount(data, 'discovered_images'))} detail="Files found in the dataset" />
        <DataCard label="Decoded referenced images" icon={ScanLine} value={displayCount(getCount(data, 'valid_images'))} detail="Images verified by the audit" />
        <DataCard label="Blocking issues" icon={ShieldCheck} value={displayCount(data.blocking_issue_count)} detail="Issues that prevent training" />
      </div>
      <div className="research-columns dataset-cohorts">
        <Panel title="Patient cohorts" description="An individual patient and their paired eyes belong to one split."
          action={<AuditStatus dataset={data} />}>
          <SplitTable data={data.split_summary} showBar />
        </Panel>
        <Panel title="Class balance" description="CIMT-derived dataset labels">
          <ClassDistribution data={data} detailed />
        </Panel>
      </div>
      <Panel title="Integrity findings" description="File validation and duplicate handling in the current audit.">
        <IntegrityFacts audit={data} />
        {Boolean(getCount(data, 'quarantined_patients')) && <div className="research-caution">
          <AlertTriangle size={17} aria-hidden="true" />
          <div><strong>Duplicate-linked training records excluded</strong>
            <p>The audit excludes conflicting labels and redundant images from eligible sampling. The patient-level validation and test assignments are preserved.</p></div>
        </div>}
        {Object.entries(data.issue_counts ?? {}).some(([, value]) => value > 0) &&
          <details className="research-details"><summary><Binary size={16} /> Audit finding counts</summary>
            <dl className="system-values">{Object.entries(data.issue_counts ?? {}).map(([key, value]) =>
              <div key={key}><dt>{displayName(key)}</dt><dd>{displayCount(value)}</dd></div>)}</dl>
          </details>}
      </Panel>
      <DatasetProvenance audit={data} />
    </>}
  </div>
}

const metricDefinitions = {
  accuracy: ['Accuracy', 'The fraction of all patients classified correctly.'],
  balanced_accuracy: ['Balanced accuracy', 'The mean of sensitivity and specificity, weighting each class equally.'],
  precision: ['Precision', 'The fraction of Abnormal calls that were labeled Abnormal in the dataset.'],
  recall: ['Sensitivity', 'The fraction of Abnormal cases classified Abnormal. Also called recall.'],
  specificity: ['Specificity', 'The fraction of Normal cases classified Normal.'],
  f1: ['F1 score', 'The harmonic mean of precision and recall for the Abnormal class.'],
  macro_f1: ['Macro F1', 'The unweighted average of the F1 score for both classes.'],
  roc_auc: ['ROC-AUC', 'Area under the ROC curve across decision thresholds.'],
  pr_auc: ['PR-AUC', 'The recorded average precision summary of the precision–recall curve.'],
  brier_score: ['Brier score', 'Mean squared difference between predicted probabilities and binary labels. Lower is better.'],
  expected_calibration_error: ['Calibration error', 'The average gap between model probabilities and observed outcomes across score bins.'],
} as const

function finite(value: unknown) {
  return typeof value === 'number' && Number.isFinite(value) ? value : undefined
}

function metricText(name: string, value?: number) {
  return name.endsWith('_auc') || name === 'brier_score' ? formatAuc(value) : percent(value)
}

function ClassificationMetrics({ metrics, provenance }: { metrics: Record<string, unknown>; provenance: string }) {
  return <div className="research-metric-grid">
    {Object.entries(metricDefinitions).flatMap(([key, [label, definition]]) => {
      const value = finite(metrics[key] ?? (key === 'recall' ? metrics.sensitivity : undefined))
      return value === undefined ? [] : [<div className="research-metric" key={key}>
        <span>{label}<span className="metric-help" tabIndex={0} aria-label={definition}><CircleHelp size={13} aria-hidden="true" />
          <span aria-hidden="true">{definition}</span></span></span>
        <strong>{metricText(key, value)}</strong><small>{provenance}</small>
      </div>]
    })}
  </div>
}

function ConfusionMatrix({ data, provenance }: { data?: Evaluation['data']; provenance: string }) {
  const candidate = Array.isArray(data) ? data : data?.matrix ?? data?.confusion_matrix
  const matrix = Array.isArray(candidate) && candidate.length === 2 &&
    candidate.every(row => Array.isArray(row) && row.length === 2 && row.every(value => finite(value) !== undefined))
    ? candidate as number[][] : undefined
  const labels = ['Normal', 'Abnormal']
  return <Panel title="Confusion matrix" description={provenance} className="research-confusion">
    {matrix ? <table>
      <thead><tr><th scope="col">Actual / predicted</th>{labels.map(label => <th scope="col" key={label}>{label}</th>)}</tr></thead>
      <tbody>{matrix.map((row, index) => <tr key={labels[index]}>
        <th scope="row">{labels[index]}</th>
        {row.map((value, column) => <td key={labels[column]} className={index === column ? 'matrix-correct' : 'matrix-mismatch'}>
          <strong>{displayCount(value)}</strong><span>{index === column ? 'Correct classification' : 'Incorrect classification'}</span>
        </td>)}
      </tr>)}</tbody>
    </table> : <Empty>No confusion matrix has been recorded for this cohort.</Empty>}
  </Panel>
}

function ModelComparison({ records, select }: { records: Experiment[]; select: (id: string) => void }) {
  const items = records.flatMap(record => {
    const id = experimentKey(record)
    return id && record.validation?.roc_auc !== undefined ? [{ id, record }] : []
  })
  return <Panel title="Model comparison" description="Validation results by recorded experiment, aligned by evaluation cohort.">
    {items.length ? <div className="table-wrap comparison-table"><table>
      <thead><tr><th scope="col">Experiment</th><th scope="col">Validation ROC-AUC</th><th scope="col">Accuracy</th><th scope="col">Balanced accuracy</th></tr></thead>
      <tbody>{items.map(({ record, id }) => <tr key={id}>
        <th scope="row"><button type="button" onClick={() => select(id)}>{experimentName(record)}</button><code>{id}</code></th>
        <td><div className="comparison-value"><span aria-hidden="true"><i style={{ width: percent(record.validation?.roc_auc) }} /></span><strong>{formatAuc(record.validation?.roc_auc)}</strong></div></td>
        <td>{percent(record.validation?.accuracy)}</td><td>{percent(record.validation?.balanced_accuracy)}</td>
      </tr>)}</tbody>
    </table></div> : <Empty>No validation experiments have been recorded.</Empty>}
  </Panel>
}

function EvaluationDetails({ metrics, provenance }: { metrics: Record<string, unknown>; provenance: string }) {
  const intervals = metrics.bootstrap_95_ci as Record<string, [number, number]> | undefined
  const groups = metrics.subgroups as Record<string, {
    patients: number; roc_auc?: number; sensitivity?: number; specificity?: number
  }> | undefined
  if (!intervals && !groups) return null
  return <div className="research-columns evaluation-details">
    {intervals && <Panel title="95% bootstrap confidence intervals" description={provenance}>
      <dl className="system-values">{Object.entries(intervals).map(([name, bounds]) => <div key={name}>
        <dt>{displayName(name)}</dt><dd>{metricText(name, bounds[0])} – {metricText(name, bounds[1])}</dd>
      </div>)}</dl>
    </Panel>}
    {groups && Object.keys(groups).length > 0 && <Panel title="Held-out subgroups" description={provenance}>
      <div className="table-wrap"><table>
        <thead><tr><th scope="col">Group</th><th scope="col">Patients</th><th scope="col">ROC-AUC</th><th scope="col">Sensitivity</th><th scope="col">Specificity</th></tr></thead>
        <tbody>{Object.entries(groups).map(([name, row]) => <tr key={name}><th scope="row">{displayName(name)}</th>
          <td>{displayCount(row.patients)}</td><td>{formatAuc(row.roc_auc)}</td>
          <td>{percent(row.sensitivity)}</td><td>{percent(row.specificity)}</td>
        </tr>)}</tbody>
      </table></div>
    </Panel>}
  </div>
}

export function Performance() {
  const [params, setParams] = useSearchParams()
  const partition = params.get('split') === 'test' ? 'test' : 'validation'
  const experiment = params.get('experiment') ?? ''
  const query = `?split=${partition}${experiment ? `&experiment_id=${encodeURIComponent(experiment)}` : ''}`
  const result = useApi<Evaluation>(`/evaluation/metrics${query}`)
  const confusion = useApi<Evaluation>(`/evaluation/confusion-matrix${query}`)
  const experiments = useApi<Results<Experiment>>('/experiments')
  const items = experiments.data?.items ?? []
  const selected = items.find(item => experimentKey(item) === (result.data?.experiment_id ?? experiment))
  const metrics = result.data?.available && !Array.isArray(result.data.data) ? result.data.data ?? undefined : undefined
  const partitionLabel = displayName(partition)
  const model = selected ? modelVersion(selected.model) : undefined
  const provenance = model && model !== '—' ? `${partitionLabel} · ${model}` : partitionLabel
  function setFilter(name: 'split' | 'experiment', value: string) {
    const updated = new URLSearchParams(params)
    if (value) updated.set(name, value)
    else updated.delete(name)
    setParams(updated, { replace: true })
  }
  function compareExperiment(id: string) {
    const updated = new URLSearchParams(params)
    updated.set('split', 'validation')
    updated.set('experiment', id)
    setParams(updated, { replace: true })
    document.getElementById('evaluation-header')?.scrollIntoView({ block: 'start' })
  }
  return <div className="research-page">
    <PageTitle title="Model performance" eyebrow="Evaluation laboratory" description="Compare experimental classifiers with cohort-specific metrics and evaluation curves." />
    <section className="evaluation-filter" id="evaluation-header" aria-label="Evaluation configuration">
      <div className="evaluation-filter-intro">
        <span className="research-icon"><FileBarChart2 size={19} /></span>
        <div><strong>{selected ? experimentName(selected) : 'Experiment evaluation'}</strong>
          <small>{result.data?.experiment_id ?? (result.isPending ? 'Resolving experiment' : 'No experiment selected')}</small></div>
      </div>
      <div className="evaluation-controls">
        <label>Experiment <select value={experiment} onChange={event => setFilter('experiment', event.target.value)}>
          <option value="">Active checkpoint or latest</option>
          {items.map(item => {
            const key = experimentKey(item)
            return key ? <option key={key} value={key}>{experimentName(item)} · {key}</option> : null
          })}
        </select></label>
        <label>Partition <select value={partition} onChange={event => setFilter('split', event.target.value)}>
          <option value="validation">Validation</option><option value="test">Held-out test</option>
        </select></label>
      </div>
    </section>
    {result.error ? <ErrorNotice error={result.error} /> : result.isPending ? <Waiting /> : <>
      <Panel title="Classification metrics" description={`${provenance}${finite(metrics?.patients) !== undefined ?
        ` · ${displayCount(finite(metrics?.patients))} patients` : ''}`}
        action={<Pill>{partitionLabel}</Pill>}>
        {metrics ? <>
          <ClassificationMetrics metrics={metrics} provenance={partitionLabel} />
          {performanceConcern(finite(metrics.specificity), partition)}
        </> : <Empty>No metrics have been recorded for this experiment on the {partitionLabel.toLowerCase()} cohort.</Empty>}
      </Panel>
      <Suspense fallback={<Waiting />}>
        <ResearchCharts query={query} provenance={provenance} epochs={selected?.history ?? []}
          matrix={confusion.error ? <ErrorNotice error={confusion.error} /> : confusion.isPending ? <Waiting /> :
            <ConfusionMatrix data={confusion.data?.data} provenance={provenance} />} />
      </Suspense>
      {metrics && <EvaluationDetails metrics={metrics} provenance={provenance} />}
    </>}
    {experiments.error ? <ErrorNotice error={experiments.error} /> : experiments.isPending ? <Waiting /> :
      <ModelComparison records={items} select={compareExperiment} />}
    <details className="research-details notebook-details">
      <summary><FileText size={16} /> Historical notebook evaluations</summary>
      <p className="secondary">The workspace shows recorded, audited evaluations. Earlier notebook results used their original experimental processes.</p>
    </details>
  </div>
}

function bytes(value?: number) {
  if (value === undefined || !Number.isFinite(value) || value < 0) return '—'
  if (value < 1024) return `${value} B`
  if (value < 1024 ** 2) return `${(value / 1024).toFixed(1)} KiB`
  if (value < 1024 ** 3) return `${(value / 1024 ** 2).toFixed(1)} MiB`
  return `${(value / 1024 ** 3).toFixed(1)} GiB`
}

export function System() {
  const system = useApi<SystemStatus>('/system/status?verify_model=true', 15_000)
  const backend = system.data
  const model = backend?.model
  const modes = { 'application-only': 'Application-Only', 'quick-demo': 'Quick Demo', 'full-research': 'Full Research' }
  const storage = backend?.storage
  const capacity = storage?.total_bytes
  const free = storage?.free_bytes
  const used = capacity && free !== undefined ? Math.max(0, Math.min(1, 1 - free / capacity)) : undefined
  const systemCards = [
    { label: 'API connectivity', icon: Server, value: system.error ? 'Offline' : backend?.status === 'ok' ? 'Online' : 'Checking', detail: 'Local backend health' },
    { label: 'Compute device', icon: Cpu, value: backend?.device === 'unavailable' ? 'Unavailable' : backend?.device?.toUpperCase() ?? '—', detail: 'Active runtime device' },
    { label: 'Model checkpoint', icon: Layers3, value: system.error ? 'Unavailable' : model?.available ? 'Available' : model ? 'Unavailable' : 'Checking', detail: modelVersion(model?.model) },
  ]
  return <div className="research-page">
    <PageTitle title="System settings" description="Monitor the API, local runtime, active checkpoint and workspace storage." />
    <div className="research-kpis system-kpis">{systemCards.map(card => <DataCard key={card.label} {...card} />)}</div>
    <div className="research-columns">
      <Panel title="Backend runtime" action={<span className="research-icon"><Activity size={18} /></span>}>
        {system.error ? <ErrorNotice error={system.error} /> : system.isPending ? <Waiting /> : <dl className="system-values">
          <div><dt>Application version</dt><dd>{appPackage.version}</dd></div>
          <div><dt>API version</dt><dd>{backend?.version}</dd></div>
          <div><dt>Deployment mode</dt><dd>{backend?.mode ? modes[backend.mode] : '—'}</dd></div>
          <div><dt>SQLite</dt><dd>{backend?.database_initialized === true ? 'Ready' : 'Unavailable'}</dd></div>
          <div><dt>Python</dt><dd>{backend?.python ?? '—'}</dd></div>
          <div><dt>PyTorch</dt><dd>{backend?.pytorch ?? '—'}</dd></div>
          <div><dt>Active training job</dt><dd>{backend?.active_training_job ?
            <Link className="panel-link" to="/training">{backend.active_training_job}</Link> : 'None'}</dd></div>
        </dl>}
      </Panel>
      <Panel title="Compute acceleration" description="Availability reported by the backend runtime"
        action={<span className="research-icon"><Gauge size={18} /></span>}>
        {system.error ? <ErrorNotice error={system.error} /> : system.isPending ? <Waiting /> :
          <div className="accelerator-list">{(['cpu', 'mps', 'cuda'] as const).map(key =>
            <div className="accelerator-item" key={key}><Cpu size={17} /><strong>{key.toUpperCase()}</strong>
              <Pill good={backend?.accelerators?.[key] === true}>{backend?.accelerators?.[key] === true ?
                'Available' : backend?.accelerators?.[key] === false ? 'Unavailable' : 'Unknown'}</Pill>
            </div>)}</div>}
      </Panel>
      <Panel title="Model registry" description="Selected checkpoint metadata" action={<span className="research-icon"><Workflow size={18} /></span>}>
        {system.error ? <ErrorNotice error={system.error} /> : system.isPending ? <Waiting /> : model ? <>
          <Pill good={model.available}>{model.available ? 'Checkpoint available' : 'Checkpoint unavailable'}</Pill>
          <dl className="system-values">
            <div><dt>Inference load</dt><dd>{model.load_status === 'loaded' ? 'Verified' : model.load_status === 'failed' ? 'Failed' : 'Unavailable'}</dd></div>
            <div><dt>Model version</dt><dd>{modelVersion(model.model)}</dd></div>
            <div><dt>Architecture</dt><dd>{displayName(model.model?.architecture ?? '—')}</dd></div>
            <div><dt>Input eye</dt><dd>{model.model?.eye_mode ?? '—'}</dd></div>
            <div><dt>Decision threshold</dt><dd>{percent(model.model?.threshold)}</dd></div>
          </dl>
          {!model.available && <p className="secondary">{model.reason ?? model.message ?? 'Promote a research checkpoint to enable inference.'}</p>}
        </> : <Empty>Checkpoint status is unavailable.</Empty>}
      </Panel>
      <Panel title="Storage and retention" description="Workspace capacity and upload handling"
        action={<span className="research-icon"><HardDrive size={18} /></span>}>
        {system.error ? <ErrorNotice error={system.error} /> : system.isPending ? <Waiting /> : storage ? <>
          <div className="storage-headline"><strong>{bytes(free)} free</strong><span>{bytes(capacity)} total</span></div>
          {used !== undefined && <progress max={1} value={used} aria-label="Used storage capacity">{percent(used)}</progress>}
          <dl className="system-values">
            <div><dt>Maximum upload</dt><dd>{bytes(storage.max_upload_bytes)}</dd></div>
            <div><dt>Retained prediction media</dt><dd>{storage.media_retention_hours === undefined ? '—' :
              storage.media_retention_hours === 0 ? 'Retention disabled' : `${storage.media_retention_hours} hours`}</dd></div>
          </dl>
        </> : <Empty>Storage information is unavailable.</Empty>}
      </Panel>
    </div>
    <Panel title="Workspace data" description="Audit status and live service documentation">
      <div className="workspace-data"><span className="research-icon"><GitBranch size={18} /></span>
        <div><strong>China-Fundus-CIMT</strong><small>{!system.error && backend?.dataset?.passed ? 'Verified patient-level cohorts' : 'Dataset audit unavailable'}</small></div>
        <Link className="panel-link" to="/dataset">Open dataset <ArrowRight size={15} /></Link>
        <a className="panel-link" href="/docs" target="_blank" rel="noreferrer">API documentation <ArrowUpRight size={15} /></a>
      </div>
    </Panel>
  </div>
}
