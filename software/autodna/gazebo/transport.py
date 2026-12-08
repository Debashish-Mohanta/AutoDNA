"""GazeboTransport — same interface as MoonrakerTransport / SimTransport.

Every G-code line the orchestrator emits is executed on the Gazebo twin:
  G0/G1 X Y Z F        gantry motion at the commanded feed rate
  PLUNGER POS= SPEED=  syringe plunger; liquid flow is resolved by the process twin
  MAGNET POS=          magnet carrier lift
  SET_HEATER_TEMPERATURE / SET_TEMPERATURE_FAN_TARGET   thermal targets (first-order model)
Tip pick-up and stripping are *inferred* from motion (cone pressed into a rack position /
cone pulled up through the fork), exactly as the hardware would experience them.

Time: protocol time advances by real kinematics (distance / feed, stroke / speed); the
animation plays `speed` x faster than real time, incubations / waits `idle_speed` x.
"""
from __future__ import annotations
import math, random, time
from collections import defaultdict
from ..transport import SimTransport
from ..hardware import UL_PER_MM, MAG_ENGAGED_MM
from . import geometry as G
from .scene import Scene, HIDDEN
from .twin import Twin, BEAD_RGB


def _parse(line: str):
    w = line.split()
    args = {}
    for tok in w[1:]:
        if "=" in tok:
            k, v = tok.split("=", 1)
        else:
            k, v = tok[0], tok[1:]
        try:
            args[k.upper()] = float(v)
        except ValueError:
            args[k.upper()] = v
    return w[0].upper(), args


class GazeboTransport(SimTransport):
    def __init__(self, deck, scene: Scene, twin: Twin, speed: float = 8.0, idle_speed: float = 60.0,
                 fps: float = 30.0, echo=print):
        super().__init__()
        self.deck, self.scene, self.twin, self.echo = deck, scene, twin, echo
        self.speed, self.idle_speed, self.frame = speed, idle_speed, 1.0 / fps
        self.x, self.y, self.z = G.HOME
        self.f = 3000.0
        self.p = 0.0
        self.mag = 0.0
        self.tip: str | None = None
        self.taken: set[str] = set()
        self.dropped = 0
        self.label, self.step = "idle", None
        self.extra_poses: dict = {}
        self.extra_markers: list = []
        self._ev_seen = 0
        self._last_status = 0.0
        self.ttac = G.tip_top_above_cone(deck)
        self.entry, self.slot, self.strip_z = deck.strip_points()
        self.chute = G.tip_chute(deck)
        self.tip_homes = {}
        for kind, rack in (("wide", "tips_wide"), ("std", "tips_std")):
            lw = deck.lw[rack]
            for i in range(96):
                p = deck.tip(rack, i)
                self.tip_homes[G.tip_name(kind, i)] = (p.x, p.y, lw["top_z"], kind, lw["top_z"] - lw["engage"])
        names = sorted(twin.c)
        self.mid = {n: i + 1 for i, n in enumerate(names)}
        self.rng = random.Random(7)
        self.time_by = defaultdict(float)      # protocol seconds per activity

    # =================================================================== scene state
    def eluate_home(self, i):
        p = self.deck.tube("cold_out", i, 0.0)
        return G.to_world(p.x, p.y, self.deck.lw["cold_out"]["bottom_z"] - 1)

    def reset_scene(self):
        poses = {n: (*G.to_world(x, y, top), 0, 0, 0) for n, (x, y, top, _, _) in self.tip_homes.items()}
        for i in range(self.deck.lw["cold_out"]["n"]):
            poses[G.eluate_name(i)] = (*self.eluate_home(i), 0, 0, 0)
        poses[G.FLOWCELL] = (*G.world_mm(*G.FLOWCELL_BENCH), 0, 0, 0)
        poses[G.MK1D_LID] = (*G.lid_hinge_world(), 0, 0, 0)
        poses[G.LIB_TUBE] = (G.BENCH_LIB[0] / 1000, G.BENCH_LIB[1] / 1000, -0.5, 0, 0, 0)
        poses.update(self._machine_poses())
        self.scene.set_poses(poses)
        self.scene.clear_markers()
        self._render(force=True)

    def _machine_poses(self):
        poses = G.gantry_poses(self.x, self.y, self.z, self.p)
        if self.tip:
            poses[self.tip] = (*G.to_world(self.x, self.y, self.z + self.ttac), 0, 0, 0)
        mh = G.magnet_home(self.deck)
        poses[G.MAGNET] = (*G.to_world(mh[0], mh[1], mh[2] + self.mag), 0, 0, 0)
        return poses

    def tip_end_z(self):
        return self.z - self.deck.tip_reach

    # =================================================================== markers
    def _markers(self):
        tw, specs = self.twin, []
        for name, c in tw.c.items():
            v = c.liq.vol
            h = c.level()
            mid = self.mid[name]
            if v < 0.2 or h < 0.05:
                specs.append({"id": mid, "type": "box", "pos": HIDDEN, "scale": (0.001,) * 3, "rgba": (0, 0, 0, 0)})
                continue
            rgb = c.liq.rgb()
            if c.kind == "tube":
                r = c.profile.mean_radius(v)
                specs.append({"id": mid, "type": "cylinder", "pos": G.to_world(c.x, c.y, c.bottom + h / 2),
                              "scale": (2 * r / 1000, 2 * r / 1000, h / 1000), "rgba": (*rgb, 0.9), "glow": 0.45})
            elif c.kind == "channel":
                specs.append({"id": mid, "type": "box", "pos": G.to_world(c.x, c.y, c.bottom + h / 2),
                              "scale": (0.0076, 0.069, h / 1000), "rgba": (*rgb, 0.85), "glow": 0.35})
            else:                                            # waste carboy under the deck
                wx, wy = c.x + G.EXT + 40, c.y + G.EXT
                specs.append({"id": mid, "type": "box", "pos": G.world_mm(wx, wy, 8 + h / 2),
                              "scale": (0.096, 0.096, h / 1000), "rgba": (*rgb, 0.8)})
        for i in range(4):
            c = tw.c.get(f"S2-{i + 1}")
            sid = 110 + i
            if c is None or c.pellet_beads < 1:
                specs.append({"id": sid, "type": "ellipsoid", "pos": HIDDEN, "scale": (0.001,) * 3, "rgba": (0, 0, 0, 0)})
                continue
            s = min(1.0, (c.pellet_beads / 360.0) ** (1 / 3))
            R = c.profile.R
            specs.append({"id": sid, "type": "ellipsoid", "pos": G.to_world(c.x, c.y + R - 0.9, c.bottom + 4.5),
                          "scale": (0.0065 * s, 0.0025 * s, 0.009 * s), "rgba": (*BEAD_RGB, 1.0), "glow": 0.25})
        if tw.tip and tw.tip.liq.vol > 0.3:
            h = tw.tip_level_mm()
            r = tw.tip_profile.mean_radius(tw.tip.liq.vol)
            specs.append({"id": 100, "type": "cylinder", "pos": G.to_world(self.x, self.y, self.tip_end_z() + h / 2),
                          "scale": (2 * r / 1000, 2 * r / 1000, h / 1000), "rgba": (*tw.tip.liq.rgb(), 0.9), "glow": 0.45})
        else:
            specs.append({"id": 100, "type": "cylinder", "pos": HIDDEN, "scale": (0.001,) * 3, "rgba": (0, 0, 0, 0)})
        ox, oy = self.deck._origin("thermomag")
        tb = max(0.0, min(1.0, (self.t["block"] - 22) / 38))
        specs.append({"id": 120, "type": "sphere", "pos": G.to_world(ox + G.SBS_L / 2, oy - 1.5, 82),
                      "scale": (0.008,) * 3, "rgba": (0.2 + 0.8 * tb, 0.35 * (1 - tb), 1 - tb, 1), "glow": True})
        ox, oy = self.deck._origin("cold_out")
        cold = self.t["cold"] <= 8
        specs.append({"id": 121, "type": "sphere", "pos": G.to_world(ox + G.SBS_L / 2, oy - 1.5, 52),
                      "scale": (0.008,) * 3, "rgba": (0.1, 0.9, 1.0, 1) if cold else (0.35, 0.35, 0.45, 1),
                      "glow": cold})
        return specs + self.extra_markers

    # =================================================================== rendering
    def _render(self, force=False):
        poses = self._machine_poses()
        poses.update(self.extra_poses)
        self.scene.set_poses(poses)
        self.scene.markers(self._markers(), force=force)
        ev = self.twin.events
        while self._ev_seen < len(ev):
            e = ev[self._ev_seen]
            self._ev_seen += 1
            tag = "WARNING" if e["level"] == "warn" else "note"
            self.echo(f"    [{tag} t={e['t_min']:.1f} min {e['where'] or ''}] {e['msg']}")
        now = time.monotonic()
        if force or now - self._last_status > 0.2:
            self._last_status = now
            self.scene.status(self.status_text())

    def status_text(self) -> str:
        T = self.t
        w = sum(1 for e in self.twin.events if e["level"] == "warn")
        return (f"t = {self.clock / 60:6.1f} min | {self.label} | heater block {T['block']:5.1f} C "
                f"(set {self.target['block']:.0f}) | cold block {T['cold']:4.1f} C | magnet "
                f"{'ENGAGED' if self.mag >= MAG_ENGAGED_MM / 2 else 'down'} | tips used "
                f"{len(self.taken)} | twin warnings {w}")

    def _play(self, duration: float, update, rate: float, cat: str = "other"):
        """advance protocol time by `duration` s, calling update(frac) each frame; wall time = duration/rate"""
        duration = max(0.0, duration)
        self.time_by[cat] += duration
        wall = duration / rate if rate > 0 else 0.0
        n = max(1, int(math.ceil(wall / self.frame)))
        t0, done = time.monotonic(), 0.0
        for k in range(1, n + 1):
            fr = k / n
            update(fr)
            dt = duration * fr - done
            done = duration * fr
            self._advance(dt)
            self.twin.advance(dt, self.t, self.mag >= MAG_ENGAGED_MM / 2)
            self._render()
            lag = t0 + wall * fr - time.monotonic()
            if lag > 0:
                time.sleep(lag)

    def animate(self, wall_s: float, update):
        """purely visual animation (no protocol time), e.g. a tip falling into the bin"""
        n = max(1, min(int(wall_s / self.frame), 60))
        for k in range(1, n + 1):
            update(k / n)
            self._render()
            time.sleep(wall_s / n)

    # =================================================================== transport API
    def gcode(self, script: str) -> None:
        for line in script.strip().splitlines():
            line = line.strip()
            if not line:
                continue
            self.lines.append(f"[{self.clock / 60:7.2f} min] {line}")
            self._exec(line)

    def sleep(self, s: float) -> None:
        self._play(s, lambda fr: None, self.idle_speed, "incubation / temperature waits")

    def estop(self) -> None:
        self.lines.append("M112")
        self.label = "EMERGENCY STOP"
        self._render(force=True)

    # =================================================================== G-code
    def _exec(self, line: str):
        cmd, a = _parse(line)
        if cmd in ("G0", "G1"):
            self._move(a.get("X"), a.get("Y"), a.get("Z"), a.get("F"))
        elif cmd == "PLUNGER":
            self._plunger(a["POS"], a.get("SPEED", 5.0))
        elif cmd == "MAGNET":
            m0, m1 = self.mag, a["POS"]
            self._play(abs(m1 - m0) / G.MAG_SPEED_MM_S, lambda fr: setattr(self, "mag", m0 + (m1 - m0) * fr),
                       self.speed, "magnet")
        elif cmd == "HOME_ALL":
            self._move(None, None, G.HOME[2], 1500)
            self._move(G.HOME[0], G.HOME[1], None, 6000)
        elif cmd == "SET_HEATER_TEMPERATURE":
            self.target["block"] = float(a["TARGET"])
        elif cmd == "SET_TEMPERATURE_FAN_TARGET":
            self.target["cold"] = float(a["TARGET"])
        elif cmd == "SAFE_SHUTDOWN":
            self.target["block"] = 0.0
            if self.tip is None:
                self._move(None, None, G.HOME[2], 1500)
        elif cmd in ("SET_FAN_SPEED", "M400"):
            pass
        else:
            self.echo(f"    (twin: ignoring unknown command {line!r})")

    def _move(self, x, y, z, f):
        if f:
            self.f = float(f)
        x0, y0, z0 = self.x, self.y, self.z
        x1 = x0 if x is None else float(x)
        y1 = y0 if y is None else float(y)
        z1 = z0 if z is None else float(z)
        dist = math.dist((x0, y0, z0), (x1, y1, z1))
        if dist < 1e-6:
            return
        pure_z = abs(x1 - x0) < 1e-6 and abs(y1 - y0) < 1e-6
        stripping = (self.tip and pure_z and z1 > z0 and abs(x0 - self.slot.x) < 2 and abs(y0 - self.slot.y) < 2)
        if stripping:
            self.twin.check_strip(z0, self.ttac, self.entry, self.slot, self.strip_z)
            stripped, self.tip = self.tip, None             # the fork holds the tip; the cone pulls out
            self.twin.detach_tip()

        def upd(fr):
            self.x, self.y, self.z = x0 + (x1 - x0) * fr, y0 + (y1 - y0) * fr, z0 + (z1 - z0) * fr

        self._play(dist / (self.f / 60.0), upd, self.speed, "gantry motion")
        if stripping:
            self._drop_into_bin(stripped, z0)
        elif not self.tip and pure_z and z1 < z0:
            self._try_pickup()

    def _try_pickup(self):
        for name, (tx, ty, top, kind, engage_z) in self.tip_homes.items():
            if name in self.taken or abs(tx - self.x) > 1.0 or abs(ty - self.y) > 1.0:
                continue
            if self.z <= engage_z + 0.5:
                self.tip = name
                self.taken.add(name)
                self.twin.attach_tip(kind)
                self._render()
            return

    def _drop_into_bin(self, name, cone_z_at_strip):
        x0, y0, z0 = G.to_world(self.slot.x, self.slot.y, cone_z_at_strip + self.ttac)
        k = self.dropped
        self.dropped += 1
        cx, cy = self.chute
        jx, jy = self.rng.uniform(-18, 18), self.rng.uniform(-10, 10)
        x1, y1, z1 = G.to_world(cx + jx, cy - 40 + jy, -G.DECK_Z + 12 + 3.5 * (k // 12))
        yaw = self.rng.uniform(-0.35, 0.35)

        def upd(fr):
            e = fr * fr
            self.extra_poses[name] = (x0 + (x1 - x0) * e, y0 + (y1 - y0) * e, z0 + (z1 - z0) * e,
                                      (math.pi / 2) * fr, 0.0, yaw * fr)

        self.animate(0.3, upd)
        self.scene.set_poses({name: self.extra_poses.pop(name)})

    def _plunger(self, pos: float, speed: float):
        p0 = self.p
        last = [p0]
        tip_z = self.tip_end_z() if self.tip else 1e9
        self.twin.begin_plunger(self.x, self.y, tip_z)

        def upd(fr):
            self.p = p0 + (pos - p0) * fr
            dv = (self.p - last[0]) * UL_PER_MM
            last[0] = self.p
            if self.tip:
                self.twin.flow(dv, self.x, self.y, self.tip_end_z())

        self._play(abs(pos - p0) / max(speed, 1e-6), upd, self.speed, "plunger (aspirate / dispense / mix)")
        self.twin.end_plunger()

    # =================================================================== engine hooks
    def on_step(self, k: int, spec: dict, n_samples: int):
        op = spec["op"]
        self.step = k
        self.twin.op, self.twin.step = op, k
        extra = spec.get("reagent") or spec.get("msg", "")
        if op == "magnet":
            extra = "ENGAGE" if spec.get("engage") else "release"
        elif op in ("set_temp", "wait_temp", "incubate"):
            extra = ", ".join(f"{kk}={vv}" for kk, vv in spec.items() if kk != "op")
        elif op in ("mix", "remove_supernatant", "transfer_eluate"):
            extra = f"{spec.get('ul')} uL, {spec.get('tips')} tips"
        self.label = f"step {k:02d} {op}" + (f" ({extra})" if extra and op != "user_check" else "")
        self.echo(f"[{self.clock / 60:6.1f} min] {self.label}")
        if op == "user_check":
            self.echo(f"    OPERATOR CHECK: {spec['msg']}")
            self.label = f"OPERATOR CHECK: {spec['msg']}"
            self._render(force=True)
            time.sleep(2.0)
        else:
            self._render(force=True)
