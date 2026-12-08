"""Hardware abstraction: gantry with contamination-aware routing, air-displacement
pipette with liquid classes + calibration, thermo-magnetic block, cold block."""
from __future__ import annotations
import logging
import numpy as np
import yaml
from .deck import Deck, Point

log = logging.getLogger("autodna.hw")

UL_PER_MM = 1000.0 / 60.0      # 1 mL gastight syringe, 60 mm stroke
MAG_ENGAGED_MM = 30.0
XY_F = 9000                    # mm/min travel
Z_F = 1500


class Robot:
    def __init__(self, transport, deck: Deck, liquid_classes_yaml: str):
        self.t = transport
        self.deck = deck
        with open(liquid_classes_yaml) as f:
            self.lc = yaml.safe_load(f)
        self.has_tip = False
        self.tip_dirty = False
        self.tip_kind = None
        self.plunger_mm = 0.0
        self.pos = Point(0, 0, 235 - deck.tip_reach)
        self.tip_counter = {"wide": 0, "std": 0}
        self.tips_used = 0

    # ---------------- motion -------------------------------------------
    def _z_cone(self, z_tip_end: float) -> float:
        return z_tip_end + (self.deck.tip_reach if self.has_tip else 0.0)

    def move_z(self, z_tip_end: float, f: int = Z_F):
        zc = self._z_cone(z_tip_end)
        if not 60 <= zc <= 235:
            raise ValueError(f"Z out of range: cone {zc:.1f} mm")
        self.t.gcode(f"G0 Z{zc:.2f} F{f}")
        self.pos.z = z_tip_end

    def move_xy(self, x: float, y: float, f: int = XY_F):
        if x >= self.deck.dry_x:
            raise ValueError("refusing to enter MinION dry zone")
        self.t.gcode(f"G0 X{x:.2f} Y{y:.2f} F{f}")
        self.pos.x, self.pos.y = x, y

    def travel(self, p: Point):
        """Lift to safe Z; a DIRTY tip is routed through the transit lane so it never
        passes over another open sample tube (cross-contamination guard)."""
        self.move_z(self.deck.safe_z)
        if self.has_tip and self.tip_dirty:
            self.move_xy(self.pos.x, self.deck.lane_y)
            self.move_xy(p.x, self.deck.lane_y)
        self.move_xy(p.x, p.y)

    # ---------------- tips ---------------------------------------------
    def pick_tip(self, kind: str):
        if self.has_tip:
            self.drop_tip()
        rack = "tips_wide" if kind == "wide" else "tips_std"
        idx = self.tip_counter[kind]
        if idx >= 96:
            raise RuntimeError(f"out of {kind} tips — refill {self.deck.slot_of[rack]}")
        p = self.deck.tip(rack, idx)
        self.travel(Point(p.x, p.y, 0))
        self.t.gcode(f"G0 Z{p.z + 15:.2f} F{Z_F}\nG1 Z{p.z:.2f} F300\nG0 Z{p.z + 30:.2f} F{Z_F}")
        self.has_tip, self.tip_dirty, self.tip_kind = True, False, kind
        self.tip_counter[kind] += 1
        self.tips_used += 1
        self.pos.z = p.z + 30 - self.deck.tip_reach
        # leading air gap / blow-out volume handled per aspirate

    def drop_tip(self):
        entry, slot, z = self.deck.strip_points()
        self.travel(entry)
        zc = z - 4.0                       # cone shoulder just below the fork plate
        self.t.gcode(f"G0 Z{zc:.2f} F{Z_F}\nG0 Y{slot.y:.2f} F1200\nG0 Z{zc + 25:.2f} F600\n"
                     f"G0 Y{entry.y:.2f} F3000")
        self.has_tip = self.tip_dirty = False
        self.pos = Point(entry.x, entry.y, zc + 25)
        self.plunger_home()

    # ---------------- plunger ------------------------------------------
    def _plunger_ul(self, nominal_ul: float, lclass: str) -> float:
        c = np.array(self.lc[lclass]["calib"], dtype=float)
        return float(np.interp(nominal_ul, c[:, 0], c[:, 1]))

    def _plunger_to(self, mm: float, rate_ul_s: float):
        if not 0 <= mm <= 61:
            raise ValueError(f"plunger out of range {mm:.2f} mm (volume too large for 1 mL syringe)")
        self.t.gcode(f"PLUNGER POS={mm:.4f} SPEED={rate_ul_s / UL_PER_MM:.3f}")
        self.plunger_mm = mm

    def plunger_home(self):
        self._plunger_to(0.0, 400)

    def aspirate(self, ul: float, at: Point, lclass: str = "aqueous"):
        c = self.lc[lclass]
        if self.plunger_mm == 0 and c["blowout_ul"]:
            self._plunger_to(c["blowout_ul"] / UL_PER_MM, 200)   # leading air gap, above liquid
        self.move_z(at.z + 5)
        self.t.gcode(f"G1 Z{self._z_cone(at.z):.2f} F600")
        target = self.plunger_mm + self._plunger_ul(ul, lclass) / UL_PER_MM
        self._plunger_to(target, c["aspirate_rate"])
        self.t.sleep(c["delay_after_asp_s"])
        self.t.gcode(f"G1 Z{self._z_cone(at.z + 8):.2f} F300")      # slow withdrawal
        if c.get("trailing_air_ul"):
            self._plunger_to(self.plunger_mm + c["trailing_air_ul"] / UL_PER_MM, 100)
        self.tip_dirty = True

    def dispense(self, ul: float | None, at: Point, lclass: str = "aqueous", blowout=True):
        c = self.lc[lclass]
        self.move_z(at.z + 5)
        self.t.gcode(f"G1 Z{self._z_cone(at.z):.2f} F600")
        if ul is None:
            target = 0.0
        else:
            target = max(0.0, self.plunger_mm - (self._plunger_ul(ul, lclass) + c.get("trailing_air_ul", 0)) / UL_PER_MM)
        self._plunger_to(target if not blowout else 0.0, c["dispense_rate"])
        if c.get("touch_off"):
            self.t.gcode(f"G1 Y{self.pos.y + 3:.2f} F600\nG1 Y{self.pos.y:.2f} F600")
        self.t.gcode(f"G1 Z{self._z_cone(at.z + 10):.2f} F600")

    def mix(self, ul: float, cycles: int, at: Point, lclass: str):
        c = self.lc[lclass]
        self.move_z(at.z)
        base = self.plunger_mm
        for _ in range(cycles):
            self._plunger_to(base + self._plunger_ul(ul, lclass) / UL_PER_MM, c["aspirate_rate"])
            self._plunger_to(base, c["dispense_rate"])
        self.tip_dirty = True

    # ---------------- modules ------------------------------------------
    def magnet(self, engage: bool):
        self.t.gcode(f"MAGNET POS={MAG_ENGAGED_MM if engage else 0}")

    def set_temp(self, block: float | None = None, cold: float | None = None):
        if block is not None:
            if block > 70:
                raise ValueError("block limited to 70 degC (tubes / magnets / thermal fuse)")
            self.t.gcode(f"SET_HEATER_TEMPERATURE HEATER=block TARGET={block}")
        if cold is not None:
            self.t.gcode(f"SET_TEMPERATURE_FAN_TARGET TEMPERATURE_FAN=cold TARGET={cold}\n"
                         f"SET_FAN_SPEED FAN=tec_sink SPEED=1")

    def wait_temp(self, timeout_s=1800, **limits):
        """limits: block_min, block_max, cold_max ..."""
        waited = 0
        while waited < timeout_s:
            T = self.t.temps()
            ok = all((T[k.split("_")[0]] >= v) if k.endswith("_min") else (T[k.split("_")[0]] <= v)
                     for k, v in limits.items())
            if ok:
                return T
            self.t.sleep(5); waited += 5
        raise TimeoutError(f"temperature not reached: {limits}, now {self.t.temps()}")
