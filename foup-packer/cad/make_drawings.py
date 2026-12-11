"""
Renders + 2D drawings for the Auto FOUP Packer (run after foup_packer_cad.py).

Outputs (cad/out/):
  render_iso_front.png, render_iso_rear.png, render_top.png
  FOUP_Packer_Drawings_A3.pdf   (GA 3-view, isometric, frame + cut list,
                                 fab footprint & utilities)
  FOUP_Packer_layout.dxf        (2D: top/front/side outlines by layer, 1:1 mm)
"""
import csv
import datetime
import json
import os

import ezdxf
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import trimesh  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from matplotlib.collections import PolyCollection  # noqa: E402
from matplotlib.patches import Circle, Rectangle  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
meta = json.load(open(os.path.join(OUT, "parts.json")))
W, D, H, ZF = meta["W"], meta["D"], meta["H"], meta["Z_FOOT"]
TITLE = "AUTO FOUP / FOSB PACKER CELL  -  2020 ALU PROFILE FRAME"
DWG_NO = "AFP-001"
REV = "C"
DATE = datetime.date.today().isoformat()

# ---------------------------------------------------------------- load mesh
scene = trimesh.load(os.path.join(OUT, "foup_packer_assembly.glb"))
tris, cols, mcen, msz, mname = [], [], [], [], []
for m in scene.dump():
    mname.append(np.repeat(str(m.metadata.get("name", "")), len(m.faces)))
    v = np.asarray(m.vertices)
    v = np.c_[v[:, 0], -v[:, 2], v[:, 1]]        # glTF Y-up -> CAD Z-up
    f = np.asarray(m.faces)
    c = np.array(m.visual.material.baseColorFactor, dtype=float) / 255.0
    c[:3] = np.where(c[:3] <= 0.0031308, 12.92 * c[:3], 1.055 * c[:3] ** (1 / 2.4) - 0.055)  # linear->sRGB
    tris.append(v[f])
    msz.append(np.repeat((v.max(0) - v.min(0)).max(), len(f)))
    mcen.append(np.repeat(((v.min(0) + v.max(0)) / 2)[None, :], len(f), axis=0))
    cols.append(np.repeat(c[None, :], len(f), axis=0))
T = np.concatenate(tris)
C = np.concatenate(cols)
N = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
N /= (np.linalg.norm(N, axis=1)[:, None] + 1e-12)
print("triangles:", len(T))


def view_matrix(az, el):
    az, el = np.radians(az), np.radians(el)
    # camera looks along -d ; d points from scene to camera
    d = np.array([np.cos(el) * np.sin(az), -np.cos(el) * np.cos(az), np.sin(el)])
    up = np.array([0, 0, 1.0])
    if abs(d @ up) > 0.99:
        up = np.array([0, 1.0, 0])
    r = np.cross(up, d)
    r /= np.linalg.norm(r)
    u = np.cross(d, r)
    return r, u, d


def draw(ax, az, el, edge=False, mask=None, alpha_scale=1.0):
    r, u, d = view_matrix(az, el)
    t, c, n = (T, C, N) if mask is None else (T[mask], C[mask], N[mask])
    P2 = np.stack([t @ r, t @ u], axis=-1)
    depth = (t @ d).mean(axis=1)
    order = np.argsort(depth)
    light = np.array([0.4, -0.6, 0.7])
    light /= np.linalg.norm(light)
    shade = 0.55 + 0.45 * np.abs(n @ light)
    rgb = np.clip(c[:, :3] * shade[:, None], 0, 1)
    a = np.clip(c[:, 3] * alpha_scale, 0, 1)
    fc = np.c_[rgb, a][order]
    pc = PolyCollection(P2[order], facecolors=fc,
                        edgecolors=(np.c_[rgb * 0.45, a][order] if edge else fc), linewidths=0.15)
    ax.add_collection(pc)
    ax.set_xlim(P2[..., 0].min() - 50, P2[..., 0].max() + 50)
    ax.set_ylim(P2[..., 1].min() - 50, P2[..., 1].max() + 50)
    ax.set_aspect("equal")
    ax.axis("off")
    return r, u


# ---------------------------------------------------------------- renders (VTK z-buffer)
def vtk_render(fname, az, el, mask=None, size=(2000, 1500), parallel=False):
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray
    t, c, n = (T, C, N) if mask is None else (T[mask], C[mask], N[mask])
    ren = vtk.vtkRenderer()
    ren.SetBackground(1, 1, 1)
    ren.SetUseDepthPeeling(1)
    ren.SetMaximumNumberOfPeels(8)
    keys = np.round(c, 3)
    uniq, inv = np.unique(keys, axis=0, return_inverse=True)
    for k, col in enumerate(uniq):
        tt = t[inv.ravel() == k].reshape(-1, 3)
        pts = vtk.vtkPoints()
        pts.SetData(numpy_to_vtk(tt.astype(np.float64), deep=True))
        nt = len(tt) // 3
        ids = np.c_[np.full(nt, 3), np.arange(nt * 3).reshape(-1, 3)].astype(np.int64).ravel()
        cells = vtk.vtkCellArray()
        cells.SetCells(nt, numpy_to_vtkIdTypeArray(ids, deep=True))
        pd = vtk.vtkPolyData()
        pd.SetPoints(pts)
        pd.SetPolys(cells)
        mp = vtk.vtkPolyDataMapper()
        mp.SetInputData(pd)
        a = vtk.vtkActor()
        a.SetMapper(mp)
        a.GetProperty().SetColor(*col[:3])
        a.GetProperty().SetOpacity(float(col[3]))
        a.GetProperty().SetAmbient(0.25)
        a.GetProperty().SetDiffuse(0.75)
        a.GetProperty().SetSpecular(0.1)
        ren.AddActor(a)
        if col[3] > 0.9:   # feature edges for crisp CAD look
            cl = vtk.vtkCleanPolyData(); cl.SetInputData(pd); cl.SetTolerance(1e-6)
            fe = vtk.vtkFeatureEdges()
            fe.SetInputConnection(cl.GetOutputPort())
            fe.BoundaryEdgesOff(); fe.FeatureEdgesOn(); fe.SetFeatureAngle(50)
            fe.ManifoldEdgesOff(); fe.NonManifoldEdgesOff()
            em = vtk.vtkPolyDataMapper(); em.SetInputConnection(fe.GetOutputPort()); em.ScalarVisibilityOff()
            ea = vtk.vtkActor(); ea.SetMapper(em)
            ea.GetProperty().SetColor(*(col[:3] * 0.35)); ea.GetProperty().SetLineWidth(1.0)
            ren.AddActor(ea)
    r, u, d = view_matrix(az, el)
    cam = ren.GetActiveCamera()
    ctr = (t.reshape(-1, 3).min(0) + t.reshape(-1, 3).max(0)) / 2
    cam.SetFocalPoint(*ctr)
    cam.SetPosition(*(ctr + d * 9000))
    cam.SetViewUp(*u)
    cam.SetViewAngle(22)
    if parallel:
        cam.ParallelProjectionOn()
    ren.ResetCamera()
    cam.Zoom(1.0 if parallel else 1.15)
    rw = vtk.vtkRenderWindow()
    rw.SetOffScreenRendering(1)
    rw.SetAlphaBitPlanes(1)
    rw.SetMultiSamples(0)
    rw.AddRenderer(ren)
    rw.SetSize(*size)
    rw.Render()
    w2i = vtk.vtkWindowToImageFilter()
    w2i.SetInput(rw)
    w2i.SetScale(1)
    w2i.Update()
    wr = vtk.vtkPNGWriter()
    wr.SetFileName(fname)
    wr.SetInputConnection(w2i.GetOutputPort())
    wr.Write()


FRAME_RGB = np.array([0.78, 0.80, 0.83])
frame_mask = np.all(np.abs(C[:, :3] - FRAME_RGB) < 0.03, axis=1)
for nm, az, el, msk in (("iso_front", -35, 28, None), ("iso_rear", 145, 28, None), ("top", 0, 89.9, None),
                        ("frame_iso", -35, 25, frame_mask)):
    vtk_render(os.path.join(OUT, f"render_{nm}.png"), az, el, mask=msk, parallel=True)
    print("render", nm)

# close-ups of the moving axes (triangles whose centroid lies inside a box)
NAME = np.concatenate(mname)
CEN = np.concatenate(mcen)          # centre of the PART each triangle belongs to
not_guard = (C[:, 3] > 0.3) & (np.concatenate(msz) < 1100)     # hide PC guards, skins and long members


def inbox(x0, y0, z0, x1, y1, z1):
    return (CEN[:, 0] > x0) & (CEN[:, 0] < x1) & (CEN[:, 1] > y0) & (CEN[:, 1] < y1) & (CEN[:, 2] > z0) & (CEN[:, 2] < z1)


CLOSE = {"in_port": ((-20, -720, 0, 760, 560, 1400), -40, 24),
         "well_head": ((1250, 640, 300, 2010, 1300, 1990), 55, 22),
         "out_conv": ((1300, -720, 0, 2010, 760, 1400), -35, 26),
         "robot": ((150, 100, 815, 1500, 1250, 2060), -110, 15),
         "eoat": (("EOAT", "CRX20_J6", "CRX20_wrist"), -35, 22),
         "drawers": (("DRW_", "MAG_", "SNS_MAG", "SNS_DRW"), 75, 38),
         "head_detail": ((1250, 650, 950, 2050, 1300, 1500), -25, 35)}
for nm, (bb, az, el) in CLOSE.items():
    if isinstance(bb[0], str):
        m = np.zeros(len(NAME), bool)
        for pre in bb:
            m |= np.char.startswith(NAME.astype(str), pre)
        m &= np.char.find(NAME.astype(str), "back_wall") < 0
    else:
        m = inbox(*bb) & not_guard
    if nm == "robot":
        m &= ~frame_mask
    vtk_render(os.path.join(OUT, f"render_close_{nm}.png"), az, el, mask=m, size=(1400, 1100), parallel=True)
    print("render close", nm)


# ---------------------------------------------------------------- drawing helpers
def sheet(title_sub, sheet_no, n_sheets):
    fig = plt.figure(figsize=(16.54, 11.69))  # A3 landscape
    fig.add_artist(Rectangle((0.01, 0.01), 0.98, 0.98, fill=False, lw=1.5, transform=fig.transFigure))
    # title block
    tb = fig.add_axes([0.62, 0.015, 0.365, 0.105])
    tb.set_xlim(0, 100)
    tb.set_ylim(0, 30)
    tb.axis("off")
    tb.add_patch(Rectangle((0, 0), 100, 30, fill=False, lw=1.2))
    for y in (10, 20):
        tb.plot([0, 100], [y, y], "k", lw=0.6)
    tb.plot([70, 70], [0, 20], "k", lw=0.6)
    tb.text(1, 24.5, TITLE, fontsize=8.5, weight="bold", va="center")
    tb.text(1, 15, title_sub, fontsize=9, va="center")
    tb.text(1, 5, "Units: mm  |  3rd-angle projection  |  General tol. ISO 2768-m  |  Concept / for review",
            fontsize=6.5, va="center")
    tb.text(71, 15, f"DWG {DWG_NO}  REV {REV}", fontsize=8, va="center")
    tb.text(71, 5, f"SHEET {sheet_no}/{n_sheets}   {DATE}", fontsize=8, va="center")
    return fig


def dim(ax, p0, p1, off, text=None, horiz=True, fs=7):
    (x0, y0), (x1, y1) = p0, p1
    if horiz:
        y = y0 + off
        ax.annotate("", (x0, y), (x1, y), arrowprops=dict(arrowstyle="<->", lw=0.6))
        ax.plot([x0, x0], [y0, y], "k", lw=0.3)
        ax.plot([x1, x1], [y1, y], "k", lw=0.3)
        ax.text((x0 + x1) / 2, y + 15, text or f"{abs(x1 - x0):.0f}", ha="center", va="bottom", fontsize=fs)
    else:
        x = x0 + off
        ax.annotate("", (x, y0), (x, y1), arrowprops=dict(arrowstyle="<->", lw=0.6))
        ax.plot([x0, x], [y0, y0], "k", lw=0.3)
        ax.plot([x1, x], [y1, y1], "k", lw=0.3)
        ax.text(x - 15, (y0 + y1) / 2, text or f"{abs(y1 - y0):.0f}", ha="right", va="center", fontsize=fs,
                rotation=90)


def ortho(ax, which, mask=None):
    """front: look +Y (X right, Z up); top: look -Z (X right, Y up); right: look -X (Y right... ) """
    if which == "front":
        return draw(ax, 0, 0, edge=True, mask=mask)
    if which == "top":
        return draw(ax, 0, 89.99, edge=True, mask=mask)
    if which == "right":
        return draw(ax, 90, 0, edge=True, mask=mask)


pdf_path = os.path.join(OUT, "FOUP_Packer_Drawings_A3.pdf")
NS = 9
with PdfPages(pdf_path) as pdf:
    # ---------------- sheet 1: GA three views
    fig = sheet("GENERAL ARRANGEMENT - FRONT / TOP / RIGHT", 1, NS)
    axF = fig.add_axes([0.04, 0.10, 0.40, 0.52])
    ortho(axF, "front")
    # front view coords: x->X, y->Z
    dim(axF, (0, ZF), (W, ZF), -140, f"{W:.0f} (frame)")
    dim(axF, (0, 0), (0, ZF + H), -120, f"{ZF + H:.0f} frame top", horiz=False)
    dim(axF, (W, 0), (W, meta['Z_LP']), 160, f"{meta['Z_LP']:.0f} OUTPUT LP roller top", horiz=False)
    dim(axF, (0, 0), (0, meta['Z_LP']), -330, f"{meta['Z_LP']:.0f} INPUT LP kinematic plate", horiz=False)
    axF.text(meta["IN_LP"][0], 1560, "INPUT LP\n(E84, OHT/AGV)\nshutter + shuttle", ha="center", fontsize=7, color="purple")
    axF.text(meta["OUT_LP"][0], 1560, "OUTPUT LP\n(E84, OHT/AGV)\nshutter + 2-zone MDR", ha="center", fontsize=7, color="purple")
    axF.set_ylim(-250, ZF + H + 450)
    axF.set_xlim(-500, W + 350)
    axF.set_title("FRONT VIEW (operator side)", fontsize=9)

    axT = fig.add_axes([0.04, 0.63, 0.40, 0.33])
    no_ffu = ~np.all(np.abs(C[:, :3] - 0.92) < 0.03, axis=1)
    no_top = ~((CEN[:, 2] > ZF + H - 25) & (C[:, 3] < 0.4))
    ortho(axT, "top", mask=no_ffu & no_top)
    dim(axT, (0, D), (W, D), 120, f"{W:.0f}")
    dim(axT, (0, 0), (0, D), -120, f"{D:.0f}", horiz=False)
    rx, ry = meta["ROBOT"]
    axT.add_patch(Circle((rx, ry), meta["robot_reach"], fill=False, ls="--", lw=0.7, color="red"))
    axT.text(rx + 40, ry + 40, "CRX-20iA/L reach R1418", color="red", fontsize=7)
    axT.set_xlim(-300, W + 300)
    axT.set_ylim(meta["PORCH_Y"] - 150, D + 300)
    dim(axT, (W, meta["PORCH_Y"]), (W, 0), 150, f"{-meta['PORCH_Y']:.0f} ports protrude", horiz=False)
    axT.set_title("TOP VIEW (FFUs + top covers removed)", fontsize=9)

    axR = fig.add_axes([0.47, 0.20, 0.25, 0.52])
    ortho(axR, "right")
    dim(axR, (meta["PORCH_Y"], 0), (0, 0), -150, f"{-meta['PORCH_Y']:.0f}")
    dim(axR, (meta["PORCH_Y"], 0), (meta["PORCH_Y"], meta["Z_LP"]), -120, f"{meta['Z_LP']:.0f}", horiz=False)
    axR.text(meta["PORCH_Y"] + 20, 2150, "OHT hoist drops\nonto port here", fontsize=7, color="purple")
    axR.set_title("RIGHT VIEW (ports protrude to -Y)", fontsize=9)

    notes = fig.add_axes([0.74, 0.14, 0.24, 0.82])
    notes.axis("off")
    txt = (
        "STATIONS (Rev C)\n"
        " 1  INPUT LP protrudes 640 on a 2020 porch: shuttle\n"
        "    stage (SMC LEFS40, 590 stroke) kinematic plate\n"
        "    top = 900, pins E57, RFID E99, E84 PIO x2 (OHT\n"
        "    mast / AGV front). Stage carries the FOUP through\n"
        "    a shuttered tunnel to the pick point inside.\n"
        " 2  OUTPUT LP protrudes 640: MDR zone 2 (port,\n"
        "    stopper) + zone 1 (inside buffer), rollers 900,\n"
        "    shuttered tunnel, E84 PIO (OHT/AGV)\n"
        " 3  Cobot FANUC CRX-20iA/L + igus triflex R dress\n"
        "    pack, floor-anchored pedestal\n"
        " 4  EOAT: SCHUNK PGN-plus-P 125 flange hooks + cups\n"
        " 5  Refill drawers (left side): PE / ALU, 100 bags ea\n"
        " 6  Bag well + Z lift (V90 servo, braked)\n"
        " 7  BAG HEAD on 2nd servo axis: ALU openers, PE\n"
        "    openers, PE fold paddles + tuckers + hold-down,\n"
        "    gather clamp, vac/N2 nozzle, impulse jaws\n"
        "    (ROPEX RES-5010)\n"
        " 8  Label print&apply onto FOUP BACK-PLATE face\n"
        "    (Zebra ZE511 + tamp) + DataMan verifier\n"
        " 9  Roller-top lift (MDR) drives pack out @ 900\n"
        "10  Cabinet 800x600x300, S7-1200, PNOZmulti 2\n"
        "11  GEM gateway IPC: SECS/GEM HSMS to host (online)\n"
        "12  FFU 1175x575 + 575x575; roof fully closed\n"
        "13  Safety: 2 port shutters (BNS260), E-stops on\n"
        "    each port, door locks\n"
        "14  igus E2.1 cable carriers: shuttle, lift, head\n\n"
        "FRAME\n"
        f" 2020 profile, {sum(m['length_mm'] for m in meta['members'])/1000:.1f} m, {len(meta['members'])} pcs; bed doubled +\n"
        " 10 mm plate; 6 mm ESD PC guards; levelling feet\n"
        " (+-15 mm) set both load ports to 900 +-2\n\n"
        "NOTES\n"
        " - Purchased parts are envelopes: use vendor STEP.\n"
        " - Carrier envelope 426x355x338, 9 kg max.\n"
        " - Payload 9 + 3.5 kg < 20 kg (CRX-20iA/L).\n"
        " - ISO 12100 / 10218-2, SEMI S2/S8 before handover.\n"
    )
    notes.text(0, 1, txt, va="top", family="monospace", fontsize=7.2)
    pdf.savefig(fig)
    plt.close(fig)

    # ---------------- sheet 2: isometric
    fig = sheet("ISOMETRIC VIEWS (shaded)", 2, NS)
    ax1 = fig.add_axes([0.02, 0.13, 0.52, 0.85])
    ax1.imshow(plt.imread(os.path.join(OUT, "render_iso_front.png"))); ax1.axis("off")
    ax1.set_title("ISO FRONT-LEFT", fontsize=9)
    ax2 = fig.add_axes([0.52, 0.30, 0.46, 0.68])
    ax2.imshow(plt.imread(os.path.join(OUT, "render_iso_rear.png"))); ax2.axis("off")
    ax2.set_title("ISO REAR-RIGHT (service side)", fontsize=9)
    pdf.savefig(fig)
    plt.close(fig)

    # ---------------- sheet 3: frame only + cut list
    fig = sheet("FRAME 2020 PROFILE - VIEWS & CUT LIST", 3, NS)
    a = fig.add_axes([0.02, 0.40, 0.34, 0.56])
    a.imshow(plt.imread(os.path.join(OUT, "render_frame_iso.png"))); a.axis("off")
    a.set_title("FRAME ISO", fontsize=9)
    a = fig.add_axes([0.36, 0.45, 0.30, 0.50])
    draw(a, 0, 0, edge=True, mask=frame_mask)
    a.set_title("FRAME FRONT", fontsize=9)
    a = fig.add_axes([0.66, 0.45, 0.32, 0.50])
    draw(a, 0, 89.99, edge=True, mask=frame_mask)
    a.set_title("FRAME TOP", fontsize=9)
    rows = list(csv.reader(open(os.path.join(OUT, "cut_list.csv"))))
    t = fig.add_axes([0.03, 0.13, 0.55, 0.26])
    t.axis("off")
    body = [r[:2] + [r[2][:22]] for r in rows[1:] if len(r) >= 3]
    tbl = t.table(cellText=body, colLabels=["Length mm", "Qty", "Profile"], loc="upper left",
                  colWidths=[0.2, 0.1, 0.5])
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(7)
    t.text(0, -0.05, f"TOTAL {rows[-1][1]} m, {rows[-1][3]} members. Per-member positions: cut_list_detail.csv",
           fontsize=7, transform=t.transAxes)
    hw = fig.add_axes([0.60, 0.13, 0.38, 0.30])
    hw.axis("off")
    hw.text(0, 1, (
        "FRAME HARDWARE (per joint type)\n"
        " Corner joints: 2020 die-cast corner bracket +\n"
        "   2x M5x10 BHCS + 2x M5 drop-in/roll-in T-nut\n"
        " Butt joints (rings to posts): end-tap M5 + access\n"
        "   hole d7 or anchor connector\n"
        " Bed: add 2020 gusset plates 4x at each bed corner\n"
        " Panels: 6 mm PC in 2020 slot via panel gasket\n"
        "   (or 3 mm PC + panel holders)\n"
        " Grounding: star washers / grounding T-nut each\n"
        "   member; frame bonded to PE (SEMI S2 / IEC 60204)\n\n"
        "STIFFNESS NOTE\n"
        " 2020 is used for guarding, bed & fixtures only.\n"
        " Cobot reaction loads go to the floor through the\n"
        " separate steel pedestal. Keep bed spans <= 600 mm\n"
        " and add X-bracing to back/side bays if the fab\n"
        " requires seismic qualification (SEMI S2 sec.17)."), va="top", family="monospace", fontsize=7.2)
    pdf.savefig(fig)
    plt.close(fig)

    # ---------------- sheet 4: fab footprint & utilities
    fig = sheet("FAB FOOTPRINT, CLEARANCES & UTILITIES", 4, NS)
    a = fig.add_axes([0.05, 0.14, 0.55, 0.82])
    a.set_aspect("equal")
    a.add_patch(Rectangle((0, 0), W, D, fill=True, fc=(0.92, 0.94, 0.97), ec="k", lw=1.2))
    for p in meta["parts"]:
        if p["group"] in ("frame", "guard", "skin", "feet", "ffu", "foup"):
            continue
        x0, y0, _, x1, y1, _ = p["bbox"]
        a.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, lw=0.4, ec=p["color"][:3]))
    # service zones
    PY = meta["PORCH_Y"]
    a.add_patch(Rectangle((0, PY - 800), W, 800, fill=False, hatch="//", ec="tab:green", lw=0.6))
    a.text(W / 2, PY - 400, "AGV / OPERATOR ACCESS ZONE 800 in front of the ports", ha="center", fontsize=8, color="tab:green",
           bbox=dict(fc="white", ec="none"))
    for nm, cx in (("IN", meta["IN_LP"][0]), ("OUT", meta["OUT_LP"][0])):
        a.add_patch(Rectangle((cx - 300, meta["IN_LP"][1] - 260), 600, 520, fill=False, ls=":", ec="purple", lw=0.8))
    a.text(meta["IN_LP"][0], PY - 60, "OHT hoist column\n(both ports)", ha="center", va="top", fontsize=6.5, color="purple")
    a.text(meta["OUT_LP"][0], PY - 60, "OHT hoist column", ha="center", va="top", fontsize=6.5, color="purple")
    a.add_patch(Rectangle((0, D), W, 700, fill=False, hatch="\\\\", ec="tab:orange", lw=0.6))
    a.text(W / 2, D + 350, "SERVICE ZONE (cabinet & robot ctrl doors) 700", ha="center", fontsize=8,
           color="tab:orange", bbox=dict(fc="white", ec="none"))
    a.add_patch(Rectangle((-1000, 0), 1000, D, fill=False, hatch="..", ec="gray", lw=0.5))
    a.text(-500, D / 2, "LEFT: BAG REFILL DRAWERS pull-out 950\n+ operator 1000 clear", rotation=90, ha="center", va="center", fontsize=7.5)
    rx, ry = meta["ROBOT"]
    a.add_patch(Circle((rx, ry), meta["robot_reach"], fill=False, ls="--", color="red", lw=0.8))
    lx, ly = meta["IN_LP"]
    a.plot(lx, ly, "k+", ms=12)
    a.text(lx + 240, ly - 90, "INPUT LP (900)\nOHT drop / AGV\nE84, shuttle in", fontsize=7)
    a.plot(*meta["IN_PICK"], "kx", ms=10)
    a.text(meta["IN_PICK"][0] + 40, meta["IN_PICK"][1] + 30, "robot pick", fontsize=6.5)
    wx, wy = meta["WELL"]
    a.text(wx - 120, wy, "BAG WELL\n+ BAG HEAD", fontsize=7)
    ox_, oy_ = meta["OUT_LP"]
    a.plot(ox_, oy_, "k+", ms=12)
    a.text(ox_ - 560, oy_ - 60, "OUTPUT LP (900)\nMDR zone 2, E84", fontsize=7)
    a.text(meta["MAG_X"][0] + 20, meta["MAG_PE_Y"][0] - 60, "BAG MAGAZINES: PE (front) / ALU (rear)", fontsize=7)
    a.text(rx + 20, ry - 80, "ROBOT\npedestal\n4x M16 anchors", fontsize=7)
    # utility drops
    util = [("POWER 1ph 230VAC 32A / 3ph 400V (robot 1ph)", 150, D - 40),
            ("CDA 0.5-0.6 MPa, 1/2\"", 1300, D - 40),
            ("PN2 0.2 MPa, 1/4\"", 1450, D - 40),
            ("PCW not required", 1650, D - 120),
            ("Exhaust (vac pump) 1/2\"", 1600, D - 40),
            ("LAN: SECS/GEM HSMS host (E37), port 5000", 1050, D - 40)]
    for i, (s, x, y) in enumerate(util):
        a.plot(x, y, "s", color="tab:blue", ms=9)
        a.text(x, y, f"U{i + 1}", fontsize=6, color="white", ha="center", va="center", weight="bold")
        a.text(-780, -1000 - i * 0, "", fontsize=1)
    a.text(W + 60, D - 40, "\n".join(f"U{i + 1}  {u[0]}" for i, u in enumerate(util)), fontsize=6.5,
           color="tab:blue", va="top")
    dim(a, (0, PY - 800), (W, PY - 800), -120, f"{W:.0f}")
    dim(a, (0, 0), (0, D), -1080, f"{D:.0f}", horiz=False)
    dim(a, (0, PY), (0, 0), -350, f"{-PY:.0f}", horiz=False)
    a.set_xlim(-1150, W + 1100)
    a.set_ylim(PY - 1100, D + 900)
    a.axis("off")
    a.set_title(f"TOP - FOOTPRINT (frame {W:.0f} x {D:.0f}; overall incl. port porches approx {W + 14:.0f} x {D - PY + 50:.0f})", fontsize=9)
    n = fig.add_axes([0.62, 0.14, 0.36, 0.82])
    n.axis("off")
    n.text(0, 1, (
        "FAB INTERFACE DATA\n"
        f" Frame W x D x H        : {W:.0f} x {D:.0f} x {ZF + H:.0f} (+FFU 280)\n"
        " Overall height          : 2360 incl. FFU, 2620 incl. tower\n"
        " Est. machine mass       : ~650 kg (robot 41, pedestal 150)\n"
        " Floor load              : < 600 kg/m2 avg; pedestal\n"
        "                           point load verify w/ fab civil\n"
        " Load port height        : 900 floor->carrier surface,\n"
        "                           input AND output (SEMI E15.1)\n"
        " AMHS hand-off           : SEMI E84 parallel I/O, optical\n"
        "                           PIO (OHT mast, AGV front)\n"
        " OHT access              : ports 640 outside frame,\n"
        "                           open sky above each port\n"
        " Cleanliness             : ISO 14644-1 class 5 inside\n"
        "                           (2x FFU, H14/ULPA), +5..+10 Pa\n"
        " ESD                     : static-dissipative PC panels,\n"
        "                           ionizer bar over bag well (opt)\n"
        " Power                   : 230 VAC 1ph 50/60 Hz, 3.5 kVA\n"
        " CDA                     : 0.5-0.6 MPa, ~150 NL/min peak\n"
        " N2 (purge/backfill)     : 0.2 MPa, ~50 NL/cycle\n"
        " Vacuum                  : on-board pump/ejector\n"
        " Online control          : SECS/GEM (E30) over HSMS\n"
        "                           (E37), E87 carrier, E84 hand-off\n"
        " Cycle time target       : 60-90 s/carrier (40-60 UPH)\n\n"
        "PROCESS SEQUENCE (Rev C, two-layer pack)\n"
        " 1 E84 load to input LP (OHT/AGV) or manual\n"
        " 2 RFID read -> host ProceedWithCarrier (online)\n"
        "   shutter opens, shuttle carries FOUP inside\n"
        " 3 Robot: ALU bag -> head openers (outer)\n"
        " 4 Robot: PE bag -> inner openers inside ALU\n"
        " 5 Robot: carrier into PE bag, back plate to +Y\n"
        " 6 PE folded over carrier top (tuck + fold + press)\n"
        " 7 ALU gathered: vacuum <-> N2 x n, impulse seal\n"
        " 8 Label printed & tamped on BACK-PLATE face, verify\n"
        " 9 Lift to 900, push onto zone 1; shutter opens,\n"
        "   MDR conveys pack out to the port stopper\n"
        "10 E84 unload to AGV or manual pick; report to host\n"), va="top", family="monospace", fontsize=7.3)
    pdf.savefig(fig)
    plt.close(fig)

    # ---------------- sheet 5: two-layer packing storyboard (section through the bag well)
    fig = sheet("PACKING: PE FOLD + ALU SEAL + BACK-PLATE LABEL", 5, NS)
    steps = ["1 ALU bag held open\nby head cups (outer)", "2 PE bag hung inside\n(inner openers)",
             "3 FOUP lowered into PE\n(back plate -> +Y)", "4 PE tucked + folded\nover top, pressed",
             "5 ALU gathered, vac/N2,\nimpulse sealed", "6 Label on BACK PLATE\nface, then push out"]
    for k, title in enumerate(steps):
        ax = fig.add_axes([0.03 + (k % 3) * 0.32, 0.56 - (k // 3) * 0.42, 0.29, 0.38])
        ax.set_xlim(-450, 450); ax.set_ylim(-80, 1180); ax.set_aspect("equal"); ax.axis("off")
        ax.set_title(title, fontsize=8.5)
        ax.add_patch(Rectangle((-270, 0), 540, 430, fill=False, ec="0.4", lw=1.2))          # well
        ax.plot([-330, 330], [1120 if k == 5 else 700] * 2, color="0.6", lw=3)
        ax.text(-330, (1120 if k == 5 else 700) + 20, "bag head" + (" (raised)" if k == 5 else ""), fontsize=6)
        lift = 120 if k >= 4 else 60
        if k == 5:
            lift = 470
        if k >= 2:
            ax.add_patch(Rectangle((-178, lift), 356, 338, fc="0.35", ec="k"))                 # FOUP (side view)
            ax.add_patch(Rectangle((178, lift + 20), 8, 280, fc="#d9822b"))                    # back plate (+Y)
            ax.text(0, lift + 160, "FOUP", color="w", ha="center", fontsize=7)
        alu_top = 690 if k < 4 else lift + 338 + 230
        if k <= 3:
            ax.plot([-230, -230, 230, 230], [alu_top, 20, 20, alu_top], color="#8a8fa0", lw=2.5)
            for sx in (-1, 1):
                ax.plot(sx * 240, alu_top, "o", color="tab:blue", ms=6)
        else:
            ax.plot([-200, -200, 200, 200, 0, -200], [lift + 338 + 120, lift - 10, lift - 10, lift + 338 + 120,
                    alu_top, lift + 338 + 120], color="#8a8fa0", lw=2.5)
            ax.add_patch(Rectangle((-60, alu_top - 140), 120, 18, fc="red"))
            ax.text(70, alu_top - 140, "seal", fontsize=6.5, color="red")
        if k >= 1:
            pe_top = 520 if k < 3 else lift + 338
            if k < 3:
                ax.plot([-195, -195, 195, 195], [pe_top, 35 if k < 2 else lift - 4, 35 if k < 2 else lift - 4,
                        pe_top], color="#3aa0d8", lw=1.8)
                for sx in (-1, 1):
                    ax.plot(sx * 205, pe_top, ">" if sx < 0 else "<", color="tab:cyan", ms=6)
            else:
                ax.plot([-185, -185, 185, 185], [pe_top + 10, lift - 4, lift - 4, pe_top + 10], color="#3aa0d8", lw=1.8)
                ax.plot([-185, 30], [pe_top + 10, pe_top + 18], color="#3aa0d8", lw=1.8)
                ax.plot([185, -30], [pe_top + 10, pe_top + 22], color="#3aa0d8", lw=1.8)
                if k == 3:
                    ax.annotate("", (0, pe_top + 30), (0, pe_top + 160), arrowprops=dict(arrowstyle="->"))
                    ax.text(10, pe_top + 120, "hold-down", fontsize=6.5)
        if k == 5:
            ax.add_patch(Rectangle((200, lift + 120), 16, 100, fc="gold", ec="k"))
            ax.annotate("label tamp", (218, lift + 170), (330, lift + 260), fontsize=6.5,
                        arrowprops=dict(arrowstyle="->"))
        ax.text(-390, -60, "front / door (-Y)", fontsize=6)
        ax.text(390, -60, "back plate (+Y)", fontsize=6, ha="right")
    pdf.savefig(fig)
    plt.close(fig)
    # ---------------- sheet 6: moving axes, cable carriers, conveyors
    fig = sheet("MOVING AXES, CABLE CARRIERS, CONVEYORS & SEALER", 6, NS)
    for k, (nm, ttl) in enumerate((("in_port", "INPUT PORT: porch, shuttle LEFS40, shutter, E2.1 chain (side-lying)"),
                                   ("out_conv", "OUTPUT: MDR zone 1 (inside) + zone 2 (port), PolyVee, stopper"),
                                   ("well_head", "WELL LIFT + BAG HEAD: vertical E2.1 chains, impulse sealer jaws"),
                                   ("robot", "CRX-20iA/L with igus triflex R dress pack"))):
        ax = fig.add_axes([0.01 + (k % 2) * 0.32, 0.52 - (k // 2) * 0.40, 0.31, 0.44])
        ax.imshow(plt.imread(os.path.join(OUT, f"render_close_{nm}.png"))); ax.axis("off")
        ax.set_title(ttl, fontsize=7.5)
    t = fig.add_axes([0.655, 0.13, 0.335, 0.83]); t.axis("off")
    ax_rows = [
        ("Axis", "Drive", "Stroke", "Cable carrier"),
        ("Input shuttle Y", "SMC LEFS40 + JXCP1 PN", "590", "E2.15 40x38 R38"),
        ("Input shutter Z", "SMC MY1H25 rodless", "440", "- (hose loop)"),
        ("Output shutter Z", "SMC MY1H25 rodless", "440", "- (hose loop)"),
        ("Well lift Z", "V90 + 1FL6044 brake", "460", "E2.15 40x35 R35"),
        ("Bag head Z", "V90 + 1FL6044 brake", "560", "E2.15 50x35 R35"),
        ("Out zone 1 Y", "Interroll EC5000 MDR", "680", "-"),
        ("Out zone 2 Y", "Interroll EC5000 MDR", "620", "-"),
        ("Sealer jaws Y", "4x SMC CQ2B32", "60+60", "-"),
        ("Robot J1-J6", "FANUC CRX-20iA/L", "R1418", "triflex R TRCF.65"),
    ]
    for i, r in enumerate(ax_rows):
        for j, (v, x) in enumerate(zip(r, (0, 0.30, 0.68, 0.78))):
            t.text(x, 0.99 - i * 0.03, v, fontsize=6.6, family="monospace", weight="bold" if i == 0 else "normal", va="top")
    for i, c in enumerate(meta["moving_axes"]):
        t.text(0, 0.65 - i * 0.025, f"{c['name'][:44]:44s} L~{c['length']} R{c['bend_radius']}", fontsize=6,
               family="monospace", va="top")
    t.text(0, 0.52, (
        "CABLE CARRIER RULES\n"
        " - igus E2.1 (E2.15) opening, fill <= 60 %, cables\n"
        "   chainflex CF (servo CF270, bus CFBUS, sensor CF10)\n"
        " - Fixed end on the frame, moving end on carriage;\n"
        "   length = pi*R + stroke/2*2 + 2 pitches\n"
        " - Vertical hanging chains: no guide trough needed\n"
        "   (stroke < 1 m); horizontal shuttle chain lies on\n"
        "   its side in a 3 mm Al tray under the stage\n"
        " - Strain relief both ends (igus chainfix)\n"
        " - Cleanroom: igus E6 / igus CR-grade available for\n"
        "   ISO 1 if the fab requires, same envelope\n\n"
        "CONVEYORS\n"
        " - Rollers dia 50, pitch 75, top 900; PolyVee belts\n"
        "   link each idler to the zone MDR (1 MDR per zone)\n"
        " - Zone logic (ZPA, DriveControl 20): zone 1 buffers\n"
        "   one pack while zone 2 waits for E84 unload\n\n"
        "SEALER (ROPEX RES-5010)\n"
        " - Heat band 640 x 5 mm, PTFE tape on the front jaw,\n"
        "   silicone counter pad on the rear jaw\n"
        " - Jaws close 60 + 60 mm on guide rods, cooling air\n"
        "   manifold; thermocouple feedback\n\n"
        "PORT SHUTTERS\n"
        " - ESD PC door, guided MY1H, brush edge, BNS260 coded\n"
        "   magnet switch -> PNOZ: robot may enter the port zone\n"
        "   only while the shutter is closed (no light curtain)\n"), va="top", family="monospace", fontsize=6.4)
    pdf.savefig(fig)
    plt.close(fig)
    # ---------------- sheet 7: vacuum / CDA / N2 piping, octopus bag gripper, materials
    fig = sheet("VACUUM, CDA & N2 PIPING - OCTOPUS BAG GRIPPER - MATERIALS", 7, NS)
    for k, (nm, ttl) in enumerate((("eoat", "OCTOPUS BAG GRIPPER: 8 bellows cups on Loc-Line ESD arms, 2 vacuum zones"),
                                   ("head_detail", "BAG HEAD: 4+4 mouth tentacle cups, snorkel, seal jaws"),
                                   ("drawers", "REFILL DRAWERS: PE (front) / ALU (rear), aisle between"))):
        ax = fig.add_axes([0.01 + k * 0.215, 0.60, 0.21, 0.37])
        ax.imshow(plt.imread(os.path.join(OUT, f"render_close_{nm}.png"))); ax.axis("off")
        ax.set_title(ttl, fontsize=6.5)
    # pneumatic / vacuum one-line schematic
    a = fig.add_axes([0.01, 0.13, 0.63, 0.46]); a.set_xlim(0, 100); a.set_ylim(0, 60); a.axis("off")
    def bx(x, y, w, h, t, c):
        a.add_patch(Rectangle((x, y), w, h, fc=c, ec="k", lw=0.6)); a.text(x + w / 2, y + h / 2, t, ha="center", va="center", fontsize=5.2)
    def ln(pts, c, ls="-"):
        a.plot([p[0] for p in pts], [p[1] for p in pts], color=c, lw=1.3, ls=ls)
    CB, VC, NC = "#2a6fdb", "#9aa700", "#18a058"
    bx(1, 44, 10, 8, "FAB CDA\n0.5-0.6 MPa", "#e6efff"); bx(14, 44, 12, 8, "VHS40 lock-out\nball valve", "#e6efff")
    bx(29, 44, 13, 8, "AC40 FRL +\nAFM 0.01um\nmist sep.", "#e6efff"); bx(45, 44, 11, 8, "VP546 soft-\nstart / dump\n(-K11 safe)", "#ffe8e8")
    bx(59, 44, 12, 8, "ISE20\nCDA_PressOK", "#fff0e0"); ln([(11, 48), (14, 48)], CB); ln([(26, 48), (29, 48)], CB)
    ln([(42, 48), (45, 48)], CB); ln([(56, 48), (59, 48)], CB); ln([(71, 48), (74, 48)], CB)
    bx(74, 40, 24, 16, "SY3000 valve island\nEX260-SPN1 (32 sol)\nopeners, tuckers, fold,\nhold-down, clamp, jaws,\nshutters, stopper, snorkel", "#e6efff")
    bx(74, 24, 24, 12, "EOAT ejectors\nSchmalz SCPSi x2 (IO-Link)\nzone A 4 cups / zone B 4\n(via triflex R)", "#f4f8d0")
    ln([(66, 44), (66, 30), (74, 30)], CB)
    bx(74, 8, 24, 12, "SNORKEL: Piab P6010\nmultistage ejector\n-> bag -70 kPa, ZSE20B\nexhaust -> AMC -> fab", "#f4f8d0")
    ln([(64, 44), (64, 14), (74, 14)], CB)
    bx(1, 22, 10, 8, "FAB N2\n0.2 MPa", "#e2f6ea"); bx(14, 22, 13, 8, "SUS316L EP\nPOU filter 3 nm\n+ IR regulator", "#e2f6ea")
    bx(30, 22, 12, 8, "PFMB7201\nN2_FlowOK", "#fff0e0"); bx(45, 22, 13, 8, "SMC VX N2 valve\n+ check valve", "#e2f6ea")
    ln([(11, 26), (14, 26)], NC); ln([(27, 26), (30, 26)], NC); ln([(42, 26), (45, 26)], NC); ln([(58, 26), (62, 26), (62, 12), (74, 12)], NC)
    bx(1, 4, 14, 10, "HOUSE PV (option)\n-80 kPa, SMC VXS\n+ ZSE20B", "#f4f8d0"); ln([(15, 9), (60, 9), (60, 10), (74, 10)], VC, "--")
    a.text(1, 58, "PNEUMATIC / VACUUM / N2 ONE-LINE (blue CDA, green N2, yellow-green vacuum)", fontsize=7, weight="bold")
    a.text(17, 1.5, "Cups fail-safe: each cup with a flow-restrictor valve (Schmalz SVK) so a cup off the bag does not kill the zone; "
           "SCPSi air-saving + blow-off pulse to release.", fontsize=5.2)
    t = fig.add_axes([0.655, 0.13, 0.335, 0.84]); t.axis("off")
    rows = [f"{p['name'][:26]:26s} {p['medium']:4s} OD{p['od_mm']:>3d} {p['length_m']:5.2f} m" for p in meta["pipes"]]
    t.text(0, 1, "PIPE RUNS (from CAD)\n" + "\n".join(rows), va="top", family="monospace", fontsize=5.6)
    t.text(0, 0.80, (
        "MATERIALS\n"
        " Octopus hub    : Al 6061-T6, hard anodized black (ESD-\n"
        "                  safe), M5 radial ports per arm\n"
        " Arms (8x)      : Loc-Line 1/4in ESD-safe acetal ball-and-\n"
        "                  socket hose, set at commissioning, lock\n"
        "                  collar; or SUS304 gooseneck for ISO 4\n"
        " Cups (8x EOAT) : 1.5-fold bellows D30, polyurethane /\n"
        "                  silicone-free (no Si transfer to bags),\n"
        "                  e.g. Schmalz SPB1 / Piab BX, flow valve\n"
        " Cups (8x head) : bellows D25 same family, on short arms\n"
        " Vacuum tube    : SMC TAU antistatic PU 4/2.5 (cups),\n"
        "                  6/4 manifold, 10/6.5 snorkel\n"
        " CDA tube       : SMC TU polyurethane 6/4, 8/5, 12/8;\n"
        "                  KQ2 one-touch (clean series 10-)\n"
        " CDA main drop  : SUS304 1/2in to lock-out valve\n"
        " N2 fixed       : SUS316L EP 1/4in orbital weld, VCR\n"
        " N2 moving      : PFA 1/4in in the E2 chain\n"
        " Snorkel        : SUS316L EP flattened 25x6, electro-\n"
        "                  polished, 10 um sintered 316L tip\n"
        " Exhaust        : PU 10/6.5 -> SMC AMC cleaner -> duct\n\n"
        "BAG SPEC (suggested)\n"
        " PE inner  : 840 x 760 flat, LDPE 80 um, antistatic,\n"
        "             cleanroom-made, double-bagged in 50s\n"
        " ALU outer : 880 x 820 flat, PET12/AL9/PE100 MBB,\n"
        "             WVTR < 0.005 g/m2/day, seal 180-200 C\n"
        " Drawer capacity ~100 bags each (~2 h at 50 UPH)\n"),
        va="top", family="monospace", fontsize=5.8)
    pdf.savefig(fig)
    plt.close(fig)

    # ---------------- sheet 8: sensor map
    fig = sheet("SENSOR MAP - EVERY STATION", 8, NS)
    a = fig.add_axes([0.02, 0.13, 0.52, 0.84])
    ortho(a, "top", mask=no_ffu & no_top)
    for sn in meta["sensors"]:
        a.plot(sn["x"], sn["y"], "o", ms=7, mfc="#ff7300", mec="k", mew=0.4)
        a.text(sn["x"], sn["y"], str(sn["no"]), fontsize=4.2, ha="center", va="center", color="w", weight="bold")
    a.set_xlim(-200, W + 120); a.set_ylim(meta["PORCH_Y"] - 120, D + 80)
    a.set_title("TOP VIEW - sensor positions (numbers = table)", fontsize=8)
    t = fig.add_axes([0.55, 0.13, 0.44, 0.84]); t.axis("off")
    lines = [f"{sn['no']:>2d} {sn['area'][:8]:8s} {sn['tag'][:24]:24s} {sn['part'][:46]}" for sn in meta["sensors"]]
    half = (len(lines) + 1) // 2
    t.text(0, 1, "No AREA     TAG                      PART\n" + "\n".join(lines), va="top", family="monospace", fontsize=4.9)
    pdf.savefig(fig)
    plt.close(fig)

    # ---------------- sheet 9: how the sealed pack leaves the well
    fig = sheet("EXIT FROM WELL: ROLLER LIFT > ZONE 1 > SHUTTER > ZONE 2", 9, NS)
    WY = meta["WELL"][1]; Z1 = meta["OUT_Z1_Y"]; Z2 = meta["OUT_Y"]
    frames = [("1  Seal done. Head Z goes UP +560:\n   every opener / jaw clears the pack", 495, 1760, False, None),
              ("2  Lift rises 480 -> 900. Deck rollers\n   now flush with zone 1 rollers (900)", 900, 1760, False, None),
              ("3  Deck MDR + zone 1 MDR run -Y: pack\n   rolls over the bridge onto zone 1", 900, 1760, False, (Z1[0] + 380, 0)),
              ("4  Shutter opens, zone 1 + 2 carry the\n   pack out to the port stopper (E84)", 495, 1200, True, (Z2[0] + 200, 1))]
    for k, (ttl, lz_, hz_, sh_open, pack) in enumerate(frames):
        ax = fig.add_axes([0.02 + (k % 2) * 0.49, 0.55 - (k // 2) * 0.41, 0.47, 0.39])
        ax.set_xlim(-750, 1650); ax.set_ylim(300, 2150); ax.set_aspect("equal"); ax.axis("off")
        ax.set_title(ttl, fontsize=7.5, loc="left")
        ax.add_patch(Rectangle((-10, 0), 20, 2100, fc="#ccc"))            # frame front plane Y=0
        ax.add_patch(Rectangle((WY - 260, 380), 520, 430, fc="none", ec="k", lw=0.8))   # well box
        ax.plot([WY - 260, WY + 260], [810, 810], "k", lw=0.5)
        ax.add_patch(Rectangle((Z1[0], 875), Z1[1] - Z1[0], 25, fc="#bbb", ec="k", lw=0.5)); ax.text((Z1[0] + Z1[1]) / 2, 840, "zone 1", ha="center", fontsize=6)
        ax.add_patch(Rectangle((Z2[0], 875), Z2[1] - Z2[0], 25, fc="#bbb", ec="k", lw=0.5)); ax.text((Z2[0] + Z2[1]) / 2, 840, "zone 2 (port)", ha="center", fontsize=6)
        ax.add_patch(Rectangle((Z2[0] - 15, 860), 15, 70, fc="#2a6fdb"))
        ax.add_patch(Rectangle((-5, 860 if not sh_open else 1290), 10, 440, fc="#9cc", ec="k", lw=0.5))
        ax.text(15, 1330 if not sh_open else 1760, "shutter " + ("OPEN" if sh_open else "closed"), fontsize=6)
        ax.add_patch(Rectangle((WY - 225, lz_ - 45), 450, 50, fc="#888", ec="k", lw=0.5))       # roller deck
        for yy in range(-160, 161, 80):
            ax.add_patch(Circle((WY + yy, lz_ - 10), 25, fc="#1a5a99" if yy == 0 else "#ccc", ec="k", lw=0.4))
        ax.add_patch(Rectangle((WY - 330, hz_ - 345), 660, 420, fc="none", ec="#d33", lw=0.8, ls="--"))
        ax.text(WY + 340, hz_, "bag head", fontsize=6, color="#d33")
        if pack is None:
            px = WY
        else:
            px = pack[0] + 180
        pz = (lz_ + 15) if pack is None else 900
        ax.add_patch(Rectangle((px - 200, pz), 400, 400, fc="#c9c9d1", ec="k", lw=0.8))
        ax.text(px, pz + 200, "sealed\npack", ha="center", va="center", fontsize=6)
        ax.annotate("", xy=(px - 260, pz + 200), xytext=(px - 205, pz + 200), arrowprops=dict(arrowstyle="->", color="g", lw=1.2)) if pack else None
        ax.text(-700, 2050, "-Y  (port / OHT side)", fontsize=6); ax.text(1300, 2050, "+Y (label side)", fontsize=6)
    pdf.savefig(fig)
    plt.close(fig)
print("pdf:", pdf_path)

# ---------------------------------------------------------------- DXF
doc = ezdxf.new("R2010", setup=True)
doc.units = ezdxf.units.MM
msp = doc.modelspace()
for lay, col in (("FRAME_2020", 8), ("EQUIPMENT", 5), ("ROBOT_REACH", 1), ("SERVICE_ZONE", 3), ("TEXT", 7),
                 ("FOOTPRINT", 7)):
    doc.layers.add(lay, color=col)


def rect(x0, y0, x1, y1, layer, ox=0, oy=0):
    msp.add_lwpolyline([(x0 + ox, y0 + oy), (x1 + ox, y0 + oy), (x1 + ox, y1 + oy), (x0 + ox, y1 + oy)],
                       close=True, dxfattribs={"layer": layer})


views = {"TOP": (0, 0, 0, 1), "FRONT": (0, -2900, 0, 2), "RIGHT": (2600, -2900, 1, 2)}
for vname, (ox, oy, ia, ib) in views.items():
    msp.add_text(f"{vname} VIEW", dxfattribs={"layer": "TEXT", "height": 40}).set_placement(
        (ox, oy + (D + 150 if vname == "TOP" else ZF + H + 450)))
    for p in meta["parts"]:
        b = p["bbox"]
        lo, hi = b[:3], b[3:]
        layer = "FRAME_2020" if p["group"] == "frame" else "EQUIPMENT"
        if p["group"] in ("guard", "skin"):
            continue
        rect(lo[ia], lo[ib], hi[ia], hi[ib], layer, ox, oy)
rx, ry = meta["ROBOT"]
msp.add_circle((rx, ry), meta["robot_reach"], dxfattribs={"layer": "ROBOT_REACH"})
rect(0, meta["PORCH_Y"] - 800, W, meta["PORCH_Y"], "SERVICE_ZONE")
rect(0, D, W, D + 700, "SERVICE_ZONE")
rect(0, 0, W, D, "FOOTPRINT")
msp.add_text(f"{DWG_NO} REV {REV} - AUTO FOUP PACKER - units mm", dxfattribs={"layer": "TEXT", "height": 50}
             ).set_placement((0, -1100))
doc.saveas(os.path.join(OUT, "FOUP_Packer_layout.dxf"))
print("dxf done")
