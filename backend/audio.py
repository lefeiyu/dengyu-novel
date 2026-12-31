"""Resolve v12.7 audio events without exposing the creator upload tree."""
import math
import re
from .database import BASE
from uuid import uuid4

from fastapi import HTTPException

ROOT = BASE / "uploads" / "audio"
TYPES = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".ogg": "audio/ogg",
         ".m4a": "audio/mp4", ".aac": "audio/aac", ".flac": "audio/flac", ".webm": "audio/webm"}


def audio_path(filename):
    if not isinstance(filename, str) or not re.fullmatch(r"[a-f0-9]{32}\.[a-z0-9]+", filename):
        return None
    path = ROOT / filename
    if path.suffix in TYPES and not path.is_symlink() and path.is_file():
        return path
    return None


def number(value, limit):
    value = float(value)
    if not math.isfinite(value) or not 0 <= value <= limit:
        raise ValueError
    return value


def publish_audio(data, chapter, work_id, files):
    # Publish ranges, not just triggers. Only reachable beats may resolve files.
    beats = {n.get("timelineCol", i) for i, n in enumerate(chapter["nodes"]) if n.get("type")}
    for key in ("bgmTracks", "sfxTracks"):
        music = key == "bgmTracks"
        tracks = data.get(key) or []
        if not isinstance(tracks, list):
            raise HTTPException(400, "音轨格式不正确")
        for track in tracks:
            try:
                start = number(track.get("startIndex", 0), 2**31 - 1)
                duration = number(track.get("duration", 1), 2**31 - 1)
                action = track.get("action", "play")
                if (not start.is_integer() or not duration.is_integer() or duration < 1
                        or action not in (("play", "stop") if music else ("play",))):
                    raise ValueError
                start, duration = int(start), int(duration)
                if action == "stop":
                    duration = 1
                covered = start in beats if action == "stop" else any(
                    start <= beat < start + duration for beat in beats)
                event = dict(startIndex=start, duration=duration, action=action)
                if isinstance(track.get('sceneNodeId'), str):
                    event['sceneNodeId'] = track['sceneNodeId']
                identity = track.get("flowAudioId") or track.get("id")
                if identity is not None:
                    event["clipId"] = str(identity)
                if music:
                    event.update(fadeMs=number(track.get("fadeMs", 0), 10000),
                                 loop=track.get("loop") is not False)
                if action == "play":
                    event["volume"] = number(track.get("volume", .7 if music else .85), 1)
                    url = track.get("url")
                    if not isinstance(url, str) or not url.startswith("/uploads/audio/"):
                        raise ValueError
                    filename = url.removeprefix("/uploads/audio/")
                    if not audio_path(filename):
                        raise ValueError
                    if covered:
                        token = files.setdefault(filename, uuid4().hex)
                        event["url"] = f"/api/reader/works/{work_id}/audio/{token}"
            except (ValueError, TypeError, AttributeError, OverflowError):
                raise HTTPException(400, "请检查音轨参数及音频文件，缺失的素材请重新上传")
            if covered:
                chapter.setdefault(key, []).append(event)
