import { Activity, Aperture, ArrowUpRight, FileText, ScanLine, ShieldCheck, SlidersHorizontal } from 'lucide-react'
import { Link } from 'react-router-dom'
import { endpoint, formatDateTime, modelVersion, percent, type ImageQuality, type Prediction } from '../../api'
import { Notice, Panel } from '../../ui'
import { GradCamViewer } from './viewer'
import { VascularData } from './vascular'

const warningLabels: Record<string, string> = {
  low_resolution: 'Low pixel resolution',
  atypical_brightness: 'Atypical brightness',
  low_contrast: 'Low contrast',
  possible_blur: 'Possible blur',
  limited_retinal_field: 'Limited retinal field',
  resolution_outside_audited_source: 'Dimensions differ from the audited source images',
}

export const readableCode = (value: string) => value.replaceAll('_', ' ')
export const formatFlag = (value: string) => warningLabels[value] ?? readableCode(value)
export const reportPath = (id: string) => `/reports?id=${encodeURIComponent(id)}`

export function ImageQualityDetails({ quality }: { quality?: ImageQuality | null }) {
  if (!quality) return <p className="secondary">Image quality measurements were unavailable.</p>
  const hasWarnings = Boolean(quality.warnings?.length || quality.status === 'warning')
  return <>
    <div className={`retinal-status ${hasWarnings ? 'retinal-status-warning' : 'retinal-status-neutral'}`}>
      <ScanLine size={16} />{hasWarnings ? 'Review quality flags' : quality.status === 'acceptable' ? 'No technical quality flags' : 'Technical quality status unavailable'}
    </div>
    <dl className="retinal-reading-list">
      {quality.width && quality.height ? <div><dt>Dimensions</dt><dd>{quality.width} × {quality.height} px</dd></div> : null}
      {typeof quality.field_coverage === 'number' && <div><dt>Estimated retinal field coverage</dt><dd>{percent(quality.field_coverage)}</dd></div>}
      {typeof quality.brightness === 'number' && <div><dt>Mean brightness</dt><dd>{quality.brightness.toFixed(1)} / 255</dd></div>}
      {typeof quality.contrast === 'number' && <div><dt>Contrast</dt><dd>{quality.contrast.toFixed(1)}</dd></div>}
      {typeof quality.laplacian_variance === 'number' && <div><dt>Focus proxy</dt><dd>{quality.laplacian_variance.toFixed(1)}</dd></div>}
    </dl>
    {quality.warnings?.length ? <ul className="retinal-flag-list">{quality.warnings.map(warning => <li key={warning}>{formatFlag(warning)}</li>)}</ul> : null}
    <p className="retinal-viewer-note">These heuristics describe the photograph’s technical properties.</p>
  </>
}

export function UncertaintyDetails({ result }: { result: Prediction }) {
  const uncertainty = result.uncertainty
  const entropy = uncertainty?.entropy_bits ?? result.entropy
  const distance = uncertainty?.distance_to_threshold
  const check = uncertainty?.input_domain_check
  const ood = uncertainty?.out_of_distribution
  const unassessed = !ood || ood === 'unassessed'
  return <>
    <dl className="retinal-reading-list">
      <div><dt title="Shannon entropy across the two model outputs. Near 1 bit means the scores are similar, while near 0 means one dominates.">Entropy</dt><dd>{typeof entropy === 'number' ? `${entropy.toFixed(3)} bits` : 'Unavailable'}</dd></div>
      <div><dt title="Absolute difference between the abnormal model score and the current checkpoint’s cutoff.">Distance to cutoff</dt><dd>{typeof distance === 'number' ? `${(distance * 100).toFixed(1)} percentage points` : 'Unavailable'}</dd></div>
      <div><dt>Out-of-distribution assessment</dt><dd><span className="retinal-status retinal-status-neutral">{unassessed ? 'Not assessed' : readableCode(ood)}</span></dd></div>
    </dl>
    <p className="retinal-viewer-note">Entropy measures the spread of the model scores. Distance to cutoff describes how close this result is to a different model classification.</p>
    {unassessed && <p className="retinal-viewer-note">Compatibility with the model’s training distribution has yet to be established.</p>}
    <details className="retinal-disclosure" open>
      <summary><SlidersHorizontal size={16} />Input domain check</summary>
      {check ? <>
        {check.method === 'technical_image_quality_and_source_resolution'
          ? <p>Technical image quality and audited source dimensions were checked.</p>
          : check.method === 'technical_image_quality'
            ? <p>Technical image quality was checked. This checkpoint has no recorded source dimensions for comparison.</p>
            : <p>Method: {check.method ? readableCode(check.method) : 'unavailable'}.</p>}
        {check.flags?.length ? <ul className="retinal-flag-list">{check.flags.map(flag => <li key={flag}>{formatFlag(flag)}</li>)}</ul> : <p>No technical flags were reported.</p>}
      </> : <p>The prediction did not include a technical input check.</p>}
    </details>
  </>
}

function ScoreBar({ label, value, threshold }: { label: string; value?: number; threshold?: number }) {
  return <div className="retinal-score">
    <div className="retinal-score-label"><span>{label}</span><strong>{percent(value)}</strong></div>
    <div className="retinal-score-track" role="img" aria-label={`${label} ${percent(value)}${typeof threshold === 'number' ? `, decision cutoff ${percent(threshold)}` : ''}`}>
      {typeof value === 'number' && <span className="retinal-score-fill" style={{ width: percent(value) }} />}
      {typeof threshold === 'number' && <span className="retinal-threshold-marker" style={{ left: percent(threshold) }} title={`Decision threshold: ${percent(threshold)}`} />}
    </div>
  </div>
}

export function PredictionResult({ result }: { result: Prediction }) {
  const version = modelVersion(result.model)
  const abnormal = result.probabilities?.abnormal
  const comparison = typeof abnormal === 'number' && typeof result.threshold === 'number'
    ? (abnormal > result.threshold ? 'was above' : abnormal === result.threshold ? 'met' : 'was below') : undefined
  return <section className="retinal-results" id="result" aria-label="Analysis result">
    <Panel className="retinal-result-panel" title="Prediction result" description={formatDateTime(result.created_at)}
      action={<Link className="button secondary-button" to={reportPath(result.id)}><FileText size={16} />View research report</Link>}>
      <div className="retinal-result-grid">
        <div className="retinal-result-class">
          <span className="retinal-result-icon"><Aperture size={25} strokeWidth={1.7} /></span>
          <p>CIMT research classification</p><strong>{result.prediction.label}</strong>
          <span>Checkpoint <code title={version}>{version}</code></span>
        </div>
        <div className="retinal-scores">
          <div className="retinal-scores-heading"><h3>Model output scores</h3><span>{result.model?.calibration === 'validation_temperature_scaling' ? 'Temperature-scaled on validation data' : 'Scored by the active checkpoint'}</span></div>
          <ScoreBar label="Normal model output" value={result.probabilities?.normal} />
          <ScoreBar label="Abnormal model output" value={abnormal} threshold={result.threshold} />
          <p className="retinal-threshold-key"><i aria-hidden="true" />Decision threshold <b>{percent(result.threshold)}</b></p>
        </div>
      </div>
      <div className="retinal-interpretation"><ShieldCheck size={19} /><div><h3>What this result means</h3>
        <p>{comparison ? `The abnormal score ${comparison} the checkpoint’s decision threshold. The model assigned the ${result.prediction.label} CIMT-related research classification.` : `The model assigned the ${result.prediction.label} CIMT-related research classification.`}</p>
        <p>These scores describe a research model’s output. Clinical diagnosis and individual cardiovascular risk require separate assessment.</p>
      </div></div>
      <div className="retinal-link-row">
        {result.explanation && <a className="button secondary-button" href="#gradcam"><Aperture size={16} />Inspect Grad-CAM</a>}
        <a className="subtle-link" href={endpoint(`/predictions/${encodeURIComponent(result.id)}/report`)} target="_blank" rel="noreferrer">Open print-ready report <ArrowUpRight size={15} /></a>
      </div>
    </Panel>
    <div className="retinal-two-col">
      <Panel title="Image quality" description="Technical checks on the submitted photograph."><ImageQualityDetails quality={result.quality} /></Panel>
      <Panel title="Uncertainty and input checks" description="Interpret the model’s output and decision boundary."><UncertaintyDetails result={result} /></Panel>
    </div>
    {result.explanation && <section id="gradcam"><Panel title="Grad-CAM" description="Inspect the original, activation heatmap, and adjustable overlay.">
      <GradCamViewer explanation={result.explanation} model={result.model} />
    </Panel></section>}
    {result.vascular && <Panel title="Exploratory vascular features" action={<Activity size={19} />}><VascularData data={result.vascular} /></Panel>}
  </section>
}
