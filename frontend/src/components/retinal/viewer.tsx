import { useRef, useState, type PointerEvent } from 'react'
import { Aperture, Download, Eye, Layers3, Maximize, RotateCcw, X, ZoomIn } from 'lucide-react'
import { modelVersion, type Explanation, type ModelMetadata } from '../../api'

export interface ImageLayer {
  label: string
  image: string
  alt: string
  overlay?: string
}

function Viewport({ layer, zoom, opacity }: { layer: ImageLayer; zoom: number; opacity: number }) {
  const drag = useRef<{ x: number; y: number; left: number; top: number }>()
  function start(event: PointerEvent<HTMLDivElement>) {
    if (zoom <= 100 || event.pointerType !== 'mouse' || event.button !== 0) return
    const pane = event.currentTarget
    pane.setPointerCapture(event.pointerId)
    drag.current = { x: event.clientX, y: event.clientY, left: pane.scrollLeft, top: pane.scrollTop }
  }
  function move(event: PointerEvent<HTMLDivElement>) {
    if (!drag.current) return
    event.currentTarget.scrollLeft = drag.current.left - (event.clientX - drag.current.x)
    event.currentTarget.scrollTop = drag.current.top - (event.clientY - drag.current.y)
  }

  return <div className={`retinal-viewport ${zoom > 100 ? 'retinal-viewport-zoomed' : ''}`}
    tabIndex={zoom > 100 ? 0 : undefined} aria-label={zoom > 100 ? `Pan ${layer.label}` : undefined}
    onPointerDown={start} onPointerMove={move} onPointerUp={() => { drag.current = undefined }}
    onLostPointerCapture={() => { drag.current = undefined }}>
    <div className="retinal-image-layer" style={{ width: `${zoom}%` }}>
      <img src={layer.image} alt={layer.alt} draggable={false} decoding="async" />
      {layer.overlay && <img className="retinal-overlay-layer" src={layer.overlay} alt="" draggable={false} decoding="async" style={{ opacity: opacity / 100 }} />}
    </div>
  </div>
}

export function ImageComparison({ layers, opacity, zoom, caption }: {
  layers: ImageLayer[]; opacity: number; zoom: number; caption?: string
}) {
  const [expanded, setExpanded] = useState<ImageLayer>()
  const modal = useRef<HTMLDialogElement>(null)
  if (!layers.length) return null
  return <>
    <div className={`retinal-compare retinal-compare-${layers.length}`}>
      {layers.map((layer, index) => <figure className="retinal-frame" key={layer.label}>
        <figcaption>
          <span>{index === 0 ? <Eye size={15} /> : index === 1 ? <Aperture size={15} /> : <Layers3 size={15} />}{layer.label}</span>
          <button type="button" className="icon-button" title={`Expand ${layer.label}`} aria-label={`Expand ${layer.label}`}
            onClick={() => { setExpanded(layer); modal.current?.showModal() }}><Maximize size={16} /></button>
        </figcaption>
        <Viewport layer={layer} zoom={zoom} opacity={opacity} />
      </figure>)}
    </div>
    {caption && <p className="retinal-viewer-note">{caption}</p>}
    <dialog className="retinal-dialog retinal-image-dialog" ref={modal} onClose={() => setExpanded(undefined)} aria-label="Expanded retinal image">
      <header><h3>{expanded?.label ?? 'Expanded retinal image'}</h3><button className="icon-button" type="button" aria-label="Close expanded image" onClick={() => modal.current?.close()}><X size={19} /></button></header>
      {expanded && <Viewport layer={expanded} zoom={zoom} opacity={opacity} />}
    </dialog>
  </>
}

export function GradCamViewer({ explanation, model }: { explanation: Explanation; model?: ModelMetadata }) {
  const [opacity, setOpacity] = useState(55)
  const [zoom, setZoom] = useState(100)
  const original = explanation.original ?? explanation.original_image
  const { heatmap, overlay, target_class: target } = explanation
  const layers: ImageLayer[] = []
  if (original) layers.push({ label: 'Original', image: original, alt: 'Original fundus' })
  if (heatmap) layers.push({ label: 'Grad-CAM heatmap', image: heatmap, alt: 'Grad-CAM activated image regions' })
  if (original && heatmap) layers.push({ label: 'Adjustable overlay', image: original, alt: 'Fundus with Grad-CAM overlay', overlay: heatmap })
  const architecture = model?.architecture === 'efficientnet_b0' ? 'EfficientNet-B0' : model?.architecture
  return <div className="gradcam-viewer">
    <div className="retinal-viewer-controls">
      <label><ZoomIn size={16} /><span>Zoom</span><input aria-label="Zoom" type="range" min="100" max="300" step="5" value={zoom} onChange={event => setZoom(+event.target.value)} /><output>{zoom}%</output></label>
      {original && heatmap && <label><Layers3 size={16} /><span>Opacity</span><input aria-label="Heatmap opacity" type="range" min="0" max="100" value={opacity} onChange={event => setOpacity(+event.target.value)} /><output>{opacity}%</output></label>}
      <button type="button" className="button secondary-button" onClick={() => { setZoom(100); setOpacity(55) }}><RotateCcw size={15} />Reset</button>
    </div>
    <ImageComparison layers={layers} opacity={opacity} zoom={zoom} caption={zoom > 100 ? 'Drag or scroll a zoomed view to pan. Keyboard users can focus a view and use the arrow keys.' : undefined} />
    <div className="retinal-viewer-footer">
      <dl className="retinal-inline-meta">
        <div><dt>Attribution target</dt><dd>{target === 1 ? 'Abnormal' : target === 0 ? 'Normal' : 'Unavailable'}</dd></div>
        <div><dt>Architecture</dt><dd>{architecture ?? 'Unavailable'}</dd></div>
        <div><dt>Checkpoint</dt><dd>{modelVersion(model)}</dd></div>
      </dl>
      <div className="retinal-link-row">
        {heatmap && <a className="button secondary-button" href={heatmap} download="cardiovision-heatmap.png"><Download size={16} />Heatmap</a>}
        {overlay && <a className="button secondary-button" href={overlay} download="cardiovision-gradcam.png"><Download size={16} />Overlay</a>}
      </div>
    </div>
    <p className="retinal-viewer-note">{explanation.limitations ?? 'Grad-CAM highlights regions that contributed to the selected model class score. A highlighted region alone cannot establish disease location or causality.'}</p>
  </div>
}
