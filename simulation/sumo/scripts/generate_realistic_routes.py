"""Generate rich, realistic multi-class vehicle routes with specific traffic scenarios
and exactly ONE automatic emergency ambulance AMB-DEMO-01.

Scenarios supported:
- NORMAL (balanced flow across 4 junctions)
- MEDIUM (moderate density)
- RUSH_HOUR (high density, heavy queues)
- HEAVY_CONGESTION (peak saturation)
- UNBALANCED_TRAFFIC (heavy West-East or North-South asymmetry)
- EMERGENCY (dedicated scenario with active AMB-DEMO-01 corridor clearing)

All vehicles use realistic classes, dimensions, colors, accelerations, and follow distances:
- car (sedan/hatchback): Silver/White/Dark Grey/Blue
- bus (city transit): Bright Orange/Teal/Yellow, large shape
- truck (commercial freight): Blue/Red/Brown, heavy shape
- motorcycle (two-wheeler): Lime/Red/Cyan, small nimble shape
- ambulance (EMERGENCY USP): Pure White body, Red emergency cross, bright blue flashing accent,
  vehicleID = 'AMB-DEMO-01', vType = 'ambulance'
"""
import random
import xml.etree.ElementTree as ET
from xml.dom import minidom
from pathlib import Path

# Available boundary entry edges (origin) and exit edges (destination)
# Entry edges leading into the 4 junctions:
ENTRIES = [
    "left0A0",    # Into J1 (Rasulgarh) from West
    "bottom0A0",  # Into J1 (Rasulgarh) from South
    "top0A1",     # Into J2 (Vani Vihar) from North
    "left1A1",    # Into J2 (Vani Vihar) from West
    "bottom1B0",  # Into J3 (Master Canteen) from South
    "right0B0",   # Into J3 (Master Canteen) from East
    "top1B1",     # Into J4 (Khandagiri) from North
    "right1B1",   # Into J4 (Khandagiri) from East
]

# Valid multi-hop routes across the 4 junctions
VALID_CORRIDOR_ROUTES = [
    # West to East across top (J2 -> J4)
    ("W_to_E_top", ["left1A1", "A1B1", "B1right1"]),
    # East to West across top (J4 -> J2)
    ("E_to_W_top", ["right1B1", "B1A1", "A1left1"]),
    # West to East across bottom (J1 -> J3)
    ("W_to_E_bottom", ["left0A0", "A0B0", "B0right0"]),
    # East to West across bottom (J3 -> J1)
    ("E_to_W_bottom", ["right0B0", "B0A0", "A0left0"]),
    # North to South across left (J2 -> J1)
    ("N_to_S_left", ["top0A1", "A1A0", "A0bottom0"]),
    # South to North across left (J1 -> J2)
    ("S_to_N_left", ["bottom0A0", "A0A1", "A1top0"]),
    # North to South across right (J4 -> J3)
    ("N_to_S_right", ["top1B1", "B1B0", "B0bottom1"]),
    # South to North across right (J3 -> J4)
    ("S_to_N_right", ["bottom1B0", "B0B1", "B1top1"]),
    # Diagonal 1: J1 -> J2 -> J4 (The Ambulance Corridor)
    ("Diag_J1_J2_J4", ["left0A0", "A0A1", "A1B1", "B1right1"]),
    # Diagonal 2: J3 -> J1 -> J2
    ("Diag_J3_J1_J2", ["right0B0", "B0A0", "A0A1", "A1top0"]),
    # Diagonal 3: J4 -> J3 -> J1
    ("Diag_J4_J3_J1", ["top1B1", "B1B0", "B0A0", "A0left0"]),
    # Diagonal 4: J2 -> J4 -> J3
    ("Diag_J2_J4_J3", ["left1A1", "A1B1", "B1B0", "B0bottom1"]),
    # Turning: J1 (from south) to J3 (to east)
    ("Turn_J1_J3", ["bottom0A0", "A0B0", "B0right0"]),
    # Turning: J2 (from north) to J4 (to east)
    ("Turn_J2_J4", ["top0A1", "A1B1", "B1right1"]),
    # Turning: J4 (from north) to J2 (to west)
    ("Turn_J4_J2", ["top1B1", "B1A1", "A1left1"]),
    # Turning: J3 (from south) to J1 (to west)
    ("Turn_J3_J1", ["bottom1B0", "B0A0", "A0left0"]),
]

# Vehicle distribution classes
VEHICLE_CLASSES = [
    {
        "type": "car",
        "prob": 0.55,
        "vClass": "passenger",
        "accel": 2.8,
        "decel": 4.5,
        "sigma": 0.4,
        "length": 4.5,
        "width": 1.8,
        "minGap": 2.0,
        "maxSpeed": 14.0,
        "colors": ["236,240,241", "52,73,94", "41,128,185", "189,195,199", "241,196,15", "39,174,96"]
    },
    {
        "type": "motorcycle",
        "prob": 0.25,
        "vClass": "motorcycle",
        "accel": 3.5,
        "decel": 5.0,
        "sigma": 0.5,
        "length": 2.2,
        "width": 0.9,
        "minGap": 1.2,
        "maxSpeed": 15.0,
        "colors": ["231,76,60", "26,188,156", "243,156,18", "155,89,182", "52,152,219"]
    },
    {
        "type": "bus",
        "prob": 0.10,
        "vClass": "bus",
        "accel": 1.4,
        "decel": 3.5,
        "sigma": 0.3,
        "length": 11.5,
        "width": 2.5,
        "minGap": 3.0,
        "maxSpeed": 11.0,
        "colors": ["230,126,34", "0,168,204", "241,196,15"]  # Mo Bus Odisha livery
    },
    {
        "type": "truck",
        "prob": 0.10,
        "vClass": "truck",
        "accel": 1.2,
        "decel": 3.0,
        "sigma": 0.2,
        "length": 8.5,
        "width": 2.4,
        "minGap": 3.5,
        "maxSpeed": 10.0,
        "colors": ["127,140,141", "192,57,43", "44,62,80"]
    }
]

def generate_scenario_routes(scenario: str, duration_sec: int = 600, output_path: Path = None):
    random.seed(42)  # Reproducible fixed seed
    
    root = ET.Element("routes", {
        "xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance",
        "xsi:noNamespaceSchemaLocation": "http://sumo.dlr.de/xsd/routes_file.xsd"
    })

    # 1. Define standard vehicle types
    for vc in VEHICLE_CLASSES:
        ET.SubElement(root, "vType", {
            "id": vc["type"],
            "vClass": vc["vClass"],
            "accel": str(vc["accel"]),
            "decel": str(vc["decel"]),
            "sigma": str(vc["sigma"]),
            "length": str(vc["length"]),
            "width": str(vc["width"]),
            "minGap": str(vc["minGap"]),
            "maxSpeed": str(vc["maxSpeed"]),
            "guiShape": vc["vClass"],
        })

    # 2. Define EXACTLY ONE dedicated Ambulance Type (Emergency USP)
    ET.SubElement(root, "vType", {
        "id": "ambulance",
        "vClass": "emergency",
        "guiShape": "emergency",
        "accel": "4.5",
        "decel": "6.5",
        "sigma": "0.1",
        "length": "6.5",
        "width": "2.2",
        "minGap": "2.0",
        "maxSpeed": "18.0",
        "speedFactor": "1.4",
        "color": "255,0,0",        # Distinct bright emergency red/white
        "personCapacity": "4"
    })

    # 3. Add Predefined Named Routes
    route_map = {}
    for rname, redges in VALID_CORRIDOR_ROUTES:
        ET.SubElement(root, "route", {
            "id": rname,
            "edges": " ".join(redges)
        })
        route_map[rname] = redges

    # Predefine the ambulance corridor route upfront so it is always known
    ambulance_route_edges = ["left0A0", "A0A1", "A1B1", "B1right1"]
    ET.SubElement(root, "route", {
        "id": "route_ambulance_j1_j2_j4",
        "edges": " ".join(ambulance_route_edges)
    })

    # Frequency factor based on scenario
    # normal: 1.5s interval
    # medium: 1.0s interval
    # rush_hour: 0.6s interval
    # heavy_congestion: 0.4s interval
    # unbalanced_traffic: high west-east, low north-south
    interval = 1.2
    if scenario.upper() == "RUSH_HOUR":
        interval = 0.6
    elif scenario.upper() == "HEAVY_CONGESTION":
        interval = 0.4
    elif scenario.upper() == "MEDIUM":
        interval = 1.0
    elif scenario.upper() == "UNBALANCED_TRAFFIC":
        interval = 0.8

    # 4. Generate Normal Moving Traffic
    veh_count = 0
    t = 1.0
    vehicles_data = []

    # Insert exactly ONE ambulance entry into the vehicle list
    ambulance_inserted = False

    while t < duration_sec:
        # Check if it's time to insert AMB-DEMO-01
        if not ambulance_inserted and t >= 35.0:
            vehicles_data.append({
                "id": "AMB-DEMO-01",
                "type": "ambulance",
                "route": "route_ambulance_j1_j2_j4",
                "depart": "35.00",
                "color": "255,0,0",
                "departLane": "best",
                "departSpeed": "max"
            })
            ambulance_inserted = True

        veh_count += 1
        # Select vehicle type
        r = random.random()
        cumulative = 0.0
        chosen_vc = VEHICLE_CLASSES[0]
        for vc in VEHICLE_CLASSES:
            cumulative += vc["prob"]
            if r <= cumulative:
                chosen_vc = vc
                break
        
        # Select route
        if scenario.upper() == "UNBALANCED_TRAFFIC":
            if random.random() < 0.8:
                rname = random.choice(["W_to_E_top", "E_to_W_top", "W_to_E_bottom", "E_to_W_bottom"])
            else:
                rname = random.choice([r[0] for r in VALID_CORRIDOR_ROUTES])
        else:
            candidate_routes = [r[0] for r in VALID_CORRIDOR_ROUTES]
            rname = random.choice(candidate_routes)

        color = random.choice(chosen_vc["colors"])
        
        vehicles_data.append({
            "id": f"veh_{veh_count}",
            "type": chosen_vc["type"],
            "route": rname,
            "depart": f"{t:.2f}",
            "color": color,
            "departLane": "best",
            "departSpeed": "max"
        })

        t += interval + random.uniform(-0.2, 0.4)

    # Sort all vehicles strictly by depart time so SUMO loads them chronologically
    vehicles_data.sort(key=lambda x: float(x["depart"]))

    # Append to XML in chronological order
    for vd in vehicles_data:
        ET.SubElement(root, "vehicle", vd)

    # Indent and write output
    xml_str = ET.tostring(root, encoding="utf-8")
    parsed = minidom.parseString(xml_str)
    pretty_xml = parsed.toprettyxml(indent="  ")
    
    if output_path:
        output_path.write_text(pretty_xml, encoding="utf-8")
        print(f"PASS: Generated {veh_count} vehicles + 1 ambulance for scenario '{scenario}' at {output_path}")

if __name__ == "__main__":
    out_dir = Path("smartflow-odisha/simulation/sumo/realistic")
    out_dir.mkdir(parents=True, exist_ok=True)
    
    # Generate main realistic demo routes
    generate_scenario_routes("NORMAL", 600, out_dir / "smartflow_realistic.rou.xml")
    
    # Generate scenario-specific route sets
    generate_scenario_routes("MEDIUM", 600, out_dir / "smartflow_medium.rou.xml")
    generate_scenario_routes("RUSH_HOUR", 600, out_dir / "smartflow_rush_hour.rou.xml")
    generate_scenario_routes("HEAVY_CONGESTION", 600, out_dir / "smartflow_congestion.rou.xml")
    generate_scenario_routes("UNBALANCED_TRAFFIC", 600, out_dir / "smartflow_unbalanced.rou.xml")
