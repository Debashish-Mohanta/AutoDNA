"""Deck + labware geometry. All coordinates deck-local mm; z = tip END height above deck."""
from __future__ import annotations
from dataclasses import dataclass
import yaml


@dataclass
class Point:
    x: float
    y: float
    z: float


class Deck:
    def __init__(self, deck_yaml: str, calibration: dict | None = None):
        with open(deck_yaml) as f:
            self.cfg = yaml.safe_load(f)
        self.cal = calibration or {}
        self.slot_of = {s["module"]: name for name, s in self.cfg["slots"].items()}
        self.lw = self.cfg["labware"]
        self.reagent_ch = {v: int(k) for k, v in self.cfg["reagents"].items()}
        self.tip_reach = self.cfg["tip_reach"]
        self.safe_z = self.cfg["safe_z_tip"]
        self.lane_y = self.cfg["transit_lane_y"]
        self.dry_x = self.cfg["dry_zone_x_min"]

    def _origin(self, module: str) -> tuple[float, float]:
        slot = self.slot_of[module]
        ox, oy = self.cfg["slots"][slot]["origin"]
        dx, dy = self.cal.get(slot, (0.0, 0.0))
        return ox + dx, oy + dy

    # ---- positions -------------------------------------------------------
    def tip(self, rack: str, index: int) -> Point:
        """index 0..95, column-major A1,B1..H1,A2.. (back row first)."""
        d = self.lw[rack]; ox, oy = self._origin(rack)
        col, row = divmod(index, d["rows"])
        return Point(ox + d["a1"][0] + col * d["pitch"], oy + d["a1"][1] - row * d["pitch"],
                     d["top_z"] - d["engage"])

    def reservoir(self, reagent: str, depth_from_bottom: float = 2.0) -> Point:
        d = self.lw["reservoir12"]; ox, oy = self._origin("reservoir12")
        ch = self.reagent_ch[reagent]
        return Point(ox + d["ch1"][0] + (ch - 1) * d["pitch"], oy + d["ch1"][1],
                     d["bottom_z"] + depth_from_bottom)

    def tube(self, module: str, i: int, height: float = 2.0, dy: float = 0.0) -> Point:
        """height = mm above tube bottom (inner). dy = lateral offset (+ = toward magnet)."""
        d = self.lw[module]; ox, oy = self._origin(module)
        return Point(ox + d["t1"][0] + i * d["pitch"], oy + d["t1"][1] + dy, d["bottom_z"] + height)

    def tube_top(self, module: str, i: int) -> Point:
        p = self.tube(module, i)
        return Point(p.x, p.y, self.lw[module]["top_z"] + 3)

    def waste_trough(self) -> Point:
        d = self.lw["waste"]; ox, oy = self._origin("waste")
        return Point(ox + d["trough"][0], oy + d["trough"][1], d["trough_z"])

    def strip_points(self) -> tuple[Point, Point, float]:
        d = self.lw["waste"]; ox, oy = self._origin("waste")
        e, s = d["strip_entry"], d["strip_slot"]
        z = d["strip_z"]
        return Point(ox + e[0], oy + e[1], z), Point(ox + s[0], oy + s[1], z), z
