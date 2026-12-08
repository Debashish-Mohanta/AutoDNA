"""Moonraker (Klipper) transport + a simulator with the same interface.

Real hardware:  MoonrakerTransport("http://autodna.local:7125")
Dry run:        SimTransport()   -- logs G-code, models time and temperatures.
"""
from __future__ import annotations
import json, time, logging, urllib.request

log = logging.getLogger("autodna.transport")


class MoonrakerTransport:
    """Minimal Moonraker REST client (stdlib only; no extra deps on the Pi)."""

    def __init__(self, base_url: str, timeout: float = 3600):
        self.base = base_url.rstrip("/")
        self.timeout = timeout

    def _post(self, path: str, payload: dict | None = None) -> dict:
        req = urllib.request.Request(self.base + path, data=json.dumps(payload or {}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.loads(r.read())

    def _get(self, path: str) -> dict:
        with urllib.request.urlopen(self.base + path, timeout=30) as r:
            return json.loads(r.read())

    def gcode(self, script: str) -> None:
        """Blocks until Klipper has processed the script (Moonraker semantics)."""
        log.debug("GCODE %s", script.replace("\n", " | "))
        self._post("/printer/gcode/script", {"script": script})

    def temps(self) -> dict:
        q = self._get("/printer/objects/query?heater_generic%20block&temperature_fan%20cold"
                      "&temperature_sensor%20ambient")
        st = q["result"]["status"]
        return {"block": st["heater_generic block"]["temperature"],
                "cold": st["temperature_fan cold"]["temperature"],
                "ambient": st["temperature_sensor ambient"]["temperature"]}

    def sleep(self, s: float) -> None:
        time.sleep(s)

    def estop(self) -> None:
        self._post("/printer/emergency_stop")


class SimTransport:
    """Records G-code, advances a virtual clock, first-order thermal model."""

    def __init__(self, ambient: float = 22.0):
        self.clock = 0.0
        self.lines: list[str] = []
        self.t = {"block": ambient, "cold": ambient, "ambient": ambient}
        self.target = {"block": 0.0, "cold": ambient}
        self.ambient = ambient
        self.tau = {"block": 90.0, "cold": 120.0}   # s, rough; replace with measured step response

    def _advance(self, dt: float) -> None:
        import math
        for k in ("block", "cold"):
            tgt = self.target[k] if (k == "cold" or self.target[k] > 0) else self.ambient
            self.t[k] = tgt + (self.t[k] - tgt) * math.exp(-dt / self.tau[k])
        self.clock += dt

    def gcode(self, script: str) -> None:
        for line in script.strip().splitlines():
            self.lines.append(f"[{self.clock/60:7.2f} min] {line}")
            u = line.upper()
            if u.startswith("SET_HEATER_TEMPERATURE"):
                self.target["block"] = float(line.split("TARGET=")[1])
            elif u.startswith("SET_TEMPERATURE_FAN_TARGET"):
                self.target["cold"] = float(line.split("TARGET=")[1])
            self._advance(0.6 if u.startswith(("G0", "G1", "PLUNGER", "MANUAL")) else 0.05)

    def temps(self) -> dict:
        return dict(self.t)

    def sleep(self, s: float) -> None:
        self._advance(s)

    def estop(self) -> None:
        self.lines.append("M112")
