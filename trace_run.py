"""Private stage traces. Never persist request headers or connection settings."""

import json
import os
import re
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic
from uuid import uuid4

from fastapi.encoders import jsonable_encoder

current = ContextVar("current", default=None)


def clean(value):
    if isinstance(value, dict):
        return {
            k: clean(v)
            for k, v in value.items()
            if not re.search(
                r"api[_-]?key|authorization|token$|secret|password", k, re.I
            )
        }
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if isinstance(value, str):
        if value.startswith("data:image/"):
            return "[image omitted]"
        for k in ("LLM_API_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_KEY", "IMAGE_API_KEY"):
            secret = os.getenv(k)
            if secret:
                value = value.replace(secret, "[redacted]")
        return re.sub(r"(?i)(?:bearer\s+|sk-)[a-z0-9._-]{8,}", "[redacted]", value)
    return value


def save(path, record):
    tmp = path.with_suffix(".tmp")
    with open(
        os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf8"
    ) as f:
        json.dump(clean(jsonable_encoder(record)), f, ensure_ascii=False, indent=2)
    tmp.replace(path)


@contextmanager
def trace(stage, payload, model):
    run = payload.get("runId")
    if not isinstance(run, str) or not re.fullmatch("[a-f0-9]{32}", run):
        run = uuid4().hex
    folder = Path(os.getenv("DENGYU_LOG_DIR", Path(__file__).parent / "runs")) / run
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    now = datetime.now(timezone.utc)
    path = folder / (
        now.strftime("%Y%m%dT%H%M%S%f")
        + "-"
        + re.sub("[^a-z]", "", stage)[:32]
        + ".json"
    )
    record = dict(
        stage=stage,
        started=now.isoformat(),
        runId=run,
        model=model,
        input=clean(payload),
        calls=[],
        output=None,
        error=None,
        status="running",
    )
    save(path, record)
    t = monotonic()
    marker = current.set(record)
    try:
        yield record
        record["status"] = "ok"
    except Exception as e:
        record.update(
            error={
                "type": type(e.__cause__ or e).__name__,
                "detail": str(getattr(e, "detail", type(e).__name__))[:400],
            },
            status="failed",
        )
        raise
    finally:
        current.reset(marker)
        record["seconds"] = round(monotonic() - t, 6)
        save(path, record)


@contextmanager
def inference(task, data, schema):
    entry = dict(task=task, data=clean(data), schema=schema, error=None)
    if current.get() is not None:
        current.get()["calls"].append(entry)
    t = monotonic()
    try:
        yield entry
    except Exception as e:
        entry["error"] = type(e).__name__
        raise
    finally:
        entry["seconds"] = round(monotonic() - t, 6)
