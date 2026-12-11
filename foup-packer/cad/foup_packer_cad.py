"""
Auto FOUP/FOSB Packer cell, Rev C: parametric CAD model (CadQuery 2.x).

Rev C: both load ports protrude 640 mm in front of the frame on 2020 porches
(input = shuttle stage on an SMC LEFS40 slider, output = 2-zone MDR roller
conveyor) and pass through interlocked vertical shutters; igus cable carriers
on every moving axis (shuttle, well lift, bag head) and a triflex R robot dress
pack; detailed impulse-sealer jaws.

Rev B: input load port (kinematic, E84), output load port (roller type, E84),
both with the carrier-supporting surface at 900 mm above the fab floor;
two-layer packing (inner PE bag folded, outer ALU moisture-barrier bag
vacuum/N2 + impulse sealed) on a vertical "bag head"; label printed and
tamped onto the face that is the FOUP BACK PLATE.

Exports (out/):
    foup_packer_assembly.step / .stl / .glb, frame_only.step,
    cut_list.csv, cut_list_detail.csv, parts.json (used by make_drawings.py)

Purchased parts are simplified envelopes. Replace them with vendor STEP files
before release. Coordinates (mm): X = width (left->right seen from operator),
Y = depth (0 = operator/AMHS side), Z = up (0 = fab floor).
"""
import csv
import json
import math
import os
from collections import Counter

import cadquery as cq

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
os.makedirs(OUT, exist_ok=True)

# ------------------------------------------------------------------ parameters
P = 20.0                       # profile size (2020)
W, D, H = 2000.0, 1600.0, 2000.0
Z_FOOT = 80.0                  # frame bottom above floor (levelling feet +-15 mm)
Z_BED = 800.0                  # top of bed profiles
BT = 10.0                      # bed tooling plate thickness -> deck at 810
Z_DECK = Z_BED + BT
Z_LP = 900.0                   # BOTH load ports: carrier surface 900 mm above floor (SEMI E15.1)
X_POST = [0.0, 700.0, 1300.0, W - P]

FOUP_W, FOUP_D, FOUP_H = 426.0, 355.0, 338.0   # 25-wafer FOUP/FOSB envelope

# Rev C: both load ports PROTRUDE 640 mm in front of the frame (operator / OHT / AGV access).
PORCH_Y = -640.0               # front edge of the port porches
IN_LP = (360.0, -330.0)        # input LP: kinematic centre at the OUTER (OHT/AGV hand-off) position
IN_PICK = (360.0, 260.0)       # input LP: shuttle INNER position, robot picks here (inside the cell)
OUT_LP = (1650.0, -330.0)      # output LP: pack centre at the stopper (outer roller zone 2)
OUT_X = (1390.0, 1910.0)
OUT_Y = (-650.0, -30.0)        # roller zone 2 (output port, outside the frame)
OUT_Z1_Y = (40.0, 720.0)       # roller zone 1 (transfer / buffer, inside the frame)
TUNNEL_Z = (860.0, 1300.0)     # shutter openings in the frame front
WELL = (1650.0, 960.0)         # bag well centre
ROBOT = (1000.0, 650.0)        # cobot base centre
# Rev C: two refill DRAWERS (one per bag type), pulled out through the LEFT side wall.
# Bags stand on edge, mouth up; the two stacks face each other across a 260 mm picking aisle.
MAG_X = (20.0, 920.0)
MAG_PE_Y = (1060.0, 1180.0)    # PE inner bags, picking face +Y (toward aisle)
MAG_ALU_Y = (1440.0, 1560.0)   # ALU outer bags, picking face -Y (toward aisle)
AISLE_Y = (1180.0, 1440.0)
BAG_PE = (840.0, 760.0)        # flat PE bag W x L (mm), 80 um antistatic LDPE
BAG_ALU = (880.0, 820.0)       # flat ALU barrier bag W x L, PET12/AL9/PE100 (MBB)
Z_HEAD = 1200.0                # bag head working height (ALU mouth held here)

COL = {
    "frame": (0.78, 0.80, 0.83), "plate": (0.62, 0.64, 0.68), "panel": (0.70, 0.85, 0.95, 0.25),
    "robot": (0.95, 0.95, 0.93), "robot2": (0.20, 0.55, 0.25), "gripper": (0.25, 0.35, 0.75),
    "foup": (0.30, 0.30, 0.33), "foupdoor": (0.85, 0.55, 0.15), "steel": (0.35, 0.37, 0.40),
    "cabinet": (0.82, 0.83, 0.80), "sealer": (0.85, 0.20, 0.20), "pneu": (0.25, 0.55, 0.80),
    "conveyor": (0.40, 0.42, 0.45), "roller": (0.70, 0.72, 0.75), "alu": (0.80, 0.80, 0.84, 0.75),
    "pe": (0.85, 0.95, 1.0, 0.45), "ffu": (0.92, 0.92, 0.92), "hmi": (0.10, 0.10, 0.12),
    "label": (0.95, 0.90, 0.30), "safety": (0.95, 0.80, 0.10), "e84": (0.55, 0.20, 0.65),
    "chain": (0.16, 0.17, 0.19), "silicone": (0.90, 0.45, 0.20), "mdr": (0.10, 0.35, 0.60),
    "shutter": (0.55, 0.75, 0.85, 0.55), "belt": (0.08, 0.08, 0.08),
    "vac": (0.80, 0.85, 0.10), "n2": (0.10, 0.60, 0.30), "cda": (0.15, 0.45, 0.95), "sensor": (1.0, 0.45, 0.0),
    "cup": (0.25, 0.25, 0.28), "loc": (0.12, 0.12, 0.14),
}

assy = cq.Assembly(name="FOUP_PACKER_REV_C")
parts_meta, cut_rows = [], []
moving_axes = []               # summary for drawings / README
SENSORS = []                   # sensor map (tag, part, xyz) -> drawings sheet 8
PIPES = []                     # pneumatic / vacuum / N2 runs -> drawings sheet 7


def add(name, shape, color, group):
    c = COL[color]
    assy.add(shape, name=name, color=cq.Color(*c))
    bb = shape.val().BoundingBox() if isinstance(shape, cq.Workplane) else shape.BoundingBox()
    parts_meta.append(dict(name=name, group=group, color=list(c),
                           bbox=[bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax]))


def box(x0, y0, z0, x1, y1, z1):
    x0, x1 = sorted((x0, x1)); y0, y1 = sorted((y0, y1)); z0, z1 = sorted((z0, z1))
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def cyl(cx, cy, z0, r, h):
    return cq.Workplane("XY").circle(r).extrude(h).translate((cx, cy, z0))


def roller_x(x0, x1, y, zc, r):
    """roller with its axis along X"""
    return cq.Workplane("YZ").circle(r).extrude(x1 - x0).translate((x0, y, zc))


def profile_section():
    sk = cq.Workplane("XY").rect(P, P).extrude(1)
    for ang in (0, 90, 180, 270):
        sk = sk.cut(cq.Workplane("XY").center(P / 2 - 3.0, 0).rect(6.0, 6.2).extrude(1)
                    .rotate((0, 0, 0), (0, 0, 1), ang))
    sk = sk.cut(cq.Workplane("XY").circle(2.1).extrude(1))
    return sk.faces("<Z").wires().toPending()


def member(axis, x, y, z, length, tag):
    prof = profile_section().extrude(length)
    if axis == "Z":
        s = prof.translate((x + P / 2, y + P / 2, z))
    elif axis == "X":
        s = prof.rotate((0, 0, 0), (0, 1, 0), 90).translate((x, y + P / 2, z + P / 2))
    else:
        s = prof.rotate((0, 0, 0), (1, 0, 0), -90).translate((x + P / 2, y, z + P / 2))
    mid = f"F{len(cut_rows) + 1:03d}"
    cut_rows.append(dict(id=mid, group=tag, axis=axis, length_mm=round(length, 1),
                         x=round(x, 1), y=round(y, 1), z=round(z, 1)))
    add(f"{mid}_{tag}", s, "frame", "frame")


def energy_chain(name, F, u, v, s, R, travel, width=40.0, height=25.0, pitch=25.0, part="igus E2.1"):
    """Cable carrier (drag chain) drawn link by link.

    F: fixed end, u: travel direction, v: direction from the fixed run to the moving run,
    s: moving-end position along u (relative to F), R: bend radius, travel: (s_min, s_max).
    The moving end sits at F + s*u + 2R*v. Chain length L is set so that every s in travel works.
    """
    u, v, F = cq.Vector(*u).normalized(), cq.Vector(*v).normalized(), cq.Vector(*F)
    L = math.pi * R + max(abs(travel[0]), abs(travel[1])) + 2 * pitch
    a = (L - math.pi * R + s) / 2.0
    links, ell = [], pitch / 2
    while ell < L:
        if ell < a:
            p, t = F + u * ell, u
        elif ell < a + math.pi * R:
            th = (ell - a) / R
            c = F + u * a + v * R
            p = c + u * (R * math.sin(th)) - v * (R * math.cos(th))
            t = u * math.cos(th) + v * math.sin(th)
        else:
            p, t = F + u * a + v * (2 * R) - u * (ell - a - math.pi * R), u * -1
        n = t.cross(u.cross(v)).normalized()
        wp = cq.Workplane(cq.Plane(origin=p.toTuple(), xDir=t.toTuple(), normal=n.toTuple()))
        links.append(wp.box(pitch * 0.86, width, height).val())
        ell += pitch
    add(name, cq.Workplane("XY").newObject([cq.Compound.makeCompound(links)]), "chain", "chain")
    moving_axes.append(dict(name=name, part=part, bend_radius=R, length=round(L), travel=round(travel[1] - travel[0]),
                            links=len(links)))


def sensor(tag, part, x, y, z, area, geom=True, s=16.0):
    """sensor marker (orange cube) + entry in the sensor map"""
    if geom:
        add(f"SNS_{tag}", box(x - s / 2, y - s / 2, z - s / 2, x + s / 2, y + s / 2, z + s / 2), "sensor", "sensor")
    SENSORS.append(dict(no=len(SENSORS) + 1, tag=tag, part=part, area=area, x=round(x), y=round(y), z=round(z)))


def pipe(name, pts, r, color, medium, spec):
    """tube run as cylinders + bend spheres"""
    sol = []
    for p0, p1 in zip(pts[:-1], pts[1:]):
        v = cq.Vector(*p1) - cq.Vector(*p0)
        if v.Length > 0.1:
            sol.append(cq.Solid.makeCylinder(r, v.Length, cq.Vector(*p0), v.normalized()))
    for q in pts[1:-1]:
        sol.append(cq.Solid.makeSphere(r * 1.25, cq.Vector(*q)))
    add(f"PIPE_{name}", cq.Workplane("XY").newObject([cq.Compound.makeCompound(sol)]), color, "piping")
    L = sum((cq.Vector(*b) - cq.Vector(*a)).Length for a, b in zip(pts[:-1], pts[1:]))
    PIPES.append(dict(name=name, medium=medium, od_mm=round(2 * r), length_m=round(L / 1000, 2), spec=spec))


def tentacle(name, H, E, n_dir, ball=7.0, pitch=12.0, color="loc"):
    """Loc-Line style ball-and-socket arm from hub point H to cup root E, bowing away from the hub axis"""
    H, E, nd = cq.Vector(*H), cq.Vector(*E), cq.Vector(*n_dir).normalized()
    C = H + (E - H) * 0.55 - nd * ((E - H).dot(nd) * 0.45)          # control point: spread first, then reach
    pts, L = [], (E - H).Length * 1.2
    n = max(3, int(L / pitch))
    for k in range(n + 1):
        t = k / n
        pts.append(H * (1 - t) ** 2 + C * (2 * (1 - t) * t) + E * t * t)
    return [cq.Solid.makeSphere(ball, q) for q in pts], pts


def bellows_cup(E, nd, r=16.0):
    """1.5-fold bellows suction cup, axis nd, root at E"""
    E, nd = cq.Vector(*E), cq.Vector(*nd).normalized()
    out = [cq.Solid.makeCylinder(5, 14, E, nd)]
    z = 14
    for rr, hh in ((r * 0.75, 6), (r, 7), (r * 0.7, 4), (r * 1.05, 7), (r * 1.25, 3)):
        out.append(cq.Solid.makeCylinder(rr, hh, E + nd * z, nd))
        z += hh
    return out, E + nd * z


# ================================================================== FRAME
Z_BOT, Z_TOP = Z_FOOT, Z_FOOT + H - P
rings = {"bottom_ring": Z_BOT, "bed_ring": Z_BED - P, "mid_ring": 1520.0, "top_ring": Z_TOP}
for yy in (0.0, D - P):
    for xx in X_POST:
        member("Z", xx, yy, Z_BOT, H, "post")
for xx in (0.0, W - P):
    member("Z", xx, D / 2 - P / 2, Z_BOT, H, "post_side_mid")
for tag, zz in rings.items():
    for yy in (0.0, D - P):
        for i in range(len(X_POST) - 1):
            member("X", X_POST[i] + P, yy, zz, X_POST[i + 1] - X_POST[i] - P, tag + "_X")
    for xx in (0.0, W - P):
        member("Y", xx, P, zz, D / 2 - 1.5 * P, tag + "_Y")
        if tag == "mid_ring" and xx == 0.0:       # left rear bay: drawer openings -> header raised to 1780
            member("Y", xx, D / 2 + P / 2, 1780.0, D / 2 - 1.5 * P, "drawer_header_Y")
            continue
        member("Y", xx, D / 2 + P / 2, zz, D / 2 - 1.5 * P, tag + "_Y")
member("Z", 0.0, (AISLE_Y[0] + AISLE_Y[1]) / 2 - P / 2, Z_BED, 1780.0 - Z_BED, "drawer_divider_post")
# tunnel headers + jambs in the two port bays (shutter guides fix to them)
tunnels = {"IN": (IN_LP[0] - 240, IN_LP[0] + 240), "OUT": (OUT_X[0] - 10, OUT_X[1] + 10)}
for nm, (xa, xb) in tunnels.items():
    i0 = 0 if nm == "IN" else 2
    member("X", X_POST[i0] + P, 0.0, TUNNEL_Z[1], X_POST[i0 + 1] - X_POST[i0] - P, f"{nm.lower()}_tunnel_header")
    for xx in (xa - P, xb):
        if X_POST[i0] + P < xx < X_POST[i0 + 1] - P:
            member("Z", xx, 0.0, Z_BED, TUNNEL_Z[1] - Z_BED, f"{nm.lower()}_tunnel_jamb")
# bed: doubled cross members + stringers (spans <= 650)
for xx in (350.0, 700.0, 1300.0):
    member("Y", xx, P, Z_BED - P, D - 2 * P, "bed_cross_Y")
    member("Y", xx, P, Z_BED - 2 * P, D - 2 * P, "bed_cross_Y_lower")
for yy in (620.0, 1100.0):
    member("X", P, yy, Z_BED - 3 * P, 700.0 - P, "bed_stringer_X")
for yy in (650.0, 1250.0):   # right bay: stringers clear of the well (720..1200)
    member("X", 1300.0 + P, yy, Z_BED - 3 * P, W - P - 1300.0 - P, "bed_stringer_X")
for xx in (700.0, 1300.0):
    member("Y", xx, P, Z_TOP, D - 2 * P, "top_cross_Y")
member("X", P, D - 320.0, Z_BOT + 300.0, 700.0 - P, "shelf_X")
member("X", 1300.0 + P, D - 320.0, Z_BOT + 300.0, W - P - 1300.0 - P, "shelf_X")
# port porches: 2020 sub-frames bolted to the front posts, own legs + levelling feet
porches = {"in": (IN_LP[0] - 230, IN_LP[0] + 230), "out": (OUT_X[0] - 10, OUT_X[1] - 10)}
for nm, (xa, xb) in porches.items():
    for xx in (xa, xb):
        member("Y", xx, PORCH_Y, Z_BED - P, -PORCH_Y, f"{nm}_porch_beam_Y")
        member("Z", xx, PORCH_Y, Z_BOT, Z_BED - P - Z_BOT, f"{nm}_porch_leg")
        member("Y", xx, PORCH_Y + P, Z_BOT, -PORCH_Y - P, f"{nm}_porch_bottom_Y")
    member("X", xa + P, PORCH_Y, Z_BED - P, xb - xa - P, f"{nm}_porch_front_X")
    member("X", xa + P, PORCH_Y, Z_BOT, xb - xa - P, f"{nm}_porch_bottom_X")
    member("X", xa + P, -330.0, Z_BED - P, xb - xa - P, f"{nm}_porch_mid_X")
    add(f"{nm}_porch_plate", box(xa, PORCH_Y, Z_BED, xb + P, 0.0, Z_DECK), "plate", "porch")
    for xx in (xa + 10, xb + 10):
        add(f"{nm}_porch_foot_{int(xx)}", cyl(xx, PORCH_Y + 10, 0, 25, 15).union(cyl(xx, PORCH_Y + 10, 15, 6, Z_FOOT - 15)),
            "steel", "feet")
# well hanger posts
for dx in (-300.0, 280.0):
    for dy in (-260.0, 240.0):
        member("Z", WELL[0] + dx, WELL[1] + dy, Z_BOT + P, Z_BED - 3 * P - Z_BOT - P, "well_post")
# bag-head gantry: 4 posts + 2 side beams (Y) + rear beam
gx = (WELL[0] - 330.0, WELL[0] + 310.0)
gy = (WELL[1] - 290.0, WELL[1] + 270.0)
for xx in gx:
    for yy in gy:
        member("Z", xx, yy, Z_DECK, 1880.0 - Z_DECK, "head_gantry_post")
    member("Y", xx, gy[0] + P, 1860.0, gy[1] - gy[0] - P, "head_gantry_beam")
member("X", gx[0] + P, gy[1], 1860.0, gx[1] - gx[0] - P, "head_gantry_beam")
# file-magazine frames (2 magazines, bags stand on edge)
for (y0, y1) in (MAG_PE_Y, MAG_ALU_Y):       # drawer housings: inner-end posts + top rails
    for yy in (y0, y1 - P):
        member("Z", MAG_X[1] + 20, yy, Z_DECK, 1780.0 - Z_DECK, "drawer_housing_post")
        member("X", P, yy, 1780.0, MAG_X[1] + 20 - P, "drawer_housing_rail")

# ================================================================== PLATES / GUARDS
add("bed_plate_left", box(P, P, Z_BED, 700.0 + P, D - P, Z_DECK), "plate", "bed")
add("bed_plate_mid_front", box(700.0 + P, P, Z_BED, 1300.0, ROBOT[1] - 260, Z_DECK), "plate", "bed")
add("bed_plate_mid_back", box(700.0 + P, ROBOT[1] + 260, Z_BED, 1300.0, D - P, Z_DECK), "plate", "bed")
wc = box(WELL[0] - 280, WELL[1] - 250, Z_BED - 1, WELL[0] + 280, WELL[1] + 250, Z_DECK + 1)
add("bed_plate_right", box(1300.0, P, Z_BED, W - P, D - P, Z_DECK).cut(wc), "plate", "bed")
pc = 6.0
add("guard_back", box(P, D - P + 1, Z_BED, W - P, D - P + 1 + pc, Z_TOP), "panel", "guard")
gl = box(-pc - 1, P, Z_BED, -1, D - P, Z_TOP)
for (y0, y1) in (MAG_PE_Y, MAG_ALU_Y):
    gl = gl.cut(box(-pc - 2, y0 - 5, Z_DECK + 5, 0, y1 + 5, 1770))
add("guard_left_with_drawer_openings", gl, "panel", "guard")
add("guard_right", box(W + 1, P, Z_BED, W + 1 + pc, D - P, Z_TOP), "panel", "guard")
add("guard_front_mid", box(700.0 + P, -pc - 1, Z_BED, 1300.0, -1, Z_TOP), "panel", "guard")
for nm, (xa, xb) in tunnels.items():
    i0 = 0 if nm == "IN" else 2
    g = box(X_POST[i0] + P, -pc - 1, Z_BED, X_POST[i0 + 1], -1, Z_TOP).cut(
        box(xa, -pc - 2, TUNNEL_Z[0] - 50, xb, 0, TUNNEL_Z[1]))
    add(f"guard_front_{nm}_with_tunnel", g, "panel", "guard")
# full top cover around the FFUs (OHT now drops onto the protruding port, outside the frame)
for nm, b in (("guard_top_left", (P, P, 700.0, D - P)), ("guard_top_right_front", (1300.0, P, W - P, 890.0)),
              ("guard_top_mid_front", (700.0, P, 1300.0, 150.0)), ("guard_top_mid_gap", (700.0, 725.0, 1300.0, 900.0)),
              ("guard_top_back", (700.0, 1475.0, W - P, D - P)), ("guard_top_right_back", (1887.0, 890.0, W - P, 1475.0))):
    add(nm, box(b[0], b[1], Z_TOP + P, b[2], b[3], Z_TOP + P + pc), "panel", "guard")
for nm, b in (("skin_lower_back", (P, D - P + 1, Z_BOT + P, W - P, D - P + 4, Z_BED - P)),
              ("skin_lower_front", (P, -4, Z_BOT + P, W - P, -1, Z_BED - P)),
              ("skin_lower_left", (-4, P, Z_BOT + P, -1, D - P, Z_BED - P)),
              ("skin_lower_right", (W + 1, P, Z_BOT + P, W + 4, D - P, Z_BED - P))):
    add(nm, box(*b), "plate", "skin")
for xx in (10.0, 700.0 + 10, 1300.0 + 10, W - 10.0):
    for yy in (10.0, D - 10.0):
        add(f"foot_{int(xx)}_{int(yy)}", cyl(xx, yy, 0, 25, 15).union(cyl(xx, yy, 15, 6, Z_FOOT - 15)),
            "steel", "feet")
add("FFU_1_1175x575", box(712.0, 900.0, Z_TOP + P, 1887.0, 1475.0, Z_TOP + P + 280), "ffu", "ffu")
add("FFU_2_575x575", box(712.0, 150.0, Z_TOP + P, 1287.0, 725.0, Z_TOP + P + 280), "ffu", "ffu")
add("signal_tower", cyl(W - 60, D - 60, Z_TOP + P, 20, 260), "safety", "electrical")


# ================================================================== PORT SHUTTERS (interlocked guards)
def shutter(nm, xa, xb, closed=True):
    """vertical sliding shutter behind the tunnel, guided rodless cylinder (SMC MY1H25-450) on the jamb"""
    zb = TUNNEL_Z[0] if closed else TUNNEL_Z[1] - 10
    add(f"{nm}_SHUTTER_door_ESD_PC", box(xa - 20, 25, zb, xb + 20, 33, zb + TUNNEL_Z[1] - TUNNEL_Z[0] + 30), "shutter",
        "shutter")
    add(f"{nm}_SHUTTER_bottom_brush_edge", box(xa - 20, 22, zb - 6, xb + 20, 36, zb), "silicone", "shutter")
    add(f"{nm}_SHUTTER_cyl_MY1H25_450", box(xb + 25, 25, Z_DECK + 40, xb + 65, 70, TUNNEL_Z[1] + 470), "pneu",
        "shutter")
    add(f"{nm}_SHUTTER_carriage", box(xb + 15, 35, zb + 150, xb + 75, 80, zb + 250), "pneu", "shutter")
    for xx in (xa - 30, xb + 18):
        add(f"{nm}_SHUTTER_guide_{int(xx)}", box(xx, 22, Z_DECK + 40, xx + 12, 36, TUNNEL_Z[1] + 470), "steel",
            "shutter")
    add(f"{nm}_SHUTTER_safety_switch_BNS260", box(xa + 10, 36, TUNNEL_Z[0] - 30, xa + 50, 50, TUNNEL_Z[0] - 5),
        "safety", "shutter")
    add(f"{nm}_TUNNEL_through_beam", box(xa - 45, 5, TUNNEL_Z[0] + 30, xa - 30, 20, TUNNEL_Z[0] + 60), "pneu",
        "shutter")


shutter("IN", *tunnels["IN"], closed=True)
shutter("OUT", OUT_X[0] - 10, OUT_X[1] + 10, closed=True)

# ================================================================== INPUT LOAD PORT: shuttle stage (E84, 900 mm)
SH_Y = (-560.0, 480.0)         # linear module stroke envelope (body)
add("IN_SHUTTLE_linear_module_LEFS40_600", box(IN_LP[0] - 40, SH_Y[0], Z_DECK, IN_LP[0] + 40, SH_Y[1], Z_DECK + 48),
    "conveyor", "in_lp")
add("IN_SHUTTLE_motor_LEFS40", box(IN_LP[0] - 35, SH_Y[1], Z_DECK + 4, IN_LP[0] + 35, SH_Y[1] + 120, Z_DECK + 44),
    "hmi", "in_lp")
for yy in (SH_Y[0] + 40, SH_Y[1] - 40):
    pass
for xx in (IN_LP[0] - 150, IN_LP[0] + 150):   # support guides (MISUMI SSEBV) carry the stage overhang
    add(f"IN_SHUTTLE_support_rail_{int(xx)}", box(xx - 10, SH_Y[0], Z_DECK, xx + 10, SH_Y[1], Z_DECK + 25), "steel",
        "in_lp")
st_y = IN_LP[1]                 # stage drawn at the OUTER position (waiting for OHT deposit)
kp_z = Z_LP - 15.0
add("IN_SHUTTLE_carriage", box(IN_LP[0] - 45, st_y - 70, Z_DECK + 48, IN_LP[0] + 45, st_y + 70, Z_DECK + 60), "steel",
    "in_lp")
for xx in (IN_LP[0] - 150, IN_LP[0] + 150):
    add(f"IN_SHUTTLE_guide_block_{int(xx)}", box(xx - 20, st_y - 40, Z_DECK + 25, xx + 20, st_y + 40, kp_z), "steel",
        "in_lp")
add("IN_SHUTTLE_stage_riser", box(IN_LP[0] - 60, st_y - 60, Z_DECK + 60, IN_LP[0] + 60, st_y + 60, kp_z), "steel",
    "in_lp")
add("IN_LP_kinematic_plate", box(IN_LP[0] - 210, st_y - 210, kp_z, IN_LP[0] + 210, st_y + 210, Z_LP), "plate", "in_lp")
pins = cq.Workplane("XY")
for ang in (90, 210, 330):
    pins = pins.union(cyl(IN_LP[0] + 110 * math.cos(math.radians(ang)),
                          st_y + 110 * math.sin(math.radians(ang)), Z_LP, 6, 12))
add("IN_LP_kinematic_pins_SEMI_E57", pins, "steel", "in_lp")
for i, (dx, dy) in enumerate(((-160, -160), (160, -160), (0, 170))):
    add(f"IN_LP_placement_sensor_{i + 1}", box(IN_LP[0] + dx - 10, st_y + dy - 10, Z_LP,
                                               IN_LP[0] + dx + 10, st_y + dy + 10, Z_LP + 8), "pneu", "in_lp")
add("IN_LP_RFID_E99_antenna", box(IN_LP[0] - 40, st_y - 200, kp_z - 30, IN_LP[0] + 40, st_y - 140, kp_z), "hmi",
    "in_lp")
add("IN_LP_carrier_clamp_hook", box(IN_LP[0] - 20, st_y + 150, Z_LP - 40, IN_LP[0] + 20, st_y + 205, Z_LP + 25),
    "pneu", "in_lp")
# E84 optical PIO: OHT head on a short mast at the port corner (faces up), AGV head on the porch front
add("IN_LP_E84_PIO_mast", box(IN_LP[0] + 225, PORCH_Y + 20, Z_DECK, IN_LP[0] + 245, PORCH_Y + 40, Z_LP + 40), "steel",
    "in_lp")
add("IN_LP_E84_PIO_OHT_HokuyoDMS", box(IN_LP[0] + 200, PORCH_Y + 10, Z_LP + 40, IN_LP[0] + 260, PORCH_Y + 70,
                                       Z_LP + 75), "e84", "in_lp")
add("IN_LP_E84_PIO_AGV_HokuyoDMS", box(IN_LP[0] + 100, PORCH_Y - 30, Z_DECK - 50, IN_LP[0] + 160, PORCH_Y, Z_DECK),
    "e84", "in_lp")
add("IN_LP_status_LED_bar", box(IN_LP[0] - 200, PORCH_Y - 15, Z_DECK - 40, IN_LP[0] - 60, PORCH_Y, Z_DECK - 5),
    "safety", "in_lp")
add("IN_LP_operator_panel_load_unload", box(IN_LP[0] - 240, PORCH_Y - 40, Z_DECK - 160, IN_LP[0] - 140, PORCH_Y,
                                            Z_DECK - 60), "hmi", "in_lp")
# cable carrier for the shuttle (side-lying, on a tray under the stage)
add("IN_SHUTTLE_chain_tray", box(IN_LP[0] + 60, -420, Z_DECK, IN_LP[0] + 200, 120, Z_DECK + 3), "plate", "chain")
energy_chain("IN_SHUTTLE_cable_carrier_igus_E2.1", F=(IN_LP[0] + 85, -35.0, Z_DECK + 25), u=(0, 1, 0), v=(1, 0, 0),
             s=st_y - (-35.0), R=38, travel=(-300, 300), width=40, height=22, part="igus E2.1 E2.15.040.038.0")


def foup(cx, cy, z0, name, layers=(), door_neg_y=True):
    body = (cq.Workplane("XY").box(FOUP_W, FOUP_D, FOUP_H - 30, centered=(True, True, False))
            .edges("|Z").fillet(40).translate((cx, cy, z0)))
    add(name + "_body", body.union(box(cx - 40, cy - 40, z0 + FOUP_H - 30, cx + 40, cy + 40, z0 + FOUP_H - 12)),
        "foup", "foup")
    add(name + "_top_flange", box(cx - 100, cy - 80, z0 + FOUP_H - 12, cx + 100, cy + 80, z0 + FOUP_H), "foup", "foup")
    sgn = -1 if door_neg_y else 1
    yd = cy + sgn * FOUP_D / 2
    add(name + "_door", box(cx - FOUP_W / 2 + 30, yd, z0 + 20, cx + FOUP_W / 2 - 30, yd + sgn * 8, z0 + FOUP_H - 60),
        "foupdoor", "foup")
    for k, (col, grow, extra) in enumerate(layers):
        b = (cq.Workplane("XY").box(FOUP_W + grow, FOUP_D + grow, FOUP_H + extra, centered=(True, True, False))
             .edges("|Z").fillet(50).translate((cx, cy, z0 - grow / 4)))
        add(f"{name}_bag_{col}", b, col, "foup")


# on the load port the door faces the tool (+Y); the robot turns it 180 deg so the back plate faces +Y in the well
foup(IN_LP[0], st_y, Z_LP, "FOUP_at_input_LP", door_neg_y=False)

# ================================================================== OUTPUT: roller zone 1 (inside) + zone 2 (port, outside)
ROLLER_R, ROLLER_PITCH = 25.0, 75.0


def roller_zone(nm, y0, y1, mdr_index):
    add(f"{nm}_side_frame_L", box(OUT_X[0], y0, Z_LP - 95, OUT_X[0] + 15, y1, Z_LP + 20), "conveyor", "conveyor")
    add(f"{nm}_side_frame_R", box(OUT_X[1] - 15, y0, Z_LP - 95, OUT_X[1], y1, Z_LP + 20), "conveyor", "conveyor")
    ys = []
    y = y0 + 40
    while y < y1 - 25:
        ys.append(y)
        y += ROLLER_PITCH
    for i, yy in enumerate(ys):
        is_mdr = i == mdr_index
        add(f"{nm}_roller_{i:02d}{'_MDR_EC5000_24V' if is_mdr else '_idler_1700'}",
            roller_x(OUT_X[0] + 15, OUT_X[1] - 15, yy, Z_LP - ROLLER_R, ROLLER_R), "mdr" if is_mdr else "roller",
            "conveyor")
    for i in range(len(ys) - 1):   # PolyVee belts, alternating heads at the right-hand end
        xh = OUT_X[1] - 32 if i % 2 == 0 else OUT_X[1] - 44
        add(f"{nm}_polyvee_belt_{i:02d}", box(xh, ys[i] - 22, Z_LP - 2 * ROLLER_R + 3, xh + 9, ys[i + 1] + 22, Z_LP - 3),
            "belt", "conveyor")
    add(f"{nm}_DriveControl20_card", box(OUT_X[0] - 40, ys[mdr_index] - 50, Z_LP - 90, OUT_X[0], ys[mdr_index] + 50,
                                         Z_LP - 30), "hmi", "conveyor")
    for xx in (OUT_X[0], OUT_X[1] - 15):
        for yy in (y0 + 20, y1 - 35):
            add(f"{nm}_leg_{int(xx)}_{int(yy)}", box(xx, yy, Z_DECK, xx + 15, yy + 15, Z_LP - 95), "conveyor",
                "conveyor")
    return ys


z1 = roller_zone("OUT_ZONE1_transfer", OUT_Z1_Y[0], OUT_Z1_Y[1], mdr_index=4)
z2 = roller_zone("OUT_ZONE2_port", OUT_Y[0], OUT_Y[1], mdr_index=3)
add("OUT_ZONE1_end_sensor_E3Z_R61", box(OUT_X[1], OUT_Z1_Y[0] + 30, Z_LP + 20, OUT_X[1] + 25, OUT_Z1_Y[0] + 50,
                                        Z_LP + 50), "pneu", "conveyor")
add("OUT_ZONE1_entry_sensor_E3Z_R61", box(OUT_X[1], OUT_Z1_Y[1] - 60, Z_LP + 20, OUT_X[1] + 25, OUT_Z1_Y[1] - 40,
                                          Z_LP + 50), "pneu", "conveyor")
add("OUT_ZONE2_entry_sensor_E3Z_R61", box(OUT_X[1], OUT_Y[1] - 60, Z_LP + 20, OUT_X[1] + 25, OUT_Y[1] - 40, Z_LP + 50),
    "pneu", "conveyor")
add("OUT_ZONE2_seated_sensor_E3Z_R61", box(OUT_X[1], OUT_Y[0] + 50, Z_LP + 20, OUT_X[1] + 25, OUT_Y[0] + 70,
                                           Z_LP + 50), "pneu", "conveyor")
add("OUT_LP_stopper_CDQ2B20", box(OUT_LP[0] - 150, OUT_Y[0] + 5, Z_LP - 90, OUT_LP[0] + 150, OUT_Y[0] + 20, Z_LP + 30),
    "pneu", "conveyor")
add("OUT_LP_E84_PIO_AGV_HokuyoDMS", box(OUT_LP[0] - 200, PORCH_Y - 30, Z_DECK - 50, OUT_LP[0] - 140, PORCH_Y, Z_DECK),
    "e84", "out_lp")
add("OUT_LP_status_LED_bar", box(OUT_LP[0] + 60, PORCH_Y - 15, Z_DECK - 40, OUT_LP[0] + 200, PORCH_Y, Z_DECK - 5),
    "safety", "out_lp")
add("OUT_LP_operator_panel", box(OUT_LP[0] + 150, PORCH_Y - 40, Z_DECK - 160, OUT_LP[0] + 250, PORCH_Y, Z_DECK - 60),
    "hmi", "out_lp")
add("OUT_LP_side_guide_L", box(OUT_X[0] + 15, OUT_Y[0], Z_LP + 20, OUT_X[0] + 20, OUT_Y[1], Z_LP + 120), "plate",
    "out_lp")
add("OUT_LP_side_guide_R", box(OUT_X[1] - 20, OUT_Y[0], Z_LP + 20, OUT_X[1] - 15, OUT_Y[1], Z_LP + 120), "plate",
    "out_lp")
foup(OUT_LP[0], OUT_LP[1], Z_LP + 3, "PACK_at_output_LP", layers=(("alu", 40, 160),))

# ================================================================== ROBOT (+ dress pack)
ped = (box(ROBOT[0] - 150, ROBOT[1] - 150, 0, ROBOT[0] + 150, ROBOT[1] + 150, Z_BED - 20)
       .union(box(ROBOT[0] - 220, ROBOT[1] - 220, 0, ROBOT[0] + 220, ROBOT[1] + 220, 20))
       .union(box(ROBOT[0] - 180, ROBOT[1] - 180, Z_BED - 20, ROBOT[0] + 180, ROBOT[1] + 180, Z_BED)))
add("robot_pedestal_steel_floor_anchored", ped, "steel", "robot")
zr = Z_BED
add("CRX20_J1_base", cyl(ROBOT[0], ROBOT[1], zr, 95, 150), "robot", "robot")


def link(p0, p1, r, name, color="robot", group="robot"):
    v = cq.Vector(*p1) - cq.Vector(*p0)
    add(name, cq.Workplane("XY").add(cq.Solid.makeCylinder(r, v.Length, cq.Vector(*p0), v.normalized())), color, group)


# pose: robot waiting above the shuttle INNER pick position (gripper open)
TGT = IN_PICK
p_sh = (ROBOT[0], ROBOT[1], zr + 245)
a = math.atan2(TGT[1] - ROBOT[1], TGT[0] - ROBOT[0])
p_el = (ROBOT[0] + 220 * math.cos(a), ROBOT[1] + 220 * math.sin(a), zr + 245 + 640)
gz = Z_LP + FOUP_H + 60
p_wr = (TGT[0] + 50, TGT[1] + 50, gz + 240)
add("CRX20_J2", cq.Workplane("XY").add(cq.Solid.makeSphere(90, cq.Vector(*p_sh))), "robot", "robot")
link(p_sh, p_el, 70, "CRX20_upper_arm")
link(p_el, p_wr, 55, "CRX20_forearm")
add("CRX20_J3", cq.Workplane("XY").add(cq.Solid.makeSphere(80, cq.Vector(*p_el))), "robot", "robot")
add("CRX20_wrist", cq.Workplane("XY").add(cq.Solid.makeSphere(60, cq.Vector(*p_wr))), "robot2", "robot")
link(p_wr, (TGT[0], TGT[1], gz + 170), 45, "CRX20_J6_flange", "robot2")
add("EOAT_adapter", box(TGT[0] - 30, TGT[1] - 30, gz + 150, TGT[0] + 30, TGT[1] + 30, gz + 170), "plate", "robot")
add("EOAT_SCHUNK_PGNplusP125", box(TGT[0] - 63, TGT[1] - 60, gz + 60, TGT[0] + 63, TGT[1] + 60, gz + 150), "gripper",
    "robot")
for sx in (-1, 1):
    fx = TGT[0] + sx * 135
    add(f"EOAT_flange_hook_{sx}", box(fx - 12, TGT[1] - 50, gz - 25, fx + 12, TGT[1] + 50, gz + 60)
        .union(box(fx, TGT[1] - 50, gz - 25, fx - sx * 30, TGT[1] + 50, gz - 15)), "steel", "robot")
# ---- "octopus" bag gripper on the side of the EOAT (robot turns J6 90 deg to use it in the picking aisle)
HUB = cq.Vector(TGT[0] + 63 + 45, TGT[1], gz + 105)
nd = cq.Vector(1, 0, 0)                                     # cups face +X in this pose
add("EOAT_octo_hub_Al6061_anodized", cq.Workplane("XY").add(cq.Solid.makeCylinder(70, 22, HUB - nd * 10, nd)), "plate",
    "eoat")
add("EOAT_octo_vac_manifold_2zone", box(HUB.x - 45, HUB.y - 40, HUB.z - 35, HUB.x - 10, HUB.y + 40, HUB.z + 35), "plate",
    "eoat")
for zz, zn in ((HUB.z + 45, "A_mouth"), (HUB.z - 85, "B_body")):
    add(f"EOAT_ejector_SCPSi_zone{zn}", box(HUB.x - 60, HUB.y - 55, zz, HUB.x - 15, HUB.y + 55, zz + 40), "pneu", "eoat")
arms, cups, tubes = [], [], []
for k in range(8):
    ph = math.radians(22.5 + 45 * k)
    outer = k % 2 == 0
    a_, b_ = (300.0, 170.0) if outer else (170.0, 95.0)     # elliptic spread: wide along the bag width (Y)
    E = HUB + nd * (150 if outer else 125) + cq.Vector(0, a_ * math.cos(ph), b_ * math.sin(ph))
    balls, path = tentacle(f"arm{k}", HUB + nd * 14, E, nd)
    arms += balls
    c, tip = bellows_cup(E, nd)
    cups += c
    for q0, q1 in zip(path[:-1:2], path[2::2]):              # PU vacuum line riding on the arm
        o = cq.Vector(0, 0, 9)
        v = q1 - q0
        if v.Length > 1:
            tubes.append(cq.Solid.makeCylinder(2.5, v.Length, q0 + o, v.normalized()))
add("EOAT_octo_arms_8x_LocLine_ESD_quarter_inch", cq.Workplane("XY").newObject([cq.Compound.makeCompound(arms)]), "loc",
    "eoat")
add("EOAT_octo_cups_8x_bellows_1p5_PU_or_silicone_free",
    cq.Workplane("XY").newObject([cq.Compound.makeCompound(cups)]), "cup", "eoat")
add("EOAT_octo_vac_tubes_TAU0425_antistatic", cq.Workplane("XY").newObject([cq.Compound.makeCompound(tubes)]), "vac",
    "eoat")
add("EOAT_double_bag_sensor_ultrasonic_fork", box(HUB.x + 40, HUB.y + 120, HUB.z - 120, HUB.x + 70, HUB.y + 150,
                                                  HUB.z - 60), "sensor", "eoat")
sensor("EOAT_VacA_OK", "Schmalz SCPSi IO-Link (zone A, 4 inner cups)", HUB.x - 40, HUB.y, HUB.z + 90, "EOAT", geom=False)
sensor("EOAT_VacB_OK", "Schmalz SCPSi IO-Link (zone B, 4 outer cups)", HUB.x - 40, HUB.y, HUB.z - 65, "EOAT", geom=False)
sensor("EOAT_BagPresent", "Keyence FS-N41P + FU-35FA fibre (bag on cups)", HUB.x + 100, HUB.y - 60, HUB.z, "EOAT")
sensor("EOAT_DoubleBag", "ultrasonic double-sheet (Pepperl+Fuchs UDC / microsonic esf-1)", HUB.x + 55, HUB.y + 135,
       HUB.z - 90, "EOAT", geom=False)
sensor("EOAT_CarrierPresent", "Omron E2E-X3D1 inductive on hook (flange present)", TGT[0] + 150, TGT[1], gz + 20, "EOAT")
sensor("R_GripClosed", "SCHUNK MMS 22-PI1 (jaw closed)", TGT[0] - 70, TGT[1] + 60, gz + 110, "EOAT")


def dress_pack(pts, off, name):
    """igus triflex R TRCF.65 segments along the arm, offset from the links, with retaining clamps"""
    segs = []
    for (p0, p1) in zip(pts[:-1], pts[1:]):
        a0, a1 = cq.Vector(*p0) + cq.Vector(*off), cq.Vector(*p1) + cq.Vector(*off)
        d = a1 - a0
        n = max(2, int(d.Length // 70))
        for k in range(n):
            q0 = a0 + d * (k / n)
            segs.append(cq.Solid.makeCylinder(30, d.Length / n * 0.82, q0, d.normalized()))
    add(name, cq.Workplane("XY").newObject([cq.Compound.makeCompound(segs)]), "chain", "chain")


dress_pack([(ROBOT[0], ROBOT[1] + 110, zr + 150), (p_sh[0], p_sh[1] + 110, p_sh[2]), p_el, p_wr], (0, 0, 95),
           "ROBOT_dress_pack_igus_triflex_R_TRCF65")
moving_axes.append(dict(name="ROBOT_dress_pack_igus_triflex_R_TRCF65", part="igus triflex R TRCF.65 + retraction system",
                        bend_radius=0, length=2600, travel=0, links=0))
add("ROBOT_base_cable_duct_to_controller", box(ROBOT[0] - 50, ROBOT[1] + 150, 0, ROBOT[0] + 50, D - 440, 60), "steel",
    "robot")

# ================================================================== BAG MAGAZINES (ALU outer, PE inner)
def drawer(nm, y0, y1, face, col, bag):
    """refill drawer: Accuride 9301 full-extension slides, double end plates (the inner end plate closes the guard
    opening when the drawer is out), constant-force-spring follower pushes the stack to the picking face"""
    zb = Z_DECK + 50                                           # cassette floor
    for yy in (y0 + 12, y1 - 32):
        add(f"DRW_{nm}_slide_Accuride9301_{int(yy)}", box(MAG_X[0], yy, Z_DECK, MAG_X[1] + 20, yy + 20, zb - 5), "steel",
            "drawer")
    add(f"DRW_{nm}_cassette_floor", box(MAG_X[0], y0, zb - 5, MAG_X[1], y1, zb + 5), "plate", "drawer")
    add(f"DRW_{nm}_front_plate_outer", box(-36, y0 - 12, Z_DECK + 5, -8, y1 + 12, 1772), "plate", "drawer")
    add(f"DRW_{nm}_handle", box(-70, (y0 + y1) / 2 - 50, 1250, -36, (y0 + y1) / 2 + 50, 1280), "steel", "drawer")
    add(f"DRW_{nm}_inner_end_plate", box(MAG_X[1] - 15, y0, zb, MAG_X[1], y1, 1765), "plate", "drawer")
    yb = (y0, y0 + 4) if face > 0 else (y1 - 4, y1)
    add(f"DRW_{nm}_back_wall", box(MAG_X[0], yb[0], zb, MAG_X[1], yb[1], 1765), "plate", "drawer")
    yf = y1 if face > 0 else y0                                # picking face plane
    for xx in (MAG_X[0] + 10, MAG_X[1] - 40):                  # edge lips hold the bag edges, centre stays free
        add(f"DRW_{nm}_face_lip_{int(xx)}", box(xx, yf - face * 6, zb, xx + 25, yf, zb + bag[1]), "steel", "drawer")
    xc = (MAG_X[0] + MAG_X[1]) / 2
    for xx in (xc - bag[0] / 2 + 60, xc + bag[0] / 2 - 75):    # separation fingers at the mouth corners
        add(f"DRW_{nm}_separation_finger_{int(xx)}", box(xx, yf - face * 10, zb + bag[1] - 40, xx + 15, yf + face * 6,
                                                         zb + bag[1] - 25), "steel", "drawer")
    ys = (yf - face * 30, yf - face * 7)
    add(f"MAG_{nm}_bag_stack_{int(bag[0])}x{int(bag[1])}", box(xc - bag[0] / 2, ys[0], zb + 5, xc + bag[0] / 2, ys[1],
                                                                 zb + 5 + bag[1]), col, "magazine")
    yfo = ys[0] - face * 10
    add(f"MAG_{nm}_follower_plate", box(xc - 380, yfo, zb + 60, xc + 380, ys[0], zb + bag[1] - 90), "plate", "magazine")
    add(f"MAG_{nm}_constant_force_springs", box(xc - 60, yfo - face * 50, zb + 300, xc + 60, yfo, zb + 360), "steel",
        "magazine")
    zt = zb + bag[1] - 70
    sensor(f"MAG_{nm}_Present", "Keyence FU-77 fibre through-beam across the face", MAG_X[0] + 50, yf - face * 18, zt, nm)
    sensor(f"MAG_{nm}_Low", "Omron E2E inductive: follower within 5 bags of face", xc + 200, yf - face * 45, zb + 120, nm)
    sensor(f"MAG_{nm}_Empty", "Omron E2E inductive: follower at face (no bag)", xc - 200, yf - face * 40, zb + 120, nm)
    sensor(f"DRW_{nm}_Closed", "Schmersal AZM40 solenoid interlock (closed+locked)", 30, (y0 + y1) / 2, 1700, nm)
    add(f"DRW_{nm}_refill_andon_LED", box(-46, y0 + 10, 1700, -36, y1 - 10, 1740), "safety", "drawer")
    add(f"DRW_{nm}_refill_request_button", cyl(-41, (y0 + y1) / 2, 1640, 14, 6).rotate((-41, (y0 + y1) / 2, 1640),
                                                                                         (-41, (y0 + y1) / 2 + 1, 1640),
                                                                                         90), "label", "drawer")


drawer("PE", *MAG_PE_Y, +1, "pe", BAG_PE)
drawer("ALU", *MAG_ALU_Y, -1, "alu", BAG_ALU)

# ================================================================== BAG WELL + Z LIFT
wz0 = 380.0
lift_z = 480.0                  # platform top drawn at the receive height
add("WELL_box_5mm_Al", box(WELL[0] - 260, WELL[1] - 230, wz0, WELL[0] + 260, WELL[1] + 230, Z_DECK)
    .cut(box(WELL[0] - 255, WELL[1] - 225, wz0 + 5, WELL[0] + 255, WELL[1] + 225, Z_DECK + 1)), "plate", "well")
# roller-top lift ("zone 0"): drives the sealed pack OUT of the well at 900 onto zone 1 - no pusher, no sliding the bag
add("WELL_lift_deck_frame", box(WELL[0] - 240, WELL[1] - 210, lift_z - 45, WELL[0] + 240, WELL[1] + 210, lift_z - 35),
    "plate", "well")
for xx in (WELL[0] - 240, WELL[0] + 225):
    add(f"WELL_lift_deck_side_{int(xx)}", box(xx, WELL[1] - 210, lift_z - 45, xx + 15, WELL[1] + 210, lift_z + 12),
        "conveyor", "well")
for i, yy in enumerate((WELL[1] - 160, WELL[1] - 80, WELL[1], WELL[1] + 80, WELL[1] + 160)):
    add(f"WELL_lift_roller_{i}{'_MDR_EC5000_20W' if i == 2 else '_idler'}",
        roller_x(WELL[0] - 225, WELL[0] + 225, yy, lift_z + 15 - 25, 25), "mdr" if i == 2 else "roller", "well")
sensor("Z0_PackOnDeck", "Omron E3Z-LS81 (pack on lift deck)", WELL[0] + 250, WELL[1] + 150, lift_z + 40, "WELL")
sensor("Z0_PackAtExit", "Omron E3Z-R61 (pack leaving deck, -Y edge)", WELL[0] + 250, WELL[1] - 200, lift_z + 40, "WELL")
add("WELL_lift_arm_through_slot", box(WELL[0] - 40, WELL[1] + 210, lift_z - 20, WELL[0] + 40, WELL[1] + 245,
                                      lift_z + 15), "steel", "well")
add("WELL_Z_linear_module", box(WELL[0] - 45, WELL[1] + 235, 300, WELL[0] + 45, WELL[1] + 300, Z_BED - 60),
    "conveyor", "well")
add("WELL_Z_carriage", box(WELL[0] - 50, WELL[1] + 228, lift_z - 60, WELL[0] + 50, WELL[1] + 240, lift_z + 20),
    "steel", "well")
add("WELL_Z_servo_1FL6044_brake", box(WELL[0] - 30, WELL[1] + 240, 180, WELL[0] + 30, WELL[1] + 300, 300), "hmi",
    "well")
energy_chain("WELL_Z_cable_carrier_igus_E2.1", F=(WELL[0] + 80, WELL[1] + 250, 760.0), u=(0, 0, -1), v=(0, 1, 0),
             s=760.0 - lift_z, R=35, travel=(0, 460), width=40, height=22, part="igus E2.1 E2.15.040.035.0")
foup(WELL[0], WELL[1], lift_z + 15, "FOUP_in_well", layers=(("pe", 20, 60), ("alu", 50, 120)), door_neg_y=True)

# ================================================================== BAG HEAD (vertical axis on gantry)
hz = Z_HEAD
add("HEAD_Z_linear_module_LX3010", box(WELL[0] - 45, gy[1] - 70, Z_DECK + 400, WELL[0] + 45, gy[1], 1850),
    "conveyor", "head")
add("HEAD_Z_servo", box(WELL[0] - 30, gy[1] - 70, 1850, WELL[0] + 30, gy[1] - 10, 1950), "hmi", "head")
add("HEAD_Z_carriage", box(WELL[0] - 55, gy[1] - 80, hz + 20, WELL[0] + 55, gy[1] - 70, hz + 160), "steel", "head")
frame_plate = (box(WELL[0] - 300, WELL[1] - 260, hz + 60, WELL[0] + 300, WELL[1] + 260, hz + 75)
               .cut(box(WELL[0] - 235, WELL[1] - 205, hz + 50, WELL[0] + 235, WELL[1] + 205, hz + 80)))
add("HEAD_frame_plate", frame_plate, "plate", "head")
energy_chain("HEAD_Z_cable_carrier_igus_E2.1", F=(WELL[0] + 90, gy[1] + 5, 1840.0), u=(0, 0, -1), v=(0, 1, 0),
             s=1840.0 - (hz + 140), R=35, travel=(0, 560), width=50, height=22, part="igus E2.1 E2.15.050.035.0")
for sy in (-1, 1):  # ALU (outer) mouth openers at Z_HEAD
    yy = WELL[1] + sy * 220
    add(f"HEAD_ALU_opener_slide_MXQ16_{sy}", box(WELL[0] - 150, yy - 15, hz + 20, WELL[0] + 150, yy + 15, hz + 60),
        "pneu", "head")
    hc = []
    for dx in (-165, -55, 55, 165):                            # 4 bellows cups per side on short tentacles
        root = cq.Vector(WELL[0] + dx, yy - sy * 8, hz + 25)
        tip = cq.Vector(WELL[0] + dx * 1.05, yy - sy * 38, hz + 5)
        balls, _ = tentacle("h", root, tip, (0, -sy, 0), ball=6, pitch=10)
        c, _ = bellows_cup(tip, (0, -sy, 0), r=13)
        hc += balls + c
    add(f"HEAD_ALU_mouth_cups_4x_bellows_{sy}", cq.Workplane("XY").newObject([cq.Compound.makeCompound(hc)]), "cup",
        "head")
    yi = WELL[1] + sy * 195   # PE (inner) mouth openers hang 250 lower, inside the ALU mouth
    add(f"HEAD_PE_opener_rod_{sy}", box(WELL[0] - 8, yi - 8, hz - 250, WELL[0] + 8, yi + 8, hz + 60), "steel", "head")
    add(f"HEAD_PE_opener_slide_MXQ8_{sy}", box(WELL[0] - 110, yi - 12, hz - 280, WELL[0] + 110, yi + 12, hz - 250),
        "pneu", "head")
    add(f"HEAD_PE_fold_paddle_{sy}", box(WELL[0] - 200, yi - sy * 5, hz - 330, WELL[0] + 200, yi + sy * 120,
                                         hz - 322), "plate", "head")
    add(f"HEAD_PE_fold_rotary_MSQB_{sy}", box(WELL[0] + 205, yi - 20, hz - 345, WELL[0] + 250, yi + 20, hz - 305),
        "pneu", "head")
for sx in (-1, 1):  # short-side tuckers
    add(f"HEAD_PE_tucker_{sx}", box(WELL[0] + sx * 225, WELL[1] - 120, hz - 340, WELL[0] + sx * 245, WELL[1] + 120,
                                    hz - 250), "pneu", "head")
add("HEAD_holddown_plate_cyl", box(WELL[0] - 80, WELL[1] - 60, hz - 260, WELL[0] + 80, WELL[1] + 60, hz - 240),
    "pneu", "head")
for sy in (-1, 1):
    add(f"HEAD_gather_clamp_{sy}", box(WELL[0] - 280, WELL[1] + sy * 250, hz - 30, WELL[0] + 280,
                                       WELL[1] + sy * 270, hz - 10), "pneu", "head")

# ---- impulse sealer: two jaws closing in Y, seal line 100 mm under the ALU cups
SEAL_Z = hz - 100
JAW_OPEN = 60.0                 # each jaw 60 mm back from the seal plane when open
for sy in (-1, 1):
    yf = WELL[1] + sy * JAW_OPEN          # jaw face
    yb = yf + sy * 40                      # jaw back
    add(f"SEALER_jaw_bar_{'heat' if sy < 0 else 'counter'}", box(WELL[0] - 320, yf, SEAL_Z - 20, WELL[0] + 320, yb,
                                                                  SEAL_Z + 20), "plate", "sealer")
    if sy < 0:   # heat band (5 mm Ni-Cr, ROPEX) under PTFE tape on the front jaw
        add("SEALER_heat_band_640x5_ROPEX", box(WELL[0] - 320, yf, SEAL_Z - 3, WELL[0] + 320, yf + 3, SEAL_Z + 3),
            "sealer", "sealer")
        add("SEALER_PTFE_cover", box(WELL[0] - 320, yf + 3, SEAL_Z - 12, WELL[0] + 320, yf + 4, SEAL_Z + 12), "label",
            "sealer")
        add("SEALER_thermocouple_head", box(WELL[0] + 40, yb - 10, SEAL_Z + 20, WELL[0] + 60, yb, SEAL_Z + 40), "hmi",
            "sealer")
    else:        # silicone counter pad
        add("SEALER_silicone_counter_pad", box(WELL[0] - 320, yf, SEAL_Z - 12, WELL[0] + 320, yf - 8, SEAL_Z + 12),
            "silicone", "sealer")
    for sx in (-1, 1):
        xc = WELL[0] + sx * 345
        add(f"SEALER_jaw_cyl_CQ2B32_{sy}_{sx}", box(xc - 25, yb, SEAL_Z - 25, xc + 25, yb + sy * 90, SEAL_Z + 25),
            "pneu", "sealer")
        add(f"SEALER_guide_rod_{sy}_{sx}", roller_x(xc - 5, xc + 5, yf + sy * 20, SEAL_Z + 35, 6)
            .union(box(xc - 6, yf, SEAL_Z + 29, xc + 6, yb + sy * 120, SEAL_Z + 41)), "steel", "sealer")
        add(f"SEALER_jaw_bracket_{sy}_{sx}", box(xc - 30, yb, SEAL_Z - 30, xc - 25 + 50, yb + sy * 8, SEAL_Z + 45),
            "steel", "sealer")
add("SEALER_cooling_air_manifold", box(WELL[0] - 300, WELL[1] - JAW_OPEN - 70, SEAL_Z + 25, WELL[0] + 300,
                                       WELL[1] - JAW_OPEN - 50, SEAL_Z + 35), "pneu", "sealer")
# evacuation snorkel: flattened SUS316L-EP tube 25x6, sintered 316L filter tip (keeps the ALU film off the port)
add("SNORKEL_slide_MXQ12_75", box(WELL[0] + 330, WELL[1] - 20, hz - 85, WELL[0] + 470, WELL[1] + 20, hz - 50), "pneu",
    "head")
add("SNORKEL_tube_SUS316L_EP_25x6", box(WELL[0] + 60, WELL[1] - 3, hz - 72, WELL[0] + 340, WELL[1] + 3, hz - 47), "steel",
    "head")
add("SNORKEL_sintered_filter_tip_316L_10um", box(WELL[0] + 20, WELL[1] - 4, hz - 73, WELL[0] + 60, WELL[1] + 4, hz - 46),
    "hmi", "head")
add("SNORKEL_ejector_Piab_P6010_multistage", box(WELL[0] + 330, WELL[1] + 60, hz - 40, WELL[0] + 450, WELL[1] + 120,
                                                  hz + 20), "pneu", "head")
add("SNORKEL_N2_valve_SMC_VX_and_check", box(WELL[0] + 360, WELL[1] - 120, hz - 40, WELL[0] + 420, WELL[1] - 60,
                                              hz + 10), "n2", "head")
pipe("snorkel_vac", [(WELL[0] + 340, WELL[1], hz - 60), (WELL[0] + 390, WELL[1], hz - 60),
                     (WELL[0] + 390, WELL[1] + 60, hz - 10)], 5, "vac", "VAC", "SMC TAU1065 antistatic PU 10/6.5")
pipe("snorkel_N2", [(WELL[0] + 340, WELL[1], hz - 55), (WELL[0] + 390, WELL[1] - 60, hz - 55),
                    (WELL[0] + 390, WELL[1] - 60, hz - 40)], 3, "n2", "N2", "PFA 1/4in (Swagelok PFA fittings)")
sensor("BAG_Vac_kPa", "SMC ZSE20B-N analog (bag pressure via snorkel)", WELL[0] + 300, WELL[1] + 30, hz - 30, "HEAD")
sensor("N2_FlowOK", "SMC PFMB7201 digital flow switch (N2)", WELL[0] + 440, WELL[1] - 90, hz + 30, "HEAD")
sensor("NOZ_Extended", "SMC D-M9PL on MXQ12", WELL[0] + 470, WELL[1] + 25, hz - 70, "HEAD")

# ================================================================== EXIT BRIDGE, LABEL (BACK PLATE), VERIFY
add("TRANSFER_bridge_plate_UHMW_900", box(OUT_X[0] + 15, OUT_Z1_Y[1], Z_LP - 3, OUT_X[1] - 15, WELL[1] - 230, Z_LP),
    "steel", "conveyor")
lz = Z_LP + 170   # label centre on the back plate
add("LABEL_print_engine_ZE511_applicator", box(WELL[0] - 160, WELL[1] + 330, lz - 120, WELL[0] + 160,
                                               WELL[1] + 600, lz + 90), "label", "label")
add("LABEL_tamp_pad", box(WELL[0] - 50, WELL[1] + 220, lz - 35, WELL[0] + 50, WELL[1] + 330, lz + 35), "label",
    "label")
add("BARCODE_verifier_DataMan370", box(WELL[0] + 180, WELL[1] + 330, lz + 100, WELL[0] + 240, WELL[1] + 390,
                                       lz + 150), "hmi", "label")

# ================================================================== ELECTRICAL / SAFETY
add("CABINET_Rittal_AE_800x600x300", box(60, D - 330, Z_BOT + P + 290, 860, D - 30, Z_BED - 3 * P - 10),
    "cabinet", "electrical")
add("ROBOT_CTRL_R30iB_MiniPlus", box(1340, D - 440, Z_BOT + P + 300, 1810, D - 60, Z_BOT + P + 520), "hmi",
    "electrical")
add("PNEU_FRL_valve_island", box(1340, D - 300, Z_BOT + P + 560, 1900, D - 80, Z_BOT + P + 680), "pneu", "electrical")
add("GEM_gateway_IPC", box(900, D - 330, Z_BOT + P + 300, 1250, D - 80, Z_BOT + P + 420), "hmi", "electrical")
add("SHUTTLE_controller_JXCP1_PROFINET", box(100, D - 330, Z_BOT + P + 120, 300, D - 220, Z_BOT + P + 260), "hmi",
    "electrical")
add("HMI_panel", box(850, -95, 1330, 1160, -45, 1530), "hmi", "electrical")
add("ESTOP_front", cyl(1200, -60, 1250, 20, 30), "sealer", "electrical")
add("ESTOP_rear", cyl(1000, D + 10, 1250, 20, 30), "sealer", "electrical")
for nm, x in (("IN", IN_LP[0] - 190), ("OUT", OUT_LP[0] + 210)):
    add(f"ESTOP_{nm}_port", cyl(x, PORCH_Y - 30, Z_DECK - 120, 18, 25), "sealer", "electrical")
for xx in (300, 1700):
    add(f"DOOR_interlock_{xx}", box(xx, D + 5, 1300, xx + 40, D + 30, 1340), "safety", "safety")

# ================================================================== PIPING (CDA / VACUUM / N2 / EXHAUST)
FRL = (1360.0, D - 190.0, Z_BOT + P + 620)
add("PNEU_main_ball_valve_lockable_VHS40", box(1280, D - 70, 560, 1330, D - 20, 620), "cda", "piping")
add("PNEU_N2_POU_filter_0p003um_and_regulator", box(1425, D - 75, 1420, 1475, D - 25, 1560), "n2", "piping")
add("PNEU_exhaust_cleaner_AMC_and_silencer", box(1770, D - 80, 1960, 1830, D - 20, 2040), "vac", "piping")
cda = "SMC TU polyurethane (clean series), Swagelok/KQ2 fittings"
pipe("CDA_main_drop", [(1300, D - 40, 0), (1300, D - 40, 590), (FRL[0], FRL[1], FRL[2])], 7, "cda", "CDA",
     "SUS304 1/2in to ball valve, then " + cda)
pipe("CDA_to_head_chain", [(1600, D - 80, FRL[2]), (1600, D - 40, FRL[2]), (1600, D - 40, 1500), (1760, D - 40, 1500),
                           (1760, D - 40, 1890), (1745, gy[1] + 10, 1890), (1745, gy[1] + 10, 1850)], 4, "cda", "CDA",
     cda + " 8/5, 6/4 to head valves (via E2 chain)")
pipe("CDA_to_IN_shutter", [(1400, D - 250, FRL[2]), (1400, D - 250, 760), (1400, 60, 760), (645, 60, 760),
                           (645, 60, 880)], 3, "cda", "CDA", cda + " 6/4 (MY1H25 shutter)")
pipe("CDA_to_OUT_shutter", [(1880, D - 120, FRL[2]), (1880, D - 120, 760), (1965, D - 120, 760), (1965, 60, 760),
                            (1965, 60, 880)], 3, "cda", "CDA", cda + " 6/4 (MY1H25 shutter)")
pipe("CDA_to_robot_dresspack", [(1380, D - 200, FRL[2]), (1380, D - 200, 40), (1060, D - 200, 40),
                                (1060, ROBOT[1] + 160, 40), (1060, ROBOT[1] + 160, 900)], 4, "cda", "CDA",
     cda + " 8/5 to EOAT ejectors (in triflex R)")
pipe("CDA_to_label_applicator", [(1700, D - 80, FRL[2]), (1700, D - 140, FRL[2]), (1700, D - 140, 980)], 3, "cda",
     "CDA", cda + " 6/4")
pipe("N2_main", [(1450, D - 40, 0), (1450, D - 40, 1420)], 4, "n2", "N2",
     "SUS316L EP 1/4in, VCR/Swagelok, orbital-welded drop")
pipe("N2_to_head_chain", [(1450, D - 40, 1560), (1450, D - 40, 1910), (1725, gy[1] + 10, 1910), (1725, gy[1] + 10, 1850)],
     3, "n2", "N2", "PFA 1/4in through the E2 chain (flex), SUS316L fixed part")
pipe("VAC_exhaust_to_fab", [(1790, gy[1] + 15, 1850), (1790, gy[1] + 15, 1930), (1800, D - 50, 1930),
                            (1800, D - 50, 1960)], 5, "vac", "EXH", "PU 10/6.5 -> exhaust cleaner -> fab exhaust duct")
pipe("VAC_house_PV_optional", [(1550, D - 40, 0), (1550, D - 40, 680)], 5, "vac", "PV",
     "house vacuum (if fab provides) SUS304 1/2in -> SMC VXS valve")

# ================================================================== SENSOR MAP (positions of all field sensors)
for t, part, x, y, z, ar in [
        ("IN_Present", "Omron E3Z-LS81 BGS (carrier on stage)", IN_LP[0] - 235, st_y, Z_LP + 120, "IN PORT"),
        ("IN_Placed1-3", "Omron EE-SX672P x3 (kinematic seating)", IN_LP[0] - 160, st_y - 160, Z_LP + 4, "IN PORT"),
        ("IN_RFID", "Omron V640 E99 antenna", IN_LP[0], st_y - 170, kp_z - 15, "IN PORT"),
        ("IN_ClampHook", "SMC D-M9PL (carrier clamp)", IN_LP[0] + 30, st_y + 180, Z_LP - 10, "IN PORT"),
        ("IN_StageOut", "LEFS40 auto switch (outer)", IN_LP[0] + 50, -500, Z_DECK + 30, "IN PORT"),
        ("IN_StageIn", "LEFS40 auto switch (inner)", IN_LP[0] + 50, 440, Z_DECK + 30, "IN PORT"),
        ("IN_ShutterOpen/Closed", "SMC D-M9PL on MY1H25", tunnels["IN"][1] + 45, 75, 1100, "IN PORT"),
        ("IN_ShutterSafe", "Schmersal BNS260 coded magnet", tunnels["IN"][0] + 30, 43, TUNNEL_Z[0] - 18, "IN PORT"),
        ("IN_TunnelClear", "Omron E3Z-T61 through-beam", tunnels["IN"][0] - 38, 12, TUNNEL_Z[0] + 45, "IN PORT"),
        ("IN_E84_PIO", "Hokuyo DMS-GB1 (OHT) + DMS (AGV)", IN_LP[0] + 230, PORCH_Y + 40, Z_LP + 58, "IN PORT"),
        ("R_InPickZone", "FANUC DCS cartesian zone (virtual)", IN_PICK[0], IN_PICK[1], 1500, "ROBOT"),
        ("HEAD_ALU_Detect", "Keyence FS-N41P fibre (ALU mouth)", WELL[0] - 250, WELL[1] - 230, hz + 40, "HEAD"),
        ("ALU_CupVacOK", "SMC ZSE20B (mouth cups)", WELL[0] - 290, WELL[1] + 230, hz + 50, "HEAD"),
        ("ALUO_A/B_Ext/Ret", "SMC D-M9PL on MXQ16 x2", WELL[0] + 160, WELL[1] - 220, hz + 45, "HEAD"),
        ("HEAD_PE_Detect", "Keyence FS-N41P fibre (PE mouth)", WELL[0] - 120, WELL[1] - 195, hz - 265, "HEAD"),
        ("PE_CupVacOK", "SMC ZSE20B (PE openers)", WELL[0] + 120, WELL[1] + 195, hz - 265, "HEAD"),
        ("TUCK/FOLD/HD", "SMC D-M9PL (tuckers, MSQB, hold-down)", WELL[0] + 230, WELL[1] + 140, hz - 300, "HEAD"),
        ("CLAMP_Closed", "SMC D-M9PL (gather clamp)", WELL[0] + 290, WELL[1] + 260, hz - 20, "HEAD"),
        ("SEAL_JawOpen/Closed", "SMC D-M9PL on CQ2B32", WELL[0] + 345, WELL[1] - JAW_OPEN - 110, SEAL_Z + 30, "HEAD"),
        ("SEAL_PressOK", "SMC ISE20 pressure switch (jaw force)", WELL[0] - 345, WELL[1] + JAW_OPEN + 110, SEAL_Z + 30,
         "HEAD"),
        ("SEAL_Temp", "ROPEX RES-5010 thermocouple / band", WELL[0] + 50, WELL[1] - JAW_OPEN - 45, SEAL_Z + 30, "HEAD"),
        ("HEAD_Z_Limits", "Omron EE-SX674 x3 (home/limits)", WELL[0] + 60, gy[1] - 40, 1800, "HEAD"),
        ("WELL_CarrierIn", "Omron E3Z-LS81 (carrier in bag on deck)", WELL[0] - 250, WELL[1] - 150, lift_z + 120, "WELL"),
        ("LBL_BackFace", "Keyence LR-ZB250CP (back plate facing label)", WELL[0] - 90, WELL[1] + 225, lz, "WELL"),
        ("LBL_Verify", "Cognex DataMan 370 (read-back)", WELL[0] + 210, WELL[1] + 330, lz + 125, "WELL"),
        ("LIFT_Z_Limits", "Omron EE-SX674 x3 (home/limits)", WELL[0] + 60, WELL[1] + 300, 400, "WELL"),
        ("OUT_Z1_Entry", "Omron E3Z-R61 retro", OUT_X[1] + 12, OUT_Z1_Y[1] - 50, Z_LP + 35, "OUT PORT"),
        ("OUT_Z1_End", "Omron E3Z-R61 retro", OUT_X[1] + 12, OUT_Z1_Y[0] + 40, Z_LP + 35, "OUT PORT"),
        ("OUT_TunnelClear", "Omron E3Z-T61 through-beam", tunnels["OUT"][0] - 38, 12, TUNNEL_Z[0] + 45, "OUT PORT"),
        ("OUT_ShutterOpen/Closed/Safe", "D-M9PL + BNS260", tunnels["OUT"][0] + 30, 43, TUNNEL_Z[0] - 18, "OUT PORT"),
        ("OUT_Z2_Entry", "Omron E3Z-R61 retro", OUT_X[1] + 12, OUT_Y[1] - 50, Z_LP + 35, "OUT PORT"),
        ("OUT_Seated", "Omron E3Z-R61 retro (at stopper)", OUT_X[1] + 12, OUT_Y[0] + 60, Z_LP + 35, "OUT PORT"),
        ("OUT_StopperUp/Down", "SMC D-M9PL on CDQ2B20", OUT_LP[0] + 160, OUT_Y[0] + 12, Z_LP - 60, "OUT PORT"),
        ("OUT_E84_PIO", "Hokuyo DMS (AGV/OHT)", OUT_LP[0] - 170, PORCH_Y - 15, Z_DECK - 25, "OUT PORT"),
        ("CDA_PressOK", "SMC ISE20 (main CDA >= 0.45 MPa)", FRL[0] + 120, FRL[1], FRL[2] + 60, "UTILITY"),
        ("N2_PressOK", "SMC ISE20 (N2 >= 0.15 MPa)", 1450, D - 90, 1580, "UTILITY"),
        ("SAF_Doors", "Schmersal AZM201 x2 (rear doors)", 320, D + 18, 1320, "SAFETY"),
]:
    sensor(t, part, x, y, z, ar)

# ================================================================== EXPORT
print(f"parts: {len(parts_meta)}  frame members: {len(cut_rows)}")
assy.export(os.path.join(OUT, "foup_packer_assembly.step"))
assy.export(os.path.join(OUT, "foup_packer_assembly.glb"), tolerance=0.5, angularTolerance=0.3)
cq.exporters.export(cq.Workplane("XY").add(assy.toCompound()), os.path.join(OUT, "foup_packer_assembly.stl"),
                    tolerance=0.5, angularTolerance=0.3)
fa = cq.Assembly(name="FRAME_2020")
for ch in assy.children:
    if ch.name.startswith("F") and ch.name[1:4].isdigit():
        fa.add(ch.obj, name=ch.name, color=ch.color)
fa.export(os.path.join(OUT, "frame_only.step"))
with open(os.path.join(OUT, "cut_list_detail.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(cut_rows[0].keys()))
    w.writeheader()
    w.writerows(cut_rows)
summary = Counter(r["length_mm"] for r in cut_rows)
total = sum(r["length_mm"] for r in cut_rows)
with open(os.path.join(OUT, "cut_list.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["length_mm", "qty", "profile", "end_machining"])
    for L, q in sorted(summary.items(), reverse=True):
        w.writerow([L, q, "2020 B-type slot 6 (e.g. MISUMI HFS5-2020)", "both ends tapped M5 (or corner brackets)"])
    w.writerow([])
    w.writerow(["TOTAL_m", round(total / 1000, 2), "members", len(cut_rows)])
with open(os.path.join(OUT, "parts.json"), "w") as f:
    json.dump(dict(W=W, D=D, H=H, Z_FOOT=Z_FOOT, Z_BED=Z_BED, Z_LP=Z_LP, IN_LP=IN_LP, OUT_LP=OUT_LP,
                   OUT_X=OUT_X, OUT_Y=OUT_Y, ROBOT=ROBOT, WELL=WELL, MAG_X=MAG_X, MAG_PE_Y=MAG_PE_Y,
                   MAG_ALU_Y=MAG_ALU_Y, robot_reach=1418.0, IN_PICK=IN_PICK, PORCH_Y=PORCH_Y,
                   OUT_Z1_Y=OUT_Z1_Y, TUNNEL_Z=TUNNEL_Z, moving_axes=moving_axes, sensors=SENSORS, pipes=PIPES,
                   AISLE_Y=AISLE_Y, BAG_PE=BAG_PE, BAG_ALU=BAG_ALU, parts=parts_meta, members=cut_rows), f, indent=1)
print("total profile length m:", round(total / 1000, 2))
