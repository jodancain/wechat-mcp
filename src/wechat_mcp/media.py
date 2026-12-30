"""Local media decoding. No URLs, external playlists, uploads or model downloads."""

import hashlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import threading
from functools import lru_cache
from importlib import import_module
from pathlib import Path

from .content import category, save

IMAGE = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VIDEO = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}


def prepare_stdio_media():
    """Load the optional native array runtime before Windows starts reading stdin."""
    if os.name == "nt" and (
        os.getenv("WECHAT_MCP_INBOX") or os.getenv("WECHAT_MCP_WINDOW_EXE")
    ):
        # The first NumPy import can hang once a background stdio read is pending.
        try:
            import_module("numpy")
        except (ImportError, OSError):
            # Keep non-media tools available in installations without the extra.
            pass


@lru_cache(maxsize=1)
def _ocr_engine():
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)


_ocr_lock = threading.Lock()


def recognize(array):
    with _ocr_lock:
        rows, _ = _ocr_engine()(array)
    return rows or []


def ocr(raw):
    from PIL import Image

    with Image.open(io.BytesIO(raw)) as im:
        if im.width * im.height > 20_000_000:
            raise ValueError("Image too large")
        im.thumbnail((1800, 1800))
        import numpy as np

        rows = recognize(np.asarray(im.convert("RGB"))[:, :, ::-1].copy())
    return "\n".join(row[1] for row in rows or [])


_speech = threading.local()


def transcribe(wav):
    from faster_whisper import WhisperModel

    name = os.getenv("WECHAT_MCP_ASR_MODEL", "base")
    if getattr(_speech, "name", None) != name:
        _speech.model = WhisperModel(
            name,
            device="cpu",
            compute_type="int8",
            cpu_threads=4,
            local_files_only=True,
        )
        _speech.name = name
    model = _speech.model
    parts, _ = model.transcribe(
        str(wav),
        language=os.getenv("WECHAT_MCP_LANGUAGE", "zh") or None,
        beam_size=3,
        condition_on_previous_text=False,
    )
    return [
        {"start": round(p.start, 2), "end": round(p.end, 2), "text": p.text.strip()}
        for p in parts
        if p.text.strip()
    ][:1000]


def decode(args, timeout=45):
    try:
        return subprocess.run(
            args,
            capture_output=True,
            check=True,
            timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("FFmpeg could not decode this local media file") from exc


def screenshot(raw, kind, title="", author="", visible=False):
    category(kind)
    try:
        text = ocr(raw)
    except ImportError as exc:
        raise ValueError("Install the media extra for OCR") from exc
    if not text:
        raise ValueError("No readable text in this image")
    return {
        "category": kind,
        "text": text,
        "title": title or text.splitlines()[0][:160],
        "author": author,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "notice": "OCR 仅覆盖当前可见内容，可能有误。",
    }, "visible_page" if visible else "image_ocr"


def inspect_video(
    path,
    kind="video",
    title="",
    author="",
    samples=8,
    asr=True,
    images=None,
    *,
    metadata_only=False,
):
    path = Path(path).resolve(strict=True)
    if (
        kind not in ("channels", "video", "moments")
        or path.suffix.lower() not in VIDEO
        or not path.is_file()
    ):
        raise ValueError("Expected a local video for video, channels or moments")
    if not 1 <= samples <= 12 or not 0 < path.stat().st_size <= 2_000_000_000:
        raise ValueError("Use 1–12 samples and a video up to 2 GB")
    ff, probe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ff or not probe:
        raise ValueError("Install ffmpeg and ffprobe on PATH")
    with path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    fmt = "matroska" if path.suffix.lower() in {".webm", ".mkv"} else "mov"
    flags = ["-v", "error", "-protocol_whitelist", "file,pipe", "-f", fmt]
    info = json.loads(
        decode(
            [
                probe,
                *flags,
                "-show_entries",
                "format=duration:stream=codec_type,width,height",
                "-of",
                "json",
                str(path),
            ]
        )
    )
    dur = float(info.get("format", {}).get("duration") or 0)
    tracks = info.get("streams", [])
    videos = [s for s in tracks if s["codec_type"] == "video"]
    if (
        not videos
        or not 0 < dur <= 6 * 3600
        or any(s.get("width", 0) * s.get("height", 0) > 35_000_000 for s in videos)
    ):
        raise ValueError("Unsupported video duration or dimensions")
    audio = any(s["codec_type"] == "audio" for s in tracks)
    if metadata_only:
        return {
            "category": kind,
            "title": title or "微信视频",
            "author": author,
            "sha256": digest,
            "duration": dur,
            "has_audio": audio,
            "notice": f"{dur:.1f} 秒。已索引本地文件，仍待抽帧。",
        }
    notes, frames, parts = [], [], []
    count = min(samples, max(1, int(dur) + 1))
    for i in range(count):
        t = round(dur * (i + 0.5) / count, 3)
        try:
            raw = decode(
                [
                    ff,
                    "-nostdin",
                    *flags,
                    "-ss",
                    str(t),
                    "-i",
                    str(path),
                    "-frames:v",
                    "1",
                    "-vf",
                    "scale=1024:1024:force_original_aspect_ratio=decrease",
                    "-f",
                    "image2pipe",
                    "-vcodec",
                    "mjpeg",
                    "pipe:1",
                ]
            )
            if not raw:
                raise ValueError("Empty frame")
            try:
                text = ocr(raw)
            except Exception:
                notes.append("frame_ocr_unavailable")
                text = ""
            frames.append({"second": t, "text": text})
            if images is not None:
                images.append(raw)
        except ValueError:
            notes.append("frame_decode_failed")
    if audio and asr:
        try:
            with tempfile.TemporaryDirectory() as tmp:
                wav = Path(tmp) / "speech.wav"
                decode(
                    [
                        ff,
                        "-nostdin",
                        *flags,
                        "-i",
                        str(path),
                        "-t",
                        "600",
                        "-vn",
                        "-ar",
                        "16000",
                        "-ac",
                        "1",
                        str(wav),
                    ],
                    90,
                )
                parts = transcribe(wav)
            if not parts:
                notes.append("no_speech_detected")
            if dur > 600:
                notes.append("transcript_limited_to_first_600s")
        except Exception:
            notes.append("transcription_unavailable")
    elif audio:
        notes.append("transcription_disabled")
    if not audio:
        notes.append("silent_video")
    if not frames and not parts:
        raise ValueError("No video frames or transcript decoded")
    lines = [f"[{p['start']:.1f}s] {p['text']}" for p in parts]
    lines.extend(f"[OCR {f['second']:.1f}s] {f['text']}" for f in frames if f["text"])
    if not lines:
        notes.append("metadata_only")
    return {
        "category": kind,
        "title": title or path.stem,
        "author": author,
        "sha256": digest,
        "duration": dur,
        "has_audio": audio,
        "segments": parts,
        "frames": frames,
        "text": "\n".join(lines),
        "warnings": sorted(set(notes)),
        "notice": f"{dur:.1f} 秒，抽取 {len(frames)} 帧。转写与 OCR 可能不完整。",
    }


def ingest_file(store, path, kind="", title="", author="", samples=8, asr=True):
    from .content import article_html, parse_card

    path = Path(path)
    ext = path.suffix.lower()
    if ext in VIDEO:
        images = []
        data = inspect_video(path, kind or "video", title, author, samples, asr, images)
        return {
            **save(store, data, "video_sample", images),
            "duration": data["duration"],
            "frames": len(data["frames"]),
            "segments": len(data["segments"]),
            "warnings": data["warnings"],
        }
    if not path.is_file() or path.stat().st_size > 20_000_000:
        raise ValueError("File missing or too large")
    raw = path.read_bytes()
    if ext in IMAGE:
        data, coverage = screenshot(raw, kind, title, author)
        return save(store, data, coverage)
    text = raw.decode("utf-8-sig")
    if ext == ".json":
        data = json.loads(text)
        if isinstance(data, dict) and "chatlab" in data:
            return store.import_file(path)
        return save(store, data)
    if ext == ".xml":
        return save(store, parse_card(text))
    if ext in (".htm", ".html"):
        return save(store, article_html(text), "article_body")
    if ext == ".txt":
        return save(
            store, {"category": kind, "title": title, "text": text, "author": author}
        )
    raise ValueError("Unsupported inbox format")
