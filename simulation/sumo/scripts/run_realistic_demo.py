"""Realistic Smart City Traffic Simulation Demonstration Runner.
Executes the realistic demo with:
1. Connected 2x2 multi-lane smart city network (J1-J4).
2. Urban surrounding buildings, landscape, and POIs.
3. Realistic mixed vehicles (cars, buses, trucks, motorcycles).
4. Exactly ONE active emergency ambulance AMB-DEMO-01 on corridor J1 -> J2 -> J4.
5. Automatic adaptive signals with Conflict Matrix safety validation (YELLOW -> ALL_RED -> GREEN).
6. Captures high-resolution SUMO-GUI screenshots for all views into screenshots/realistic_demo/.
"""
import os
import sys
import time
import traci

sys.path.insert(0, os.path.abspath("smartflow-odisha/backend"))
from app.simulation.emergency_priority_manager import EmergencyPriorityManager
from app.simulation.junction_mapper import JunctionMapper

SCREENSHOT_DIR = os.path.abspath("smartflow-odisha/screenshots/realistic_demo")
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

CONFIG_PATH = os.path.abspath("smartflow-odisha/simulation/sumo/config/smartflow_realistic_demo.sumocfg")

def run_realistic_demo(gui: bool = True, max_ticks: int = 140):
    binary = "sumo-gui" if gui else "sumo"
    cmd = [binary, "-c", CONFIG_PATH, "--start", "--quit-on-end"]
    print(f"Launching {binary} with config {CONFIG_PATH}...")
    
    traci.start(cmd)
    view_id = "View #0"
    
    # Initialize Emergency Priority Manager
    mapper = JunctionMapper()
    epm = EmergencyPriorityManager(mapper)
    
    screenshots_taken = set()
    
    def capture(name, zoom=None, offset=None):
        if not gui:
            return
        try:
            if zoom is not None:
                traci.gui.setZoom(view_id, zoom)
            if offset is not None:
                traci.gui.setOffset(view_id, offset[0], offset[1])
            path = os.path.join(SCREENSHOT_DIR, f"{name}.png")
            traci.gui.screenshot(view_id, path)
            print(f"Captured screenshot: {name}.png")
            screenshots_taken.add(name)
        except Exception as e:
            print(f"Screenshot error for {name}: {e}")

    # Initial view: Overview of 4 connected junctions
    time.sleep(1.0)
    capture("01_full_network_overview", zoom=240, offset=(300.0, 300.0))
    capture("02_j1_rasulgarh_view", zoom=600, offset=(150.0, 150.0))
    capture("03_j2_vani_vihar_view", zoom=600, offset=(150.0, 450.0))
    capture("04_j3_master_canteen_view", zoom=600, offset=(450.0, 150.0))
    capture("05_j4_khandagiri_view", zoom=600, offset=(450.0, 450.0))
    
    print("\nAdvancing simulation steps...")
    for tick in range(1, max_ticks + 1):
        traci.simulationStep()
        
        # Advance emergency priority manager
        updates = epm.step_controller(traci)
        
        if updates:
            u = updates[0]
            st = u["status"]
            junc = u["current_junction"]
            dist = u["distance_to_target_m"]
            spd = u["speed_kmh"]
            x, y = u["x"], u["y"]
            
            # Capture ambulance entering network
            if "06_ambulance_in_network" not in screenshots_taken and tick >= 36:
                capture("06_ambulance_in_network", zoom=650, offset=(x, y))
                
            # Capture ambulance crossing J1 (Rasulgarh)
            if "07_ambulance_crossing_j1" not in screenshots_taken and junc == "J1" and st == "GREEN_GRANTED":
                capture("07_ambulance_crossing_j1", zoom=600, offset=(150.0, 150.0))
                
            # Capture yellow/all-red signal transition
            if "08_automatic_signal_transitions" not in screenshots_taken and "PREEMPT" in st:
                capture("08_automatic_signal_transitions", zoom=600, offset=(150.0, 450.0 if junc=="J2" else 450.0, 450.0))
                
            # Capture ambulance crossing J2 (Vani Vihar)
            if "09_ambulance_crossing_j2" not in screenshots_taken and junc == "J2" and st == "GREEN_GRANTED":
                capture("09_ambulance_crossing_j2", zoom=600, offset=(150.0, 450.0))
                
            # Capture ambulance crossing J4 (Khandagiri)
            if "10_ambulance_crossing_j4" not in screenshots_taken and (junc == "J4" and (st == "GREEN_GRANTED" or st == "CLEARED")):
                capture("10_ambulance_crossing_j4", zoom=600, offset=(450.0, 450.0))
                
            if tick % 10 == 0:
                print(f"Tick {tick}: AMB-DEMO-01 {st} at {junc} (dist={dist}m, spd={spd}km/h, pos=({x},{y}))")
        else:
            if tick % 20 == 0:
                running_vehs = len(traci.vehicle.getIDList())
                print(f"Tick {tick}: {running_vehs} active vehicles moving in 2x2 grid.")
                
    time.sleep(1.0)
    # Final full overview screenshot
    capture("11_final_network_adaptive_flow", zoom=240, offset=(300.0, 300.0))
    
    traci.close()
    print("\nSUCCESS: Realistic simulation run completed successfully!")
    print(f"Screenshots saved to {SCREENSHOT_DIR}: {len(screenshots_taken)} images captured.")

if __name__ == "__main__":
    run_realistic_demo(gui=True, max_ticks=120)
