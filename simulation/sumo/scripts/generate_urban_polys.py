"""Generate realistic urban surrounding objects (buildings, grass lawns, trees, water bodies, road signs)
for SMARTFLOW ODISHA 2x2 realistic smart-city network.

Grid spans (0, 0) to (600, 600).
Junction centers:
- A0 (J1 Rasulgarh): (150, 150)
- A1 (J2 Vani Vihar): (150, 450)
- B0 (J3 Master Canteen): (450, 150)
- B1 (J4 Khandagiri): (450, 450)

Roads run at x=150, x=450, y=150, y=450 with half-width approx 12m.
Blocks:
Block SW: x in [15, 135], y in [15, 135]
Block NW: x in [15, 135], y in [465, 585]
Block SE: x in [465, 585], y in [15, 135]
Block NE: x in [465, 585], y in [465, 585]
Center Core (Between 4 junctions): x in [168, 432], y in [168, 432]
Outer Corridors:
West corridor: x in [15, 135], y in [168, 432]
East corridor: x in [465, 585], y in [168, 432]
South corridor: x in [168, 432], y in [15, 135]
North corridor: x in [168, 432], y in [465, 585]
"""
import xml.etree.ElementTree as ET
from xml.dom import minidom
from pathlib import Path

def create_realistic_polys(output_path: Path):
    root = ET.Element("additional", {
        "xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance",
        "xsi:noNamespaceSchemaLocation": "http://sumo.dlr.de/xsd/additional_file.xsd"
    })

    # Ground base (large urban landscape backdrop)
    ET.SubElement(root, "poly", {
        "id": "landscape_base",
        "type": "background",
        "color": "45,52,54",
        "fill": "true",
        "layer": "-5",
        "shape": "-200,-200 800,-200 800,800 -200,800"
    })

    # Green grass lawns
    lawns = [
        # SW lawn
        ("lawn_sw", "39,174,96", "10,10 138,10 138,138 10,138"),
        # NW lawn
        ("lawn_nw", "39,174,96", "10,462 138,462 138,590 10,590"),
        # SE lawn
        ("lawn_se", "39,174,96", "462,10 590,10 590,138 462,138"),
        # NE lawn
        ("lawn_ne", "39,174,96", "462,462 590,462 590,590 462,590"),
        # Center Park (Central Bhubaneswar Urban Plaza)
        ("lawn_center_park", "46,204,113", "168,168 432,168 432,432 168,432"),
        # West avenue park strip
        ("lawn_west_park", "39,174,96", "10,168 138,168 138,432 10,432"),
        # East avenue park strip
        ("lawn_east_park", "39,174,96", "462,168 590,168 590,432 462,432"),
        # South avenue strip
        ("lawn_south_park", "39,174,96", "168,10 432,10 432,138 168,138"),
        # North avenue strip
        ("lawn_north_park", "39,174,96", "168,462 432,462 432,590 168,590"),
    ]
    for lid, col, shp in lawns:
        ET.SubElement(root, "poly", {
            "id": lid,
            "type": "grass",
            "color": col,
            "fill": "true",
            "layer": "-3",
            "shape": shp
        })

    # Center Lake / Water Body (Bindu Sagar Heritage Pond in center park)
    ET.SubElement(root, "poly", {
        "id": "lake_heritage",
        "type": "water",
        "color": "52,152,219",
        "fill": "true",
        "layer": "-2",
        "shape": "260,260 340,260 340,340 260,340"
    })
    ET.SubElement(root, "poly", {
        "id": "lake_promenade",
        "type": "plaza",
        "color": "189,195,199",
        "fill": "true",
        "layer": "-2",
        "shape": "252,252 348,252 348,348 252,348"
    })

    # Realistic Commercial & Smart City Buildings (Smart Tower, Hospital, Tech Park, Govt Complex)
    buildings = [
        # Center Park East - SmartFlow Traffic Command & Control HQ (Glass blue-grey)
        ("bldg_smartflow_hq", "SmartFlow TMC Command Center", "52,73,94", "360,220 420,220 420,380 360,380"),
        # Center Park West - AI Mobility Center
        ("bldg_ai_center", "Odisha Innovation Hub", "44,62,80", "180,220 240,220 240,380 180,380"),
        # SW Block: AIIMS / Emergency Trauma Center (Near J1 Rasulgarh)
        ("bldg_hospital_main", "Kalinga Emergency Trauma Center", "236,240,241", "25,25 90,25 90,80 25,80"),
        ("bldg_hospital_er", "Emergency Ambulance Bay", "231,76,60", "95,25 130,25 130,55 95,55"),
        ("bldg_sw_commercial", "Rasulgarh Metro Mall", "127,140,141", "25,90 130,90 130,130 25,130"),

        # NW Block: Educational Hub (Near J2 Vani Vihar - Utkal University)
        ("bldg_university_admin", "Utkal University Heritage Hall", "142,68,173", "25,475 80,475 80,535 25,535"),
        ("bldg_university_library", "Central Academic Library", "155,89,182", "25,545 130,545 130,580 25,580"),
        ("bldg_vani_vihar_tech", "Vani Vihar Tech Campus", "41,128,185", "90,475 130,475 130,535 90,535"),

        # SE Block: Railway & Commercial Hub (Near J3 Master Canteen)
        ("bldg_railway_terminal", "Bhubaneswar Central Railway Station", "211,84,0", "475,25 575,25 575,70 475,70"),
        ("bldg_canteen_bazaar", "Master Canteen Commercial Complex", "230,126,34", "475,80 520,80 520,130 475,130"),
        ("bldg_canteen_plaza", "City Grand Hotel", "127,140,141", "530,80 575,80 575,130 530,130"),

        # NE Block: Tech Park & Heritage Plaza (Near J4 Khandagiri)
        ("bldg_khandagiri_resort", "Khandagiri Heritage Arcade", "192,57,43", "475,475 520,475 520,530 475,530"),
        ("bldg_it_tower_alpha", "Infocity Cyber Tower 1", "44,62,80", "530,475 575,475 575,530 530,530"),
        ("bldg_it_tower_beta", "Infocity Cyber Tower 2", "52,73,94", "475,540 575,540 575,580 475,580"),

        # West Corridor Buildings (between J1 and J2)
        ("bldg_west_apt1", "Vani-Rasulgarh Royal Towers", "149,165,166", "25,185 80,185 80,240 25,240"),
        ("bldg_west_apt2", "Smart Green Residency", "127,140,141", "25,255 80,255 80,310 25,310"),
        ("bldg_west_plaza", "Sub-urban Mart", "189,195,199", "25,325 80,325 80,410 25,410"),

        # East Corridor Buildings (between J3 and J4)
        ("bldg_east_finance1", "Odisha State Bank Headquarters", "41,128,185", "515,185 575,185 575,245 515,245"),
        ("bldg_east_finance2", "Fintech Innovation Tower", "52,73,94", "515,255 575,255 575,320 515,320"),
        ("bldg_east_finance3", "Global Software Labs", "44,62,80", "515,335 575,335 575,410 515,410"),

        # South Corridor Buildings (between J1 and J3)
        ("bldg_south_metro", "Janpath Metro Terminal", "22,160,133", "185,25 245,25 245,80 185,80"),
        ("bldg_south_market", "Kharvel Nagar Wholesale Arcade", "243,156,18", "255,25 345,25 345,80 255,80"),
        ("bldg_south_civic", "Municipal Corporation Center", "127,140,141", "355,25 415,25 415,80 355,80"),

        # North Corridor Buildings (between J2 and J4)
        ("bldg_north_stadium", "Kalinga International Sports Arena", "192,57,43", "185,520 280,520 280,575 185,575"),
        ("bldg_north_auditorium", "State Convention Auditorium", "142,68,173", "300,520 415,520 415,575 300,575"),
    ]

    for bid, desc, col, shp in buildings:
        ET.SubElement(root, "poly", {
            "id": bid,
            "type": "building",
            "color": col,
            "fill": "true",
            "layer": "-1",
            "shape": shp
        })

    # POIs (Points of Interest: Junction Landmark signs & Hospital Trauma Bay)
    pois = [
        # Four major Junction labels
        ("poi_j1_label", "JUNCTION 1: RASULGARH", "231,76,60", 150.0, 150.0, 1.2),
        ("poi_j2_label", "JUNCTION 2: VANI VIHAR", "52,152,219", 150.0, 450.0, 1.2),
        ("poi_j3_label", "JUNCTION 3: MASTER CANTEEN", "241,196,15", 450.0, 150.0, 1.2),
        ("poi_j4_label", "JUNCTION 4: KHANDAGIRI", "46,204,113", 450.0, 450.0, 1.2),

        # Hospital Ambulance Station
        ("poi_ambulance_station", "EMERGENCY AMBULANCE BASE (AMB-DEMO-01)", "255,0,0", 110.0, 40.0, 1.0),
        ("poi_tmc_center", "SMARTFLOW TMC CONTROL ROOM", "0,240,255", 390.0, 300.0, 1.0),
    ]
    for pid, ptype, col, px, py, sz in pois:
        ET.SubElement(root, "poi", {
            "id": pid,
            "type": ptype,
            "color": col,
            "x": str(px),
            "y": str(py),
            "width": str(sz),
            "height": str(sz),
            "layer": "5"
        })

    # Trees along avenues (green dots along the roadside park strips)
    tree_idx = 0
    # Center park tree borders
    for x in range(175, 430, 25):
        for y in [175, 425]:
            tree_idx += 1
            ET.SubElement(root, "poi", {
                "id": f"tree_c_{tree_idx}",
                "type": "tree",
                "color": "34,139,34",
                "x": str(float(x)),
                "y": str(float(y)),
                "width": "2.5",
                "height": "2.5",
                "layer": "3"
            })
    for y in range(200, 405, 25):
        for x in [175, 425]:
            tree_idx += 1
            ET.SubElement(root, "poi", {
                "id": f"tree_c_{tree_idx}",
                "type": "tree",
                "color": "46,139,87",
                "x": str(float(x)),
                "y": str(float(y)),
                "width": "2.5",
                "height": "2.5",
                "layer": "3"
            })

    # Indent and write
    xml_str = ET.tostring(root, encoding="utf-8")
    parsed = minidom.parseString(xml_str)
    pretty_xml = parsed.toprettyxml(indent="  ")
    output_path.write_text(pretty_xml, encoding="utf-8")
    print(f"PASS: Realistic urban polygons and POIs generated at {output_path}")

if __name__ == "__main__":
    out = Path("smartflow-odisha/simulation/sumo/realistic/smartflow_urban_environment.add.xml")
    create_realistic_polys(out)
