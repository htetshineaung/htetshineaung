"""
Auto FOUP/FOSB Packer cell, Rev B: parametric CAD model (CadQuery 2.x).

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

IN_LP = (360.0, 400.0)         # input load port (kinematic centre)
OUT_LP = (1650.0, 300.0)       # output load port (roller) centre
OUT_X = (1390.0, 1910.0)
OUT_Y = (30.0, 570.0)
WELL = (1650.0, 960.0)         # bag well centre
ROBOT = (1000.0, 900.0)        # cobot base centre
MAG_X = (150.0, 1100.0)        # file magazines (bags stand on edge, mouth up)
MAG_ALU_Y = (1440.0, 1560.0)
MAG_PE_Y = (1290.0, 1410.0)
Z_HEAD = 1200.0                # bag head working height (ALU mouth held here)

COL = {
    "frame": (0.78, 0.80, 0.83), "plate": (0.62, 0.64, 0.68), "panel": (0.70, 0.85, 0.95, 0.25),
    "robot": (0.95, 0.95, 0.93), "robot2": (0.20, 0.55, 0.25), "gripper": (0.25, 0.35, 0.75),
    "foup": (0.30, 0.30, 0.33), "foupdoor": (0.85, 0.55, 0.15), "steel": (0.35, 0.37, 0.40),
    "cabinet": (0.82, 0.83, 0.80), "sealer": (0.85, 0.20, 0.20), "pneu": (0.25, 0.55, 0.80),
    "conveyor": (0.40, 0.42, 0.45), "roller": (0.70, 0.72, 0.75), "alu": (0.80, 0.80, 0.84, 0.75),
    "pe": (0.85, 0.95, 1.0, 0.45), "ffu": (0.92, 0.92, 0.92), "hmi": (0.10, 0.10, 0.12),
    "label": (0.95, 0.90, 0.30), "safety": (0.95, 0.80, 0.10), "e84": (0.55, 0.20, 0.65),
}

assy = cq.Assembly(name="FOUP_PACKER_REV_B")
parts_meta, cut_rows = [], []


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
            # leave the mid ring out of the two front load-port openings
            if tag == "mid_ring" and yy == 0.0 and i != 1:
                continue
            member("X", X_POST[i] + P, yy, zz, X_POST[i + 1] - X_POST[i] - P, tag + "_X")
    for xx in (0.0, W - P):
        member("Y", xx, P, zz, D / 2 - 1.5 * P, tag + "_Y")
        member("Y", xx, D / 2 + P / 2, zz, D / 2 - 1.5 * P, tag + "_Y")
# opening headers above the two load-port openings (operator / AGV side)
for i in (0, 2):
    member("X", X_POST[i] + P, 0.0, 1500.0, X_POST[i + 1] - X_POST[i] - P, "lp_opening_header")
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
# input load-port standoffs (kinematic plate rests on them)
kp_z = Z_LP - 15.0
for dx in (-180.0, 160.0):
    for dy in (-180.0, 160.0):
        member("Z", IN_LP[0] + dx, IN_LP[1] + dy, Z_DECK, kp_z - Z_DECK, "in_lp_standoff")
# output load-port legs
for xx in (OUT_X[0], OUT_X[1] - P):
    for yy in (OUT_Y[0] + 20, OUT_Y[1] - 40):
        member("Z", xx, yy, Z_DECK, Z_LP - 70 - Z_DECK, "out_lp_leg")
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
for (y0, y1) in (MAG_PE_Y, MAG_ALU_Y):
    for xx in (MAG_X[0], MAG_X[1] - P):
        member("Z", xx, y0, Z_DECK, 1050.0, "magazine_post")
    member("X", MAG_X[0] + P, y0, Z_DECK + 1030.0, MAG_X[1] - MAG_X[0] - 2 * P, "magazine_rail")
# front posts for HMI / light curtains
for xx in (40.0, 660.0, 1360.0, 1940.0):
    member("Z", xx, -P - 5.0, Z_BED, 700.0, "curtain_post")

# ================================================================== PLATES / GUARDS
add("bed_plate_left", box(P, P, Z_BED, 700.0 + P, D - P, Z_DECK), "plate", "bed")
add("bed_plate_mid_front", box(700.0 + P, P, Z_BED, 1300.0, ROBOT[1] - 260, Z_DECK), "plate", "bed")
add("bed_plate_mid_back", box(700.0 + P, ROBOT[1] + 260, Z_BED, 1300.0, D - P, Z_DECK), "plate", "bed")
wc = box(WELL[0] - 280, WELL[1] - 250, Z_BED - 1, WELL[0] + 280, WELL[1] + 250, Z_DECK + 1)
add("bed_plate_right", box(1300.0, P, Z_BED, W - P, D - P, Z_DECK).cut(wc), "plate", "bed")
pc = 6.0
add("guard_back", box(P, D - P + 1, Z_BED, W - P, D - P + 1 + pc, Z_TOP), "panel", "guard")
add("guard_left", box(-pc - 1, P, Z_BED, -1, D - P, Z_TOP), "panel", "guard")
add("guard_right", box(W + 1, P, Z_BED, W + 1 + pc, D - P, Z_TOP), "panel", "guard")
add("guard_front_mid", box(700.0 + P, -pc - 1, Z_BED, 1300.0, -1, Z_TOP), "panel", "guard")
for i, x0 in ((0, 0.0), (2, 1300.0)):
    add(f"guard_front_above_lp{i}", box(x0 + P, -pc - 1, 1520.0, X_POST[i + 1], -1, Z_TOP), "panel", "guard")
# top cover except the OHT port opening above the input load port
add("guard_top_back_left", box(P, 760.0, Z_TOP + P, 700.0, D - P, Z_TOP + P + pc), "panel", "guard")
for nm, b in (("skin_lower_back", (P, D - P + 1, Z_BOT + P, W - P, D - P + 4, Z_BED - P)),
              ("skin_lower_front", (P, -4, Z_BOT + P, W - P, -1, Z_BED - P)),
              ("skin_lower_left", (-4, P, Z_BOT + P, -1, D - P, Z_BED - P)),
              ("skin_lower_right", (W + 1, P, Z_BOT + P, W + 4, D - P, Z_BED - P))):
    add(nm, box(*b), "plate", "skin")
for xx in (10.0, 700.0 + 10, 1300.0 + 10, W - 10.0):
    for yy in (10.0, D - 10.0):
        add(f"foot_{int(xx)}_{int(yy)}", cyl(xx, yy, 0, 25, 15).union(cyl(xx, yy, 15, 6, Z_FOOT - 15)),
            "steel", "feet")
# FFUs: kept off the OHT drop zone above the input load port
add("FFU_1_1175x575", box(712.0, 900.0, Z_TOP + P, 1887.0, 1475.0, Z_TOP + P + 280), "ffu", "ffu")
add("FFU_2_575x575", box(712.0, 150.0, Z_TOP + P, 1287.0, 725.0, Z_TOP + P + 280), "ffu", "ffu")
add("signal_tower", cyl(W - 60, D - 60, Z_TOP + P, 20, 260), "safety", "electrical")

# ================================================================== INPUT LOAD PORT (E84, 900 mm)
add("IN_LP_kinematic_plate", box(IN_LP[0] - 210, IN_LP[1] - 210, kp_z, IN_LP[0] + 210, IN_LP[1] + 210, Z_LP),
    "plate", "in_lp")
pins = cq.Workplane("XY")
for ang in (90, 210, 330):
    pins = pins.union(cyl(IN_LP[0] + 110 * math.cos(math.radians(ang)),
                          IN_LP[1] + 110 * math.sin(math.radians(ang)), Z_LP, 6, 12))
add("IN_LP_kinematic_pins_SEMI_E57", pins, "steel", "in_lp")
for i, (dx, dy) in enumerate(((-160, -160), (160, -160), (0, 170))):
    add(f"IN_LP_placement_sensor_{i + 1}", box(IN_LP[0] + dx - 10, IN_LP[1] + dy - 10, Z_LP,
                                               IN_LP[0] + dx + 10, IN_LP[1] + dy + 10, Z_LP + 8), "pneu", "in_lp")
add("IN_LP_RFID_E99_antenna", box(IN_LP[0] - 40, IN_LP[1] - 200, kp_z - 30, IN_LP[0] + 40, IN_LP[1] - 140, kp_z),
    "hmi", "in_lp")
add("IN_LP_status_LED_load_unload", box(IN_LP[0] - 200, -60, Z_LP - 40, IN_LP[0] - 120, -45, Z_LP), "safety",
    "in_lp")
# E84 optical PIO: one on top for OHT (faces up), one on the front for AGV/PGV
add("IN_LP_E84_PIO_OHT_HokuyoDMS", box(IN_LP[0] + 230, IN_LP[1] - 30, Z_TOP + P, IN_LP[0] + 290,
                                       IN_LP[1] + 30, Z_TOP + P + 40), "e84", "in_lp")
add("IN_LP_E84_PIO_AGV_HokuyoDMS", box(IN_LP[0] + 120, -70, Z_LP - 60, IN_LP[0] + 180, -40, Z_LP), "e84", "in_lp")


def foup(cx, cy, z0, name, layers=()):
    body = (cq.Workplane("XY").box(FOUP_W, FOUP_D, FOUP_H - 30, centered=(True, True, False))
            .edges("|Z").fillet(40).translate((cx, cy, z0)))
    add(name + "_body", body.union(box(cx - 40, cy - 40, z0 + FOUP_H - 30, cx + 40, cy + 40, z0 + FOUP_H - 12)),
        "foup", "foup")
    add(name + "_top_flange", box(cx - 100, cy - 80, z0 + FOUP_H - 12, cx + 100, cy + 80, z0 + FOUP_H), "foup", "foup")
    # door faces -Y here (operator side); back plate faces +Y
    add(name + "_door", box(cx - FOUP_W / 2 + 30, cy - FOUP_D / 2 - 8, z0 + 20, cx + FOUP_W / 2 - 30,
                            cy - FOUP_D / 2, z0 + FOUP_H - 60), "foupdoor", "foup")
    for k, (col, grow, extra) in enumerate(layers):
        b = (cq.Workplane("XY").box(FOUP_W + grow, FOUP_D + grow, FOUP_H + extra, centered=(True, True, False))
             .edges("|Z").fillet(50).translate((cx, cy, z0 - grow / 4)))
        add(f"{name}_bag_{col}", b, col, "foup")


foup(IN_LP[0], IN_LP[1], Z_LP, "FOUP_at_input_LP")

# ================================================================== OUTPUT LOAD PORT (roller, E84, 900 mm)
add("OUT_LP_side_L", box(OUT_X[0], OUT_Y[0], Z_LP - 70, OUT_X[0] + 15, OUT_Y[1], Z_LP + 25), "conveyor", "out_lp")
add("OUT_LP_side_R", box(OUT_X[1] - 15, OUT_Y[0], Z_LP - 70, OUT_X[1], OUT_Y[1], Z_LP + 25), "conveyor", "out_lp")
y, i = OUT_Y[0] + 35, 0
while y < OUT_Y[1] - 20:
    r = (cq.Workplane("YZ").circle(25).extrude(OUT_X[1] - OUT_X[0] - 30)
         .translate((OUT_X[0] + 15, y, Z_LP - 25)))   # roller tops = 900
    add(f"OUT_LP_roller_{i:02d}{'_MDR_EC5000' if i in (1, 6) else ''}", r, "roller", "out_lp")
    y += 65
    i += 1
add("OUT_LP_front_stopper", box(OUT_X[0] + 60, OUT_Y[0] - 10, Z_LP - 40, OUT_X[1] - 60, OUT_Y[0] + 5, Z_LP + 30),
    "pneu", "out_lp")
for j, yy in enumerate((OUT_Y[0] + 60, OUT_Y[1] - 60)):
    add(f"OUT_LP_presence_sensor_{j + 1}", box(OUT_X[1], yy - 10, Z_LP + 20, OUT_X[1] + 25, yy + 10, Z_LP + 50),
        "pneu", "out_lp")
add("OUT_LP_E84_PIO_AGV_HokuyoDMS", box(OUT_LP[0] - 200, -70, Z_LP - 60, OUT_LP[0] - 140, -40, Z_LP), "e84",
    "out_lp")
add("OUT_LP_status_LED", box(OUT_LP[0] + 140, -60, Z_LP - 40, OUT_LP[0] + 220, -45, Z_LP), "safety", "out_lp")
add("TRANSFER_bridge_plate_900", box(OUT_X[0] + 15, OUT_Y[1], Z_LP - 3, OUT_X[1] - 15, WELL[1] - 230, Z_LP),
    "steel", "out_lp")
foup(OUT_LP[0], OUT_LP[1] + 20, Z_LP + 3, "PACK_at_output_LP", layers=(("alu", 40, 160),))

# ================================================================== ROBOT
ped = (box(ROBOT[0] - 150, ROBOT[1] - 150, 0, ROBOT[0] + 150, ROBOT[1] + 150, Z_BED - 20)
       .union(box(ROBOT[0] - 220, ROBOT[1] - 220, 0, ROBOT[0] + 220, ROBOT[1] + 220, 20))
       .union(box(ROBOT[0] - 180, ROBOT[1] - 180, Z_BED - 20, ROBOT[0] + 180, ROBOT[1] + 180, Z_BED)))
add("robot_pedestal_steel_floor_anchored", ped, "steel", "robot")
zr = Z_BED
add("CRX20_J1_base", cyl(ROBOT[0], ROBOT[1], zr, 95, 150), "robot", "robot")


def link(p0, p1, r, name, color="robot"):
    v = cq.Vector(*p1) - cq.Vector(*p0)
    add(name, cq.Workplane("XY").add(cq.Solid.makeCylinder(r, v.Length, cq.Vector(*p0), v.normalized())), color,
        "robot")


p_sh = (ROBOT[0], ROBOT[1], zr + 245)
a = math.atan2(IN_LP[1] - ROBOT[1], IN_LP[0] - ROBOT[0])
p_el = (ROBOT[0] + 260 * math.cos(a), ROBOT[1] + 260 * math.sin(a), zr + 245 + 660)
gz = Z_LP + FOUP_H
p_wr = (IN_LP[0] + 50, IN_LP[1] + 50, gz + 240)
add("CRX20_J2", cq.Workplane("XY").add(cq.Solid.makeSphere(90, cq.Vector(*p_sh))), "robot", "robot")
link(p_sh, p_el, 70, "CRX20_upper_arm")
link(p_el, p_wr, 55, "CRX20_forearm")
add("CRX20_J3", cq.Workplane("XY").add(cq.Solid.makeSphere(80, cq.Vector(*p_el))), "robot", "robot")
add("CRX20_wrist", cq.Workplane("XY").add(cq.Solid.makeSphere(60, cq.Vector(*p_wr))), "robot2", "robot")
link(p_wr, (IN_LP[0], IN_LP[1], gz + 170), 45, "CRX20_J6_flange", "robot2")
add("EOAT_adapter", box(IN_LP[0] - 30, IN_LP[1] - 30, gz + 150, IN_LP[0] + 30, IN_LP[1] + 30, gz + 170), "plate",
    "robot")
add("EOAT_SCHUNK_PGNplusP125", box(IN_LP[0] - 63, IN_LP[1] - 60, gz + 60, IN_LP[0] + 63, IN_LP[1] + 60, gz + 150),
    "gripper", "robot")
for sx in (-1, 1):
    fx = IN_LP[0] + sx * 112
    add(f"EOAT_flange_hook_{sx}", box(fx - 12, IN_LP[1] - 50, gz - 25, fx + 12, IN_LP[1] + 50, gz + 60)
        .union(box(fx, IN_LP[1] - 50, gz - 25, fx - sx * 30, IN_LP[1] + 50, gz - 15)), "steel", "robot")
for sy in (-1, 1):
    add(f"EOAT_bag_cup_{sy}", cyl(IN_LP[0] + 95, IN_LP[1] + sy * 70, gz + 40, 15, 20), "pneu", "robot")

# ================================================================== BAG MAGAZINES (ALU outer, PE inner)
for nm, (y0, y1), col in (("PE_inner", MAG_PE_Y, "pe"), ("ALU_outer", MAG_ALU_Y, "alu")):
    add(f"MAG_{nm}_base", box(MAG_X[0], y0, Z_DECK, MAG_X[1], y1, Z_DECK + 10), "plate", "magazine")
    add(f"MAG_{nm}_bag_stack", box(MAG_X[0] + 30, y0 + 40, Z_DECK + 10, MAG_X[0] + 930, y0 + 70, Z_DECK + 1010),
        col, "magazine")
    add(f"MAG_{nm}_spring_follower", box(MAG_X[0] + 30, y0 + 75, Z_DECK + 200, MAG_X[0] + 930, y0 + 85,
                                         Z_DECK + 800), "plate", "magazine")
    add(f"MAG_{nm}_level_sensor", box(MAG_X[1] - 40, y0 + 90, Z_DECK + 900, MAG_X[1] - 10, y0 + 110, Z_DECK + 930),
        "pneu", "magazine")

# ================================================================== BAG WELL + Z LIFT
wz0 = 380.0
add("WELL_box_5mm_Al", box(WELL[0] - 260, WELL[1] - 230, wz0, WELL[0] + 260, WELL[1] + 230, Z_DECK)
    .cut(box(WELL[0] - 255, WELL[1] - 225, wz0 + 5, WELL[0] + 255, WELL[1] + 225, Z_DECK + 1)), "plate", "well")
add("WELL_lift_platform", box(WELL[0] - 240, WELL[1] - 210, 480, WELL[0] + 240, WELL[1] + 210, 495), "plate", "well")
add("WELL_Z_linear_module", box(WELL[0] - 45, WELL[1] + 235, 300, WELL[0] + 45, WELL[1] + 300, Z_BED - 60),
    "conveyor", "well")
add("WELL_Z_servo_1FL6044_brake", box(WELL[0] - 30, WELL[1] + 240, 180, WELL[0] + 30, WELL[1] + 300, 300), "hmi",
    "well")
foup(WELL[0], WELL[1], 500, "FOUP_in_well", layers=(("pe", 20, 60), ("alu", 50, 120)))

# ================================================================== BAG HEAD (vertical axis on gantry)
hz = Z_HEAD
add("HEAD_Z_linear_module_LX3010", box(WELL[0] - 45, gy[1] - 70, Z_DECK + 400, WELL[0] + 45, gy[1], 1850),
    "conveyor", "head")
add("HEAD_Z_servo", box(WELL[0] - 30, gy[1] - 70, 1850, WELL[0] + 30, gy[1] - 10, 1950), "hmi", "head")
frame_plate = (box(WELL[0] - 300, WELL[1] - 260, hz + 60, WELL[0] + 300, WELL[1] + 260, hz + 75)
               .cut(box(WELL[0] - 235, WELL[1] - 205, hz + 50, WELL[0] + 235, WELL[1] + 205, hz + 80)))
add("HEAD_frame_plate", frame_plate, "plate", "head")
for sy in (-1, 1):  # ALU (outer) mouth openers at Z_HEAD
    yy = WELL[1] + sy * 220
    add(f"HEAD_ALU_opener_slide_MXQ16_{sy}", box(WELL[0] - 150, yy - 15, hz + 20, WELL[0] + 150, yy + 15, hz + 60),
        "pneu", "head")
    for dx in (-100, 0, 100):
        add(f"HEAD_ALU_cup_{sy}_{dx}", cyl(WELL[0] + dx, yy - sy * 25, hz, 12, 20), "pneu", "head")
    yi = WELL[1] + sy * 195   # PE (inner) mouth openers hang 250 lower, inside the ALU mouth
    add(f"HEAD_PE_opener_rod_{sy}", box(WELL[0] - 8, yi - 8, hz - 250, WELL[0] + 8, yi + 8, hz + 60), "steel", "head")
    add(f"HEAD_PE_opener_slide_MXQ8_{sy}", box(WELL[0] - 110, yi - 12, hz - 280, WELL[0] + 110, yi + 12, hz - 250),
        "pneu", "head")
    # PE fold paddles (rotary MSQB) on the long sides
    add(f"HEAD_PE_fold_paddle_{sy}", box(WELL[0] - 200, yi - sy * 5, hz - 330, WELL[0] + 200, yi + sy * 120,
                                         hz - 322), "plate", "head")
    add(f"HEAD_PE_fold_rotary_MSQB_{sy}", box(WELL[0] + 205, yi - 20, hz - 345, WELL[0] + 250, yi + 20, hz - 305),
        "pneu", "head")
for sx in (-1, 1):  # short-side tuckers
    add(f"HEAD_PE_tucker_{sx}", box(WELL[0] + sx * 225, WELL[1] - 120, hz - 340, WELL[0] + sx * 245, WELL[1] + 120,
                                    hz - 250), "pneu", "head")
add("HEAD_holddown_plate_cyl", box(WELL[0] - 80, WELL[1] - 60, hz - 260, WELL[0] + 80, WELL[1] + 60, hz - 240),
    "pneu", "head")
# ALU gather clamp + vacuum/N2 nozzle + impulse jaws (seal line 100 below the cups)
for sy in (-1, 1):
    add(f"HEAD_gather_clamp_{sy}", box(WELL[0] - 280, WELL[1] + sy * 250, hz - 30, WELL[0] + 280,
                                       WELL[1] + sy * 270, hz - 10), "pneu", "head")
    add(f"HEAD_seal_jaw_{sy}", box(WELL[0] - 300, WELL[1] + sy * 245, hz - 115, WELL[0] + 300, WELL[1] + sy * 275,
                                   hz - 85), "sealer", "head")
add("HEAD_vac_N2_nozzle_MXQ12", box(WELL[0] + 300, WELL[1] - 10, hz - 70, WELL[0] + 460, WELL[1] + 10, hz - 50),
    "steel", "head")

# ================================================================== PUSHER, LABEL (BACK PLATE), VERIFY
add("PUSHER_rodless_CY3B25_alongY", box(gx[0] - 70, WELL[1] - 400, Z_LP + 10, gx[0] - 30, WELL[1] + 300,
                                        Z_LP + 50), "pneu", "pusher")
add("PUSHER_paddle", box(WELL[0] - 220, WELL[1] + 200, Z_LP + 5, WELL[0] + 220, WELL[1] + 215, Z_LP + 90), "plate",
    "pusher")
add("PUSHER_arm", box(gx[0] - 30, WELL[1] + 200, Z_LP + 20, WELL[0] - 220, WELL[1] + 215, Z_LP + 40), "plate",
    "pusher")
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
add("HMI_panel", box(850, -95, 1330, 1160, -45, 1530), "hmi", "electrical")
add("ESTOP_front", cyl(1200, -60, 1250, 20, 30), "sealer", "electrical")
add("ESTOP_rear", cyl(1000, D + 10, 1250, 20, 30), "sealer", "electrical")
for nm, (xa, xb) in (("IN", (40.0, 660.0)), ("OUT", (1360.0, 1940.0))):
    add(f"LIGHT_CURTAIN_{nm}_TX", box(xa, -55, Z_DECK, xa + 20, -35, 1490), "safety", "safety")
    add(f"LIGHT_CURTAIN_{nm}_RX", box(xb, -55, Z_DECK, xb + 20, -35, 1490), "safety", "safety")
for xx in (300, 1700):
    add(f"DOOR_interlock_{xx}", box(xx, D + 5, 1300, xx + 40, D + 30, 1340), "safety", "safety")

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
                   MAG_ALU_Y=MAG_ALU_Y, robot_reach=1418.0, parts=parts_meta, members=cut_rows), f, indent=1)
print("total profile length m:", round(total / 1000, 2))
