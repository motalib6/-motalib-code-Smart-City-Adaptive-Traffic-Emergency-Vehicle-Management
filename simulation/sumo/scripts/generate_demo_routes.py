"""Generate a rich, multi-modal 10-minute (600s) demonstration traffic route file for SMARTFLOW ODISHA.

Uses randomTrips.py from Eclipse SUMO with a fixed seed (42) and assigns
realistic mixed vehicle classes (cars, buses, motorcycles, trucks) with proper colors and guiShapes.
"""
import os
import subprocess
import sys
from pathlib import Path
import xml.etree.ElementTree as ET

SUMO_HOME = os.environ.get("SUMO_HOME", r"C:\Program Files (x86)\SUMO")
RANDOM_TRIPS = Path(SUMO_HOME) / "tools" / "randomTrips.py"
DUAROUTER = Path(SUMO_HOME) / "bin" / "duarouter.exe"

PROJECT_ROOT = Path(__file__).resolve().parent.parent
NET_FILE = PROJECT_ROOT / "network" / "smartflow.net.xml"
TYPES_FILE = PROJECT_ROOT / "routes" / "demo_types.add.xml"
TRIPS_FILE = PROJECT_ROOT / "routes" / "demo.trips.xml"
RAW_ROU_FILE = PROJECT_ROOT / "routes" / "demo_raw.rou.xml"
FINAL_ROU_FILE = PROJECT_ROOT / "routes" / "demo.rou.xml"

# Mixed vehicle distribution:
# Cars: 60%, Motorcycles: 20%, Buses: 10%, Trucks: 10%
VTYPE_WEIGHTS = [
    ("car", 0.60),
    ("motorcycle", 0.20),
    ("bus", 0.10),
    ("truck", 0.10),
]

def generate_demo_routes():
    print(f"[DEMO] Generating trips using {RANDOM_TRIPS}...")
    # 600s duration (10 min), departure period = 1.2s (~500 vehicles inserted with steady continuous flow)
    cmd = [
        sys.executable,
        str(RANDOM_TRIPS),
        "-n", str(NET_FILE),
        "-o", str(TRIPS_FILE),
        "-r", str(RAW_ROU_FILE),
        "-b", "0",
        "-e", "600",
        "-p", "1.2",
        "--fringe-factor", "5",
        "--min-distance", "80.0",
        "-s", "42",
        "--validate",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print(f"[DEMO] randomTrips failed: {res.stderr}")
        sys.exit(res.returncode)
    print(f"[DEMO] Raw routes generated: {RAW_ROU_FILE}")

    # Now assign mixed classes deterministically
    tree = ET.parse(RAW_ROU_FILE)
    root = tree.getroot()

    import random
    rng = random.Random(42)

    vtypes = ["car"] * 60 + ["motorcycle"] * 20 + ["bus"] * 10 + ["truck"] * 10

    vehicles = root.findall("vehicle")
    print(f"[DEMO] Distributing classes across {len(vehicles)} vehicles...")
    for i, v in enumerate(vehicles):
        assigned_type = rng.choice(vtypes)
        v.set("type", assigned_type)
        # Ensure staggered departure is preserved
        v.set("departPos", "base")
        v.set("departSpeed", "max")

    # Prepend the vType definitions directly into demo.rou.xml
    types_tree = ET.parse(TYPES_FILE)
    types_root = types_tree.getroot()
    for vt in reversed(types_root.findall("vType")):
        root.insert(0, vt)

    tree.write(FINAL_ROU_FILE, encoding="utf-8", xml_declaration=True)
    print(f"[DEMO] Final demo routes written with mixed vehicle classes to: {FINAL_ROU_FILE}")

    # Clean up raw temp
    if RAW_ROU_FILE.exists():
        RAW_ROU_FILE.unlink()

if __name__ == "__main__":
    generate_demo_routes()
