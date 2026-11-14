"""Comprehensive automated tests for all four junctions, emergency corridor, and signal safety."""
import pytest
from app.simulation.sumo_engine import SumoEngine, sumo_available
from app.simulation.junction_mapper import JunctionMapper
from app.simulation.closed_loop_controller import process_camera_density_to_sumo, process_sumo_adaptive_junction
from app.state import STATE


@pytest.fixture(scope="module")
def sumo():
    ok, why = sumo_available()
    if not ok:
        pytest.skip(f"SUMO not available: {why}")
    engine = SumoEngine(gui=False)
    engine.start("normal")
    STATE.running = True
    STATE.engine = engine
    yield engine
    engine.close()
    STATE.running = False


def test_four_junctions_mapping(sumo):
    """Test that all 4 junctions correctly map to real SUMO nodes A0, A1, B0, B1."""
    mapper = JunctionMapper()
    expected = {"J1": "A0", "J2": "A1", "J3": "B0", "J4": "B1"}
    for jid, node in expected.items():
        assert mapper.to_sumo_id(jid) == node
        assert mapper.to_app_id(node) == jid
        # Verify traffic light exists in SUMO
        tls_id = mapper.to_sumo_id(jid)
        assert tls_id in sumo._traci.trafficlight.getIDList()


@pytest.mark.parametrize("jid", ["J1", "J2", "J3", "J4"])
def test_junction_closed_loop_signal_transition(sumo, jid):
    """Test closed-loop signal control and safety transition on each junction."""
    # Reset junction to Phase 0 (GREEN_NS)
    STATE.phases[jid] = "GREEN_NS"
    sumo.set_phase(jid, 0)
    assert sumo.get_phase(jid) == "GREEN_NS"

    # Trigger EW green demand
    res = process_camera_density_to_sumo("CAM-TEST", jid, {"N": 0, "S": 0, "E": 20, "W": 15})
    assert res["target_green"] == "GREEN_EW"
    assert res["transition_steps"] == ["YELLOW_NS", "ALL_RED", "GREEN_EW"]
    assert res["applied_to_sumo"] is True

    # Verify readback from real SUMO TraCI
    readback = sumo.get_phase(jid)
    assert readback == "GREEN_EW"


@pytest.mark.parametrize("jid", ["J1", "J2", "J3", "J4"])
def test_junction_no_conflicting_greens(sumo, jid):
    """Verify that NS and EW green movements are strictly mutually exclusive."""
    mapper = JunctionMapper()
    tls_id = mapper.to_sumo_id(jid)
    state_ns = sumo._traci.trafficlight.getCompleteRedYellowGreenDefinition(tls_id)[0].phases[0].state
    state_ew = sumo._traci.trafficlight.getCompleteRedYellowGreenDefinition(tls_id)[0].phases[2].state

    ns_greens = {i for i, c in enumerate(state_ns) if c in "Gg"}
    ew_greens = {i for i, c in enumerate(state_ew) if c in "Gg"}
    overlapping = ns_greens & ew_greens
    assert len(overlapping) == 0, f"Conflicting links detected at {jid}"


def test_emergency_corridor_traversal(sumo):
    """Verify ambulance physical traversal from J1 -> J2 -> J4 in SUMO."""
    t = sumo._traci
    try:
        t.vehicletype.copy("DEFAULT_VEHTYPE", "amb_test_type")
        t.vehicletype.setVehicleClass("amb_test_type", "emergency")
    except Exception:
        pass

    corridor_edges = ["left0A0", "A0A1", "A1B1", "B1right1"]
    route_id = "route_amb_j1_j2_j4"
    if route_id not in t.route.getIDList():
        t.route.add(route_id, corridor_edges)

    amb_id = "AMB_CORRIDOR_VERIFY"
    if amb_id in t.vehicle.getIDList():
        t.vehicle.remove(amb_id)

    t.vehicle.add(amb_id, route_id, typeID="amb_test_type", depart="now", departSpeed="max")
    
    completed = False
    edges_traversed = set()
    for step in range(180):
        t.simulationStep()
        vehs = t.vehicle.getIDList()
        if amb_id in vehs:
            edge = t.vehicle.getRoadID(amb_id)
            edges_traversed.add(edge)
        else:
            if step > 5:
                completed = True
                break

    assert completed is True, "Ambulance did not complete J1->J2->J4 corridor traversal"
    assert "left0A0" in edges_traversed
    assert "A0A1" in edges_traversed
    assert "A1B1" in edges_traversed
