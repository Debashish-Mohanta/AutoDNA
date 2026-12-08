#!/usr/bin/env python3
"""Generate the AutoDNA-Nano Gazebo (Harmonic) world from deck.yaml + the CAD STLs.

    python3 sim/build_world.py            # -> sim/worlds/autodna_nano.sdf (+ sim/worlds/meshes/)

Every moving part is its own *static* model that the driver repositions with
/world/<w>/set_pose_vector, so there is no physics to tune: the motion you see is
exactly the G-code the orchestrator emits.
"""
from __future__ import annotations
import argparse, math, os, shutil, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "software"))

from autodna.deck import Deck                                          # noqa: E402
from autodna.gazebo import geometry as G                                # noqa: E402

STL = os.path.join(ROOT, "cad", "stl")


# =============================================================================
# SDF helpers (all inputs in mm, output in m)
# =============================================================================
def f(*v):
    return " ".join(f"{x:.5g}" for x in v)


def pose_mm(x=0, y=0, z=0, r=0, p=0, yw=0):
    return f"<pose>{f(x / 1000, y / 1000, z / 1000, r, p, yw)}</pose>"


def box(sx, sy, sz):
    return f"<box><size>{f(sx / 1000, sy / 1000, sz / 1000)}</size></box>"


def cyl(r, length):
    return f"<cylinder><radius>{r / 1000:.5g}</radius><length>{length / 1000:.5g}</length></cylinder>"


def mesh(uri):
    return f"<mesh><uri>{uri}</uri><scale>0.001 0.001 0.001</scale></mesh>"


_vid = [0]


def visual(geom, rgb, at=(0, 0, 0), rpy=(0, 0, 0), alpha=1.0, name=None, shadows=True, emissive=None):
    _vid[0] += 1
    r, g, b = rgb
    em = f"<emissive>{f(*emissive, 1)}</emissive>" if emissive else ""
    tr = f"<transparency>{1 - alpha:.3g}</transparency>" if alpha < 1 else ""
    return (f'<visual name="{name or f"v{_vid[0]}"}">{pose_mm(*at, *rpy)}<geometry>{geom}</geometry>'
            f"<material><ambient>{f(r * .55, g * .55, b * .55, 1)}</ambient><diffuse>{f(r, g, b, 1)}</diffuse>"
            f"<specular>0.25 0.25 0.25 1</specular>{em}</material>{tr}"
            f"<cast_shadows>{'true' if shadows and alpha > 0.9 else 'false'}</cast_shadows></visual>")


def bx(x0, y0, z0, x1, y1, z1, rgb, **kw):
    """axis-aligned box from two corners (mm, relative to model origin)"""
    return visual(box(x1 - x0, y1 - y0, z1 - z0), rgb, at=((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), **kw)


def model(name, origin_m, visuals, static=True):
    return (f'<model name="{name}"><static>{"true" if static else "false"}</static>'
            f"<pose>{f(*origin_m, 0, 0, 0)}</pose><link name=\"link\">{''.join(visuals)}</link></model>\n")


# =============================================================================
# Generated meshes
# =============================================================================
def write_stl(path, tris):
    with open(path, "wb") as fh:
        fh.write(b"autodna-nano sim mesh".ljust(80, b" "))
        fh.write(struct.pack("<I", len(tris)))
        for a, b, c in tris:
            ux, uy, uz = (b[i] - a[i] for i in range(3))
            vx, vy, vz = (c[i] - a[i] for i in range(3))
            n = (uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx)
            ln = math.sqrt(sum(k * k for k in n)) or 1.0
            fh.write(struct.pack("<12fH", *(k / ln for k in n), *a, *b, *c, 0))


def revolve(profile, seg=24):
    """profile: list of (r, z) from top to bottom; returns closed surface of revolution"""
    tris = []
    ring = lambda r, z: [(r * math.cos(2 * math.pi * k / seg), r * math.sin(2 * math.pi * k / seg), z) for k in range(seg)]
    rings = [ring(r, z) for r, z in profile]
    for A, B in zip(rings, rings[1:]):
        for k in range(seg):
            k2 = (k + 1) % seg
            tris += [(A[k], B[k], B[k2]), (A[k], B[k2], A[k2])]
    top, bot = rings[0], rings[-1]
    ct, cb = (0, 0, profile[0][1]), (0, 0, profile[-1][1])
    for k in range(seg):
        k2 = (k + 1) % seg
        tris += [(ct, top[k], top[k2]), (cb, bot[k2], bot[k])]
    return tris


def tip_mesh(path):
    # collar 9.6 mm OD x 8 mm, then taper to a 0.9 mm orifice, total 85 mm (origin = collar top)
    write_stl(path, revolve([(4.8, 0.0), (4.8, -8.0), (3.9, -8.0), (2.2, -45.0), (0.45, -G.TIP_LEN)]))


def submesh(src, dst, keep):
    """copy only triangles whose centroid satisfies keep(cx, cy, cz) (split print layouts)"""
    tris, cur = [], []
    for line in open(src):
        t = line.split()
        if t and t[0] == "vertex":
            cur.append(tuple(float(v) for v in t[1:4]))
            if len(cur) == 3:
                c = [sum(p[i] for p in cur) / 3 for i in range(3)]
                if keep(*c):
                    tris.append(tuple(cur))
                cur = []
    write_stl(dst, tris)


# =============================================================================
# Colours
# =============================================================================
ALU = (0.75, 0.76, 0.78)
DARK = (0.12, 0.12, 0.13)
C = dict(teal=(0.0, 0.5, 0.5), steel=(0.27, 0.51, 0.71), corn=(0.39, 0.58, 0.93), gold=(1.0, 0.84, 0.0),
         ivory=(1.0, 1.0, 0.88), cyan=(0.80, 0.95, 0.97), purple=(0.58, 0.44, 0.86), orange=(1.0, 0.55, 0.0),
         coral=(1.0, 0.5, 0.31), glass=(0.92, 0.95, 0.98), wood=(0.80, 0.68, 0.52), green=(0.0, 0.39, 0.0))


# =============================================================================
def build(deck_yaml, out_dir, camera=False):
    deck = Deck(deck_yaml)
    mdir = os.path.join(out_dir, "meshes")
    os.makedirs(mdir, exist_ok=True)
    for name in ("p01_thermomag_housing", "m01_heater_block", "p02_magnet_carrier", "p05_cold_housing",
                 "m02_cold_block", "p06_waste_module", "p07_minion_cradle"):
        shutil.copyfile(os.path.join(STL, name + ".stl"), os.path.join(mdir, name + ".stl"))
    submesh(os.path.join(STL, "p03_pipette_head.stl"), os.path.join(mdir, "p03a_head_plate.stl"),
            lambda x, y, z: x < 70)                      # print layout -> head plate only
    submesh(os.path.join(STL, "p04_tip_cone.stl"), os.path.join(mdir, "p04_tip_cone.stl"),
            lambda x, y, z: x < 7)                       # first of the 3 cone variants
    tip_mesh(os.path.join(mdir, "tip1000.stl"))
    M = lambda n: mesh(f"meshes/{n}.stl")

    E, W, D, H = G.EXT, G.FRAME_W, G.FRAME_D, G.FRAME_H
    out = []

    # ---------------- frame, deck, splash wall, under-deck ------------------
    v = []
    for x in (0, W - E):
        for y in (0, D - E):
            v.append(bx(x, y, 0, x + E, y + E, H, ALU))
    for z in (0, G.DECK_Z - G.DECK_T - E, H - E):
        for y in (0, D - E):
            v.append(bx(E, y, z, W - E, y + E, z + E, ALU))
        for x in (0, W - E):
            v.append(bx(x, E, z, x + E, D - E, z + E, ALU))
    for x in (0, W - E):                                                   # Y rails (MGN12) on top
        v.append(bx(x + 4, E, H, x + 16, D - E, H + 8, (0.35, 0.35, 0.37)))
    for x in (0, W - E - 22):                                              # dual-Y motors
        v.append(bx(x, D - E - 42, H + 8, x + 42, D - E, H + 48, DARK))
    v.append(bx(E, E, G.DECK_Z - G.DECK_T, W - E, D - E, G.DECK_Z, (0.69, 0.77, 0.87)))   # deck plate
    v.append(bx(E, E, 3, W - E, D - E, 8, (0.55, 0.57, 0.6)))                            # base panel
    v.append(bx(E + deck.dry_x, E, G.DECK_Z, E + deck.dry_x + 3, D - E, G.DECK_Z + 120,
                (0.53, 0.81, 0.98), alpha=0.35))                                           # splash wall
    v.append(visual(cyl(15, 14), (0.9, 0.05, 0.05), at=(W - E - 30, -8, G.DECK_Z + 30), rpy=(math.pi / 2, 0, 0)))
    # under-deck (sim layout): tip bin under the chute, waste carboy under the trough drain, electronics right
    cx, cy = G.tip_chute(deck)
    v.append(bx(cx + E - 32, cy + E - 40, 8, cx + E + 32, cy + E + 40, 68, (0.6, 0.6, 0.65), alpha=0.35))
    wt = deck.waste_trough()
    wx, wy = wt.x, wt.y
    v.append(bx(wx + E - 10, wy + E - 50, 8, wx + E + 90, wy + E + 50, 68, (0.95, 0.95, 0.95), alpha=0.35))
    v.append(visual(cyl(3, 12), (0.9, 0.9, 0.9), at=(wx + E, wy + E, 69), alpha=0.6))
    v.append(bx(300, 200, 8, 460, 300, 28, C["green"]))            # BTT Octopus Pro
    v.append(bx(470, 220, 8, 532, 276, 26, (0.13, 0.55, 0.13)))      # Raspberry Pi 5
    v.append(bx(300, 40, 8, 459, 137, 38, (0.5, 0.5, 0.5)))          # LRS-150-24
    v.append(bx(470, 40, 8, 532, 137, 38, (0.5, 0.5, 0.5)))          # LRS-100-12
    out.append(model("frame", (0, 0, 0), v))
    out.append(model("floor", (0, 0, 0), [bx(-1500, -1500, -10, 2000, 2000, 0, (0.86, 0.86, 0.84), shadows=False)]))

    # ---------------- deck modules -------------------------------------------
    def slot_m(module):
        ox, oy = deck._origin(module)
        return G.to_world(ox, oy, 0)

    out.append(model("s1_waste", slot_m("waste"), [visual(M("p06_waste_module"), C["teal"])]))

    bxo, byo = (G.SBS_L - 96) / 2, (G.SBS_W - 30) / 2
    tm = deck.lw["thermomag"]
    tubes = []
    for i in range(tm["n"]):
        tx, ty = tm["t1"][0] + i * tm["pitch"], tm["t1"][1]
        z0 = tm["bottom_z"] - 1
        tubes.append(visual(cyl(5.45, tm["top_z"] - z0 - 1), C["glass"], at=(tx, ty, (z0 + tm["top_z"] - 1) / 2), alpha=0.35))
        tubes.append(visual(cyl(6.2, 2), C["glass"], at=(tx, ty, tm["top_z"]), alpha=0.5))
    out.append(model("s2_thermomag", slot_m("thermomag"),
                     [visual(M("p01_thermomag_housing"), C["steel"], alpha=0.28),
                      visual(M("m01_heater_block"), (0.86, 0.86, 0.88), at=(bxo, byo, 95 - 36 + 2), alpha=0.32)] + tubes))

    cxo, cyo = (G.SBS_L - 96) / 2, (G.SBS_W - 40) / 2
    out.append(model("s3_cold", slot_m("cold_out"),
                     [visual(M("p05_cold_housing"), C["corn"], alpha=0.3),
                      visual(M("m02_cold_block"), (0.68, 0.85, 0.9), at=(cxo, cyo, 10 + 20 + 3.9), alpha=0.35)]))
    co = deck.lw["cold_out"]
    for i in range(co["n"]):
        p = deck.tube("cold_out", i, 0)
        z0 = co["bottom_z"] - 1
        hgt = co["top_z"] - z0 - 1
        out.append(model(G.eluate_name(i), G.to_world(p.x, p.y, z0),
                         [visual(cyl(5.4, hgt), (0.9, 0.9, 1.0), at=(0, 0, hgt / 2), alpha=0.35),
                          visual(cyl(6.1, 2), (0.9, 0.9, 1.0), at=(0, 0, hgt + 1), alpha=0.5)]))

    for module, col in (("tips_wide", C["gold"]), ("tips_std", C["ivory"])):
        top = deck.lw[module]["top_z"]
        out.append(model(f"rack_{module}", slot_m(module), [bx(0, 0, 0, G.SBS_L, G.SBS_W, top - 28, col)]))

    # reservoir: base + walls + 11 dividers (12 channels, 8 mm wide)
    rv = deck.lw["reservoir12"]
    rh, rb, x1 = rv["top_z"], rv["bottom_z"], rv["ch1"][0]
    col = C["cyan"]
    rvv = [bx(0, 0, 0, G.SBS_L, G.SBS_W, rb, col, alpha=0.8),
           bx(0, 0, rb, x1 - 4, G.SBS_W, rh, col, alpha=0.5), bx(x1 + 11 * 9 + 4, 0, rb, G.SBS_L, G.SBS_W, rh, col, alpha=0.5),
           bx(x1 - 4, 0, rb, x1 + 103, 8, rh, col, alpha=0.5), bx(x1 - 4, G.SBS_W - 8, rb, x1 + 103, G.SBS_W, rh, col, alpha=0.5)]
    rvv += [bx(x1 + 4 + 9 * k, 8, rb, x1 + 5 + 9 * k, G.SBS_W - 8, rh, col, alpha=0.5) for k in range(11)]
    out.append(model("s5_reservoir", slot_m("reservoir12"), rvv))

    # tips: one model each so the driver can pick / drop them
    for kind, module, col in (("wide", "tips_wide", (0.96, 0.9, 0.62)), ("std", "tips_std", (0.97, 0.97, 0.97))):
        top = deck.lw[module]["top_z"]
        for i in range(96):
            p = deck.tip(module, i)
            out.append(model(G.tip_name(kind, i), G.to_world(p.x, p.y, top),
                             [visual(M("tip1000"), col, alpha=0.55, shadows=False)]))

    # ---------------- MinION Mk1D on the dry-zone shelf ----------------------
    mx, my = G.MK1D_ORIGIN
    bxm, bym, bzm = G.mk1d_body_deck()
    mk = G.MK1D
    out.append(model("minion", G.to_world(mx, my, 0),
                     [visual(M("p07_minion_cradle"), C["purple"]),
                      bx(3.6, 3.6, 3, 3.6 + mk["W"], 3.6 + mk["D"], 3 + mk["H"] - 3, (0.23, 0.23, 0.24)),
                      bx(3.6 + 6, 3.6 + 15, 3 + mk["H"] - 3, 3.6 + mk["W"] - 6, 3.6 + mk["D"] - 12, 3 + mk["H"] - 2.5,
                         (0.15, 0.15, 0.16))]))
    out.append(model(G.MK1D_LID, G.lid_hinge_world(),
                     [bx(-mk["W"] / 2, -112, 0, mk["W"] / 2, 0, 3, (0.30, 0.30, 0.32))]))
    out.append(model(G.FLOWCELL, G.world_mm(*G.FLOWCELL_BENCH),
                     [bx(-18, -50, -3, 18, 50, 3, (0.86, 0.88, 0.9)),
                      bx(-7, -12, 3, 7, 12, 3.6, (0.12, 0.14, 0.2)),
                      visual(cyl(2.2, 2), (0.3, 0.3, 0.35), at=(0, 30, 3.8))]))

    # ---------------- library-prep bench (outside the frame) -----------------
    bx0, bt = G.BENCH_X0, G.BENCH_TOP
    bench = [bx(bx0, 0, bt - 20, bx0 + 300, D, bt, C["wood"])]
    bench += [bx(x, y, 0, x + 25, y + 25, bt - 20, (0.5, 0.42, 0.33)) for x in (bx0 + 10, bx0 + 265) for y in (10, D - 35)]
    bench.append(bx(640, 92, bt, 750, 118, bt + 2, (0.93, 0.93, 0.93)))                      # tube rack base
    bench.append(bx(640, 160, bt, 760, 240, bt + 45, (0.42, 0.42, 0.45)))                    # prep station
    bench.append(bx(650, 170, bt + 45, 750, 230, bt + 47, (0.2, 0.2, 0.22)))
    out.append(model("bench", (0, 0, 0), bench))
    out.append(model(G.LIB_TUBE, G.world_mm(G.BENCH_LIB[0], G.BENCH_LIB[1], -500),
                     [visual(cyl(5.4, 38), (0.9, 0.95, 0.9), at=(0, 0, 19), alpha=0.4),
                      visual(cyl(4.0, 6), (0.85, 0.55, 0.9), at=(0, 0, 3), alpha=0.9)]))

    # ---------------- moving gantry ------------------------------------------
    poses = G.gantry_poses(*G.HOME, 0.0)
    out.append(model(G.GANTRY_Y, poses[G.GANTRY_Y][:3], [
        bx(E, 0, H + 8, W - E, 20, H + 48, (0.82, 0.83, 0.85)),            # 2040 X beam
        bx(E, -8, H + 22, W - E, 0, H + 34, (0.35, 0.35, 0.37)),            # MGN12 X rail
        bx(W - E - 42, 20, H + 8, W - E, 62, H + 48, DARK),                 # X motor
        bx(-1, -10, H + 8, 21, 30, H + 16, (0.4, 0.4, 0.42)),                # Y carriages
        bx(W - 21, -10, H + 8, W + 1, 30, H + 16, (0.4, 0.4, 0.42))]))
    out.append(model(G.GANTRY_X, poses[G.GANTRY_X][:3], [
        bx(-35, 43, H - 40, 35, 51, H + 50, C["orange"]),                   # P09 X carriage
        bx(14, -7, H + 10, 56, 35, H + 50, DARK),                           # Z motor
        visual(cyl(4, 220), (0.8, 0.8, 0.82), at=(35, 14, H - 100))]))       # Z lead screw
    out.append(model(G.Z_STAGE, poses[G.Z_STAGE][:3], [
        bx(-35, 35, -8, 35, 43, 292, C["orange"]),                          # Z backbone (moving-rail)
        bx(-4.5, 29, 2, 4.5, 35, 282, (0.35, 0.35, 0.37)),                   # MGN9 rail
        visual(M("p03a_head_plate"), C["coral"], at=(30, 29, 16), rpy=(0, 0, math.pi)),
        visual(cyl(5.15, 95), (0.85, 0.9, 0.95), at=(0, 0, 62 + 47.5), alpha=0.35),   # 1 mL gastight barrel
        bx(-21, -21, 206, 21, 21, 254, DARK),                               # plunger NEMA17
        visual(cyl(4, 62), (0.8, 0.8, 0.82), at=(0, 0, 175)),               # plunger lead screw
        visual(cyl(6, 16), (0.4, 0.45, 0.5), at=(0, 0, 24)),                # cone mount
        visual(M("p04_tip_cone"), (0.37, 0.62, 0.63))]))                    # SLA tip cone
    out.append(model(G.PLUNGER, poses[G.PLUNGER][:3], [
        visual(cyl(5.0, 3), DARK, at=(0, 0, 1.5)),
        visual(cyl(2.2, 67), (0.85, 0.85, 0.87), at=(0, 0, 33.5)),
        visual(cyl(12, 14), C["orange"], at=(0, 0, 74))]))
    mh = G.magnet_home(deck)
    mags = [bx(-35 + 20 * i, 7.3 - 5, 24, -25 + 20 * i, 7.3 + 5, 44, (0.55, 0.57, 0.6)) for i in range(4)]
    out.append(model(G.MAGNET, G.to_world(*mh), [visual(M("p02_magnet_carrier"), C["orange"])] + mags))

    if camera:   # offscreen snapshot camera for headless checks (needs the Sensors system)
        out.append(snapshot_camera())

    world = WORLD_TMPL.format(name=G.WORLD, models="".join(out), gui=gui_config(camera_pose()),
                              sensors=SENSORS if camera else "")
    path = os.path.join(out_dir, f"{G.WORLD}.sdf")
    with open(path, "w", newline="\n") as fh:
        fh.write(world)
    return path


def look_at(eye, target):
    dx, dy, dz = (target[i] - eye[i] for i in range(3))
    return (*eye, 0.0, math.atan2(-dz, math.hypot(dx, dy)), math.atan2(dy, dx))


def camera_pose():
    return look_at((0.86, -0.44, 0.70), (0.33, 0.17, 0.19))


def snapshot_camera():
    return (f'<model name="snapshot_cam"><static>true</static><pose>{f(*camera_pose())}</pose><link name="link">'
            '<sensor name="cam" type="camera"><update_rate>2</update_rate><always_on>true</always_on>'
            '<topic>snapshot</topic><camera><horizontal_fov>0.9</horizontal_fov>'
            '<image><width>1280</width><height>900</height></image><clip><near>0.02</near><far>20</far></clip>'
            '</camera></sensor></link></model>\n')


SENSORS = ('<plugin filename="gz-sim-sensors-system" name="gz::sim::systems::Sensors">'
           '<render_engine>ogre2</render_engine></plugin>')


def gui_config(cam):
    small = lambda: ('<gz-gui><property key="resizable" type="bool">false</property>'
                     '<property key="width" type="double">5</property><property key="height" type="double">5</property>'
                     '<property key="state" type="string">floating</property>'
                     '<property key="showTitleBar" type="bool">false</property></gz-gui>')
    plugins = "".join(f'<plugin filename="{p}" name="{p}">{small()}</plugin>' for p in
                      ("EntityContextMenuPlugin", "GzSceneManager", "InteractiveViewControl", "CameraTracking",
                       "MarkerManager", "SelectEntities", "VisualizationCapabilities"))
    return f"""
    <gui fullscreen="0">
      <plugin filename="MinimalScene" name="3D View">
        <gz-gui><title>3D View</title><property type="bool" key="showTitleBar">false</property>
          <property type="string" key="state">docked</property></gz-gui>
        <engine>ogre2</engine><scene>scene</scene>
        <ambient_light>0.55 0.55 0.55</ambient_light><background_color>0.86 0.89 0.93</background_color>
        <camera_pose>{f(*cam)}</camera_pose>
        <camera_clip><near>0.01</near><far>50</far></camera_clip>
      </plugin>
      {plugins}
      <plugin filename="WorldControl" name="World control">
        <gz-gui><title>World control</title><property type="bool" key="showTitleBar">false</property>
          <property type="bool" key="resizable">false</property><property type="double" key="height">72</property>
          <property type="double" key="z">1</property><property type="string" key="state">floating</property>
          <anchors target="3D View"><line own="left" target="left"/><line own="bottom" target="bottom"/></anchors></gz-gui>
        <play_pause>true</play_pause><step>true</step><start_paused>false</start_paused><use_event>true</use_event>
      </plugin>
      <plugin filename="Screenshot" name="Screenshot">
        <gz-gui><property key="resizable" type="bool">false</property><property key="x" type="double">0</property>
          <property key="y" type="double">0</property><property key="width" type="double">50</property>
          <property key="height" type="double">50</property><property key="state" type="string">floating</property>
          <property key="showTitleBar" type="bool">false</property>
          <property key="cardBackground" type="string">#777777</property></gz-gui>
      </plugin>
      <plugin filename="TopicEcho" name="AutoDNA-Nano status">
        <gz-gui><title>AutoDNA-Nano status</title><property type="string" key="state">docked</property></gz-gui>
        <topic>/autodna/status</topic>
      </plugin>
      <plugin filename="EntityTree" name="Entity tree">
        <gz-gui><property type="bool" key="showTitleBar">false</property><property type="string" key="state">docked</property></gz-gui>
      </plugin>
    </gui>"""


WORLD_TMPL = """<?xml version="1.0"?>
<!-- GENERATED by sim/build_world.py from software/config/deck.yaml + cad/stl. Do not edit by hand. -->
<sdf version="1.11">
  <world name="{name}">
    <gravity>0 0 0</gravity>
    <physics name="kinematic" type="ignored"><max_step_size>0.01</max_step_size><real_time_factor>1.0</real_time_factor></physics>
    <plugin filename="gz-sim-physics-system" name="gz::sim::systems::Physics"/>
    <plugin filename="gz-sim-user-commands-system" name="gz::sim::systems::UserCommands"/>
    <plugin filename="gz-sim-scene-broadcaster-system" name="gz::sim::systems::SceneBroadcaster"/>
    {sensors}
    <scene><ambient>0.5 0.5 0.5 1</ambient><background>0.86 0.89 0.93 1</background><grid>false</grid></scene>
    <light type="directional" name="sun">
      <visualize>false</visualize><cast_shadows>true</cast_shadows><pose>0.3 0.2 3 0 0 0</pose>
      <diffuse>0.85 0.85 0.85 1</diffuse><specular>0.2 0.2 0.2 1</specular>
      <direction>-0.35 0.45 -0.85</direction>
    </light>
    <light type="point" name="cabinet">
      <visualize>false</visualize><cast_shadows>false</cast_shadows><pose>0.28 0.10 0.45 0 0 0</pose>
      <diffuse>0.45 0.45 0.45 1</diffuse><specular>0 0 0 1</specular>
      <attenuation><range>3</range><constant>0.6</constant><linear>0.1</linear><quadratic>0.05</quadratic></attenuation>
    </light>
    {gui}
{models}
  </world>
</sdf>
"""


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--deck", default=os.path.join(ROOT, "software", "config", "deck.yaml"))
    ap.add_argument("--out", default=os.path.join(HERE, "worlds"))
    ap.add_argument("--camera", action="store_true", help="add an offscreen snapshot camera (headless checks)")
    a = ap.parse_args()
    print(build(a.deck, a.out, a.camera))
