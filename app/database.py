"""Private, local persistence for predictions and training state."""

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
from tempfile import TemporaryFile
from typing import Any

from sqlalchemy import Boolean, Column, Integer, JSON, MetaData, String, Table, create_engine, event, func, or_, select, update
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


metadata = MetaData()
predictions = Table(
    "predictions",
    metadata,
    Column("id", String, primary_key=True),
    Column("created_at", String, nullable=False, index=True),
    Column("eye", String, nullable=False),
    Column("label", String, nullable=False, index=True),
    Column("model_version", String, nullable=False),
    Column("explanation_available", Boolean, nullable=False),
    Column("result", JSON, nullable=False),
    Column("media", JSON(none_as_null=True)),
    Column("media_expires_at", String),
)
jobs = Table(
    "training_jobs",
    metadata,
    Column("id", String, primary_key=True),
    Column("status", String, nullable=False),
    Column("options", JSON, nullable=False),
    Column("created_at", String, nullable=False),
    Column("started_at", String),
    Column("finished_at", String),
    Column("error", String),
    Column("active_slot", Integer, unique=True),
    Column("owner_pid", Integer),
    Column("worker_pid", Integer),
)


class ActiveTrainingJobError(RuntimeError):
    pass


class Store:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        descriptor = os.open(path, os.O_CREAT | os.O_RDONLY, 0o600)
        os.close(descriptor)
        self.engine = create_engine(URL.create("sqlite", database=str(path)), connect_args={"timeout": 10})

        @event.listens_for(self.engine, "connect")
        def configure_sqlite(connection, _connection_record):
            connection.execute("PRAGMA secure_delete=ON")

        metadata.create_all(self.engine)

    def check_ready(self) -> None:
        """Verify the runtime mount and a SQLite write transaction without changing records."""
        with TemporaryFile(dir=self.path.parent), self.engine.begin() as connection:
            connection.execute(update(predictions).where(False).values(id=predictions.c.id))

    def close(self) -> None:
        self.engine.dispose()

    def purge_expired_media(self) -> None:
        with self.engine.begin() as connection:
            connection.execute(
                update(predictions)
                .where(predictions.c.media_expires_at <= timestamp())
                .values(media=None, media_expires_at=None, explanation_available=False)
            )

    @staticmethod
    def _prediction(row: Any, *, include_media: bool = False) -> dict:
        output = dict(row.result)
        output["explanation_available"] = row.explanation_available
        if include_media and row.media:
            output.update(row.media)
        return output

    def add_prediction(self, result: dict, label: str, model_version: str, media: dict, hours: int) -> None:
        expires_at = (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat() if media and hours else None
        with self.engine.begin() as connection:
            connection.execute(predictions.insert().values(
                id=result["id"], created_at=result["created_at"], eye=result["eye"], label=label,
                model_version=model_version, explanation_available=bool(expires_at and media.get("explanation")),
                result=result, media=media if expires_at else None, media_expires_at=expires_at,
            ))

    def get_prediction(self, prediction_id: str, *, include_media: bool = True) -> dict | None:
        self.purge_expired_media()
        with self.engine.connect() as connection:
            row = connection.execute(select(predictions).where(predictions.c.id == prediction_id)).first()
        return self._prediction(row, include_media=include_media) if row else None

    def delete_prediction(self, prediction_id: str) -> bool:
        with self.engine.begin() as connection:
            result = connection.execute(predictions.delete().where(predictions.c.id == prediction_id))
        return result.rowcount > 0

    def history(self, limit: int, offset: int, label: str | None, search: str | None) -> dict:
        self.purge_expired_media()
        filters = []
        if label:
            filters.append(predictions.c.label == label)
        if search:
            filters.append(or_(
                predictions.c.id.contains(search, autoescape=True),
                predictions.c.model_version.contains(search, autoescape=True),
            ))
        count = select(func.count()).select_from(predictions).where(*filters)
        listing = select(predictions).where(*filters).order_by(predictions.c.created_at.desc(), predictions.c.id.desc())
        with self.engine.connect() as connection:
            total = connection.execute(count).scalar_one()
            rows = connection.execute(listing.limit(limit).offset(offset)).all()
        return {"items": [self._prediction(row) for row in rows], "total": total, "limit": limit, "offset": offset}

    def prediction_count(self) -> int:
        with self.engine.connect() as connection:
            return connection.execute(select(func.count()).select_from(predictions)).scalar_one()

    def create_job(self, job_id: str, options: dict) -> dict:
        try:
            with self.engine.begin() as connection:
                connection.execute(jobs.insert().values(
                    id=job_id, status="queued", options=options, created_at=timestamp(),
                    active_slot=1, owner_pid=os.getpid(),
                ))
        except IntegrityError as error:
            raise ActiveTrainingJobError("A training job is already active.") from error
        return self.get_job(job_id)

    def get_job(self, job_id: str) -> dict | None:
        with self.engine.connect() as connection:
            row = connection.execute(select(jobs).where(jobs.c.id == job_id)).mappings().first()
        return dict(row) if row else None

    def active_job(self) -> dict | None:
        with self.engine.connect() as connection:
            row = connection.execute(select(jobs).where(jobs.c.active_slot == 1)).mappings().first()
        return dict(row) if row else None

    def update_job(self, job_id: str, **values: Any) -> None:
        with self.engine.begin() as connection:
            connection.execute(update(jobs).where(jobs.c.id == job_id).values(**values))
