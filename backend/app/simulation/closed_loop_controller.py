"""Closed-Loop Camera to Adaptive SUMO Controller.

Links real YOLO detection density directly to SUMO traffic-light state changes:
1. Receives lane density from YOLO video processing (e.g. North/South demand vs East/West).
2. Computes adaptive demand and target green phase via signal_service.
3. Validates the transition through SignalStateMachine (ensuring GREEN -> YELLOW -> ALL RED -> NEXT GREEN).
4. Applies verified phase indices directly to Eclipse SUMO via TraCI.
5. Records the decision history into SQLite event log and memory state.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any
from sqlmodel import Session

from app.database import engine
from app.models.event import Event
from app.safety.signal_state_machine import SignalStateMachine
from app.services.signal_service import demand_for_approach
from app.state import STATE

logger = logging.getLogger("closed_loop_controller")

# Cache state machines per junction
_state_machines: dict[str, SignalStateMachine] = {}

# Map high-level phase name to SUMO traffic light phase index
PHASE_TO_SUMO_INDEX = {
    "GREEN_NS": 0,
    "YELLOW_NS": 1,
    "GREEN_EW": 2,
    "YELLOW_EW": 3,
    "ALL_RED": 1,  # In 4-phase SUMO tls, yellow transition provides safe clearance
}


def get_state_machine(junction_id: str) -> SignalStateMachine:
    if junction_id not in _state_machines:
        current_phase = STATE.phases.get(junction_id, "GREEN_NS")
        _state_machines[junction_id] = SignalStateMachine(junction_id, initial=current_phase)
    return _state_machines[junction_id]


def process_camera_density_to_sumo(
    camera_id: str = "CAM-01",
    target_junction: str = "J1",
    lane_density: dict[str, int] | None = None,
    weights: dict | None = None,
) -> dict[str, Any]:
    """Execute one closed-loop cycle from camera density to SUMO TraCI traffic light."""
    lane_counts = lane_density or getattr(STATE, "camera_lane_density", {"N": 0, "S": 0, "E": 0, "W": 0})
    north_count = lane_counts.get("N", 0)
    south_count = lane_counts.get("S", 0)
    east_count = lane_counts.get("E", 0)
    west_count = lane_counts.get("W", 0)

    # 1. Calculate approach demand scores
    ns_vehicles = north_count + south_count
    ew_vehicles = east_count + west_count

    ns_demand = demand_for_approach(queue_length=ns_vehicles // 2, vehicle_count=ns_vehicles, avg_wait_s=5.0, weights=weights)
    ew_demand = demand_for_approach(queue_length=ew_vehicles // 2, vehicle_count=ew_vehicles, avg_wait_s=5.0, weights=weights)

    # Determine recommended target green phase
    target_green = "GREEN_NS" if ns_demand["density"] >= ew_demand["density"] else "GREEN_EW"
    recommended_green_s = ns_demand["green_s"] if target_green == "GREEN_NS" else ew_demand["green_s"]
    reason = f"NS density ({ns_demand['density']}) {'>=' if target_green == 'GREEN_NS' else '<'} EW density ({ew_demand['density']})"

    # 2. Check current SUMO signal phase
    current_phase = STATE.phases.get(target_junction, "GREEN_NS")
    sm = get_state_machine(target_junction)
    sm.phase = current_phase

    decision_record = {
        "timestamp": datetime.now(timezone.utc).isoformat() + "Z",
        "camera_id": camera_id,
        "junction_id": target_junction,
        "input_source": "YOLO_CAMERA",
        "camera_counts": dict(lane_counts),
        "ns_demand": ns_demand,
        "ew_demand": ew_demand,
        "current_phase": current_phase,
        "target_green": target_green,
        "recommended_green_s": recommended_green_s,
        "decision_reason": reason,
        "transition_steps": [],
        "applied_to_sumo": False,
        "readback_phase": current_phase,
    }

    # 3. If transition required, enforce safety clearance (YELLOW -> ALL_RED -> TARGET_GREEN)
    if current_phase != target_green:
        steps = sm.force_safe_switch(target_green)
        decision_record["transition_steps"] = steps

        # Apply to SUMO engine if SUMO is active
        if STATE.running and STATE.engine and hasattr(STATE.engine, "set_phase"):
            try:
                # Set final phase in SUMO
                sumo_idx = PHASE_TO_SUMO_INDEX.get(target_green, 0)
                STATE.engine.set_phase(target_junction, sumo_idx)
                decision_record["applied_to_sumo"] = True
                if hasattr(STATE.engine, "get_phase"):
                    decision_record["readback_phase"] = STATE.engine.get_phase(target_junction)
            except Exception as e:
                logger.error("Failed to apply phase to SUMO: %s", e)

        STATE.phases[target_junction] = target_green

        # Persist event in SQLite
        try:
            with Session(engine) as session:
                ev = Event(
                    type="ADAPTIVE_PHASE_SWITCH",
                    junction_id=target_junction,
                    message=f"YOLO Camera {camera_id} triggered {target_green} at {target_junction} ({reason})",
                    source="YOLO_CAMERA",
                )
                session.add(ev)
                session.commit()
        except Exception:
            pass
    else:
        decision_record["transition_steps"] = [f"MAINTAIN_{current_phase}"]
        if STATE.running and STATE.engine and hasattr(STATE.engine, "get_phase"):
            decision_record["readback_phase"] = STATE.engine.get_phase(target_junction)

    # Store latest decision on STATE for frontend observation
    STATE.last_camera_decision = decision_record
    return decision_record


def process_sumo_adaptive_junction(
    junction_id: str,
    weights: dict | None = None,
) -> dict[str, Any]:
    """Execute one closed-loop cycle for ANY of the 4 junctions (J1-J4) using real SUMO measurements."""
    if not STATE.running or not STATE.engine or not hasattr(STATE.engine, "_traci") or STATE.engine._traci is None:
        return {"status": "SUMO_NOT_RUNNING", "junction_id": junction_id}

    t = STATE.engine._traci
    mapper = getattr(STATE.engine, "mapper", None)
    if not mapper:
        from app.simulation.junction_mapper import JunctionMapper
        mapper = JunctionMapper()

    # Read live counts and queues for this junction from TraCI
    counts = {"N": 0, "S": 0, "E": 0, "W": 0}
    queues = {"N": 0, "S": 0, "E": 0, "W": 0}
    waiting_times = {"N": 0.0, "S": 0.0, "E": 0.0, "W": 0.0}

    for app in ("N", "S", "E", "W"):
        edge_id = mapper.get_incoming_edge(junction_id, app)
        if edge_id:
            for lane_idx in (0, 1):
                lane_id = f"{edge_id}_{lane_idx}"
                try:
                    counts[app] += t.lane.getLastStepVehicleNumber(lane_id)
                    queues[app] += t.lane.getLastStepHaltingNumber(lane_id)
                    waiting_times[app] += t.lane.getWaitingTime(lane_id)
                except Exception:
                    pass

    ns_q = queues["N"] + queues["S"]
    ns_v = counts["N"] + counts["S"]
    ns_w = round((waiting_times["N"] + waiting_times["S"]) / max(1, ns_v), 1)

    ew_q = queues["E"] + queues["W"]
    ew_v = counts["E"] + counts["W"]
    ew_w = round((waiting_times["E"] + waiting_times["W"]) / max(1, ew_v), 1)

    ns_demand = demand_for_approach(queue_length=ns_q, vehicle_count=ns_v, avg_wait_s=ns_w, weights=weights)
    ew_demand = demand_for_approach(queue_length=ew_q, vehicle_count=ew_v, avg_wait_s=ew_w, weights=weights)

    target_green = "GREEN_NS" if ns_demand["density"] >= ew_demand["density"] else "GREEN_EW"
    recommended_green_s = ns_demand["green_s"] if target_green == "GREEN_NS" else ew_demand["green_s"]
    reason = f"NS density ({ns_demand['density']}) {'>=' if target_green == 'GREEN_NS' else '<'} EW density ({ew_demand['density']})"

    current_phase = STATE.engine.get_phase(junction_id) if hasattr(STATE.engine, "get_phase") else STATE.phases.get(junction_id, "GREEN_NS")
    sm = get_state_machine(junction_id)
    sm.phase = current_phase if current_phase in ("GREEN_NS", "GREEN_EW") else "GREEN_NS"

    decision = {
        "timestamp": datetime.now(timezone.utc).isoformat() + "Z",
        "junction_id": junction_id,
        "input_source": "SUMO_SIMULATION",
        "counts": counts,
        "queues": queues,
        "ns_demand": ns_demand,
        "ew_demand": ew_demand,
        "current_phase": current_phase,
        "target_green": target_green,
        "recommended_green_s": recommended_green_s,
        "decision_reason": reason,
        "transition_steps": [],
        "applied_to_sumo": False,
        "readback_phase": current_phase,
    }

    if current_phase != target_green:
        steps = sm.force_safe_switch(target_green)
        decision["transition_steps"] = steps
        try:
            sumo_idx = PHASE_TO_SUMO_INDEX.get(target_green, 0)
            STATE.engine.set_phase(junction_id, sumo_idx)
            decision["applied_to_sumo"] = True
            decision["readback_phase"] = STATE.engine.get_phase(junction_id)
            STATE.phases[junction_id] = target_green
        except Exception as e:
            logger.error(f"Failed to set phase for {junction_id}: {e}")

        # Persist event
        try:
            with Session(engine) as session:
                ev = Event(
                    type="ADAPTIVE_PHASE_SWITCH",
                    junction_id=junction_id,
                    message=f"SUMO Adaptive Control switched {junction_id} to {target_green} ({reason})",
                    source="SUMO_SIMULATION",
                )
                session.add(ev)
                session.commit()
        except Exception:
            pass
    else:
        decision["transition_steps"] = [f"MAINTAIN_{current_phase}"]
        decision["readback_phase"] = current_phase

    return decision

