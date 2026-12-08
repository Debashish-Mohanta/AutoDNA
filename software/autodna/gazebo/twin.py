"""Process twin of the AutoDNA-Nano deck: liquids, magnetic beads and DNA.

The transport feeds it nothing but machine state (tip position, plunger travel, magnet,
temperatures, time). From that it infers what physically happens:
  * plunger up with the tip end below a liquid surface -> liquid enters the tip; above it -> air
  * plunger down -> tip contents leave into whatever container is under the tip (or spill)
  * magnet engaged -> suspended beads (and the DNA on them) migrate into a pellet
and runs simple first-order lysis / binding / elution kinetics.

It is a TOY mass balance meant for plausibility checks (starved aspirations, spills,
overflow, bead loss, residual ethanol, pellet over-drying, tip-strip geometry), not a
yield prediction. Parameters: sim/twin.yaml.
"""
from __future__ import annotations
import math
from dataclasses import dataclass, field

# liquid colours (RGB) for the markers
COLORS = {
    "sample": (1.00, 0.72, 0.78), "lysis_pk": (1.00, 0.50, 0.38), "bead_bind": (0.93, 0.83, 0.55),
    "wash1": (0.45, 0.82, 0.55), "wash2": (0.30, 0.68, 0.50), "ethanol80": (0.55, 0.80, 0.96),
    "eb": (0.82, 0.62, 0.92),
}
BEAD_RGB = (0.36, 0.22, 0.08)


# ---------------------------------------------------------------------------------------
class Profile:
    """Vessel inner profile: frustum (r_bottom -> r_cyl over cone_h) + cylinder, or a box."""

    def __init__(self, r_bottom=0.0, r_cyl=0.0, cone_h=0.0, area=None):
        self.r0, self.R, self.hc, self.area = r_bottom, r_cyl, cone_h, area

    def _r(self, h):
        return self.r0 + (self.R - self.r0) * min(h, self.hc) / self.hc if self.hc else self.R

    def volume(self, h: float) -> float:
        h = max(0.0, h)
        if self.area:
            return self.area * h
        hc = min(h, self.hc)
        v = math.pi * hc / 3 * (self.r0 ** 2 + self.r0 * self._r(hc) + self._r(hc) ** 2)
        return v + (math.pi * self.R ** 2 * (h - self.hc) if h > self.hc else 0.0)

    def height(self, v: float) -> float:
        if v <= 0:
            return 0.0
        if self.area:
            return v / self.area
        vc = self.volume(self.hc)
        if v >= vc:
            return self.hc + (v - vc) / (math.pi * self.R ** 2)
        lo, hi = 0.0, self.hc
        for _ in range(40):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if self.volume(mid) < v else (lo, mid)
        return (lo + hi) / 2

    def mean_radius(self, v: float) -> float:
        h = self.height(v)
        return math.sqrt(v / (math.pi * h)) if h > 1e-6 else self.r0


# ---------------------------------------------------------------------------------------
@dataclass
class Contents:
    comp: dict = field(default_factory=dict)   # reagent -> uL
    beads: float = 0.0                          # suspended bead units (uL of bead suspension)
    dna_free: float = 0.0                       # ng in solution
    dna_bound: float = 0.0                      # ng on suspended beads
    dna_cells: float = 0.0                      # ng still inside intact cells

    @property
    def vol(self) -> float:
        return sum(self.comp.values())

    def frac(self, reagent: str) -> float:
        v = self.vol
        return self.comp.get(reagent, 0.0) / v if v > 0 else 0.0

    def take(self, v: float) -> "Contents":
        """remove v uL (and proportional beads / DNA); returns what was removed"""
        tot = self.vol
        if tot <= 0 or v <= 0:
            return Contents()
        k = min(1.0, v / tot)
        out = Contents({r: x * k for r, x in self.comp.items()}, self.beads * k, self.dna_free * k,
                       self.dna_bound * k, self.dna_cells * k)
        for r in self.comp:
            self.comp[r] *= (1 - k)
        self.beads *= (1 - k); self.dna_free *= (1 - k); self.dna_bound *= (1 - k); self.dna_cells *= (1 - k)
        return out

    def add(self, o: "Contents"):
        for r, x in o.comp.items():
            self.comp[r] = self.comp.get(r, 0.0) + x
        self.beads += o.beads; self.dna_free += o.dna_free; self.dna_bound += o.dna_bound
        self.dna_cells += o.dna_cells

    def rgb(self) -> tuple:
        v = self.vol
        if v <= 0:
            return (0.8, 0.8, 0.8)
        c = [sum(COLORS.get(r, (0.8, 0.8, 0.8))[i] * x for r, x in self.comp.items()) / v for i in range(3)]
        b = min(1.0, 3.0 * self.beads / v)          # suspended beads turn the liquid brown
        return tuple(c[i] * (1 - b) + BEAD_RGB[i] * b for i in range(3))


@dataclass
class Container:
    name: str
    kind: str                     # tube | channel | waste
    x: float
    y: float
    half_x: float
    half_y: float
    bottom: float                 # inner bottom, deck-local z
    top: float                    # rim
    profile: Profile
    max_ul: float
    liq: Contents = field(default_factory=Contents)
    pellet_beads: float = 0.0
    pellet_dna: float = 0.0
    dry_s: float = 0.0
    stats: dict = field(default_factory=dict)

    def contains(self, x, y) -> bool:
        return abs(x - self.x) <= self.half_x and abs(y - self.y) <= self.half_y

    def level(self) -> float:
        return self.profile.height(self.liq.vol)

    def surface_z(self) -> float:
        return self.bottom + self.level()


@dataclass
class Tip:
    kind: str
    liq: Contents = field(default_factory=Contents)
    air: float = 0.0
    src: str | None = None


# ---------------------------------------------------------------------------------------
class Twin:
    def __init__(self, deck, params: dict, samples: list[dict], protocol_params: dict):
        self.d, self.P, self.samples = deck, params, samples
        self.pp = protocol_params
        self.k = params["kinetics"]
        self.chk = params["checks"]
        self.t = 0.0
        self.events: list[dict] = []
        self.tip: Tip | None = None
        self.op: str | None = None
        self.step: int | None = None
        self.magnet = False
        self._asp = None
        self.discarded = {"waste_ul": 0.0, "tips_ul": 0.0}
        self.strip_checked = False
        tp = params["tip"]
        self.tip_profile = Profile(tp["r_end"], tp["r_top"], tp["length"])
        self._build()

    # ---------------- layout ---------------------------------------------------------
    def _build(self):
        d, P = self.d, self.P
        self.c: dict[str, Container] = {}
        for module, label in (("thermomag", "S2"), ("cold_out", "S3")):
            lw, pr = d.lw[module], P["tubes"][module]
            prof = Profile(pr["r_bottom"], pr["r_cyl"], pr["cone_h"])
            for i in range(lw["n"]):
                p = d.tube(module, i, 0.0)
                self.c[f"{label}-{i + 1}"] = Container(f"{label}-{i + 1}", "tube", p.x, p.y, pr["r_cyl"] + 0.6,
                                                       pr["r_cyl"] + 0.6, lw["bottom_z"], lw["top_z"], prof, lw["max_ul"])
        rv = d.lw["reservoir12"]
        area = rv["max_ml"] * 1000.0 / (rv["top_z"] - rv["bottom_z"])
        for reagent, ch in d.reagent_ch.items():
            p = d.reservoir(reagent, 0.0)
            self.c[f"S5-{reagent}"] = Container(f"S5-{reagent}", "channel", p.x, p.y, 4.0, 34.7, rv["bottom_z"],
                                                rv["top_z"], Profile(area=area), rv["max_ml"] * 1000)
        w = d.waste_trough()
        self.c["waste"] = Container("waste", "waste", w.x, w.y, 25.0, 34.7, w.z - 18, w.z + 40,
                                    Profile(area=96 * 96), 1.0e6)          # under-deck carboy footprint
        s = P["sample"]
        for i, smp in enumerate(self.samples):
            c = self.c[f"S2-{i + 1}"]
            cells = float(smp.get("cells") or s["cells_per_sample"])
            c.liq = Contents({"sample": float(s["sample_ul"])}, dna_cells=cells * s["dna_pg_per_cell"] / 1000.0)
            c.stats = {"sample": smp["sample_id"], "input_ng": c.liq.dna_cells, "lost_ng": 0.0,
                       "beads_lost": 0.0, "air_ul": 0.0}

    def load_reservoir(self, loads_ul: dict):
        for reagent, ul in loads_ul.items():
            c = self.c[f"S5-{reagent}"]
            c.liq = Contents({reagent: float(ul)})
            c.stats = {"loaded_ul": float(ul)}
            if reagent == "bead_bind":
                c.liq.beads = float(ul)

    def container_at(self, x, y) -> Container | None:
        for c in self.c.values():
            if c.contains(x, y):
                return c
        return None

    def event(self, level, msg, where=None, **kw):
        """record a finding; repeats within the same step/vessel are counted, not re-listed"""
        key = (level, self.step, where, msg.split(":")[0])
        for e in reversed(self.events[-8:]):
            if (e["level"], e["step"], e["where"], e["msg"].split(":")[0]) == key:
                e["count"] = e.get("count", 1) + 1
                return e
        e = {"t_min": round(self.t / 60, 2), "level": level, "step": self.step, "op": self.op,
             "where": where, "msg": msg, "count": 1, **kw}
        self.events.append(e)
        return e

    # ---------------- tips -----------------------------------------------------------
    def attach_tip(self, kind):
        self.tip = Tip(kind)

    def detach_tip(self):
        if self.tip and self.tip.liq.vol > 0.5:
            self.discarded["tips_ul"] += self.tip.liq.vol
            if self.tip.liq.vol > 5:
                self.event("warn", f"tip discarded still holding {self.tip.liq.vol:.0f} uL", "tip")
        self.tip = None

    def tip_level_mm(self) -> float:
        return self.tip_profile.height(self.tip.liq.vol) if self.tip else 0.0

    # ---------------- plunger / liquid flow ------------------------------------------
    def begin_plunger(self, x, y, tip_z):
        c = self.container_at(x, y)
        self._asp = {"c": c, "submerged": bool(c and tip_z < c.surface_z() - 0.05), "liq": 0.0, "air": 0.0,
                     "out": 0.0, "spill": 0.0}

    def flow(self, dv: float, x, y, tip_z):
        """dv uL of plunger displacement (+ aspirate / - dispense) with the tip end at (x, y, tip_z)."""
        if not self.tip or abs(dv) < 1e-9:
            return
        a = self._asp or {}
        c = self.container_at(x, y)
        inside = bool(c and tip_z < c.top)
        if c and tip_z < c.bottom - 0.2 and not a.get("crash"):
            a["crash"] = True
            self.event("warn", f"tip end {tip_z:.1f} mm is below the vessel bottom {c.bottom:.1f} mm (crash)", c.name)
        if dv > 0:
            got = 0.0
            if c and tip_z < c.surface_z():
                avail = c.liq.vol - c.profile.volume(tip_z - c.bottom)
                got = max(0.0, min(dv, avail))
                if got > 0:
                    self.tip.liq.add(c.liq.take(got))
                    self.tip.src = c.name
            self.tip.air += dv - got
            a["liq"] = a.get("liq", 0) + got
            if inside:
                a["air"] = a.get("air", 0) + dv - got
        else:
            out = min(-dv, self.tip.liq.vol)
            self.tip.air = max(0.0, self.tip.air - (-dv - out))
            if out <= 0:
                return
            moved = self.tip.liq.take(out)
            a["out"] = a.get("out", 0) + out
            if c and tip_z < c.top + 15:
                self._receive(c, moved)
            else:
                a["spill"] = a.get("spill", 0) + out
        self._asp = a

    def end_plunger(self):
        a, self._asp = self._asp, None
        if not a:
            return
        c = a.get("c")
        if a.get("spill", 0) > 0.5:
            self.event("warn", f"{a['spill']:.0f} uL dispensed with no vessel under the tip (spill)", "deck")
        if a.get("submerged") and a.get("air", 0) > self.chk["starved_ul"] and c:
            if self.op == "remove_supernatant":
                return                                      # over-aspiration is by design here
            if c.name.startswith("S2"):
                c.stats["air_ul"] = c.stats.get("air_ul", 0) + a["air"]
            self.event("warn", f"starved aspiration: liquid ran out, drew {a['air']:.0f} uL air "
                               f"(got {a['liq']:.0f} uL liquid; {c.liq.vol:.0f} uL left)", c.name)

    def _receive(self, c: Container, m: Contents):
        if c.kind == "waste":
            self.discarded["waste_ul"] += m.vol
            src = self.c.get(self.tip.src or "")
            if src is not None and src.name.startswith("S2"):
                src.stats["lost_ng"] = src.stats.get("lost_ng", 0) + m.dna_free + m.dna_bound + m.dna_cells
                if m.beads > 0.05:
                    src.stats["beads_lost"] = src.stats.get("beads_lost", 0) + m.beads
                    total = m.beads + src.liq.beads + src.pellet_beads
                    pct = 100 * m.beads / total if total else 0
                    if pct > self.chk["bead_loss_warn_pct"]:
                        self.event("warn", f"bead loss: {pct:.0f} % of the beads ({m.dna_bound:.0f} ng bound DNA) "
                                           f"discarded with the supernatant (not captured yet)", src.name)
            c.liq.add(m)
            return
        if "eb" in m.comp and c.name.startswith("S2") and "eb_added_t" not in c.stats:
            c.stats.update(eb_added_t=self.t, residual_etoh_ul=c.liq.comp.get("ethanol80", 0.0),
                           dry_min=c.dry_s / 60)
            lim = self.chk["max_residual_etoh_ul"]
            if c.stats["residual_etoh_ul"] > lim:
                self.event("warn", f"{c.stats['residual_etoh_ul']:.1f} uL ethanol left when EB was added "
                                   f"(> {lim} uL inhibits library prep)", c.name)
            dmax = self.chk["max_dry_factor"] * float(self.pp.get("dry_min", 4))
            if c.dry_s / 60 > dmax:
                self.event("warn", f"pellet sat dry {c.dry_s / 60:.1f} min (> {dmax:.0f} min): HMW DNA elutes "
                                   f"poorly from over-dried beads", c.name)
        c.liq.add(m)
        if c.kind == "tube" and not self.magnet and c.pellet_beads > 0 and m.vol > 0:
            self._resuspend(c, self.k["resuspend_per_volume"] * min(1.0, m.vol / max(c.liq.vol, 1.0)))
        if c.liq.vol > c.max_ul * 1.0 + 1:
            self.event("warn", f"overflow: {c.liq.vol:.0f} uL in a {c.max_ul:.0f} uL vessel", c.name)

    def _resuspend(self, c: Container, f: float):
        f = max(0.0, min(1.0, f))
        c.liq.beads += c.pellet_beads * f; c.liq.dna_bound += c.pellet_dna * f
        c.pellet_beads *= (1 - f); c.pellet_dna *= (1 - f)

    # ---------------- time-dependent processes ---------------------------------------
    def advance(self, dt: float, temps: dict, magnet: bool, max_step: float = 1.0):
        """integrate in <= max_step s sub-steps so results do not depend on playback speed"""
        self.magnet = magnet
        while dt > 1e-9:
            h = min(dt, max_step)
            self._step(h, temps, magnet)
            dt -= h

    def _step(self, dt: float, temps: dict, magnet: bool):
        self.t += dt
        k, pp = self.k, self.pp
        lysis_T, elute_T = float(pp.get("lysis_temp", 56)), float(pp.get("elute_temp", 37))
        Tb = temps.get("block", 22.0)
        for name, c in self.c.items():
            if not name.startswith("S2"):
                continue
            L = c.liq
            if magnet and (L.beads > 0 or L.dna_bound > 0):
                f = 1 - math.exp(-dt / k["capture_tau_s"])
                c.pellet_beads += L.beads * f; c.pellet_dna += L.dna_bound * f
                L.beads *= (1 - f); L.dna_bound *= (1 - f)
            if L.dna_cells > 0 and L.frac("lysis_pk") >= k["lysis_min_buffer_fraction"]:
                rate = k["lysis_k_hot_per_min"] / 60 * (1.0 if Tb >= lysis_T - 2 else k["lysis_rt_factor"])
                r = L.dna_cells * (1 - math.exp(-rate * dt))
                L.dna_cells -= r; L.dna_free += r
            if L.beads > 0 and L.dna_free > 0 and L.frac("bead_bind") >= k["bind_min_buffer_fraction"]:
                r = L.dna_free * (1 - math.exp(-dt / k["bind_tau_s"]))
                L.dna_free -= r; L.dna_bound += r
            if L.frac("eb") >= 0.5:
                c.stats.setdefault("bound_at_elution", L.dna_bound + c.pellet_dna)
                floor = (1 - k["elute_max"]) * c.stats["bound_at_elution"]
                tau = k["elute_tau_hot_s"] if Tb >= elute_T - 2 else k["elute_tau_rt_s"]
                f = 1 - math.exp(-dt / tau)
                tot = L.dna_bound + c.pellet_dna
                if tot > floor:
                    rel = (tot - floor) * f
                    s = rel / tot
                    L.dna_free += rel; L.dna_bound *= (1 - s); c.pellet_dna *= (1 - s)
            e = L.comp.get("ethanol80", 0.0)
            if e > 0:
                rate = k["etoh_evap_film_ul_min"] if L.vol < 40 else k["etoh_evap_bulk_ul_min"]
                L.comp["ethanol80"] = max(0.0, e - rate * dt / 60)
            if c.pellet_beads > 1 and L.vol < 0.5 and "eb_added_t" not in c.stats:
                c.dry_s += dt

    # ---------------- geometry checks ------------------------------------------------
    def check_strip(self, cone_z: float, tip_top_above_cone: float, entry, slot, strip_z: float):
        """Tip stripping needs the tip collar BELOW the fork plate when the cone is pulled up."""
        if self.strip_checked:
            return
        self.strip_checked = True
        collar = cone_z + tip_top_above_cone
        ox, oy = self.d._origin("waste")
        plate_y = (oy + 85.48 / 2 - 2, oy + 85.48 / 2 + 24)            # p06 fork plate footprint
        problems = []
        if collar > strip_z:
            problems.append(f"tip collar top at Z {collar:.1f} mm is above the fork-plate underside "
                            f"(strip_z {strip_z:.1f}) when the cone is pulled up, so the fork cannot catch it")
        if plate_y[0] <= entry.y <= plate_y[1]:
            problems.append(f"strip_entry Y {entry.y:.1f} lies over the fork plate (Y {plate_y[0]:.1f}-"
                            f"{plate_y[1]:.1f}): descending there lands the collar on the plate instead of under it")
        if problems:
            self.event("warn", "TIP-STRIP GEOMETRY: " + "; ".join(problems) +
                       f". Assumes tip collar top = cone + {tip_top_above_cone:.0f} mm (TIP_LEN - tip_reach). "
                       "Fix deck.yaml strip_entry/strip_z or Robot.drop_tip, then re-check.", "S1 waste")

    # ---------------- report ---------------------------------------------------------
    def report(self) -> dict:
        out = {"samples": [], "reservoir": {}, "discarded": {k: round(v, 1) for k, v in self.discarded.items()},
               "warnings": sum(1 for e in self.events if e["level"] == "warn")}
        for i, smp in enumerate(self.samples):
            src, dst = self.c[f"S2-{i + 1}"], self.c[f"S3-{i + 1}"]
            st = src.stats
            ng, vol = dst.liq.dna_free + dst.liq.dna_bound, dst.liq.vol
            out["samples"].append({
                "sample": smp["sample_id"], "input_ng": round(st["input_ng"], 0),
                "eluate_ul": round(vol, 1), "eluate_ng": round(ng, 0),
                "conc_ng_ul": round(ng / vol, 1) if vol > 0 else 0.0,
                "recovery_pct": round(100 * ng / st["input_ng"], 1) if st["input_ng"] else 0.0,
                "dna_to_waste_ng": round(st.get("lost_ng", 0), 0),
                "beads_lost_ul": round(st.get("beads_lost", 0), 1),
                "residual_etoh_at_eb_ul": round(st.get("residual_etoh_ul", float("nan")), 2),
                "pellet_dry_min": round(st.get("dry_min", float("nan")), 1),
                "left_in_tube_ul": round(src.liq.vol, 1),
                "dna_left_on_beads_ng": round(src.pellet_dna + src.liq.dna_bound, 0),
            })
        for name, c in self.c.items():
            if c.kind == "channel" and c.stats:
                out["reservoir"][name[3:]] = {"loaded_ul": round(c.stats["loaded_ul"], 0),
                                              "left_ul": round(c.liq.vol, 0)}
        return out
