"""Video manager — local MP4 / webcam handling for the vision module.

Video stays local by default; nothing is sent to a cloud service.
If OpenCV is absent, status reports unavailable with the exact reason.
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from app.vision.detector import Detector
from app.vision.lane_roi import approach_for_point


class VideoManager:
    def __init__(self, upload_dir: Path) -> None:
        self.upload_dir = upload_dir
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.cap = None
        self.running = False
        self.source: str | None = None
        self.filename: str | None = None
        self.detector = Detector()
        self.last_counts: dict[str, Any] = {}
        self.last_frame_detections: list[dict] = []
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    @property
    def available(self) -> bool:
        try:
            import cv2  # noqa: F401
            return True
        except ImportError:
            return False

    def status(self) -> dict:
        return {
            "available": self.available,
            "detector_available": self.detector.available,
            "detector_error": self.detector.error,
            "running": self.running,
            "source": self.source,
            "filename": self.filename,
            "last_counts": self.last_counts,
        }

    def start_file(self, path: str | Path) -> dict:
        if not self.available:
            raise RuntimeError("opencv-python is not installed — vision unavailable")
        import cv2

        self.stop()
        self.cap = cv2.VideoCapture(str(path))
        if not self.cap.isOpened():
            raise RuntimeError(f"could not open video: {path}")
        self.source, self.filename = "file", Path(path).name
        self.running = True
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return self.status()

    def start_webcam(self, index: int = 0) -> dict:
        if not self.available:
            raise RuntimeError("opencv-python is not installed — vision unavailable")
        import cv2

        self.stop()
        self.cap = cv2.VideoCapture(index)
        if not self.cap.isOpened():
            raise RuntimeError("could not open webcam")
        self.source, self.filename = "webcam", None
        self.running = True
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return self.status()

    def stop(self) -> dict:
        self._stop.set()
        self.running = False
        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass
            self.cap = None
        return self.status()

    def _loop(self) -> None:
        import asyncio
        import cv2
        from app.state import STATE
        from app.websocket.manager import manager as ws_manager

        frame_idx = 0
        while not self._stop.is_set() and self.cap is not None:
            ok, frame = self.cap.read()
            if not ok:
                # If reading a file, loop it for continuous live preview
                if self.source == "file" and self.filename:
                    file_path = self.upload_dir / self.filename
                    if not file_path.exists():
                        alt = Path(__file__).resolve().parent.parent.parent / "data" / "videos" / "input" / self.filename
                        file_path = alt if alt.exists() else file_path
                    self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    ok, frame = self.cap.read()
                    if not ok:
                        break
                else:
                    break

            frame_idx += 1
            if self.detector.available:
                try:
                    detections = self.detector.detect(frame)
                except Exception:
                    detections = []
                self.last_frame_detections = detections
                counts: dict[str, dict[str, int]] = {}
                lane_density: dict[str, int] = {"N": 0, "S": 0, "E": 0, "W": 0}
                class_totals: dict[str, int] = {"car": 0, "bus": 0, "truck": 0, "motorcycle": 0}

                for d in detections:
                    app = approach_for_point(*d["centre"]) or "unassigned"
                    cls = d["class"]
                    counts.setdefault(app, {}).setdefault(cls, 0)
                    counts[app][cls] += 1
                    class_totals[cls] = class_totals.get(cls, 0) + 1
                    if app in lane_density:
                        lane_density[app] += 1

                self.last_counts = counts

                # If operator chose YOLO_CAMERA as active data source, feed camera density into STATE
                if getattr(STATE, "engine_source", None) == "yolo" or getattr(STATE, "traffic_source", None) == "YOLO_CAMERA" or STATE.settings.get("input_source") == "yolo":
                    STATE.camera_counts = class_totals
                    STATE.camera_lane_density = lane_density

                    # Execute closed-loop adaptive signal decision every 5 frames
                    if frame_idx % 5 == 0:
                        try:
                            from app.simulation.closed_loop_controller import process_camera_density_to_sumo
                            decision = process_camera_density_to_sumo(
                                camera_id=self.filename or "CAM-01",
                                target_junction="J1",
                                lane_density=lane_density,
                                weights=STATE.settings,
                            )
                        except Exception:
                            decision = {}

                # Broadcast live camera telemetry over WebSocket
                try:
                    ws_payload = {
                        "video_id": self.filename or "webcam",
                        "frame_idx": frame_idx,
                        "detections": detections,
                        "counts": counts,
                        "class_totals": class_totals,
                        "lane_density": lane_density,
                        "status": "PROCESSING",
                    }
                    asyncio.run(ws_manager.broadcast("FRAME_PROCESSED", ws_payload))
                except Exception:
                    pass

            # ~10 fps processing cap
            self._stop.wait(0.1)
        self.running = False
