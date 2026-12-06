"""Run local research training outside the web server process."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from dataclasses import asdict
import json
import logging
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
from tempfile import NamedTemporaryFile
from threading import Event, Lock

from src.config import Config

from .database import Store, timestamp
from .schemas import TrainingOptions


logger = logging.getLogger(__name__)
# Training progress is deliberately narrow. Arbitrary stderr may contain patient filenames.
PROGRESS_LINE = re.compile(
    r"(?:Epoch \d+ (?:batch \d+/\d+ train loss [\d.]+|validation ROC-AUC [\d.]+)|"
    r"Early stopping at epoch \d+)"
)


def training_command(config_path: Path, job_id: str, options: TrainingOptions) -> list[str]:
    command = [
        sys.executable, "-u", "-m", "src.training.train", "--config", str(config_path),
        "--experiment-id", job_id, "--eye-mode", options.eye_mode,
    ]
    for option in ("epochs", "batch_size", "learning_rate", "device", "seed", "threshold_objective",
                   "target_sensitivity"):
        value = getattr(options, option)
        if value is not None:
            command.extend(("--" + option.replace("_", "-"), str(value)))
    if options.pretrained is not None:
        command.append("--pretrained" if options.pretrained else "--no-pretrained")
    if options.freeze_backbone:
        command.append("--freeze-backbone")
    return command


def _alive(pid: int | None) -> bool:
    if pid is None:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _stop_process(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    with suppress(ProcessLookupError):
        if os.name == "posix":
            os.killpg(process.pid, signal.SIGTERM)
        else:
            process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        with suppress(ProcessLookupError):
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
        process.wait()


class TrainingRunner:
    def __init__(self, store: Store, config: Config, runtime_dir: Path):
        self.store = store
        self.config = config
        self.log_dir = runtime_dir / "logs"
        self.log_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="cardiovision-training")
        self.process: subprocess.Popen | None = None
        self.process_lock = Lock()
        self.closing = Event()

    def close(self) -> None:
        self.closing.set()
        with self.process_lock:
            process = self.process
        if process is not None:
            _stop_process(process)
        self.pool.shutdown()

    def _experiment_exists(self, job_id: str) -> bool:
        return (self.config.experiments_dir / job_id / "experiment.json").is_file()

    def active_job(self) -> dict | None:
        job = self.store.active_job()
        if job is None or _alive(job["owner_pid"]) or _alive(job["worker_pid"]):
            return job
        completed = self._experiment_exists(job["id"])
        self.store.update_job(
            job["id"], status="completed" if completed else "failed", finished_at=timestamp(), active_slot=None,
            error=None if completed else "The training process stopped before publishing an experiment.",
        )
        return None

    def start(self, job_id: str, options: TrainingOptions) -> dict:
        self.active_job()
        job = self.store.create_job(job_id, options.model_dump())
        try:
            self.pool.submit(self._run, job_id, options)
        except RuntimeError:
            self.store.update_job(job_id, status="failed", finished_at=timestamp(), active_slot=None,
                                  error="The training worker is shutting down.")
            raise
        return job

    def _run(self, job_id: str, options: TrainingOptions) -> None:
        error = "The training process could not start."
        process = None
        try:
            descriptor = os.open(self.log_dir / f"{job_id}.log", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "wb") as log, NamedTemporaryFile(
                mode="w", encoding="utf-8", suffix=".yaml", dir=self.log_dir,
            ) as config_file:
                json.dump(asdict(self.config), config_file, default=str)
                config_file.flush()
                command = training_command(Path(config_file.name), job_id, options)
                project_root = Path(__file__).resolve().parents[1]
                with self.process_lock:
                    if self.closing.is_set():
                        error = "Training stopped when the local API shut down."
                        return
                    process = subprocess.Popen(command, cwd=project_root, stdout=log, stderr=subprocess.STDOUT,
                                               start_new_session=os.name == "posix")
                    self.process = process
                self.store.update_job(job_id, status="running", started_at=timestamp(), worker_pid=process.pid)
                return_code = process.wait()
            if self._experiment_exists(job_id):
                error = None
            elif return_code != 0:
                error = ("Training stopped when the local API shut down." if self.closing.is_set()
                         else f"Training exited with code {return_code}. Review the local job log.")
            else:
                error = "Training exited without publishing an experiment. Review the local job log."
        except Exception:
            logger.exception("Training job worker failed", extra={"job_id": job_id})
        finally:
            if process is not None:
                _stop_process(process)
            with self.process_lock:
                self.process = None
            self.store.update_job(job_id, status="failed" if error else "completed", error=error,
                                  finished_at=timestamp(), active_slot=None, worker_pid=None)

    def logs(self, job: dict, offset: int, limit: int) -> dict:
        path = self.log_dir / f"{job['id']}.log"
        lines = [f"Training job {job['id']} queued."]
        if path.is_file():
            with path.open(encoding="utf-8", errors="replace") as stream:
                for raw_line in stream:
                    line = raw_line.strip()
                    if PROGRESS_LINE.fullmatch(line):
                        lines.append(line)
        if job["status"] == "completed":
            lines.append("Training completed. The experiment artifact is available.")
        if job["error"]:
            lines.append(job["error"])
        return {
            "lines": lines[offset:offset + limit], "next_offset": min(offset + limit, len(lines)),
            "status": job["status"],
        }
