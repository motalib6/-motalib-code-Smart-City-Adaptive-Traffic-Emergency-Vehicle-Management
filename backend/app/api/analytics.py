"""Analytics API: GET /api/analytics/summary, GET /api/analytics/comparison, GET /api/analytics/experiments."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from app.core.permissions import get_current_user
from app.database import get_session
from app.models import SimulationRun, User
from app.services.analytics_service import fixed_vs_adaptive, summary as analytics_summary

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/summary")
def analytics(session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    return analytics_summary(session)


@router.get("/comparison")
def comparison(session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    return fixed_vs_adaptive(session)


@router.get("/experiments")
def list_experiments(session: Session = Depends(get_session)):
    """Return list of completed simulation experiment runs for frontend comparison."""
    runs = session.exec(select(SimulationRun).order_by(SimulationRun.created_at.desc())).all()
    return [
        {
            "id": f"RUN-{r.id:04d}",
            "mode": r.mode,
            "seed": r.seed,
            "durationSec": r.duration_s,
            "meanWaitSec": round(r.mean_wait_s or 0.0, 1),
            "maxQueue": r.max_queue or 0,
            "throughput": r.throughput or 0,
            "emergencyTravelSec": round(r.emergency_travel_s, 1) if r.emergency_travel_s is not None else None,
            "createdAt": r.created_at.isoformat(),
        }
        for r in runs
    ]

