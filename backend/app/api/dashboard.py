"""Dashboard API: GET /api/dashboard/summary (live engine snapshot + DB)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlmodel import Session, func, select

from app.core.permissions import get_current_user
from app.database import get_session
from app.models import Event, TrafficReading, User
from app.services.analytics_service import summary as analytics_summary
from app.state import STATE

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/summary")
def dashboard_summary(
    session: Session = Depends(get_session), user: User = Depends(get_current_user)
):
    snap = STATE.engine.snapshot() if STATE.engine else {}
    junctions = snap.get("junctions", {})
    total_wait = sum(j.get("avg_wait_s", 0) for j in junctions.values()) if junctions else 0
    n_j = len(junctions) or 1
    
    # Calculate measured throughput from engine or readings
    throughput = snap.get("arrived_vehicles", 0)
    if throughput == 0 and snap.get("departed_vehicles", 0) > 0:
        throughput = snap.get("departed_vehicles", 0)

    mgr = getattr(STATE, "simulation_manager", None)
    is_running = getattr(mgr, "_running", STATE.running) if mgr else STATE.running
    is_paused = getattr(mgr, "_paused", not is_running) if mgr else not is_running

    return {
        "source": snap.get("source", STATE.engine_source or "simulated"),
        "simulation_running": is_running and not is_paused,
        "is_paused": is_paused,
        "scenario": snap.get("scenario", STATE.settings.get("scenario")),
        "tick": snap.get("tick", STATE.tick),
        "total_vehicles": snap.get("total_vehicles", 0),
        "vehicle_classes": snap.get("vehicle_classes", {}),
        "active_junctions": len(junctions),
        "avg_wait_s": round(total_wait / n_j, 2),
        "throughput": throughput,
        "active_emergencies": 1 if STATE.emergency_active else 0,
        "emergency": STATE.emergency_active,
        "phases": dict(STATE.phases),
        "junctions": junctions,
        "analytics": analytics_summary(session),
        "settings": STATE.settings,
    }
