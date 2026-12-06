import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Activity, Aperture, ArrowDownToLine, ArrowLeft, ArrowRight, ArrowUpRight, BookOpen, Check,
  ClipboardList, Cpu, Eye, FileText, History, LoaderCircle, Search, ShieldCheck, Trash2, X,
} from 'lucide-react'
import {
  endpoint, formatDateTime, modelVersion, percent, request, type ModelStatus,
  type Prediction, type Results, type SystemStatus, type Vascular, type VascularStatistics,
} from './api'
import { Empty, ErrorNotice, Notice, PageTitle, Panel, Pill, useApi, Waiting } from './ui'
import { Button } from './components/ui/button'
import { FundusUpload, useImageSelection } from './components/retinal/upload'
import { GradCamViewer } from './components/retinal/viewer'
import { ImageQualityDetails, PredictionResult, reportPath, UncertaintyDetails } from './components/retinal/result'
import { ExtractionMethod, VascularComparison, VascularData, vesselLabel, vesselValue } from './components/retinal/vascular'
import './studio.css'

const sessionKey = ['recent-prediction']
const sessionLifetime = 30 * 60 * 1000
const detailPath = (id: string) => `/predictions/${encodeURIComponent(id)}`
const historyPath = '/predictions/history'
const predictionQueries = (query: { queryKey: readonly unknown[] }) => {
  const path = String(query.queryKey[0])
  return path.startsWith(historyPath) || path === '/system/status'
}

function useRecentAnalysis() {
  return useQuery<Prediction>({ queryKey: sessionKey, enabled: false, staleTime: Infinity, gcTime: sessionLifetime }).data
}

function useSavedAnalysis(id: string) {
  const recent = useRecentAnalysis()
  const cached = id && recent?.id === id ? recent : undefined
  const path = detailPath(id)
  const query = useQuery({
    queryKey: [path], enabled: Boolean(id) && !cached,
    queryFn: ({ signal }) => request<Prediction>(path, { signal }),
  })
  return { data: cached ?? query.data, error: query.error, pending: Boolean(id) && !cached && query.isPending }
}

function useScrollTarget(active: boolean) {
  const location = useLocation()
  useEffect(() => {
    if (!active || !['#result', '#gradcam'].includes(location.hash)) return
    const target = document.getElementById(location.hash.slice(1))
    target?.scrollIntoView({ block: 'start' })
  }, [active, location.hash])
}

function AnalysisAction({ pending, disabled, label, pendingText }: {
  pending: boolean; disabled: boolean; label: string; pendingText: string
}) {
  return <>
    <Button type="submit" className="retinal-primary-action" disabled={disabled || pending}>
      {pending ? <LoaderCircle className="spin" size={18} aria-hidden="true" /> : <Activity size={18} aria-hidden="true" />}
      {pending ? pendingText : label}
      {!pending && <ArrowRight size={17} aria-hidden="true" />}
    </Button>
    {pending && <p className="retinal-progress" role="status">The server is processing the photograph. Results will appear here when analysis is complete.</p>}
  </>
}

export function Studio() {
  const model = useApi<ModelStatus>('/model/status')
  const status = useApi<SystemStatus>('/system/status')
  const selection = useImageSelection(status.data?.storage?.max_upload_bytes)
  const recent = useRecentAnalysis()
  const [eye, setEye] = useState('unknown')
  const [explain, setExplain] = useState(true)
  const [vascular, setVascular] = useState(false)
  const client = useQueryClient()
  const analyze = useMutation({
    mutationFn: (file: File) => {
      const body = new FormData()
      body.set('file', file)
      body.set('eye', eye)
      body.set('explain', String(explain))
      body.set('vascular', String(vascular))
      return request<Prediction>('/predictions', { method: 'POST', body })
    },
    onSuccess: result => {
      client.setQueryData(sessionKey, result)
      void client.invalidateQueries({ predicate: predictionQueries })
      requestAnimationFrame(() => document.getElementById('result')?.scrollIntoView({ block: 'start' }))
    },
  })
  const result = analyze.data ?? recent
  useScrollTarget(Boolean(result))
  const ready = Boolean(selection.file && selection.dimensions && !selection.error && model.data?.available)
  function submit(event: FormEvent) {
    event.preventDefault()
    if (selection.file && ready && !analyze.isPending) analyze.mutate(selection.file)
  }
  return <>
    <PageTitle title="Retinal analysis" description="Submit a fundus photograph for checkpoint-based classification and image attribution." />
    <form className="retinal-workbench" onSubmit={submit} aria-busy={analyze.isPending}>
      <Panel className="retinal-intake" title="Fundus image" description="Choose one retinal photograph to start the analysis.">
        <FundusUpload selection={selection} disabled={analyze.isPending} />
      </Panel>
      <Panel className="retinal-protocol" title="Analysis configuration" description="Select the eye and additional outputs for this run.">
        <fieldset className="retinal-fields" disabled={analyze.isPending}>
          <label className="retinal-field">Eye photographed <select value={eye} onChange={event => setEye(event.target.value)}>
            <option value="unknown">Unknown</option><option value="right">Right eye</option><option value="left">Left eye</option>
          </select></label>
          <label className="retinal-option"><Aperture size={18} className="retinal-option-icon" /><span><strong>Generate Grad-CAM</strong><small>Show image regions contributing to the class score.</small></span><input type="checkbox" aria-label="Generate Grad-CAM" checked={explain} onChange={event => setExplain(event.target.checked)} /></label>
          <label className="retinal-option"><Activity size={18} className="retinal-option-icon" /><span><strong>Extract vascular measurements</strong><small>Calculate exploratory density and topology features.</small></span><input type="checkbox" aria-label="Extract vascular measurements" checked={vascular} onChange={event => setVascular(event.target.checked)} /></label>
        </fieldset>
        {model.error ? <ErrorNotice error={model.error} /> : model.isPending ? <Waiting /> : <div className="retinal-model-readiness">
          <Cpu size={19} />
          <div><strong>{model.data.available ? 'Active checkpoint' : 'Checkpoint unavailable'}</strong>
            <small>{model.data.available ? modelVersion(model.data.model) : (model.data.reason ?? 'Select a trained checkpoint to run inference.')}</small>
            {model.data.model?.eye_mode && <small>Eye protocol · {model.data.model.eye_mode}</small>}
          </div>
          {model.data.available && <Check size={17} aria-label="Available" />}
        </div>}
        <AnalysisAction pending={analyze.isPending} disabled={!ready} label="Analyze image" pendingText="Analyzing image…" />
        {analyze.error && <ErrorNotice error={analyze.error} />}
      </Panel>
    </form>
    {result ? <PredictionResult result={result} /> : <div className="retinal-practice-note"><ShieldCheck size={16} /><p>Use images you have permission to analyze. The result classifies a CIMT-related research label.</p></div>}
  </>
}

export function ExplanationLab() {
  const [params, setParams] = useSearchParams()
  const recent = useRecentAnalysis()
  const requested = params.get('id') ?? (params.get('recent') ? recent?.id : undefined) ?? ''
  const { data: result, pending, error } = useSavedAnalysis(requested)
  const history = useApi<Results<Prediction>>(`${historyPath}?limit=50`)
  const options = history.data?.items.filter(row => row.explanation_available || row.id === requested) ?? []
  if (recent?.explanation && !options.some(row => row.id === recent.id)) options.unshift(recent)
  const recentFallback = !requested && params.get('recent')
  return <>
    <PageTitle title="Explainability laboratory" description="Compare the input photograph with the regions contributing to a model class score." />
    <Panel className="retinal-lab" title="Grad-CAM workspace" description="Select a saved analysis with retained imagery or open the current session result.">
      <div className="retinal-record-controls">
        <label className="retinal-field">Prediction <select value={requested} onChange={event => setParams(event.target.value ? { id: event.target.value } : {})}>
          <option value="">Select an analysis</option>
          {requested && !options.some(row => row.id === requested) && <option value={requested}>Linked analysis</option>}
          {options.map(row => <option key={row.id} value={row.id}>{formatDateTime(row.created_at)} · {row.prediction.label}{row.id === recent?.id ? ' · This session' : ''}</option>)}
        </select></label>
        {!requested && recent?.explanation && <Link className="button secondary-button" to="/explainability?recent=1"><Aperture size={16} />Open latest analysis</Link>}
      </div>
      {history.error && <ErrorNotice error={history.error} />}
      {error && <ErrorNotice error={error} />}
      {pending ? <Waiting /> : result?.explanation ? <GradCamViewer key={result.id} explanation={result.explanation} model={result.model} /> :
        <div className="retinal-empty">
          <span className="retinal-empty-icon"><Aperture size={25} /></span>
          <h3>{result ? 'No Grad-CAM imagery available' : recentFallback ? 'No analysis in this browser session' : 'Select an analysis to compare images'}</h3>
          <p>{result ? 'The explanation was not requested or its media retention window ended.' : 'Generate Grad-CAM when you run a retinal analysis, or choose a saved result with retained media.'}</p>
          <Link className="button secondary-button" to="/analysis">Open retinal analysis <ArrowRight size={16} /></Link>
        </div>}
    </Panel>
    <Panel title="What is Grad-CAM?" action={<BookOpen size={20} aria-hidden="true" />}>
      <p className="retinal-prose">Gradient-weighted class activation mapping highlights image regions that contributed to the model’s selected class score. The heatmap can help you inspect what influenced the model. It cannot establish disease location or establish causality.</p>
    </Panel>
  </>
}

export function VascularLab() {
  const [params] = useSearchParams()
  const recent = useRecentAnalysis()
  const status = useApi<SystemStatus>('/system/status')
  const selection = useImageSelection(status.data?.storage?.max_upload_bytes)
  const features = useApi<{ statistics?: VascularStatistics; experiment_id?: string }>('/vascular/features')
  const analyze = useMutation({
    mutationFn: (file: File) => {
      const body = new FormData()
      body.set('file', file)
      return request<Vascular>('/vascular/analyze', { method: 'POST', body })
    },
  })
  const displayed = analyze.data ?? (params.get('recent') ? recent?.vascular : undefined)
  return <>
    <PageTitle title="Vascular analysis" description="Inspect exploratory vessel candidates and their density, topology, and cohort relationships." />
    <div className="retinal-workbench vascular-workbench">
      <Panel title="Vessel extraction" description="Measure a fundus photograph independently of the prediction model.">
        <form className="retinal-fields" aria-busy={analyze.isPending} onSubmit={event => { event.preventDefault(); if (selection.file && selection.dimensions && !selection.error && !analyze.isPending) analyze.mutate(selection.file) }}>
          <FundusUpload selection={selection} disabled={analyze.isPending} />
          <AnalysisAction pending={analyze.isPending} disabled={!selection.file || !selection.dimensions || Boolean(selection.error)} label="Extract features" pendingText="Extracting features…" />
        </form>
        {analyze.error && <ErrorNotice error={analyze.error} />}
      </Panel>
      <Panel title="Measurement method" description="Image-processing pipeline"><ExtractionMethod /></Panel>
    </div>
    {displayed ? <Panel title="Vascular measurements" description={analyze.data ? 'Measurements from the submitted photograph.' : 'Measurements from the current session prediction.'}><VascularData data={displayed} /></Panel> : params.get('recent') && <Notice>No vascular outputs are available from this session. Upload an image to extract measurements.</Notice>}
    {features.error ? <ErrorNotice error={features.error} /> : features.isPending ? <Waiting /> : features.data?.statistics ? <VascularComparison data={features.data.statistics} experiment={features.data.experiment_id} /> :
      <Panel title="Training cohort comparison"><Empty>No audited vascular cohort statistics are available.</Empty></Panel>}
  </>
}

function exportHistory(rows: Prediction[]) {
  const lines = [['id', 'created_at', 'class', 'abnormal_model_score', 'threshold', 'model'], ...rows.map(row => [
    row.id, row.created_at, row.prediction.label, row.probabilities?.abnormal ?? '', row.threshold ?? '', modelVersion(row.model),
  ])]
  const escapeCell = (item: unknown) => {
    const value = String(item)
    return '"' + (/^[=+@\-\t\r\n]/.test(value) ? "'" : '') + value.replaceAll('"', '""') + '"'
  }
  const csv = lines.map(line => line.map(escapeCell).join(',')).join('\n')
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }))
  const link = document.createElement('a')
  link.href = url
  link.download = 'cardiovision-predictions.csv'
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1_000)
}

function usePredictionHistory(page: number, search: string, label: string, order: string, pageSize: number) {
  const filters = new URLSearchParams({ ...(search ? { search } : {}), ...(label ? { label } : {}) })
  const oldest = order === 'oldest'
  const pathFor = (limit: number, offset: number) => {
    const params = new URLSearchParams(filters)
    params.set('limit', String(limit))
    params.set('offset', String(offset))
    return `${historyPath}?${params}`
  }
  const countPath = pathFor(1, 0)
  const count = useQuery({ queryKey: [countPath], enabled: oldest, queryFn: () => request<Results<Prediction>>(countPath) })
  const total = count.data?.total ?? 0
  const currentSize = oldest ? Math.max(1, Math.min(pageSize, total - page * pageSize)) : pageSize
  const offset = oldest ? Math.max(0, total - (page + 1) * pageSize) : page * pageSize
  const path = pathFor(currentSize, offset)
  const records = useQuery({ queryKey: [path], enabled: !oldest || count.isSuccess, queryFn: ({ signal }) => request<Results<Prediction>>(path, { signal }) })
  const rows = records.data?.items ?? []
  return { rows: oldest ? [...rows].reverse() : rows, total: records.data?.total ?? total, error: (oldest ? count.error : null) ?? records.error, pending: records.isPending || (oldest && count.isPending) }
}

function RecordsEmpty({ filtered }: { filtered?: boolean }) {
  return <div className="retinal-empty"><span className="retinal-empty-icon"><History size={25} /></span>
    <h3>{filtered ? 'No matching predictions' : 'No analyses yet'}</h3>
    <p>{filtered ? 'Try another identifier, model version, or classification filter.' : 'Run a retinal analysis to start a research record you can review here.'}</p>
    {!filtered && <Link className="button secondary-button" to="/analysis">Start a retinal analysis <ArrowRight size={16} /></Link>}
  </div>
}

export function HistoryPage() {
  const [params, setParams] = useSearchParams()
  const id = params.get('id') ?? ''
  const [search, setSearch] = useState('')
  const [label, setLabel] = useState('')
  const [order, setOrder] = useState('newest')
  const [page, setPage] = useState(0)
  const [target, setTarget] = useState<Prediction>()
  const [deleted, setDeleted] = useState(false)
  const confirm = useRef<HTMLDialogElement>(null)
  const pageSize = 12
  const history = usePredictionHistory(page, search.trim(), label, order, pageSize)
  const detail = useSavedAnalysis(id)
  const client = useQueryClient()
  const remove = useMutation({
    mutationFn: (predictionId: string) => request<void>(detailPath(predictionId), { method: 'DELETE' }),
    onSuccess: async (_, predictionId) => {
      if (id === predictionId) setParams({})
      confirm.current?.close()
      setDeleted(true)
      if (client.getQueryData<Prediction>(sessionKey)?.id === predictionId) client.setQueryData(sessionKey, null)
      client.removeQueries({ queryKey: [detailPath(predictionId)] })
      if (history.rows.length === 1 && page > 0) setPage(page - 1)
      await client.invalidateQueries({ predicate: predictionQueries })
    },
  })
  return <>
    <PageTitle title="Prediction history" description="Find, inspect, and manage the research records saved in this workspace." />
    <Panel title="Saved predictions" description={`${history.total.toLocaleString()} ${history.total === 1 ? 'record' : 'records'}${search || label ? ' matching filters' : ''}`}
      action={<Button variant="outline" type="button" disabled={!history.rows.length} onClick={() => exportHistory(history.rows)}><ArrowDownToLine size={16} />Export page</Button>}>
      <div className="retinal-record-controls">
        <label className="retinal-field retinal-search">Search predictions<span><Search size={17} /><input placeholder="Prediction ID or model" value={search} maxLength={100} onChange={event => { setSearch(event.target.value); setPage(0) }} /></span></label>
        <label className="retinal-field">Classification<select value={label} onChange={event => { setLabel(event.target.value); setPage(0) }}><option value="">All classes</option><option>Normal</option><option>Abnormal</option></select></label>
        <label className="retinal-field">Order<select value={order} onChange={event => { setOrder(event.target.value); setPage(0) }}><option value="newest">Newest first</option><option value="oldest">Oldest first</option></select></label>
      </div>
      {deleted && <Notice>Prediction and associated retained media removed.</Notice>}
      {history.error ? <ErrorNotice error={history.error} /> : history.pending ? <Waiting /> : history.rows.length ?
        <div className="table-wrap retinal-record-table" tabIndex={0} aria-label="Scrollable prediction records"><table>
          <thead><tr><th scope="col">Analysis</th><th scope="col">Class</th><th scope="col">Abnormal score</th><th scope="col">Cutoff</th><th scope="col">Checkpoint</th><th scope="col">Grad-CAM</th><th scope="col">Actions</th></tr></thead>
          <tbody>{history.rows.map(row => <tr key={row.id}>
            <th scope="row"><Link className="subtle-link" to={`/history?id=${encodeURIComponent(row.id)}#result`} title={row.id}><code>{row.id.slice(0, 8)}</code></Link><small>{formatDateTime(row.created_at)}</small></th>
            <td><Pill>{row.prediction.label}</Pill><small>Completed</small></td>
            <td>{percent(row.probabilities?.abnormal)}</td><td>{percent(row.threshold)}</td><td><code>{modelVersion(row.model)}</code></td>
            <td>{row.explanation_available ? <Link className="subtle-link" to={`/explainability?id=${encodeURIComponent(row.id)}`}>View</Link> : 'Unavailable'}</td>
            <td><div className="retinal-row-actions"><Link className="icon-button" title="Open report" aria-label={`Open report ${row.id.slice(0, 8)}`} to={reportPath(row.id)}><FileText size={17} /></Link>
            <button className="icon-button retinal-delete" type="button" title="Delete prediction" aria-label={`Delete prediction ${row.id.slice(0, 8)}`} onClick={() => { remove.reset(); setDeleted(false); setTarget(row); confirm.current?.showModal() }}><Trash2 size={17} /></button></div></td>
          </tr>)}</tbody>
        </table></div> : <RecordsEmpty filtered={Boolean(search || label)} />}
      {history.total > 0 && <div className="retinal-pagination"><span>{(page * pageSize + 1).toLocaleString()}–{Math.min(history.total, (page + 1) * pageSize).toLocaleString()} of {history.total.toLocaleString()}</span>
        <Button variant="outline" disabled={!page || history.pending} onClick={() => setPage(page - 1)}><ArrowLeft size={15} />Previous</Button>
        <Button variant="outline" disabled={(page + 1) * pageSize >= history.total || history.pending} onClick={() => setPage(page + 1)}>Next<ArrowRight size={15} /></Button>
      </div>}
    </Panel>
    {detail.error && <ErrorNotice error={detail.error} />}
    {detail.pending && <Waiting />}
    {detail.data && <HistoryDetail result={detail.data} />}
    <dialog className="retinal-dialog retinal-delete-dialog" ref={confirm} aria-labelledby="delete-prediction-title" onCancel={event => { if (remove.isPending) event.preventDefault() }}>
      <header><h2 id="delete-prediction-title">Delete prediction?</h2><button type="button" className="icon-button" aria-label="Close delete dialog" disabled={remove.isPending} onClick={() => confirm.current?.close()}><X size={18} /></button></header>
      <p>Deleting <code>{target?.id.slice(0, 8)}</code> removes its saved prediction and any retained images. This action is permanent.</p>
      {remove.error && <ErrorNotice error={remove.error} />}
      <div className="retinal-link-row"><Button type="button" variant="outline" autoFocus disabled={remove.isPending} onClick={() => confirm.current?.close()}>Cancel</Button>
        <button className="button retinal-danger-button" type="button" disabled={!target || remove.isPending} onClick={() => { if (target) remove.mutate(target.id) }}>{remove.isPending ? 'Deleting…' : 'Delete prediction'}</button>
      </div>
    </dialog>
  </>
}

function HistoryDetail({ result }: { result: Prediction }) {
  useScrollTarget(true)
  return <PredictionResult result={result} />
}

export function Reports() {
  const [params] = useSearchParams()
  const recent = useRecentAnalysis()
  const id = params.get('id') ?? (params.get('recent') ? recent?.id : undefined) ?? ''
  const { data: selected, error, pending } = useSavedAnalysis(id)
  const history = useApi<Results<Prediction>>(`${historyPath}?limit=30`)
  const reports = history.data?.items ?? []
  return <>
    <div className="retinal-no-print"><PageTitle title="Research reports" description="Review source imagery and research results in a print-ready report." /></div>
    {selected ? <>
      <div className="report-document-toolbar retinal-no-print"><Link to="/reports" className="button secondary-button"><ArrowLeft size={16} />All reports</Link>
        <div className="retinal-link-row">
          <a href={endpoint(`${detailPath(selected.id)}/report`)} className="button secondary-button" target="_blank" rel="noreferrer">Server report <ArrowUpRight size={15} /></a>
          <Button type="button" onClick={() => window.print()}><ArrowDownToLine size={17} />Print or save PDF</Button>
        </div>
      </div>
      <ReportDocument result={selected} />
    </> : <Panel title="Available reports" description="Each completed prediction produces a research report." className="retinal-no-print">
      {pending && <Waiting />}
      {error && <ErrorNotice error={error} />}
      {!id && params.get('recent') && <Notice>No analysis is available in this browser session. Select a saved report or run an analysis.</Notice>}
      {history.error ? <ErrorNotice error={history.error} /> : history.isPending ? <Waiting /> : reports.length ?
        <div className="report-index-grid">{reports.map(row => <article className="report-index-card" key={row.id}>
          <span className="retinal-file-icon"><FileText size={19} /></span>
          <div><h3>Retinal analysis <code>{row.id.slice(0, 8)}</code></h3><p>{row.prediction.label} CIMT class · {formatDateTime(row.created_at)}</p>
          <small>{modelVersion(row.model)}</small></div>
          <Link className="button secondary-button" to={reportPath(row.id)}>Open report <ArrowRight size={15} /></Link>
        </article>)}</div> : <RecordsEmpty />}
    </Panel>}
  </>
}

function ReportDocument({ result }: { result: Prediction }) {
  const source = result.explanation?.original ?? result.image
  const images = [
    { label: 'Original fundus image', url: source },
    { label: 'Grad-CAM heatmap', url: result.explanation?.heatmap },
    { label: 'Grad-CAM overlay', url: result.explanation?.overlay },
  ].filter(item => Boolean(item.url))
  return <article className="research-document" aria-labelledby="research-document-title">
    <header className="research-document-header"><span><ClipboardList size={23} />CardioVision AI</span><small>Research use only</small></header>
    <div className="research-document-title"><h2 id="research-document-title">Retinal analysis report</h2><p>{formatDateTime(result.created_at)} · <code>{result.id}</code></p></div>
    <section className="report-document-summary">
      <div><h3>CIMT classification</h3><strong>{result.prediction.label}</strong></div>
      <dl className="retinal-reading-list">
        <div><dt>Normal model score</dt><dd>{percent(result.probabilities?.normal)}</dd></div>
        <div><dt>Abnormal model score</dt><dd>{percent(result.probabilities?.abnormal)}</dd></div>
        <div><dt>Decision threshold</dt><dd>{percent(result.threshold)}</dd></div>
        <div><dt>Checkpoint</dt><dd>{modelVersion(result.model)}</dd></div>
        <div><dt>Architecture</dt><dd>{result.model?.architecture === 'efficientnet_b0' ? 'EfficientNet-B0' : result.model?.architecture ?? 'Unavailable'}</dd></div>
        <div><dt>Eye photographed</dt><dd>{result.eye ?? 'Unknown'}</dd></div>
      </dl>
    </section>
    <section><h3>Input and model attribution</h3>
      {images.length ? <div className="research-document-images">{images.map(image => <figure key={image.label}><img src={image.url || undefined} alt={image.label} /><figcaption>{image.label}</figcaption></figure>)}</div> : <p>No image assets are available for this record. Saved media is subject to the configured retention window.</p>}
      {result.explanation?.limitations && <p>{result.explanation.limitations}</p>}
    </section>
    <div className="retinal-two-col report-detail-grid"><section><h3>Technical image quality</h3><ImageQualityDetails quality={result.quality} /></section>
      <section><h3>Model uncertainty</h3><UncertaintyDetails result={result} /></section></div>
    {result.vascular?.features && <section><h3>Exploratory vascular measurements</h3><dl className="retinal-reading-list">
      {Object.entries(result.vascular.features).map(([key, value]) => <div key={key}><dt>{vesselLabel(key)}</dt><dd>{vesselValue(key, value)}</dd></div>)}
    </dl></section>}
    <footer>Research classification of a CIMT-derived label. The scores describe this model’s output. Clinical interpretation and individual risk assessment require separate evidence.</footer>
  </article>
}
