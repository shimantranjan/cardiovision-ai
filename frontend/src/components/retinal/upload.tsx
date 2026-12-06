import { useEffect, useRef, useState } from 'react'
import { FileImage, ScanLine, Upload, X } from 'lucide-react'
import { validateFile } from '../../api'
import { Notice } from '../../ui'
import { Button } from '../ui/button'

export function useImageSelection(maxBytes = 10 * 1024 ** 2) {
  const [file, setFile] = useState<File>()
  const [error, setError] = useState('')
  const [preview, setPreview] = useState('')
  const [dimensions, setDimensions] = useState<{ width: number; height: number }>()
  useEffect(() => {
    if (!file) return
    const url = URL.createObjectURL(file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  function choose(next?: File) {
    if (file && next === file) return
    const issue = next ? validateFile(next, maxBytes) : ''
    setError(issue)
    setPreview('')
    setDimensions(undefined)
    setFile(issue ? undefined : next)
  }

  function decode(image: HTMLImageElement) {
    const { naturalWidth: width, naturalHeight: height } = image
    if (Math.min(width, height) < 32 || Math.max(width, height) > 8192 || width * height > 20_000_000) {
      setError('Image dimensions are outside the supported range. Choose a photograph with sides between 32 and 8,192 pixels and at most 20 megapixels.')
      return
    }
    setDimensions({ width, height })
  }

  return { file, error, preview, choose, dimensions, decode, maxBytes, rejectDecode: () => setError('This image could not be opened. Choose a readable JPEG or PNG.') }
}

export function FundusUpload({ selection, disabled = false }: {
  selection: ReturnType<typeof useImageSelection>; disabled?: boolean
}) {
  const input = useRef<HTMLInputElement>(null)
  const dragDepth = useRef(0)
  const [dragging, setDragging] = useState(false)
  const { file, preview, dimensions } = selection
  const readable = file && preview
  return <>
    <div className={`fundus-drop ${dragging ? 'fundus-drop-active' : ''} ${readable ? 'fundus-drop-filled' : ''}`}
      onDragOver={event => { event.preventDefault(); event.dataTransfer.dropEffect = disabled ? 'none' : 'copy' }}
      onDragEnter={event => { event.preventDefault(); dragDepth.current++; if (!disabled) setDragging(true) }}
      onDragLeave={event => { event.preventDefault(); dragDepth.current = Math.max(0, dragDepth.current - 1); if (!dragDepth.current) setDragging(false) }}
      onDrop={event => {
        event.preventDefault()
        dragDepth.current = 0
        setDragging(false)
        if (!disabled) selection.choose(event.dataTransfer.files[0])
      }}>
      <input className="file-input" ref={input} type="file" tabIndex={-1} aria-label="Fundus image file"
        accept="image/png,image/jpeg,.png,.jpeg,.jpg" disabled={disabled}
        onChange={event => { selection.choose(event.target.files?.[0]); event.target.value = '' }} />
      {readable ? <>
        <div className="fundus-preview-stage">
          <img src={preview} alt="Selected fundus image" onLoad={event => selection.decode(event.currentTarget)}
            onError={selection.rejectDecode} />
        </div>
        <div className="fundus-filebar">
          <span className="retinal-file-icon"><FileImage size={18} aria-hidden="true" /></span>
          <span className="fundus-filemeta"><strong title={file.name}>{file.name}</strong>
            <small>{dimensions ? `${dimensions.width} × ${dimensions.height} px` : 'Reading image'} · {(file.size / 1024).toLocaleString(undefined, { maximumFractionDigits: 1 })} KB</small>
          </span>
          <button className="icon-button" type="button" aria-label="Remove image" disabled={disabled} onClick={() => selection.choose()}><X size={18} /></button>
        </div>
      </> : <div className="fundus-drop-content">
        <span className="retinal-upload-mark"><ScanLine size={30} strokeWidth={1.6} aria-hidden="true" /></span>
        <h3>Drop a fundus image here</h3>
        <p>Use a clear color photograph of a single eye.</p>
        <Button type="button" variant="outline" disabled={disabled} onClick={() => input.current?.click()}><Upload size={16} />Browse files</Button>
        <small>JPG, JPEG, PNG · Up to {(selection.maxBytes / 1024 ** 2).toLocaleString(undefined, { maximumFractionDigits: 2 })} MB</small>
      </div>}
    </div>
    {selection.error && <Notice error>{selection.error}</Notice>}
  </>
}
