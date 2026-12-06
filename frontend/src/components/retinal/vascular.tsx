import { Activity, ChartNoAxesColumnIncreasing, GitBranch, Layers3, Waypoints } from 'lucide-react'
import { useState } from 'react'
import { percent, type Vascular, type VascularStatistics } from '../../api'
import { Empty, Notice, Panel } from '../../ui'
import { ImageComparison, type ImageLayer } from './viewer'

const features: Record<string, { label: string; detail: string }> = {
  vessel_density: { label: 'Vessel density', detail: 'Candidate pixels per retinal field pixel' },
  vessel_pixels: { label: 'Vessel pixels', detail: 'Pixels marked by the candidate mask' },
  skeleton_pixels: { label: 'Skeleton pixels', detail: 'Pixels remaining after thinning' },
  endpoint_count: { label: 'Endpoints', detail: 'Terminal points in the skeleton' },
  branch_point_count: { label: 'Branch points', detail: 'Skeleton junctions' },
  skeleton_density: { label: 'Skeleton density', detail: 'Skeleton pixels per retinal field pixel' },
  branch_point_density: { label: 'Branch point density', detail: 'Junctions per retinal field pixel' },
}

export const vesselLabel = (key: string) => features[key]?.label ?? key.replaceAll('_', ' ')
export function vesselValue(key: string, value?: number) {
  if (typeof value !== 'number') return 'Unavailable'
  if (key === 'branch_point_density') return `${(value * 100).toFixed(3)}%`
  if (key.includes('density')) return percent(value)
  return value.toLocaleString(undefined, { maximumFractionDigits: 1 })
}

export function VascularData({ data }: { data: Vascular; }) {
  const density = data.features?.vessel_density
  const skeleton = data.features?.skeleton_density
  const layers: ImageLayer[] = []
  if (data.mask) layers.push({ label: 'Vessel candidate mask', image: data.mask, alt: 'Exploratory vessel mask' })
  if (data.overlay) layers.push({ label: 'Vessel overlay', image: data.overlay, alt: 'Exploratory vessels overlaid on the fundus' })
  return <div className="vascular-results">
    {data.extraction_status === 'review' && <Notice>Review the candidate mask and the technical image quality before interpreting these measurements.</Notice>}
    <div className="vascular-stat-grid">
      {Object.entries(data.features ?? {}).map(([key, value]) => <div className="vascular-stat" key={key}>
        <span><Activity size={15} />{vesselLabel(key)}</span><strong>{vesselValue(key, value)}</strong>
        <small>{features[key]?.detail}</small>
      </div>)}
    </div>
    {typeof density === 'number' && <div className="vascular-composition">
      <h3>Retinal field composition</h3>
      <div className="vascular-composition-track" role="img" aria-label={`${percent(density)} of retinal field pixels were vessel candidates; ${percent(skeleton)} were skeleton pixels`}>
        <span style={{ width: percent(skeleton ?? 0) }} /><span style={{ width: percent(Math.max(0, density - (skeleton ?? 0))) }} />
      </div>
      <div className="vascular-legend"><span>Skeleton</span><span>Vessel candidates outside skeleton</span><span>Other field pixels</span></div>
    </div>}
    <ImageComparison layers={layers} opacity={100} zoom={100} caption={layers.length ? 'Visualization of heuristic vessel candidates from the submitted fundus photograph.' : undefined} />
    <p className="retinal-viewer-note">{data.limitations ?? 'These measurements describe candidate vessels extracted by image-processing heuristics.'}</p>
  </div>
}

export function VascularComparison({ data, experiment }: { data: VascularStatistics; experiment?: string }) {
  const [selection, setSelection] = useState('vessel_density')
  const feature = data.features.includes(selection) ? selection : data.features[0]
  const max = Math.max(0, ...data.by_class.map(group => group.means[feature] ?? 0))
  if (!feature) return <Empty>No vascular comparison features were available.</Empty>
  return <div className="retinal-two-col vascular-research-grid">
    <Panel title="Training cohort comparison" description={`${data.patients.toLocaleString()} eligible patients · Means by CIMT label`}
      action={<ChartNoAxesColumnIncreasing size={20} aria-hidden="true" />}>
      <label className="retinal-field">Comparison feature<select value={feature} onChange={event => setSelection(event.target.value)}>
        {data.features.map(key => <option key={key} value={key}>{vesselLabel(key)}</option>)}
      </select></label>
      <div className="vascular-class-bars">
        {data.by_class.map(group => <div key={group.class_id}>
          <div><span>{group.label} <small>n = {group.patients.toLocaleString()}</small></span><strong>{vesselValue(feature, group.means[feature])}</strong></div>
          <div className="vascular-class-track" role="img" aria-label={`${group.label}: ${vesselValue(feature, group.means[feature])}`}>
            <span style={{ width: `${max > 0 ? 100 * group.means[feature] / max : 0}%` }} />
          </div>
        </div>)}
      </div>
      <p className="retinal-viewer-note">{experiment ? <>Training data only · <code>{experiment}</code></> : 'Training data only.'} Bars show the reported class means.</p>
    </Panel>
    <Panel title="Training feature correlations" description="Pearson correlations across eligible training patients."
      action={<Waypoints size={20} aria-hidden="true" />}>
      <div className="table-wrap vascular-correlation" tabIndex={0} aria-label="Scrollable feature correlation table"><table>
        <thead><tr><th scope="col">Feature</th>{data.correlation.features.map((key, index) => <th scope="col" title={vesselLabel(key)} key={key}>{index + 1}</th>)}</tr></thead>
        <tbody>{data.correlation.matrix.map((row, index) => <tr key={data.correlation.features[index]}>
          <th scope="row">{index + 1}. {vesselLabel(data.correlation.features[index])}</th>
          {row.map((value, column) => <td key={data.correlation.features[column]} style={value === null ? undefined : { background: `color-mix(in srgb, var(${value >= 0 ? '--primary' : '--retinal-negative'}) ${Math.abs(value) * 22}%, transparent)` }}>{value?.toFixed(2) ?? '—'}</td>)}
        </tr>)}</tbody>
      </table></div>
    </Panel>
  </div>
}

export function ExtractionMethod() {
  return <div className="retinal-method">
    <div><span><Layers3 size={17} /></span><div><strong>Contrast enhancement</strong><p>Green-channel contrast is enhanced at a standardized 512 × 512 resolution.</p></div></div>
    <div><span><Activity size={17} /></span><div><strong>Vessel candidates</strong><p>Adaptive thresholding and component filtering estimate candidate structures.</p></div></div>
    <div><span><GitBranch size={17} /></span><div><strong>Skeleton topology</strong><p>Thinning estimates terminal points, junctions, and density within the retinal field.</p></div></div>
    <p className="retinal-viewer-note">Use these exploratory measurements to inspect feature engineering. Image artifacts can affect the estimates.</p>
  </div>
}
