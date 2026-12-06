import { useEffect, useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import {
  Activity, ArrowDown, ArrowRight, BadgeCheck, Check, ChevronLeft, ChevronRight, CircleDot, Cpu,
  FlaskConical, Layers3, Play, RefreshCw, ShieldCheck, SlidersHorizontal, Terminal,
} from 'lucide-react'
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import {
  ApiError, displayCount, formatAuc, formatDateTime, modelVersion, percent, request,
  type DatasetSummary, type Epoch, type Experiment, type Job, type JobLog, type JobStatus, type ModelStatus,
  type Results, type SystemStatus, type TrainingOptions,
} from './api'
import { Button } from './components/ui/button'
import { Empty, ErrorNotice, Notice, PageTitle, Panel, Pill, useApi, useToast, Waiting } from './ui'
import './training.css'

const STORAGE_KEY = 'cardiovision-training-job'
const LOG_PAGE_SIZE = 100
const JOB_LABELS: Record<JobStatus, string> = {
  queued: 'Queued', running: 'Running', completed: 'Completed', failed: 'Failed',
}
const EYE_LABELS: Record<string, string> = {
  right: 'Right eye', left: 'Left eye', bilateral: 'Both eyes · patient aggregation',
}
const ARCHITECTURES: Record<string, string> = {
  efficientnet_b0: 'EfficientNet-B0',
  random_forest: 'Random Forest',
  extra_trees: 'Extra Trees',
  gradient_boosting: 'Gradient Boosting',
  svm: 'Support Vector Machine',
}

function active(status?: JobStatus) {
  return status === 'queued' || status === 'running'
}

function experimentId(experiment: Experiment) {
  return experiment.experiment_id ?? experiment.id ?? ''
}

function architecture(experiment: Experiment) {
  const name = experiment.model?.architecture ?? experiment.architecture
  return name ? ARCHITECTURES[name] ?? name : '—'
}

function readLastJob() {
  try { return localStorage.getItem(STORAGE_KEY) ?? '' } catch { return '' }
}

function storeLastJob(id: string) {
  try {
    if (id) localStorage.setItem(STORAGE_KEY, id)
    else localStorage.removeItem(STORAGE_KEY)
  } catch { /* The active job is also discoverable from system status. */ }
}

export function Training() {
  const [lastJobId, setLastJobId] = useState(readLastJob)
  const [selectedId, setSelectedId] = useState('')
  const dataset = useApi<DatasetSummary>('/dataset/summary')
  const system = useApi<SystemStatus>('/system/status', 8_000)
  const experiments = useApi<Results<Experiment>>('/experiments')
  const model = useApi<ModelStatus>('/model/status')
  const client = useQueryClient()
  const toast = useToast()
  const liveId = system.data?.active_training_job
  const jobId = liveId ?? lastJobId
  const jobPath = `/training/jobs/${encodeURIComponent(jobId)}`
  const job = useQuery<Job>({
    queryKey: [jobPath],
    queryFn: ({ signal }) => request(jobPath, { signal: AbortSignal.any([signal, AbortSignal.timeout(20_000)]) }),
    enabled: Boolean(jobId),
    refetchInterval: query => active(query.state.data?.status) ? 2_500 : false,
  })
  const records = experiments.data?.items ?? []
  const activeId = model.data?.available ? model.data.experiment_id ?? model.data.model?.experiment_id : undefined
  const selected = records.find(row => experimentId(row) === selectedId) ?? records[0]

  useEffect(() => {
    if (!liveId) return
    storeLastJob(liveId)
    setLastJobId(liveId)
  }, [liveId])

  useEffect(() => {
    if (job.data?.status !== 'completed' && job.data?.status !== 'failed') return
    void client.invalidateQueries({ queryKey: ['/system/status'] })
    if (job.data.status === 'completed') void client.invalidateQueries({ queryKey: ['/experiments'] })
  }, [client, job.data?.status, jobId])

  const promotion = useMutation({
    mutationFn: (id: string) => request<ModelStatus>(`/experiments/${encodeURIComponent(id)}/promote`, { method: 'POST' }),
    onSuccess: (status) => {
      client.setQueryData(['/model/status'], status)
      if (status.available) toast('Checkpoint activated for retinal analysis.', 'success')
      void client.invalidateQueries({ predicate: query => {
        const path = String(query.queryKey[0])
        return path === '/system/status' || path.startsWith('/evaluation/')
      } })
    },
  })
  const start = useMutation({
    mutationFn: (options: TrainingOptions) => request<Job>('/training/jobs', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(options),
    }),
    onSuccess: data => {
      client.setQueryData([`/training/jobs/${encodeURIComponent(data.id)}`], data)
      storeLastJob(data.id)
      setLastJobId(data.id)
      toast('Training job queued.', 'success')
      void client.invalidateQueries({ queryKey: ['/system/status'] })
    },
  })

  const busy = start.isPending || Boolean(liveId) || active(job.data?.status)
  const canTrain = dataset.data?.passed === true && !dataset.isError && Boolean(system.data) && !system.isError && !busy
  const oldJobMissing = job.error instanceof ApiError && job.error.status === 404 && !liveId
  function clearJob() {
    storeLastJob('')
    setLastJobId('')
  }

  return <>
    <PageTitle title="Training center" description="Configure a reproducible run, monitor training, and review the checkpoints recorded for this workspace."
      action={<a className="button secondary-button" href="#experiment-history">Experiment history <ArrowDown size={15} /></a>} />

    <div className="training-context" aria-label="Training environment">
      <div><ShieldCheck size={18} aria-hidden="true" /><span>Dataset gate</span><Pill good={dataset.data?.passed && !dataset.isError}>{dataset.isPending ? 'Checking audit' : dataset.isError ? 'Unavailable' : dataset.data?.passed ? 'Audit passed' : 'Audit required'}</Pill></div>
      <div><Cpu size={18} aria-hidden="true" /><span>Default device</span><strong>{system.data?.device && !system.isError ? system.data.device.toUpperCase() : '—'}</strong></div>
      <div><Layers3 size={18} aria-hidden="true" /><span>Inference checkpoint</span><strong className="training-mono" title={activeId}>{model.isError ? 'Unavailable' : activeId ?? '—'}</strong></div>
    </div>

    <div className="training-workspace">
      <Panel title="Run configuration" description="EfficientNet-B0 training on the audited patient split." className="training-panel"
        action={<SlidersHorizontal size={19} aria-hidden="true" />}>
        {dataset.error && <ErrorNotice error={dataset.error} />}
        {!dataset.isPending && !dataset.error && !dataset.data?.passed && <Notice>
          {dataset.data?.message ?? 'Training requires a passing dataset audit.'} <Link to="/dataset">View dataset intelligence</Link>
        </Notice>}
        {system.error && <ErrorNotice error={system.error} />}
        <RunForm
          accelerators={system.data?.accelerators} pending={start.isPending}
          busy={busy} canTrain={canTrain} onStart={options => start.mutate(options)}
        />
        {start.error && <ErrorNotice error={start.error} />}
      </Panel>

      <Panel title="Execution monitor" description="Job state, recorded epochs, and backend logs." className="training-panel"
        action={job.data && <JobState status={job.data.status} />}>
        {!jobId ? <div className="training-job-empty"><Terminal size={30} aria-hidden="true" /><strong>No training job selected</strong><p>Start a run to follow its state, epoch measurements, and logs here.</p></div>
          : oldJobMissing ? <><Notice>This job is unavailable in the current workspace.</Notice><Button type="button" variant="outline" onClick={clearJob}>Dismiss job</Button></>
            : job.error ? <ErrorNotice error={job.error} />
              : job.data ? <JobProgress job={job.data} key={job.data.id} /> : <Waiting />}
      </Panel>
    </div>

    <div id="experiment-history" className="training-anchor">
      <Panel title="Experiment history" description="Compare recorded checkpoints on their original evaluation partitions."
        action={<Button type="button" variant="outline" disabled={experiments.isFetching} onClick={() => void experiments.refetch()}><RefreshCw size={15} /> Refresh</Button>}>
        {experiments.error ? <ErrorNotice error={experiments.error} /> : experiments.isPending ? <Waiting /> : records.length ?
          <div className="table-wrap"><table className="training-table"><thead><tr>
            <th scope="col">Experiment</th><th scope="col">Architecture</th><th scope="col">Validation ROC-AUC</th>
            <th scope="col">Held-out ROC-AUC</th><th scope="col">Inference</th>
          </tr></thead><tbody>
            {records.map(row => {
              const id = experimentId(row)
              const isCurrent = Boolean(id && id === activeId)
              const isSelected = selected === row
              return <tr key={id} className={isSelected ? 'training-selected' : undefined}>
                <th scope="row"><button className="training-run-link" type="button" aria-pressed={isSelected} onClick={() => setSelectedId(id)}>
                  <span className="training-mono">{id}</span><span>{formatDateTime(row.completed_at)}</span>
                </button></th>
                <td>{architecture(row)}</td><td className="training-mono">{formatAuc(row.validation?.roc_auc)}</td>
                <td className="training-mono">{formatAuc(row.test?.roc_auc)}</td>
                <td>{isCurrent ? <Pill good>Active checkpoint</Pill> : promotable(row) ? <span className="training-available">Eligible</span> : '—'}</td>
              </tr>
            })}
          </tbody></table></div> : <Empty>No experiments have been recorded. Start a training run to review a checkpoint here.</Empty>}
      </Panel>
    </div>

    {selected && <ExperimentReview
      experiment={selected} activeId={activeId} onPromote={() => promotion.mutate(experimentId(selected))}
      activating={promotion.isPending} activationError={promotion.error}
      activationMessage={promotion.isSuccess && promotion.data.experiment_id === experimentId(selected) ? 'This checkpoint is active for retinal analysis.' : undefined}
    />}
  </>
}

function RunForm({ accelerators, pending, busy, canTrain, onStart }: {
  accelerators?: SystemStatus['accelerators']; pending: boolean; busy: boolean; canTrain: boolean;
  onStart: (options: TrainingOptions) => void
}) {
  const [objective, setObjective] = useState<TrainingOptions['threshold_objective']>('f1')
  const [formError, setFormError] = useState('')
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!canTrain) return
    const form = new FormData(event.currentTarget)
    const learningRate = Number(form.get('learning_rate'))
    if (!Number.isFinite(learningRate) || learningRate <= 0 || learningRate > 0.1) {
      setFormError('Enter a learning rate greater than zero and no higher than 0.1.')
      return
    }
    setFormError('')
    onStart({
      architecture: 'efficientnet_b0',
      eye_mode: form.get('eye_mode') as TrainingOptions['eye_mode'],
      epochs: Number(form.get('epochs')),
      batch_size: Number(form.get('batch_size')),
      learning_rate: learningRate,
      seed: Number(form.get('seed')),
      device: form.get('device') as TrainingOptions['device'],
      pretrained: form.has('pretrained'),
      freeze_backbone: form.has('freeze_backbone'),
      threshold_objective: objective,
      target_sensitivity: objective === 'sensitivity' ? Number(form.get('target_sensitivity')) : 0.9,
    })
  }

  return <form className="training-form" onSubmit={submit}>
    <fieldset>
      <legend>Model and data</legend>
      <div className="field-grid training-fields">
        <label>Architecture <select name="architecture"><option value="efficientnet_b0">EfficientNet-B0</option></select></label>
        <label>Training eyes <select name="eye_mode">{Object.entries(EYE_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <label>Compute device <select name="device">
          <option value="auto">Automatic selection</option>
          <option value="cpu">CPU</option>
          <option value="mps" disabled={accelerators?.mps === false}>Apple MPS{accelerators?.mps === false ? ' · unavailable' : ''}</option>
          <option value="cuda" disabled={accelerators?.cuda === false}>NVIDIA CUDA{accelerators?.cuda === false ? ' · unavailable' : ''}</option>
        </select></label>
        <label>Random seed <input name="seed" type="number" min="0" max="4294967295" defaultValue="42" step="1" required /></label>
      </div>
    </fieldset>
    <fieldset>
      <legend>Optimization</legend>
      <div className="field-grid training-fields training-fields-three">
        <label>Epochs <input name="epochs" type="number" min="1" max="200" step="1" defaultValue="10" required /></label>
        <label>Batch size <input name="batch_size" type="number" min="1" max="256" step="1" defaultValue="32" required /></label>
        <label>Learning rate <input name="learning_rate" type="number" min="0" max="0.1" step="any" defaultValue="0.0001" required /></label>
      </div>
      <dl className="training-fixed">
        <div><dt>Optimizer</dt><dd>AdamW</dd></div>
        <div><dt>Loss function</dt><dd>Class-weighted cross-entropy</dd></div>
        <div><dt>Input resolution</dt><dd>Configured on server</dd></div>
      </dl>
      <div className="training-options">
        <label><input name="pretrained" type="checkbox" defaultChecked /><span>Initialize from ImageNet weights</span></label>
        <label><input name="freeze_backbone" type="checkbox" /><span>Train only the classifier head</span></label>
      </div>
    </fieldset>
    <fieldset>
      <legend>Decision threshold</legend>
      <div className="field-grid training-fields">
        <label>Validation objective <select name="threshold_objective" value={objective} onChange={event => setObjective(event.target.value as TrainingOptions['threshold_objective'])}>
          <option value="f1">Maximum F1</option><option value="sensitivity">Target sensitivity</option>
        </select></label>
        {objective === 'sensitivity' && <label>Target sensitivity <input name="target_sensitivity" type="number" min="0.01" max="1" step="0.01" defaultValue="0.90" required /></label>}
      </div>
    </fieldset>
    {formError && <Notice error>{formError}</Notice>}
    <div className="training-submit">
      <Button type="submit" disabled={!canTrain}><Play size={16} />{pending ? 'Queuing…' : 'Start training'}</Button>
      {busy && !pending && <span>One training job can run at a time.</span>}
    </div>
  </form>
}

function JobState({ status }: { status: JobStatus }) {
  return <span className={`training-state is-${status}`}>
    {status === 'completed' ? <Check size={14} /> : status === 'running' ? <Activity size={14} /> : <CircleDot size={14} />}
    {JOB_LABELS[status]}
  </span>
}

function JobProgress({ job }: { job: Job }) {
  const history = job.history ?? []
  const latest = history.at(-1)
  const target = job.options?.epochs
  return <div className="training-execution">
    <div className="training-job-id"><span>Job ID</span><code>{job.id}</code></div>
    <dl className="training-job-timestamps">
      <div><dt>Queued at</dt><dd>{formatDateTime(job.created_at)}</dd></div>
      <div><dt>{job.finished_at ? 'Finished at' : 'Started at'}</dt><dd>{formatDateTime(job.finished_at ?? job.started_at)}</dd></div>
    </dl>
    {job.error && <Notice error>{job.error}</Notice>}
    {target != null && <div className="training-progress">
      <div><span>Recorded epochs</span><strong>{history.length} / {target}</strong></div>
      <progress aria-label="Recorded epochs" value={Math.min(history.length, target)} max={target} />
    </div>}
    {latest ? <>
      <div className="training-epoch-metrics">
        <div><span>Training loss</span><strong>{latest.train_loss.toFixed(3)}</strong></div>
        <div><span>Validation loss</span><strong>{latest.validation_loss.toFixed(3)}</strong></div>
        <div><span>Validation ROC-AUC</span><strong>{formatAuc(latest.validation_roc_auc)}</strong></div>
      </div>
      <EpochChart history={history} />
    </> : <p className="training-log-note">Epoch metrics appear after the backend records validation results.</p>}
    <JobLogs id={job.id} status={job.status} />
    {job.status === 'completed' && <a href="#experiment-history" className="panel-link">Review recorded experiments <ArrowRight size={15} /></a>}
  </div>
}

function JobLogs({ id, status }: { id: string; status: JobStatus }) {
  const [offset, setOffset] = useState(0)
  const path = `/training/jobs/${encodeURIComponent(id)}/logs?offset=${offset}&limit=${LOG_PAGE_SIZE}`
  const logs = useQuery<JobLog>({
    queryKey: [path, status],
    queryFn: ({ signal }) => request(path, { signal: AbortSignal.any([signal, AbortSignal.timeout(20_000)]) }),
    refetchInterval: active(status) ? 3_000 : false,
  })
  return <section className="training-log" aria-label="Job console">
    <div className="training-log-header"><span><Terminal size={15} /> Training logs</span>{active(status) && <span>Live polling</span>}</div>
    {logs.error ? <ErrorNotice error={logs.error} /> : logs.isPending ? <p className="training-log-note" role="status">Loading job logs…</p>
      : logs.data.lines.length ? <pre tabIndex={0} aria-label="Training logs">{logs.data.lines.join('\n')}</pre>
        : <p className="training-log-note">No additional log lines.</p>}
    {(offset > 0 || logs.data?.lines.length === LOG_PAGE_SIZE) && <div className="training-log-pages">
      <button type="button" className="icon-button" aria-label="Previous log page" disabled={!offset} onClick={() => setOffset(Math.max(0, offset - LOG_PAGE_SIZE))}><ChevronLeft size={17} /></button>
      <span>Log page {Math.floor(offset / LOG_PAGE_SIZE) + 1}</span>
      <button type="button" className="icon-button" aria-label="Next log page" disabled={logs.data?.lines.length !== LOG_PAGE_SIZE} onClick={() => setOffset(logs.data?.next_offset ?? offset)}><ChevronRight size={17} /></button>
    </div>}
  </section>
}

function EpochChart({ history }: { history: Epoch[] }) {
  return <div className="training-chart" role="img" aria-label="Recorded training and validation loss by epoch">
    <ResponsiveContainer width="100%" height={198}>
      <LineChart data={history} accessibilityLayer margin={{ left: -12, right: 12, top: 12, bottom: 4 }}>
        <CartesianGrid vertical={false} stroke="var(--line)" strokeDasharray="3 4" />
        <XAxis dataKey="epoch" tickLine={false} stroke="var(--muted)" tick={{ fontSize: 10 }} allowDecimals={false} />
        <YAxis tickLine={false} stroke="var(--muted)" tick={{ fontSize: 10 }} width={51} domain={[0, 'auto']} />
        <Tooltip labelFormatter={label => `Epoch ${label}`} formatter={value => typeof value === 'number' ? value.toFixed(3) : value}
          contentStyle={{ background: 'var(--surface)', border: '1px solid var(--line)', borderRadius: 10, color: 'var(--foreground)' }} />
        <Legend wrapperStyle={{ fontSize: 11 }} />
        <Line name="Training loss" type="linear" dataKey="train_loss" stroke="var(--primary)" strokeWidth={2.3} isAnimationActive={false} dot={{ r: history.length === 1 ? 4 : 2 }} />
        <Line name="Validation loss" type="linear" dataKey="validation_loss" stroke="var(--training-validation)" strokeWidth={2.3} strokeDasharray="4 3" isAnimationActive={false} dot={{ r: history.length === 1 ? 4 : 2 }} />
      </LineChart>
    </ResponsiveContainer>
  </div>
}

function promotable(experiment: Experiment) {
  return Boolean(experimentId(experiment) && experiment.model?.architecture === 'efficientnet_b0' &&
    (experiment.model.eye_mode === 'left' || experiment.model.eye_mode === 'right'))
}

function ExperimentReview({ experiment, activeId, activating, activationError, activationMessage, onPromote }: {
  experiment: Experiment; activeId?: string; activating: boolean; activationError: Error | null; activationMessage?: string; onPromote: () => void
}) {
  const id = experimentId(experiment)
  const metadata = experiment.model
  const training = experiment.training
  const current = id && id === activeId
  const reviewedMetrics = [
    { name: 'Validation', values: experiment.validation },
    { name: 'Held-out test', values: experiment.test },
  ]
  return <Panel title="Checkpoint review" description={id} className="training-review"
    action={current ? <Pill good>Active checkpoint</Pill> : promotable(experiment) ?
      <Button type="button" variant="outline" onClick={onPromote} disabled={activating}><BadgeCheck size={16} />{activating ? 'Activating…' : 'Activate checkpoint'}</Button> : undefined}>
    {activationError && <ErrorNotice error={activationError} />}
    {activationMessage && <Notice>{activationMessage}</Notice>}
    <div className="training-review-grid">
      <div>
        <h3><FlaskConical size={17} /> Run configuration</h3>
        <dl className="key-values training-config-values">
          <div><dt>Architecture</dt><dd>{architecture(experiment)}</dd></div>
          <div><dt>Model version</dt><dd className="training-mono">{modelVersion(metadata)}</dd></div>
          <div><dt>Training eyes</dt><dd>{EYE_LABELS[metadata?.eye_mode ?? ''] ?? '—'}</dd></div>
          <div><dt>Image size</dt><dd>{metadata?.image_size ? `${metadata.image_size} × ${metadata.image_size} px` : '—'}</dd></div>
          {metadata?.architecture === 'efficientnet_b0' && <><div><dt>Optimizer</dt><dd>AdamW</dd></div><div><dt>Loss</dt><dd>Class-weighted cross-entropy</dd></div></>}
          <div><dt>Eligible training patients</dt><dd>{displayCount(training?.training_patients)}</dd></div>
          <div><dt>Batch size</dt><dd>{displayCount(training?.batch_size)}</dd></div>
          <div><dt>Initial learning rate</dt><dd className="training-mono">{training?.learning_rate ?? '—'}</dd></div>
          <div><dt>Random seed</dt><dd className="training-mono">{training?.seed ?? '—'}</dd></div>
          <div><dt>Compute device</dt><dd>{training?.device?.toUpperCase() ?? '—'}</dd></div>
        </dl>
      </div>
      <div>
        <h3><Activity size={17} /> Recorded evaluation</h3>
        <dl className="key-values training-config-values">
          <div><dt>Best validation checkpoint</dt><dd>{metadata?.best_epoch ? `Epoch ${metadata.best_epoch}` : '—'}</dd></div>
          <div><dt>Decision threshold</dt><dd className="training-mono">{percent(metadata?.threshold ?? experiment.threshold)}</dd></div>
          <div><dt>Checkpoint SHA-256</dt><dd className="training-mono" title={experiment.checkpoint_sha256}>{experiment.checkpoint_sha256?.slice(0, 12) ?? '—'}{experiment.checkpoint_sha256 && '…'}</dd></div>
        </dl>
        <div className="table-wrap"><table className="training-scores"><thead><tr>
          <th scope="col">Partition</th><th scope="col">ROC-AUC</th><th scope="col">Accuracy</th><th scope="col">Specificity</th>
        </tr></thead><tbody>{reviewedMetrics.map(({ name, values }) => <tr key={name}>
          <th scope="row">{name}</th><td>{formatAuc(values?.roc_auc)}</td><td>{percent(values?.accuracy)}</td><td>{percent(values?.specificity)}</td>
        </tr>)}</tbody></table></div>
        {!experiment.test && <p className="training-log-note">Held-out results have not been recorded for this checkpoint.</p>}
        {id && <Link className="panel-link" to={`/performance?experiment=${encodeURIComponent(id)}&split=validation`}>Open evaluation <ArrowRight size={14} /></Link>}
      </div>
    </div>
    {Boolean(experiment.history?.length) && <section className="training-review-epochs" aria-label="Experiment epoch history">
      <h3><Activity size={17} /> Learning curves</h3>
      <EpochChart history={experiment.history ?? []} />
      <details><summary>Recorded epoch metrics</summary><div className="table-wrap"><table><thead><tr>
        <th scope="col">Epoch</th><th scope="col">Training loss</th><th scope="col">Validation loss</th><th scope="col">Validation ROC-AUC</th>
      </tr></thead><tbody>{experiment.history?.map(epoch => <tr key={epoch.epoch}>
        <th scope="row">{epoch.epoch}</th><td>{epoch.train_loss.toFixed(4)}</td><td>{epoch.validation_loss.toFixed(4)}</td><td>{formatAuc(epoch.validation_roc_auc)}</td>
      </tr>)}</tbody></table></div></details>
    </section>}
  </Panel>
}
