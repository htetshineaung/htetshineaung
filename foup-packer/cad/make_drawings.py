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
REV = "B"
DATE = datetime.date.today().isoformat()

# ---------------------------------------------------------------- load mesh
scene = trimesh.load(os.path.join(OUT, "foup_packer_assembly.glb"))
tris, cols = [], []
for m in scene.dump():
    v = np.asarray(m.vertices)
    v = np.c_[v[:, 0], -v[:, 2], v[:, 1]]        # glTF Y-up -> CAD Z-up
    f = np.asarray(m.faces)
    c = np.array(m.visual.material.baseColorFactor, dtype=float) / 255.0
    c[:3] = np.where(c[:3] <= 0.0031308, 12.92 * c[:3], 1.055 * c[:3] ** (1 / 2.4) - 0.055)  # linear->sRGB
    tris.append(v[f])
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
NS = 5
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
    axF.text(meta["IN_LP"][0], 1560, "INPUT LP\n(E84, OHT/AGV)", ha="center", fontsize=7, color="purple")
    axF.text(meta["OUT_LP"][0], 1560, "OUTPUT LP\n(E84, AGV)", ha="center", fontsize=7, color="purple")
    axF.set_ylim(-250, ZF + H + 450)
    axF.set_xlim(-500, W + 350)
    axF.set_title("FRONT VIEW (operator side)", fontsize=9)

    axT = fig.add_axes([0.04, 0.63, 0.40, 0.33])
    no_ffu = ~np.all(np.abs(C[:, :3] - 0.92) < 0.03, axis=1)
    ortho(axT, "top", mask=no_ffu)
    dim(axT, (0, D), (W, D), 120, f"{W:.0f}")
    dim(axT, (0, 0), (0, D), -120, f"{D:.0f}", horiz=False)
    rx, ry = meta["ROBOT"]
    axT.add_patch(Circle((rx, ry), meta["robot_reach"], fill=False, ls="--", lw=0.7, color="red"))
    axT.text(rx + 40, ry + 40, "CRX-20iA/L reach R1418", color="red", fontsize=7)
    axT.set_xlim(-300, W + 300)
    axT.set_ylim(-250, D + 300)
    axT.set_title("TOP VIEW (FFUs removed for clarity)", fontsize=9)

    axR = fig.add_axes([0.47, 0.20, 0.25, 0.52])
    ortho(axR, "right")
    axR.set_title("RIGHT VIEW", fontsize=9)

    notes = fig.add_axes([0.74, 0.14, 0.24, 0.82])
    notes.axis("off")
    txt = (
        "STATIONS (Rev B)\n"
        " 1  INPUT load port: kinematic plate top = 900 above\n"
        "    floor, 3 pins (SEMI E57), RFID (E99), placement\n"
        "    sensors, E84 optical PIO x2 (OHT top / AGV front)\n"
        " 2  OUTPUT load port: MDR roller port, roller top =\n"
        "    900, stopper, E84 PIO (AGV), presence sensors\n"
        " 3  Cobot FANUC CRX-20iA/L on floor-anchored pedestal\n"
        " 4  EOAT: SCHUNK PGN-plus-P 125 flange hooks + cups\n"
        " 5  File magazines: PE inner bags / ALU outer bags\n"
        " 6  Bag well + Z lift (V90 servo, braked)\n"
        " 7  BAG HEAD on 2nd servo axis: ALU openers, PE\n"
        "    openers, PE fold paddles + tuckers + hold-down,\n"
        "    gather clamp, vac/N2 nozzle, impulse jaws\n"
        "    (ROPEX RES-5010)\n"
        " 8  Label print&apply onto FOUP BACK-PLATE face\n"
        "    (Zebra ZE511 + tamp) + DataMan verifier\n"
        " 9  Pusher (SMC CY3B rodless) -> output LP @ 900\n"
        "10  Cabinet 800x600x300, S7-1200, PNOZmulti 2\n"
        "11  GEM gateway IPC: SECS/GEM HSMS to host (online)\n"
        "12  FFU 1175x575 + 575x575; open OHT port above #1\n"
        "13  Safety: 2 light curtains, E-stops, door locks\n\n"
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
    a.add_patch(Rectangle((0, -800), W, 800, fill=False, hatch="//", ec="tab:green", lw=0.6))
    a.text(W / 2, -400, "AMHS / AGV / OPERATOR ACCESS ZONE 800 (both load ports)", ha="center", fontsize=8, color="tab:green",
           bbox=dict(fc="white", ec="none"))
    a.add_patch(Rectangle((0, D), W, 700, fill=False, hatch="\\\\", ec="tab:orange", lw=0.6))
    a.text(W / 2, D + 350, "SERVICE ZONE (cabinet & robot ctrl doors) 700", ha="center", fontsize=8,
           color="tab:orange", bbox=dict(fc="white", ec="none"))
    a.add_patch(Rectangle((-500, 0), 500, D, fill=False, hatch="..", ec="gray", lw=0.5))
    a.text(-250, D / 2, "SIDE ACCESS 500", rotation=90, ha="center", va="center", fontsize=8)
    rx, ry = meta["ROBOT"]
    a.add_patch(Circle((rx, ry), meta["robot_reach"], fill=False, ls="--", color="red", lw=0.8))
    lx, ly = meta["IN_LP"]
    a.plot(lx, ly, "k+", ms=12)
    a.text(lx + 30, ly - 90, "INPUT LP (900)\nkinematic centre\nOHT drop / AGV\nE84", fontsize=7)
    wx, wy = meta["WELL"]
    a.text(wx - 120, wy, "BAG WELL\n+ BAG HEAD", fontsize=7)
    ox_, oy_ = meta["OUT_LP"]
    a.plot(ox_, oy_, "k+", ms=12)
    a.text(ox_ - 200, oy_ - 120, "OUTPUT LP (900)\nroller, E84 AGV", fontsize=7)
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
    dim(a, (0, -800), (W, -800), -120, f"{W:.0f}")
    dim(a, (0, 0), (0, D), -650, f"{D:.0f}", horiz=False)
    a.set_xlim(-800, W + 1100)
    a.set_ylim(-1100, D + 900)
    a.axis("off")
    a.set_title(f"TOP - FOOTPRINT (frame {W:.0f} x {D:.0f}; overall incl. HMI, curtains & PIO approx {W + 14:.0f} x {D + 105:.0f})", fontsize=9)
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
        "                           PIO (OHT top, AGV front)\n"
        " OHT access              : open top above input LP\n"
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
        "PROCESS SEQUENCE (Rev B, two-layer pack)\n"
        " 1 E84 load to input LP (OHT/AGV) or manual\n"
        " 2 RFID read -> host ProceedWithCarrier (online)\n"
        " 3 Robot: ALU bag -> head openers (outer)\n"
        " 4 Robot: PE bag -> inner openers inside ALU\n"
        " 5 Robot: carrier into PE bag, back plate to +Y\n"
        " 6 PE folded over carrier top (tuck + fold + press)\n"
        " 7 ALU gathered: vacuum <-> N2 x n, impulse seal\n"
        " 8 Label printed & tamped on BACK-PLATE face, verify\n"
        " 9 Lift to 900, push onto output LP rollers\n"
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
rect(0, -800, W, 0, "SERVICE_ZONE")
rect(0, D, W, D + 700, "SERVICE_ZONE")
rect(0, 0, W, D, "FOOTPRINT")
msp.add_text(f"{DWG_NO} REV {REV} - AUTO FOUP PACKER - units mm", dxfattribs={"layer": "TEXT", "height": 50}
             ).set_placement((0, -1100))
doc.saveas(os.path.join(OUT, "FOUP_Packer_layout.dxf"))
print("dxf done")
