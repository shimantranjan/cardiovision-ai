"""Request and response contracts for the local research API."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


Eye = Literal["left", "right", "unknown"]
Label = Literal["Normal", "Abnormal"]


class Health(BaseModel):
    status: Literal["ok"] = "ok"
    version: str
    database_initialized: Literal[True]


class ClassProbabilities(BaseModel):
    normal: float = Field(ge=0, le=1)
    abnormal: float = Field(ge=0, le=1)


class Classification(BaseModel):
    class_id: Literal[0, 1]
    label: Label


class Explanation(BaseModel):
    method: str
    target_class: Literal[0, 1]
    original: str
    heatmap: str
    overlay: str
    limitations: str


class Uncertainty(BaseModel):
    model_config = ConfigDict(extra="allow")

    entropy_bits: float = Field(ge=0)
    distance_to_threshold: float | None = None
    out_of_distribution: str | None = None
    input_domain_check: dict[str, Any] | None = None


class PredictionResult(BaseModel):
    id: str
    created_at: str
    eye: Eye
    explanation_available: bool
    probabilities: ClassProbabilities
    prediction: Classification
    threshold: float = Field(ge=0, le=1)
    entropy: float = Field(ge=0)
    uncertainty: Uncertainty
    quality: dict[str, Any]
    model: dict[str, Any]
    explanation: Explanation | None = None
    vascular: dict[str, Any] | None = None
    image: str | None = None


class PredictionHistory(BaseModel):
    items: list[PredictionResult]
    total: int
    limit: int
    offset: int


class BatchItem(BaseModel):
    index: int
    result: PredictionResult | None = None
    error: str | None = None
    status_code: int | None = None


class BatchResult(BaseModel):
    items: list[BatchItem]


class TrainingOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    architecture: Literal["efficientnet_b0"] = "efficientnet_b0"
    eye_mode: Literal["right", "left", "bilateral"] = "right"
    epochs: int | None = Field(default=None, ge=1, le=200)
    batch_size: int | None = Field(default=None, ge=1, le=256)
    learning_rate: float | None = Field(default=None, gt=0, le=0.1)
    seed: int | None = Field(default=None, ge=0, le=2**32 - 1)
    device: Literal["auto", "cpu", "mps", "cuda"] | None = None
    pretrained: bool | None = None
    freeze_backbone: bool = False
    threshold_objective: Literal["f1", "sensitivity"] = "f1"
    target_sensitivity: float = Field(default=0.90, gt=0, le=1)


class TrainingJob(BaseModel):
    id: str
    status: Literal["queued", "running", "completed", "failed"]
    options: TrainingOptions
    created_at: str
    started_at: str | None
    finished_at: str | None
    error: str | None
    history: list[dict[str, float | int]] = Field(default_factory=list)


class TrainingLog(BaseModel):
    lines: list[str]
    next_offset: int
    status: Literal["queued", "running", "completed", "failed"]


class EvaluationResult(BaseModel):
    available: bool
    experiment_id: str | None = None
    split: Literal["validation", "test"]
    data: Any = None
