const base = import.meta.env.VITE_API_BASE ?? '/api/v1'
export const endpoint = (path: string) => `${base}${path}`

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message)
    this.name = 'ApiError'
  }
}

export async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(endpoint(path), {
    ...options,
    signal: options?.signal ?? AbortSignal.timeout(120_000),
  })
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}))
    const detail = payload?.detail
    const validation = Array.isArray(detail)
      ? detail.slice(0, 3).map(issue => issue?.msg).filter(Boolean).join('. ')
      : ''
    throw new ApiError(
      (typeof detail === 'string' ? detail : detail?.message ?? validation) || `Request failed (${response.status})`,
      response.status,
    )
  }
  if (response.status === 204) return undefined as T
  return response.json()
}

export interface ModelStatus {
  available: boolean
  load_status?: 'loaded' | 'failed'
  status?: 'available' | 'unavailable'
  experiment_id?: string
  device?: string
  model?: ModelMetadata
  model_version?: string
  version?: string
  architecture?: string
  threshold?: number
  eye_mode?: string
  reason?: string
  message?: string
}

export interface ModelMetadata {
  architecture: string
  experiment_id?: string
  model_version?: string
  version?: string
  threshold: number
  eye_mode: string
  schema_version?: number
  calibration?: string
  temperature?: number
  image_size?: number
  source_image_size?: [number, number]
  best_epoch?: number
  validation_roc_auc?: number
  threshold_objective?: string
  feature_set?: string
  patient_aggregation?: string
  dataset_sha256?: string
  manifest_sha256?: string
}

export interface Split {
  patients: number
  eligible_patients: number
  class_counts: Record<string, number>
  eligible_class_counts?: Record<string, number>
}

export interface DatasetSummary {
  available?: boolean
  passed?: boolean
  status?: 'verified' | 'unavailable' | 'stale' | 'failed'
  message?: string
  schema_version?: number
  counts?: Record<string, number>
  class_mapping?: Record<string, string>
  class_counts?: Record<string, number>
  split_summary?: Record<string, Split>
  issue_counts?: Record<string, number>
  image_sizes?: Record<string, number>
  image_modes?: Record<string, number>
  metadata_schemas?: Array<{ fields: string[]; records: number }>
  duplicate_disposition?: {
    strategy: string
    affected_patients: number
    quarantined_by_reason: Record<string, number>
    reassigned_patients: number
  }
  blocking_issue_count?: number
  warning_count?: number
  metadata_path?: string
  metadata_sha256?: string
  dataset_sha256?: string
  manifest_sha256?: string
}

export interface SystemStatus {
  status: string
  version: string
  mode?: 'application-only' | 'quick-demo' | 'full-research'
  database_initialized?: boolean
  research_enabled?: boolean
  pytorch?: string
  python?: string
  device?: string
  storage?: {
    free_bytes?: number
    total_bytes?: number
    media_retention_hours?: number
    max_upload_bytes?: number
  }
  accelerators?: Record<string, boolean>
  completed_predictions?: number
  active_training_job?: string | null
  dataset?: DatasetSummary
  model?: ModelStatus
}

export interface ImageQuality {
  width?: number
  height?: number
  brightness?: number
  contrast?: number
  laplacian_variance?: number
  field_coverage?: number
  status?: 'warning' | 'acceptable'
  warnings?: string[]
  method?: string
}

export interface InputDomainCheck {
  method?: string
  flags?: string[]
}

export interface PredictionUncertainty {
  entropy_bits?: number
  distance_to_threshold?: number | null
  out_of_distribution?: string | null
  input_domain_check?: InputDomainCheck | null
}

export interface Prediction {
  id: string
  created_at: string
  eye?: string
  prediction: { label: string; class_id: number }
  probabilities?: Record<string, number>
  threshold?: number
  model: ModelMetadata
  entropy?: number
  uncertainty?: PredictionUncertainty
  quality?: ImageQuality
  explanation?: Explanation | null
  explanation_available: boolean
  vascular?: Vascular | null
  image?: string | null
}

export const modelVersion = (model?: ModelMetadata) =>
  model?.model_version ?? model?.version ?? model?.experiment_id ?? '—'

export interface Explanation {
  method?: string
  target_class?: number
  prediction_id?: string
  original?: string
  heatmap?: string
  overlay?: string
  original_image?: string
  limitations?: string
}

export interface Vascular {
  features?: Record<string, number>
  quality?: ImageQuality
  mask?: string
  overlay?: string
  method?: string
  limitations?: string
  extraction_status?: 'review' | 'available'
  retinal_field_pixels?: number
}

export interface VascularStatistics {
  split?: string
  patients: number
  features: string[]
  by_class: Array<{ class_id: number; label: string; patients: number; means: Record<string, number> }>
  correlation: { features: string[]; matrix: Array<Array<number | null>> }
  method: string
}

export interface TrainingOptions {
  architecture: 'efficientnet_b0'
  eye_mode: 'right' | 'left' | 'bilateral'
  epochs: number | null
  batch_size: number | null
  learning_rate: number | null
  seed: number | null
  device: 'auto' | 'cpu' | 'mps' | 'cuda' | null
  pretrained: boolean | null
  freeze_backbone: boolean
  threshold_objective: 'f1' | 'sensitivity'
  target_sensitivity: number
}

export type JobStatus = 'queued' | 'running' | 'completed' | 'failed'

export interface Job {
  id: string
  status: JobStatus
  error?: string | null
  options?: TrainingOptions
  created_at?: string
  started_at?: string | null
  finished_at?: string | null
  history?: Epoch[]
}

export interface JobLog {
  lines: string[]
  next_offset: number
  status: JobStatus
}

export interface Epoch {
  epoch: number
  train_loss: number
  validation_loss: number
  validation_roc_auc: number
  learning_rate?: number
}

export interface EvaluationMetrics {
  roc_auc?: number
  pr_auc?: number
  accuracy?: number
  balanced_accuracy?: number
  sensitivity?: number
  specificity?: number
  precision?: number
  recall?: number
  f1?: number
  n?: number
  patients?: number
  [key: string]: unknown
}

export interface Experiment {
  id?: string
  experiment_id?: string
  architecture?: string
  model_version?: string
  status?: string
  completed_at?: string
  source?: string
  validation?: EvaluationMetrics
  test?: EvaluationMetrics
  threshold?: number
  model?: ModelMetadata
  training?: Partial<TrainingOptions> & {
    weight_decay?: number
    training_patients?: number
    train_augmentations?: boolean
    device?: string
  }
  history?: Epoch[]
  checkpoint_sha256?: string
  training_duration_seconds?: number
  vascular_statistics?: VascularStatistics
}

export interface Results<T> {
  items: T[]
  total: number
}

export interface Evaluation {
  available: boolean
  experiment_id?: string | null
  split?: string
  data?: Record<string, unknown> | unknown[] | null
}

export function validateFile(file: File, maxBytes = 10 * 1024 * 1024) {
  if (!/\.(jpe?g|png)$/i.test(file.name) || !['image/jpeg', 'image/png', ''].includes(file.type)) {
    return 'Choose a PNG or JPEG image.'
  }
  if (!file.size || file.size > maxBytes) {
    return `Choose an image between 1 byte and ${new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(maxBytes / 1024 ** 2)} MB.`
  }
  return ''
}

export function percent(value?: number | null) {
  return typeof value === 'number' && Number.isFinite(value) ? `${(value * 100).toFixed(1)}%` : '—'
}

export function displayCount(value?: number | null) {
  return typeof value === 'number' && Number.isFinite(value) ? value.toLocaleString() : '—'
}

export function formatAuc(value?: number | null) {
  return typeof value === 'number' && Number.isFinite(value) ? value.toFixed(3) : '—'
}

const timestamp = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

export function formatDateTime(value?: string | null) {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '—' : timestamp.format(date)
}
