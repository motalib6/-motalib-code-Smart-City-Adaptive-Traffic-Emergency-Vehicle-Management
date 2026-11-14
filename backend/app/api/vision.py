"""Vision API: upload / start / stop / stream / video playback / status.

YOLO is optional: without ultralytics/OpenCV the endpoints report
available=False with the exact reason instead of fake detections.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlmodel import Session

from app.core.permissions import get_current_user, get_current_user_or_token, require_role
from app.database import get_session
from app.models import User
from app.state import STATE
from app.vision.video_manager import VideoManager

router = APIRouter(prefix="/api/vision", tags=["vision"])
UPLOAD_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "uploads"
PROCESSED_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "videos" / "processed"
INPUT_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "videos" / "input"

_manager: VideoManager | None = None


def manager() -> VideoManager:
    global _manager
    if _manager is None:
        _manager = VideoManager(UPLOAD_DIR)
    return _manager


def _ensure_browser_compatible(video_path: Path) -> Path:
    """Ensure MP4 is H.264/yuv420p with faststart for HTML5 video element.
    If already H.264/yuv420p, returns the original path (or cached browser copy).
    Never overwrites original file.
    """
    if not video_path.exists():
        return video_path

    # Cache name
    browser_copy = video_path.with_name(f"{video_path.stem}.browser.mp4")
    if browser_copy.exists() and browser_copy.stat().st_mtime >= video_path.stat().st_mtime:
        return browser_copy

    # Check codec via ffprobe if available
    try:
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=codec_name,pix_fmt", "-of", "default=noprint_wrappers=1",
             str(video_path)],
            capture_output=True, text=True, timeout=10
        )
        output = probe.stdout or ""
        is_h264 = "codec_name=h264" in output
        is_yuv420p = "pix_fmt=yuv420p" in output
        if is_h264 and is_yuv420p and not browser_copy.exists():
            return video_path
    except Exception:
        pass

    # Convert with ffmpeg
    if shutil.which("ffmpeg"):
        try:
            cmd = [
                "ffmpeg", "-y", "-i", str(video_path),
                "-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
                "-c:a", "aac", "-b:a", "128k",
                str(browser_copy)
            ]
            res = subprocess.run(cmd, capture_output=True, timeout=60)
            if res.returncode == 0 and browser_copy.exists() and browser_copy.stat().st_size > 0:
                return browser_copy
        except Exception:
            pass

    return video_path


def _resolve_video_file(filename: str, kind: str = "original") -> Path:
    """Resolve video path safely preventing directory traversal."""
    safe_name = Path(filename).name
    if not safe_name:
        raise HTTPException(status_code=400, detail="Invalid filename")

    if kind == "annotated":
        # Look for annotated version
        candidates = [
            PROCESSED_DIR / f"{Path(safe_name).stem}_annotated.mp4",
            PROCESSED_DIR / f"{Path(safe_name).stem}_annotated_browser.mp4",
            PROCESSED_DIR / safe_name,
            PROCESSED_DIR / "traffic_annotated_browser.mp4",
            PROCESSED_DIR / "traffic_annotated.mp4",
            PROCESSED_DIR / "whatsapp_annotated_browser.mp4",
            PROCESSED_DIR / "whatsapp_annotated.mp4",
        ]
        for p in candidates:
            if p.exists() and p.is_file():
                return _ensure_browser_compatible(p)
        raise HTTPException(status_code=404, detail=f"Annotated video for '{safe_name}' not found or not ready yet.")

    # kind == "original"
    search_dirs = [
        UPLOAD_DIR,
        INPUT_DIR,
        Path(__file__).resolve().parent.parent.parent.parent / "data" / "videos" / "input",
        Path(__file__).resolve().parent.parent.parent.parent / "data" / "uploads",
    ]
    for d in search_dirs:
        target = d / safe_name
        if target.exists() and target.is_file():
            return _ensure_browser_compatible(target)

    raise HTTPException(status_code=404, detail=f"Video file '{safe_name}' not found on server.")


@router.get("/status")
def status(user: User = Depends(get_current_user)):
    return manager().status()


@router.post("/upload", status_code=201)
async def upload(
    file: UploadFile = File(...),
    user: User = Depends(require_role("ADMIN", "OPERATOR")),
):
    if not file.filename or not file.filename.lower().endswith((".mp4", ".avi", ".mov", ".mkv")):
        raise HTTPException(status_code=422, detail="upload a local MP4/AVI/MOV video file")
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    dest = UPLOAD_DIR / file.filename
    dest.write_bytes(await file.read())
    STATE.vision.update({"filename": file.filename, "source": "file", "status": "uploaded"})
    
    # Pre-generate browser copy if needed
    try:
        _ensure_browser_compatible(dest)
    except Exception:
        pass

    return {
        "status": "uploaded",
        "filename": file.filename,
        "path": str(dest),
        "playback_url": f"/api/vision/video?filename={file.filename}&kind=original",
        "note": "Video stays local; nothing is sent to a cloud service.",
    }


@router.get("/video")
def get_video_stream(
    filename: str = Query(..., description="Video filename"),
    kind: str = Query("original", pattern="^(original|annotated)$"),
    token: str | None = Query(None),
    user: User = Depends(get_current_user_or_token),
):
    """Serve video with HTTP Range request support for HTML5 video element inline playback."""
    file_path = _resolve_video_file(filename, kind=kind)
    
    # Return FileResponse which handles 206 Partial Content, Accept-Ranges: bytes, video/mp4 MIME
    return FileResponse(
        path=str(file_path),
        media_type="video/mp4",
        filename=file_path.name,
        content_disposition_type="inline",
        headers={
            "Accept-Ranges": "bytes",
            "Cache-Control": "public, max-age=3600",
        },
    )


@router.post("/start")
def start(
    body: dict | None = None,
    user: User = Depends(require_role("ADMIN", "OPERATOR")),
):
    body = body or {}
    vm = manager()
    if not vm.available:
        raise HTTPException(status_code=503, detail="opencv-python not installed — vision unavailable")
    try:
        if body.get("source") == "webcam":
            result = vm.start_webcam(int(body.get("index", 0)))
        else:
            filename = body.get("filename") or STATE.vision.get("filename") or "traffic_sample.mp4"
            target_path = UPLOAD_DIR / filename
            if not target_path.exists():
                # Check sample video directory
                sample_path = INPUT_DIR / filename
                if sample_path.exists():
                    target_path = sample_path
                else:
                    alt_sample = Path(__file__).resolve().parent.parent.parent.parent / "data" / "videos" / "input" / filename
                    if alt_sample.exists():
                        target_path = alt_sample
                    else:
                        raise HTTPException(status_code=422, detail=f"video '{filename}' not found; upload an MP4 first")
            result = vm.start_file(target_path)
    except HTTPException:
        raise
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))
    STATE.vision.update({"status": "running", "source": result["source"], "filename": result.get("filename")})
    return result


@router.post("/stop")
def stop(user: User = Depends(require_role("ADMIN", "OPERATOR"))):
    result = manager().stop()
    STATE.vision.update({"status": "stopped"})
    return result


@router.get("/metrics")
def get_vision_metrics(user: User = Depends(get_current_user)):
    """Retrieve live computer vision metrics, vehicle counts, and lane density."""
    vm = manager()
    st = vm.status()
    # Compute totals
    class_totals = {"car": 0, "bus": 0, "truck": 0, "motorcycle": 0}
    lane_density = {"N": 0, "S": 0, "E": 0, "W": 0}
    for app, counts in vm.last_counts.items():
        for cls, count in counts.items():
            if cls in class_totals:
                class_totals[cls] += count
            if app in lane_density:
                lane_density[app] += count

    last_decision = getattr(STATE, "last_camera_decision", None)

    # Check if annotated video is available for current file
    safe_name = vm.filename or STATE.vision.get("filename") or ""
    has_annotated = False
    if safe_name:
        for p in [
            PROCESSED_DIR / f"{Path(safe_name).stem}_annotated.mp4",
            PROCESSED_DIR / f"{Path(safe_name).stem}_annotated_browser.mp4",
            PROCESSED_DIR / "traffic_annotated_browser.mp4",
            PROCESSED_DIR / "traffic_annotated.mp4",
        ]:
            if p.exists():
                has_annotated = True
                break

    return {
        "running": vm.running,
        "source": vm.source,
        "filename": vm.filename or STATE.vision.get("filename"),
        "has_annotated_output": has_annotated,
        "detections": vm.last_frame_detections,
        "counts": vm.last_counts,
        "class_totals": class_totals,
        "lane_density": lane_density,
        "status": "PROCESSING" if vm.running else "STOPPED",
        "last_decision": last_decision,
        "active_input_source": STATE.settings.get("input_source", "simulated"),
    }


@router.get("/stream")
def stream(user: User = Depends(get_current_user)):
    """Detection preview. No MJPEG stream exists without a running video +
    detector, so this returns the live status (counts + availability)
    instead of a fake video feed."""
    vm = manager()
    st = vm.status()
    if not st["running"]:
        return {"stream": "unavailable", "reason": "no video processing running", **st}
    return {"stream": "status-only",
            "note": "MJPEG preview not implemented in this build; use /api/vision/status for live counts.",
            "detections": vm.last_frame_detections, **st}
