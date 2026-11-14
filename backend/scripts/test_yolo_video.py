#!/usr/bin/env python3
"""SMARTFLOW ODISHA — Automated YOLOv8 Video Test Script.

Processes real traffic video with YOLOv8n + OpenCV:
1. Opens video and verifies metadata (FPS, frames, resolution, duration).
2. Performs YOLOv8 object detection & tracking per frame.
3. Classifies vehicle types (car, bus, truck, motorcycle).
4. Assigns detections to polygon lane regions (N, S, E, W).
5. Writes annotated video to data/videos/processed/traffic_annotated.mp4.
6. Saves sample preview frames to data/videos/reports/.
7. Exports detailed structured metrics to data/videos/reports/test_report.json.
"""
import os
import sys
import time
import json
import argparse
from pathlib import Path
from collections import Counter, defaultdict

import cv2
import numpy as np

# Vehicle classes mapped from COCO
SUPPORTED_VEHICLE_CLASSES = {"car", "bus", "truck", "motorcycle"}

CLASS_COLORS = {
    "car": (248, 189, 56),        # Cyan/Sky blue in BGR
    "bus": (36, 191, 251),        # Amber in BGR
    "motorcycle": (250, 139, 167), # Purple in BGR
    "truck": (184, 163, 148),     # Slate in BGR
}

DEFAULT_ROIS = {
    "N": [(0.35, 0.0), (0.65, 0.0), (0.65, 0.45), (0.35, 0.45)],
    "S": [(0.35, 0.55), (0.65, 0.55), (0.65, 1.0), (0.35, 1.0)],
    "E": [(0.55, 0.35), (1.0, 0.35), (1.0, 0.65), (0.55, 0.65)],
    "W": [(0.0, 0.35), (0.45, 0.35), (0.45, 0.65), (0.0, 0.65)],
}


def point_in_polygon(x: float, y: float, polygon: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(polygon)
    for i in range(n):
        x1, y1 = polygon[i]
        x2, y2 = polygon[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xinters = (x2 - x1) * (y - y1) / (y2 - y1 + 1e-9) + x1
            if x < xinters:
                inside = not inside
    return inside


def approach_for_point(x: float, y: float, rois: dict = None) -> str:
    rois = rois or DEFAULT_ROIS
    for approach, poly in rois.items():
        if point_in_polygon(x, y, poly):
            return approach
    return "unassigned"


def run_video_test(
    video_path: str,
    weights_path: str = "yolov8n.pt",
    output_video_path: str = "data/videos/processed/traffic_annotated.mp4",
    reports_dir: str = "data/videos/reports",
    conf_threshold: float = 0.25,
    max_frames: int | None = None,
) -> dict:
    video_file = Path(video_path).resolve()
    if not video_file.exists():
        raise FileNotFoundError(f"Input video not found: {video_file}")

    reports_path = Path(reports_dir).resolve()
    reports_path.mkdir(parents=True, exist_ok=True)
    out_video_file = Path(output_video_path).resolve()
    out_video_file.parent.mkdir(parents=True, exist_ok=True)

    print(f"[TEST] Opening input video: {video_file}")
    cap = cv2.VideoCapture(str(video_file))
    if not cap.isOpened():
        raise RuntimeError(f"OpenCV could not open video: {video_file}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    duration_s = round(total_frames / fps, 2) if fps > 0 else 0.0

    print(f"[TEST] Video Specs: {width}x{height} @ {fps:.1f} FPS, {total_frames} frames ({duration_s}s)")

    # Load YOLOv8
    print(f"[TEST] Loading YOLOv8 model from {weights_path}...")
    from ultralytics import YOLO
    model = YOLO(weights_path)
    print(f"[TEST] Loaded model successfully. Class names available: {len(model.names)}")

    # Setup video writer using mp4v
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(out_video_file), fourcc, fps, (width, height))

    frames_to_process = min(total_frames, max_frames) if max_frames else total_frames
    print(f"[TEST] Starting inference over {frames_to_process} frames (confidence threshold: {conf_threshold})...")

    start_time = time.time()
    processed_count = 0
    total_detections_count = 0
    unique_track_ids = set()
    class_counter = Counter()
    lane_counter = Counter()
    detections_per_frame = []
    saved_preview_frames = []

    frame_idx = 0
    while cap.isOpened() and frame_idx < frames_to_process:
        ret, frame = cap.read()
        if not ret:
            break

        # Run YOLO tracking/detection
        try:
            results = model.track(frame, persist=True, verbose=False, conf=conf_threshold)[0]
        except Exception:
            results = model(frame, verbose=False, conf=conf_threshold)[0]

        current_frame_dets = []
        names = results.names

        # Draw ROIs on frame
        for lane_name, poly in DEFAULT_ROIS.items():
            pts = np.array([[int(px * width), int(py * height)] for px, py in poly], np.int32)
            pts = pts.reshape((-1, 1, 2))
            cv2.polylines(frame, [pts], isClosed=True, color=(100, 100, 100), thickness=1)
            # Label ROI
            cx = int(sum(p[0] for p in poly) / len(poly) * width)
            cy = int(sum(p[1] for p in poly) / len(poly) * height)
            cv2.putText(frame, lane_name, (cx, cy), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (120, 120, 120), 1)

        if results.boxes is not None and len(results.boxes) > 0:
            for box in results.boxes:
                cls_id = int(box.cls[0])
                cls_name = names.get(cls_id, str(cls_id))

                if cls_name not in SUPPORTED_VEHICLE_CLASSES:
                    continue

                conf = float(box.conf[0])
                track_id = int(box.id[0]) if box.id is not None else None

                if track_id is not None:
                    unique_track_ids.add(f"{cls_name}_{track_id}")

                xyxy = [float(v) for v in box.xyxy[0]]
                x1, y1, x2, y2 = [int(v) for v in xyxy]
                cx_norm = ((x1 + x2) / 2.0) / width
                cy_norm = ((y1 + y2) / 2.0) / height
                lane = approach_for_point(cx_norm, cy_norm)

                class_counter[cls_name] += 1
                lane_counter[lane] += 1
                total_detections_count += 1

                det_info = {
                    "frame": frame_idx,
                    "class": cls_name,
                    "confidence": round(conf, 3),
                    "track_id": track_id,
                    "bbox": [x1, y1, x2, y2],
                    "lane": lane,
                }
                current_frame_dets.append(det_info)

                # Draw bounding box & label
                color = CLASS_COLORS.get(cls_name, (0, 255, 0))
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                label_text = f"{cls_name} {int(conf * 100)}%"
                if track_id is not None:
                    label_text = f"#{track_id} {label_text}"
                label_text += f" [{lane}]"

                (tw, th), _ = cv2.getTextSize(label_text, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
                cv2.rectangle(frame, (x1, max(0, y1 - 18)), (x1 + tw + 4, max(0, y1)), color, -1)
                cv2.putText(frame, label_text, (x1 + 2, max(12, y1 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 1)

        # Overlay dashboard counters on frame header
        header_text = f"SMARTFLOW ODISHA | YOLOv8n Real Traffic Test | Frame {frame_idx}/{frames_to_process}"
        cv2.rectangle(frame, (0, 0), (width, 24), (20, 20, 20), -1)
        cv2.putText(frame, header_text, (10, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)

        stats_text = f"Vehicles: {total_detections_count} | Unique: {len(unique_track_ids)} | Cars:{class_counter['car']} Buses:{class_counter['bus']} Trucks:{class_counter['truck']}"
        cv2.rectangle(frame, (0, height - 22), (width, height), (20, 20, 20), -1)
        cv2.putText(frame, stats_text, (10, height - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (200, 200, 200), 1)

        # Write frame to output video
        writer.write(frame)
        processed_count += 1
        frame_idx += 1

        # Capture preview frames with detections
        if len(current_frame_dets) > 0 and len(saved_preview_frames) < 3:
            preview_filename = f"preview_frame_{frame_idx}.jpg"
            preview_path = reports_path / preview_filename
            cv2.imwrite(str(preview_path), frame)
            saved_preview_frames.append(str(preview_path))

    cap.release()
    writer.release()
    elapsed_time = round(time.time() - start_time, 2)
    fps_processing = round(processed_count / elapsed_time, 1) if elapsed_time > 0 else 0.0

    print(f"[TEST] Processing complete in {elapsed_time}s ({fps_processing} FPS)")
    print(f"[TEST] Annotated output saved to: {out_video_file} ({out_video_file.stat().st_size} bytes)")
    print(f"[TEST] Detections Summary: {dict(class_counter)}")
    print(f"[TEST] Lane-wise Summary: {dict(lane_counter)}")

    # Verify output video is readable
    check_cap = cv2.VideoCapture(str(out_video_file))
    out_valid = check_cap.isOpened() and int(check_cap.get(cv2.CAP_PROP_FRAME_COUNT)) > 0
    check_cap.release()

    report_data = {
        "status": "PASS" if out_valid and processed_count > 0 else "FAIL",
        "video_input": str(video_file),
        "video_output": str(out_video_file),
        "output_size_bytes": out_video_file.stat().st_size if out_video_file.exists() else 0,
        "model_weights": str(Path(weights_path).resolve()),
        "video_metadata": {
            "width": width,
            "height": height,
            "fps": fps,
            "total_frames": total_frames,
            "duration_seconds": duration_s,
        },
        "processing_metrics": {
            "processed_frames": processed_count,
            "processing_duration_s": elapsed_time,
            "processing_fps": fps_processing,
            "total_vehicle_detections": total_detections_count,
            "unique_tracked_vehicles": len(unique_track_ids),
            "class_counts": dict(class_counter),
            "lane_counts": dict(lane_counter),
        },
        "preview_frames": saved_preview_frames,
    }

    report_json_path = reports_path / "test_report.json"
    with open(report_json_path, "w", encoding="utf-8") as f:
        json.dump(report_data, f, indent=2)

    print(f"[TEST] JSON test report written to: {report_json_path}")
    return report_data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Test YOLOv8 traffic video detection")
    parser.add_argument("--video", type=str, default="data/videos/input/traffic_sample.mp4", help="Path to traffic video")
    parser.add_argument("--weights", type=str, default="yolov8n.pt", help="Path to yolov8 weights")
    parser.add_argument("--output", type=str, default="data/videos/processed/traffic_annotated.mp4", help="Output video path")
    parser.add_argument("--max-frames", type=int, default=None, help="Maximum frames to process")
    args = parser.parse_args()

    run_video_test(
        video_path=args.video,
        weights_path=args.weights,
        output_video_path=args.output,
        max_frames=args.max_frames,
    )
