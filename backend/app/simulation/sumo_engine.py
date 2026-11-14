"""Real SUMO engine via TraCI with telemetry extraction.

Implements SimulationEngine interface using real Eclipse SUMO and TraCI.
"""
from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path
from typing import Any

from app.simulation.engine_interface import JUNCTIONS, SCENARIOS, SimulationEngine
from app.simulation.junction_mapper import JunctionMapper
from app.simulation.telemetry_collector import TelemetryCollector
from app.simulation.emergency_priority_manager import EmergencyPriorityManager

logger = logging.getLogger("sumo_engine")


def get_project_root() -> Path:
    """Resolve the stable absolute project root regardless of terminal cwd."""
    # This file is located at <project_root>/backend/app/simulation/sumo_engine.py
    # or inside <outer_workspace>/smartflow-odisha/backend/app/simulation/sumo_engine.py
    here = Path(__file__).resolve()
    # Check parents
    for parent in [here.parents[2], here.parents[3], here.parents[4]]:
        if (parent / "simulation" / "sumo" / "config" / "smartflow.sumocfg").exists():
            return parent
    return here.parents[3]


def get_sumo_config_path() -> Path:
    """Find and return the guaranteed absolute path to smartflow.sumocfg."""
    root = get_project_root()
    primary = (root / "simulation" / "sumo" / "config" / "smartflow.sumocfg").resolve()
    if primary.exists():
        return primary

    # Secondary fallback search across potential locations
    here = Path(__file__).resolve()
    candidates = [
        here.parents[3] / "simulation" / "sumo" / "config" / "smartflow.sumocfg",
        here.parents[4] / "simulation" / "sumo" / "config" / "smartflow.sumocfg",
        Path(r"C:\Users\91720\Pictures\Screenshots\gec hacktho 2\smartflow-odisha\simulation\sumo\config\smartflow.sumocfg"),
        Path(r"C:\Users\91720\Pictures\Screenshots\gec hacktho 2\simulation\sumo\config\smartflow.sumocfg"),
    ]
    for c in candidates:
        if c.exists():
            return c.resolve()

    return primary


SUMO_CONFIG = get_sumo_config_path()


def sumo_available() -> tuple[bool, str]:
    """Check whether SUMO binaries and Python TraCI are properly available."""
    from app.config import settings
    sumo_bin = os.environ.get("SUMO_BINARY", settings.sumo_binary)
    if not os.path.exists(sumo_bin) and shutil.which("sumo") is None:
        return False, f"SUMO binary 'sumo' not found at {sumo_bin} or on PATH — install Eclipse SUMO and add its bin/ to PATH"

    try:
        import traci  # noqa: F401
    except ImportError:
        sumo_home = os.environ.get("SUMO_HOME", settings.sumo_home)
        tools_path = os.path.join(sumo_home, "tools")
        if os.path.exists(tools_path):
            import sys
            if tools_path not in sys.path:
                sys.path.insert(0, tools_path)
            try:
                import traci  # noqa: F401
            except ImportError as e:
                return False, f"traci not importable from {tools_path}: {e}"
        else:
            return False, f"SUMO tools directory not found at {tools_path}"
    return True, "ok"


class SumoEngine(SimulationEngine):
    source = "sumo"

    def __init__(self, sumocfg: str | os.PathLike | None = None, gui: bool = False) -> None:
        self.sumocfg = self._resolve_config_path(sumocfg)
        self.gui = gui
        self.running = False
        self.scenario = "normal"
        self.tick = 0
        self._traci = None
        self.mapper = JunctionMapper()
        self.collector = TelemetryCollector(self.mapper)
        self.emergency_manager = EmergencyPriorityManager(self.mapper)
        self._latest_snapshot: dict[str, Any] = {}

    def _resolve_config_path(self, user_cfg: str | os.PathLike | None) -> str:
        """Always resolve to a verified absolute filesystem path."""
        if user_cfg:
            p = Path(user_cfg)
            if p.is_absolute() and p.exists():
                return str(p.resolve())
            # Try relative to current working directory
            if p.exists():
                return str(p.resolve())
            # Try relative to project roots
            root = get_project_root()
            candidate1 = (root / p).resolve()
            if candidate1.exists():
                return str(candidate1)
            candidate2 = (root / "simulation" / "sumo" / p).resolve()
            if candidate2.exists():
                return str(candidate2)
            candidate3 = (root / "simulation" / "sumo" / "config" / p.name).resolve()
            if candidate3.exists():
                return str(candidate3)

        # Use canonical resolved path
        cfg = get_sumo_config_path()
        if not cfg.exists():
            raise FileNotFoundError(
                f"SUMO configuration file could not be found. Checked: {cfg} and known roots."
            )
        return str(cfg.resolve())

    def _connect(self) -> None:
        ok, why = sumo_available()
        if not ok:
            raise RuntimeError(f"SUMO unavailable: {why}")
        import traci

        # Re-verify config file existence as absolute path
        abs_cfg = Path(self.sumocfg).resolve()
        if not abs_cfg.exists():
            abs_cfg = get_sumo_config_path()
            if not abs_cfg.exists():
                raise FileNotFoundError(
                    f"Could not access configuration '{self.sumocfg}'. "
                    f"Absolute path checked: '{abs_cfg}'"
                )
            self.sumocfg = str(abs_cfg)

        # Verify network and route dependencies referenced in sumocfg exist
        cfg_dir = abs_cfg.parent
        net_file = (cfg_dir / ".." / "network" / "smartflow.net.xml").resolve()
        rou_file = (cfg_dir / ".." / "routes" / "smartflow.rou.xml").resolve()
        if not net_file.exists():
            logger.warning("SUMO network file not found at expected path: %s", net_file)
        if not rou_file.exists():
            logger.warning("SUMO route file not found at expected path: %s", rou_file)

        from app.config import settings
        binary = os.environ.get("SUMO_GUI_BINARY" if self.gui else "SUMO_BINARY")
        if not binary or not os.path.exists(binary):
            conf_bin = settings.sumo_gui_binary if self.gui else settings.sumo_binary
            if conf_bin and os.path.exists(conf_bin):
                binary = conf_bin
            else:
                binary = "sumo-gui" if self.gui else "sumo"

        # Explicit absolute arguments list
        cmd = [binary, "-c", str(abs_cfg), "--start", "--quit-on-end"]
        logger.info("Launching SUMO with command: %s (cwd: %s)", cmd, cfg_dir)

        # Cleanly disconnect any stale TraCI connection
        try:
            import traci.connection
            if traci.connection.has("default"):
                try:
                    traci.close()
                except Exception:
                    pass
        except Exception:
            pass

        try:
            # Launch with cmd list; traci.start manages the remote-port and subprocess
            traci.start(cmd)
            self._traci = traci
        except Exception as e:
            self._traci = None
            raise RuntimeError(
                f"Failed to start SUMO ({binary}) with config '{abs_cfg}': {e}"
            ) from e

    def start(self, scenario: str = "normal") -> dict:
        self.set_scenario(scenario)
        if self._traci is None:
            self._connect()
        self.running = True
        return self.status()

    def pause(self) -> dict:
        self.running = False
        return self.status()

    def reset(self) -> dict:
        self.close()
        self.tick = 0
        self._latest_snapshot = {}
        return self.status()

    def close(self) -> None:
        if self._traci is not None:
            try:
                self._traci.close()
            except Exception:
                pass
            self._traci = None
        self.running = False

    def set_scenario(self, scenario: str) -> dict:
        if scenario not in SCENARIOS:
            raise ValueError(f"unknown scenario {scenario}")
        self.scenario = scenario
        return self.status()

    def step(self) -> dict:
        if not self.running or self._traci is None:
            return self.snapshot()
        self._traci.simulationStep()
        self.tick += 1

        # Advance emergency preemption lifecycle
        emergency_updates = self.emergency_manager.step_controller(self._traci)

        self._latest_snapshot = self.collector.collect_network_telemetry(self._traci, self.tick, self.scenario)
        if emergency_updates:
            self._latest_snapshot["emergency_updates"] = emergency_updates
        return self._latest_snapshot

    def get_phase(self, junction_id: str) -> str:
        sumo_id = self.mapper.to_sumo_id(junction_id)
        if self._traci is None:
            return ""
        try:
            phase_idx = self._traci.trafficlight.getPhase(sumo_id)
            phase_name_map = {0: "GREEN_NS", 1: "YELLOW_NS", 2: "GREEN_EW", 3: "YELLOW_EW"}
            return phase_name_map.get(phase_idx, "ALL_RED")
        except Exception:
            return ""

    def set_phase(self, junction_id: str, phase_index: int) -> None:
        """Set a TLS phase by index."""
        if self._traci is None:
            raise RuntimeError("SUMO not connected")
        sumo_id = self.mapper.to_sumo_id(junction_id)
        self._traci.trafficlight.setPhase(sumo_id, phase_index)

    def snapshot(self) -> dict:
        if self._traci is None:
            return {
                "source": "sumo",
                "running": False,
                "scenario": self.scenario,
                "tick": self.tick,
                "total_vehicles": 0,
                "waiting_to_depart": 0,
                "avg_wait_s": 0.0,
                "junctions": {},
                "vehicles": [],
            }
        if not self._latest_snapshot:
            self._latest_snapshot = self.collector.collect_network_telemetry(self._traci, self.tick, self.scenario)
        return self._latest_snapshot

    def status(self) -> dict:
        ok, why = sumo_available()
        return {
            "source": "sumo",
            "engine": "SumoEngine",
            "available": ok,
            "detail": why,
            "running": self.running,
            "scenario": self.scenario,
            "tick": self.tick,
            "sumocfg": str(self.sumocfg),
        }
