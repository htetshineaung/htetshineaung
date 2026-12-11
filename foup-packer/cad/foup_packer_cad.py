"""
Auto FOUP/FOSB Packer cell: parametric CAD model (CadQuery 2.x).

Builds the 20x20 aluminium-profile cell frame plus envelope models of the
purchased equipment (cobot, gripper, bag well, sealer, conveyor, cabinet...)
and exports:
    out/foup_packer_assembly.step   colored STEP assembly (open in SolidWorks,
                                    Fusion 360, FreeCAD, NX, Inventor...)
    out/foup_packer_assembly.stl    single mesh (viewers, fab layout tools)
    out/frame_only.step             frame only (for the profile supplier)
    out/cut_list.csv                every 2020 member: id, axis, length, qty
    out/parts.json                  part boxes/colors used by the drawing script

Purchased parts are modelled as simplified envelopes. Replace them with the
vendor STEP files (FANUC, SCHUNK, Interroll, SMC, Rittal publish them) before
release.

Coordinate system (mm): X = cell width (left->right seen from operator),
Y = depth (0 = operator/front side), Z = up (0 = fab floor).
Run:  python3 foup_packer_cad.py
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
P = 20.0                 # profile size (2020)
W, D, H = 1800.0, 1400.0, 2000.0   # frame outside dimensions
Z_FOOT = 80.0            # bottom of frame above floor (levelling feet)
Z_BED = 800.0            # top of machine bed profiles
BED_PLATE_T = 10.0       # aluminium tooling plate on bed
Z_LP = 900.0             # SEMI E15.1 load-port / kinematic-plate height
X_POST = [0.0, 600.0, 1200.0, W - P]   # front/back vertical posts (left edge X)

# FOUP envelope (Entegris A300 25-wafer class; verify with your carrier)
FOUP_W, FOUP_D, FOUP_H = 426.0, 355.0, 338.0

# station locations (centres)
LP = (350.0, 380.0)          # input load port
ROBOT = (900.0, 820.0)       # cobot base centre
WELL = (1450.0, 760.0)       # bag well centre
CONV_X = (1200.0, 1700.0)    # output conveyor X span
CONV_Y = (40.0, 500.0)       # output conveyor Y span
MAG = (420.0, 1130.0)        # bag magazine centre

COL = {
    "frame": (0.78, 0.80, 0.83),
    "plate": (0.62, 0.64, 0.68),
    "panel": (0.70, 0.85, 0.95, 0.25),
    "robot": (0.95, 0.95, 0.93),
    "robot2": (0.20, 0.55, 0.25),
    "gripper": (0.25, 0.35, 0.75),
    "foup": (0.30, 0.30, 0.33),
    "foupdoor": (0.85, 0.55, 0.15),
    "steel": (0.35, 0.37, 0.40),
    "cabinet": (0.82, 0.83, 0.80),
    "sealer": (0.85, 0.20, 0.20),
    "pneu": (0.25, 0.55, 0.80),
    "conveyor": (0.40, 0.42, 0.45),
    "roller": (0.70, 0.72, 0.75),
    "bag": (0.75, 0.75, 0.80, 0.5),
    "ffu": (0.92, 0.92, 0.92),
    "hmi": (0.10, 0.10, 0.12),
    "label": (0.95, 0.90, 0.30),
    "safety": (0.95, 0.80, 0.10),
}

assy = cq.Assembly(name="FOUP_PACKER")
parts_meta = []          # for drawings
cut_rows = []            # for cut list


def add(name, shape, color, group):
    c = COL[color]
    assy.add(shape, name=name, color=cq.Color(*c))
    bb = shape.val().BoundingBox() if isinstance(shape, cq.Workplane) else shape.BoundingBox()
    parts_meta.append(dict(name=name, group=group, color=list(c),
                           bbox=[bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax]))


def box(x0, y0, z0, x1, y1, z1):
    x0, x1 = sorted((x0, x1)); y0, y1 = sorted((y0, y1)); z0, z1 = sorted((z0, z1))
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def cyl(cx, cy, z0, r, h, axis="Z"):
    wp = {"Z": "XY", "X": "YZ", "Y": "XZ"}[axis]
    s = cq.Workplane(wp).circle(r).extrude(h)
    if axis == "Z":
        return s.translate((cx, cy, z0))
    return s


# ---------------------------------------------------------- 2020 T-slot profile
def profile_section():
    """20x20 B-type slot 6 profile (simplified: 6.2 slot, 4.2 core bore)."""
    s = cq.Workplane("XY").rect(P, P)
    sk = s.extrude(1)
    for ang in (0, 90, 180, 270):
        slot = (cq.Workplane("XY").center(P / 2 - 3.0, 0).rect(6.0, 6.2).extrude(1)
                .rotate((0, 0, 0), (0, 0, 1), ang))
        sk = sk.cut(slot)
    sk = sk.cut(cq.Workplane("XY").circle(2.1).extrude(1))
    return sk.faces("<Z").wires().toPending()


_member_count = Counter()


def member(axis, x, y, z, length, tag):
    """2020 member, min corner at (x,y,z), running +axis for `length`."""
    sec = profile_section()
    prof = sec.extrude(length)  # along +Z, centred in XY
    if axis == "Z":
        s = prof.translate((x + P / 2, y + P / 2, z))
    elif axis == "X":
        s = prof.rotate((0, 0, 0), (0, 1, 0), 90).translate((x, y + P / 2, z + P / 2))
    else:  # Y
        s = prof.rotate((0, 0, 0), (1, 0, 0), -90).translate((x + P / 2, y, z + P / 2))
    _member_count[tag] += 1
    mid = f"F{len(cut_rows) + 1:03d}"
    cut_rows.append(dict(id=mid, group=tag, axis=axis, length_mm=round(length, 1),
                         x=round(x, 1), y=round(y, 1), z=round(z, 1)))
    add(f"{mid}_{tag}", s, "frame", "frame")
    return s


# ---------------------------------------------------------------- the frame
Z_BOT = Z_FOOT
Z_TOP = Z_FOOT + H - P          # bottom face of top ring
ring_levels = {"bottom_ring": Z_BOT, "bed_ring": Z_BED - P, "mid_ring": 1450.0, "top_ring": Z_TOP}
post_len = H - 2 * P            # verticals between bottom & top ring... butt-joined
# Verticals run full height; rings butt between them (common 2020 practice
# with M5 end-tap + access hole or corner brackets).

# vertical posts: front & back rows at X_POST, sides mid at Y=690
for yy in (0.0, D - P):
    for xx in X_POST:
        member("Z", xx, yy, Z_BOT, H, "post")
for xx in (0.0, W - P):
    member("Z", xx, D / 2 - P / 2, Z_BOT, H, "post_side_mid")

# horizontal rings
for tag, zz in ring_levels.items():
    # X-direction rails front/back between posts
    for yy in (0.0, D - P):
        for i in range(len(X_POST) - 1):
            x0 = X_POST[i] + P
            x1 = X_POST[i + 1]
            member("X", x0, yy, zz, x1 - x0, tag + "_X")
    # Y-direction rails on left/right sides, split by mid post
    for xx in (0.0, W - P):
        member("Y", xx, P, zz, D / 2 - P / 2 - P, tag + "_Y")
        member("Y", xx, D / 2 + P / 2, zz, D / 2 - P / 2 - P, tag + "_Y")

# bed cross-members (Y direction) under the tooling plates: stiff bed
for xx in (300.0, 600.0, 1200.0, 1500.0):
    member("Y", xx, P, Z_BED - P, D - 2 * P, "bed_cross_Y")
# doubled bed (second layer below) for stiffness under load port & bag well
for xx in (300.0, 600.0, 1200.0, 1500.0):
    member("Y", xx, P, Z_BED - 2 * P, D - 2 * P, "bed_cross_Y_lower")
# bed X stringers left & right bays
for yy in (450.0, 900.0):
    member("X", P, yy, Z_BED - 3 * P, 600.0 - P, "bed_stringer_X")
    member("X", 1200.0 + P, yy, Z_BED - 3 * P, W - P - 1200.0 - P, "bed_stringer_X")
# top ring cross members to carry FFU
for xx in (600.0, 1200.0):
    member("Y", xx, P, Z_TOP, D - 2 * P, "top_cross_Y")
# diagonal-replacement: lower shelf rails for cabinet & robot controller
member("X", P, D - 300.0, Z_BOT + 300.0, 600.0 - P, "shelf_X")
member("X", 1200.0 + P, D - 300.0, Z_BOT + 300.0, W - P - 1200.0 - P, "shelf_X")
# load port standoff posts (4x) from bed plate to kinematic plate
lp_plate_z = Z_LP - 15.0
for dx in (-170.0, 150.0):
    for dy in (-170.0, 150.0):
        member("Z", LP[0] + dx, LP[1] + dy, Z_BED + BED_PLATE_T,
               lp_plate_z - (Z_BED + BED_PLATE_T), "lp_standoff")
# bag well hanger frame (around well, under bed)
for dx in (-300.0, 280.0):
    member("Z", WELL[0] + dx, WELL[1] - 260.0, Z_BOT + P, Z_BED - 3 * P - Z_BOT - P, "well_post")
    member("Z", WELL[0] + dx, WELL[1] + 240.0, Z_BOT + P, Z_BED - 3 * P - Z_BOT - P, "well_post")
# sealer gantry over the bag well (2 posts + beam)
for dx in (-330.0, 310.0):
    member("Z", WELL[0] + dx, WELL[1] + 280.0, Z_BED + BED_PLATE_T, 420.0, "sealer_post")
member("X", WELL[0] - 330.0, WELL[1] + 280.0, Z_BED + BED_PLATE_T + 420.0, 660.0, "sealer_beam")
# light-curtain / HMI posts at front opening
member("Z", 80.0, -P - 5.0, Z_BED, 900.0, "hmi_curtain_post")
member("Z", 620.0, -P - 5.0, Z_BED, 900.0, "hmi_curtain_post")

# --------------------------------------------------------------- plates etc.
zp = Z_BED
add("bed_plate_left", box(P, P, zp, 600.0 + P, D - P, zp + BED_PLATE_T), "plate", "bed")
well_cut = box(WELL[0] - 270, WELL[1] - 240, zp - 1, WELL[0] + 270, WELL[1] + 240, zp + BED_PLATE_T + 1)
right = box(1200.0, P, zp, W - P, D - P, zp + BED_PLATE_T).cut(well_cut)
add("bed_plate_right", right, "plate", "bed")
# middle bay: robot pedestal goes through, small plates front/back of pedestal
add("bed_plate_mid_front", box(600.0 + P, P, zp, 1200.0, ROBOT[1] - 260, zp + BED_PLATE_T), "plate", "bed")
add("bed_plate_mid_back", box(600.0 + P, ROBOT[1] + 260, zp, 1200.0, D - P, zp + BED_PLATE_T), "plate", "bed")

# polycarbonate guards (6 mm) - upper section, front left open for load port
pc = 6.0
add("guard_back", box(P, D - P + 1, Z_BED, W - P, D - P + 1 + pc, Z_TOP), "panel", "guard")
add("guard_left", box(-pc - 1, P, Z_BED, -1, D - P, Z_TOP), "panel", "guard")
add("guard_right", box(W + 1, P, Z_BED, W + 1 + pc, D - P, Z_TOP), "panel", "guard")
add("guard_front_mid", box(600.0 + P, -pc - 1, Z_BED, 1200.0, -1, Z_TOP), "panel", "guard")
add("guard_front_right_upper", box(1200.0 + P, -pc - 1, Z_BED + 300, W - P, -1, Z_TOP), "panel", "guard")
add("guard_front_left_upper", box(P, -pc - 1, Z_LP + FOUP_H + 250, 600.0, -1, Z_TOP), "panel", "guard")
# lower skins (3 mm aluminium composite)
add("skin_lower_back", box(P, D - P + 1, Z_BOT + P, W - P, D - P + 4, Z_BED - P), "plate", "skin")
add("skin_lower_left", box(-4, P, Z_BOT + P, -1, D - P, Z_BED - P), "plate", "skin")
add("skin_lower_right", box(W + 1, P, Z_BOT + P, W + 4, D - P, Z_BED - P), "plate", "skin")
add("skin_lower_front", box(P, -4, Z_BOT + P, W - P, -1, Z_BED - P), "plate", "skin")

# levelling feet + casters
for xx in (10.0, W - 10.0, 600.0 + 10, 1200.0 + 10):
    for yy in (10.0, D - 10.0):
        add(f"foot_{int(xx)}_{int(yy)}", cyl(xx, yy, 0, 25, 15).union(cyl(xx, yy, 15, 6, Z_FOOT - 15)),
            "steel", "feet")

# FFU on top (ISO class 4-5 mini-environment) 1175x575 standard module x2
for i, y0 in enumerate((130.0, 720.0)):
    add(f"FFU_{i + 1}", box(312.5, y0, Z_TOP + P, 312.5 + 1175, y0 + 575, Z_TOP + P + 280), "ffu", "ffu")

# signal tower
add("signal_tower", cyl(W - 60, 60, Z_TOP + P, 20, 260), "safety", "electrical")

# ------------------------------------------------------- input load port
kp = box(LP[0] - 200, LP[1] - 200, lp_plate_z, LP[0] + 200, LP[1] + 200, Z_LP)
add("LP_kinematic_plate", kp, "plate", "loadport")
# three kinematic pins (SEMI E57 pattern, approx triangle)
pins = cq.Workplane("XY")
for ang in (90, 210, 330):
    px = LP[0] + 110 * math.cos(math.radians(ang))
    py = LP[1] + 110 * math.sin(math.radians(ang))
    pins = pins.union(cyl(px, py, Z_LP, 6, 12))
add("LP_kinematic_pins", pins, "steel", "loadport")
# presence/placement sensors (3x) + RFID antenna
for i, (dx, dy) in enumerate(((-150, -150), (150, -150), (0, 160))):
    add(f"LP_sensor_{i + 1}", box(LP[0] + dx - 10, LP[1] + dy - 10, Z_LP, LP[0] + dx + 10, LP[1] + dy + 10, Z_LP + 8),
        "pneu", "loadport")
add("LP_RFID_antenna", box(LP[0] - 40, LP[1] + 120, lp_plate_z - 30, LP[0] + 40, LP[1] + 180, lp_plate_z), "hmi",
    "loadport")


def foup(cx, cy, z0, name, with_bag=False):
    body = (cq.Workplane("XY").box(FOUP_W, FOUP_D, FOUP_H - 30, centered=(True, True, False))
            .edges("|Z").fillet(40).translate((cx, cy, z0)))
    flange_post = box(cx - 40, cy - 40, z0 + FOUP_H - 30, cx + 40, cy + 40, z0 + FOUP_H - 12)
    flange = box(cx - 100, cy - 80, z0 + FOUP_H - 12, cx + 100, cy + 80, z0 + FOUP_H)
    add(name + "_body", body.union(flange_post), "foup", "foup")
    add(name + "_top_flange", flange, "foup", "foup")
    door = box(cx - FOUP_W / 2 + 30, cy - FOUP_D / 2 - 8, z0 + 20, cx + FOUP_W / 2 - 30, cy - FOUP_D / 2, z0 + FOUP_H - 60)
    add(name + "_door", door, "foupdoor", "foup")
    if with_bag:
        bag = (cq.Workplane("XY").box(FOUP_W + 30, FOUP_D + 30, FOUP_H + 120, centered=(True, True, False))
               .edges("|Z").fillet(50).translate((cx, cy, z0 - 3)))
        add(name + "_bag", bag, "bag", "foup")


foup(LP[0], LP[1], Z_LP, "FOUP_at_loadport")

# ----------------------------------------------------- robot pedestal + cobot
ped = box(ROBOT[0] - 150, ROBOT[1] - 150, 0, ROBOT[0] + 150, ROBOT[1] + 150, Z_BED - 20)
ped = ped.union(box(ROBOT[0] - 220, ROBOT[1] - 220, 0, ROBOT[0] + 220, ROBOT[1] + 220, 20))
ped = ped.union(box(ROBOT[0] - 180, ROBOT[1] - 180, Z_BED - 20, ROBOT[0] + 180, ROBOT[1] + 180, Z_BED))
add("robot_pedestal_steel", ped, "steel", "robot")

# FANUC CRX-20iA/L simplified envelope (replace with FANUC STEP)
zr = Z_BED
rb = cyl(ROBOT[0], ROBOT[1], zr, 95, 150)                       # J1 base
add("CRX20_J1_base", rb, "robot", "robot")
j2 = (cq.Workplane("XZ").circle(85).extrude(120, both=True)
      .translate((ROBOT[0], ROBOT[1], zr + 245)))
add("CRX20_J2", j2, "robot", "robot")
# upper arm 710 mm leaning toward load port, forearm 540 mm
def link(p0, p1, r, name, color="robot"):
    v = cq.Vector(*p1) - cq.Vector(*p0)
    L = v.Length
    s = cq.Solid.makeCylinder(r, L, cq.Vector(*p0), v.normalized())
    add(name, cq.Workplane("XY").add(s), color, "robot")

p_sh = (ROBOT[0], ROBOT[1], zr + 245)
ang_to_lp = math.atan2(LP[1] - ROBOT[1], LP[0] - ROBOT[0])
p_el = (ROBOT[0] + 250 * math.cos(ang_to_lp), ROBOT[1] + 250 * math.sin(ang_to_lp), zr + 245 + 660)
p_wr = (LP[0] + 40, LP[1] + 40, Z_LP + FOUP_H + 230)
link(p_sh, p_el, 70, "CRX20_upper_arm")
link(p_el, p_wr, 55, "CRX20_forearm")
add("CRX20_J3", cq.Workplane("XY").add(cq.Solid.makeSphere(80, cq.Vector(*p_el))), "robot", "robot")
add("CRX20_wrist", cq.Workplane("XY").add(cq.Solid.makeSphere(60, cq.Vector(*p_wr))), "robot2", "robot")
# EOAT: SCHUNK PGN-plus-P 125 + flange hook fingers + 2 bag vacuum cups
gz = Z_LP + FOUP_H
add("EOAT_adapter_plate", box(LP[0] - 30, LP[1] - 30, gz + 150, LP[0] + 30, LP[1] + 30, gz + 170), "plate", "robot")
link((p_wr[0], p_wr[1], p_wr[2]), (LP[0], LP[1], gz + 170), 45, "CRX20_J6_flange", "robot2")
add("EOAT_PGNplusP125_gripper", box(LP[0] - 63, LP[1] - 60, gz + 60, LP[0] + 63, LP[1] + 60, gz + 150), "gripper",
    "robot")
for sx in (-1, 1):
    fx = LP[0] + sx * 112
    finger = box(fx - 12, LP[1] - 50, gz - 25, fx + 12, LP[1] + 50, gz + 60)
    hook = box(min(fx, fx - sx * 30) - 0, LP[1] - 50, gz - 25, max(fx, fx - sx * 30), LP[1] + 50, gz - 15)
    add(f"EOAT_finger_{'L' if sx < 0 else 'R'}", finger.union(hook), "steel", "robot")
for sy in (-1, 1):
    add(f"EOAT_bag_vac_cup_{sy}", cyl(LP[0] + 90, LP[1] + sy * 70, gz + 40, 15, 20), "pneu", "robot")

# ------------------------------------------------------- bag magazine
add("BAG_magazine_tray", box(MAG[0] - 300, MAG[1] - 200, Z_BED + BED_PLATE_T, MAG[0] + 300, MAG[1] + 200,
                             Z_BED + BED_PLATE_T + 8), "plate", "bag")
add("BAG_stack", box(MAG[0] - 280, MAG[1] - 180, Z_BED + BED_PLATE_T + 8, MAG[0] + 280, MAG[1] + 180,
                     Z_BED + BED_PLATE_T + 60), "bag", "bag")
for dx in (-300, 290):
    add(f"BAG_guide_{dx}", box(MAG[0] + dx, MAG[1] - 200, Z_BED + BED_PLATE_T, MAG[0] + dx + 10, MAG[1] + 200,
                               Z_BED + 200), "plate", "bag")
add("BAG_level_sensor", box(MAG[0] + 300, MAG[1] - 10, Z_BED + 150, MAG[0] + 330, MAG[1] + 10, Z_BED + 180), "pneu",
    "bag")

# ------------------------------------------------------- bag well + Z lift
wz0, wz1 = 380.0, Z_BED + BED_PLATE_T
well_outer = box(WELL[0] - 260, WELL[1] - 230, wz0, WELL[0] + 260, WELL[1] + 230, wz1)
well_inner = box(WELL[0] - 255, WELL[1] - 225, wz0 + 5, WELL[0] + 255, WELL[1] + 225, wz1 + 1)
add("WELL_box_5mm_Al", well_outer.cut(well_inner), "plate", "well")
# slot in front wall so the pack can be pushed out toward the conveyor
# (front wall top opening modelled by the lift raising pack above rim)
add("WELL_lift_platform", box(WELL[0] - 240, WELL[1] - 210, 420, WELL[0] + 240, WELL[1] + 210, 435), "plate",
    "well")
# vertical ballscrew module (HIWIN KK / Misumi LX) behind the well + servo
add("WELL_Z_ballscrew_module", box(WELL[0] - 45, WELL[1] + 235, 300, WELL[0] + 45, WELL[1] + 300, Z_BED - 60),
    "conveyor", "well")
add("WELL_Z_servo_V90_1FL6", box(WELL[0] - 30, WELL[1] + 240, 180, WELL[0] + 30, WELL[1] + 300, 300), "hmi",
    "well")
# bag-opening vacuum cups on two SMC MXQ slides at the rim
for sy in (-1, 1):
    yy = WELL[1] + sy * 245
    add(f"WELL_bag_open_slide_{sy}", box(WELL[0] - 150, yy - 15, Z_BED + BED_PLATE_T,
                                          WELL[0] + 150, yy + 15, Z_BED + BED_PLATE_T + 40), "pneu", "well")
    for dx in (-100, 0, 100):
        add(f"WELL_cup_{sy}_{dx}", cyl(WELL[0] + dx, yy - sy * 20, Z_BED + BED_PLATE_T + 20, 12, 20), "pneu", "well")
# a packed FOUP inside the well (bag shown)
foup(WELL[0], WELL[1], 440, "FOUP_in_bag", with_bag=True)

# ------------------------------------------------------- sealer (impulse)
sz = Z_BED + BED_PLATE_T + 330
for sy, nm in ((-1, "front"), (1, "rear")):
    yy = WELL[1] + sy * 60
    jaw = box(WELL[0] - 320, yy - 15, sz - 20, WELL[0] + 320, yy + 15, sz + 20)
    add(f"SEALER_jaw_{nm}", jaw, "sealer", "sealer")
    add(f"SEALER_cyl_{nm}", box(WELL[0] - 25, yy + sy * 15, sz - 20, WELL[0] + 25, yy + sy * 140, sz + 20), "pneu",
        "sealer")
add("SEALER_vac_N2_nozzle", box(WELL[0] + 330, WELL[1] - 10, sz - 60, WELL[0] + 470, WELL[1] + 10, sz - 40),
    "steel", "sealer")
add("SEALER_nozzle_cyl", box(WELL[0] + 330, WELL[1] - 20, sz - 40, WELL[0] + 340, WELL[1] + 20, sz), "pneu",
    "sealer")

# pack pusher (SMC CY3B rodless) behind well, pushes -Y onto conveyor
add("PUSHER_rodless_CY3B", box(WELL[0] - 300, WELL[1] + 330, Z_BED + BED_PLATE_T + 40,
                               WELL[0] + 300, WELL[1] + 370, Z_BED + BED_PLATE_T + 80), "pneu", "pusher")
add("PUSHER_paddle", box(WELL[0] - 200, WELL[1] + 300, Z_BED + BED_PLATE_T + 20,
                         WELL[0] + 200, WELL[1] + 320, Z_BED + BED_PLATE_T + 250), "plate", "pusher")
add("TRANSFER_bridge_plate", box(CONV_X[0] + 10, CONV_Y[1], Z_BED + BED_PLATE_T - 2,
                                 CONV_X[1] - 10, WELL[1] - 230, Z_BED + BED_PLATE_T), "steel", "pusher")

# ------------------------------------------------------- output conveyor (MDR)
cz = Z_BED + BED_PLATE_T + 80
add("CONV_side_L", box(CONV_X[0], CONV_Y[0], Z_BED + BED_PLATE_T, CONV_X[0] + 15, CONV_Y[1], cz + 20), "conveyor",
    "conveyor")
add("CONV_side_R", box(CONV_X[1] - 15, CONV_Y[0], Z_BED + BED_PLATE_T, CONV_X[1], CONV_Y[1], cz + 20), "conveyor",
    "conveyor")
y = CONV_Y[0] + 30
i = 0
while y < CONV_Y[1] - 20:
    r = (cq.Workplane("YZ").circle(25).extrude(CONV_X[1] - CONV_X[0] - 30)
         .translate((CONV_X[0] + 15, y, cz - 25)))
    add(f"CONV_roller_{i:02d}{'_MDR_EC5000' if i in (1, 5) else ''}", r, "roller", "conveyor")
    y += 60
    i += 1
add("CONV_end_stop_sensor", box(CONV_X[1] - 15, CONV_Y[0] + 20, cz + 20, CONV_X[1] + 15, CONV_Y[0] + 40, cz + 60),
    "pneu", "conveyor")

# label print & apply + barcode verifier
add("LABEL_print_apply_ZE511", box(1040, 60, Z_BED + BED_PLATE_T, 1190, 420, Z_BED + 420), "label", "label")
add("LABEL_tamp_pad", box(1190, 200, cz + 80, 1230, 300, cz + 180), "label", "label")
add("BARCODE_verifier", box(CONV_X[1] - 40, 300, cz + 360, CONV_X[1] + 10, 360, cz + 400), "hmi", "label")

# ------------------------------------------------------- electrical
add("CABINET_Rittal_AE_600x600x250", box(60, D - 280, Z_BOT + P + 300, 660, D - 30, Z_BOT + P + 900 - 20),
    "cabinet", "electrical")
add("ROBOT_CTRL_R30iB_MiniPlus", box(1260, D - 410, Z_BOT + P + 300, 1730, D - 30, Z_BOT + P + 520), "hmi",
    "electrical")
add("PNEU_FRL_and_valve_island", box(1250, D - 260, Z_BOT + P + 560, 1730, D - 60, Z_BOT + P + 680), "pneu",
    "electrical")
# HMI on swing arm at the middle bay (clear of the load-port opening)
add("HMI_panel_on_arm", box(820, -95, 1330, 1130, -45, 1530), "hmi", "electrical")
add("HMI_arm", box(1130, -75, 1420, 1200, -55, 1440), "steel", "electrical")
add("ESTOP_front", cyl(1050, -60, 1250, 20, 30), "sealer", "electrical")
add("ESTOP_rear", cyl(900, D + 10, 1250, 20, 30), "sealer", "electrical")
# safety light curtain pair on the open load port
add("LIGHT_CURTAIN_TX", box(80, -55, Z_LP - 50, 100, -35, Z_LP + 600), "safety", "safety")
add("LIGHT_CURTAIN_RX", box(600, -55, Z_LP - 50, 620, -35, Z_LP + 600), "safety", "safety")
# door interlocks on rear service doors
for xx in (300, 1500):
    add(f"DOOR_interlock_{xx}", box(xx, D + 5, 1300, xx + 40, D + 30, 1340), "safety", "safety")

# ---------------------------------------------------------------- export
print(f"parts: {len(parts_meta)}  frame members: {len(cut_rows)}")
assy.export(os.path.join(OUT, "foup_packer_assembly.step"))
assy.export(os.path.join(OUT, "foup_packer_assembly.glb"), tolerance=0.5, angularTolerance=0.3)
compound = assy.toCompound()
cq.exporters.export(cq.Workplane("XY").add(compound), os.path.join(OUT, "foup_packer_assembly.stl"),
                    tolerance=0.5, angularTolerance=0.3)
frame_assy = cq.Assembly(name="FRAME_2020")
for ch in assy.children:
    if ch.name.startswith("F") and ch.name[1:4].isdigit():
        frame_assy.add(ch.obj, name=ch.name, color=ch.color)
frame_assy.export(os.path.join(OUT, "frame_only.step"))

with open(os.path.join(OUT, "cut_list_detail.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(cut_rows[0].keys()))
    w.writeheader()
    w.writerows(cut_rows)
summary = Counter((r["length_mm"]) for r in cut_rows)
with open(os.path.join(OUT, "cut_list.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["length_mm", "qty", "profile", "end_machining"])
    for L, q in sorted(summary.items(), reverse=True):
        w.writerow([L, q, "2020 B-type slot 6 (e.g. MISUMI HFS5-2020)", "both ends tapped M5 (or corner brackets)"])
    total = sum(r["length_mm"] for r in cut_rows)
    w.writerow([])
    w.writerow(["TOTAL_m", round(total / 1000, 2), "members", len(cut_rows)])
with open(os.path.join(OUT, "parts.json"), "w") as f:
    json.dump(dict(W=W, D=D, H=H, Z_FOOT=Z_FOOT, Z_BED=Z_BED, Z_LP=Z_LP, LP=LP, ROBOT=ROBOT, WELL=WELL,
                   CONV_X=CONV_X, CONV_Y=CONV_Y, MAG=MAG, robot_reach=1418.0, parts=parts_meta,
                   members=cut_rows), f, indent=1)
print("total profile length m:", round(sum(r['length_mm'] for r in cut_rows) / 1000, 2))
