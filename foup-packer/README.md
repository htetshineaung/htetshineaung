# Auto FOUP packer: design package (Rev C, concept)

A robot cell that takes a 300 mm FOUP from an **input load port**, packs it in **two layers**
(inner PE bag folded over the carrier, then an outer aluminium moisture-barrier bag that is evacuated,
N₂-purged and impulse-sealed), **prints a label and sticks it on the bag over the FOUP back plate**,
and hands the pack out on an **output load port**. Rev C adds protruding ports with shutters, cable chains on every moving axis,
an octopus vacuum gripper, two refill drawers, full piping and sensor maps, and a roller-top lift that drives the pack out of the well.
Both load ports have their carrier surface at **900 mm above the floor** and talk **SEMI E84** to OHT / AGV.
The cell is **online controllable** from the fab host through **SECS/GEM (E30) over HSMS (E37)**.

The body is **20×20 mm aluminium profile**. Every motion part is a **catalogue product** (cobot, gripper,
linear modules, servos, cylinders, MDR rollers). The only custom parts are plates, gripper fingers and brackets.

![iso](cad/out/render_iso_front.png)

| | |
|---|---|
| Frame (W×D×H) | 2000 × 1600 × 2000 mm (+280 FFU) + 640 mm port porches · 108 profile members, 95.3 m of 2020 |
| Carrier envelope | 426 × 355 × 338 mm, ≤ 9 kg loaded (25 × 300 mm wafers) |
| Input load port | 900 mm, protrudes 640 mm, 3-pin kinematic plate (SEMI E57) on a shuttle, RFID (E99), E84 PIO for OHT |
| Output load port | 900 mm, protrudes 640 mm, MDR roller zone 2 fed through a shutter from zone 1, E84 PIO |
| Packing | PE inner bag → fold → ALU outer bag → vacuum / N₂ purge × n → impulse seal → label on back plate → verify |
| Robot | FANUC CRX-20iA/L, 20 kg / 1418 mm, on its own floor-anchored steel pedestal |
| Target cycle | 80–100 s per carrier (≈ 36–45 per hour) |
| Control | Siemens S7-1200 (CPU 1215C) + ET 200SP with IO-Link master, 2 × V90 PN, SMC JXCP1, EX260 valve island, Pilz PNOZmulti 2 |
| Online | SECS/GEM gateway IPC (HSMS passive, port 5000), E87-style carrier ID verification, 21 collection events, 32 alarms |
| HMI | Siemens Unified Comfort 7″ or a panel PC. `hmi/index.html` is a live simulator in the style of the OHT simulator |

---

## 1. Files

| Folder | File | What it is |
|---|---|---|
| `cad/` | `foup_packer_cad.py` | Parametric CadQuery model (449 parts). Change the parameters at the top and re-run. |
| `cad/out/` | `foup_packer_assembly.step` | Coloured STEP assembly (449 bodies). Open in SolidWorks, Fusion 360, Inventor, NX or FreeCAD. |
| | `frame_only.step` | The 2020 frame only, for the profile supplier |
| | `foup_packer_assembly.stl` / `.glb` | Mesh for viewers, VR, fab-layout tools |
| | `FOUP_Packer_Drawings_A3.pdf` | 9 sheets: GA 3-view, isometric + close-ups, frame + cut list, fab footprint / OHT / access zones, packing storyboard, moving axes + chains, piping + materials, sensor map, exit storyboard |
| | `FOUP_Packer_layout.dxf` | 2D top/front/side outlines by layer, 1:1 mm (drop it into the fab AutoCAD layout) |
| | `cut_list.csv`, `cut_list_detail.csv` | Profile cut list and the position of every member |
| | `parts.json`, `render_*.png`, `render_close_*.png` | Station coordinates, axes, sensors, pipes; renders incl. close-ups of ports, EOAT, drawers, well |
| `electrical/` | `FOUP_Packer_Electrical_A3.pdf` | 19 sheets: power, 24 V, safety (shutter switches, drawer locks, port E-stops, 2 STO), network, I/O per module incl. E84, ET 200SP / IO-Link, cabinet |
| | `io_map.csv` | 196 wired/PROFINET/IO-Link I/O + 22 robot signals: address, tag, terminal, wire no., device |
| | `plc_tags_TIA.csv` | PLC tag table for TIA Portal |
| `plc/` | `AFP_Types_and_Blocks.scl` | Recipe UDT, `FB_Cylinder`, `FB_ZLift`, `FB_Robot`, `FB_E84Port`, **`FB_Shuttle`, `FB_OutTransfer`, `FB_Drawer`** |
| | `AFP_Host.scl` | `DB_HOST` (DB100, fixed offsets for the gateway) + `FC_PushEvent` |
| | `AFP_Main.scl` | `DB_HMI`, `FB_PackerSeq` (Rev C step chain incl. shuttle, drawers, roller-lift exit), OB1 |
| | `alarms.csv` | Alarm bits / ALIDs, texts and operator actions |
| | `robot_FANUC_CRX_jobs.md` | Robot jobs (octopus bag picks across the aisle, shuttle pick), PROFINET signal map, DCS |
| `online/` | `afp_gem_gateway.py` | SECS/GEM equipment (secsgem): SVs, DVs, CEs, alarms, remote commands, ZPL label to the printer |
| | `afp_plc_link.py` | DB100 link over S7 PUT/GET (python-snap7) + `SimPLC` simulator |
| | `host_test.py` | End-to-end test: a host goes online, starts, proceeds / cancels carriers, waits for the packs |
| | `events.csv`, `variables.csv` | CEID / SVID / DVID list for the fab host integration team |
| `hmi/` | `index.html` | Live operator simulator: plan + section map, OHT, E84 lamps, drawers, octopus vacuum, host log, settings, fault injection |
| `docs/` | `BOM.csv` | Bill of materials: 113 lines, manufacturer and part number |

Regenerate / test:
```bash
pip install cadquery matplotlib ezdxf trimesh vtk      # + libosmesa6 for headless renders
python3 cad/foup_packer_cad.py && python3 cad/make_drawings.py
python3 electrical/make_electrical.py
pip install -r online/requirements.txt && (cd online && python3 host_test.py)   # prints RESULT: PASS
```

---

## 2. Cell layout (top view, OHT rail and operator side at the front)

```
  rear  ┌──────────────────────────────────────────────────────────────┐
  left  │ ⇐ [ALU bag drawer, cups face −Y ]                    [label] │
  wall  │     ─ ─ ─ ─ aisle 260 mm (octopus picks here) ─ ─ ─          │
  refill│ ⇐ [PE  bag drawer, cups face +Y ]          [ WELL: roller-   │
  doors │                                             top lift + head ]│
        │              (CRX-20iA/L on pedestal)              │ zone 1  │
        │   IN pick  ▲ shuttle (LEFS40)                     ▼ rollers  │
        │════shutter═╪═tunnel════════════════════════shutter═╪═tunnel══│ front wall
        │      [ IN LP 900 ]  porch 640 mm      [ OUT LP 900, zone 2 ] │
  front └──────────────────────────────────────────────────────────────┘
   ════ OHT rail above both ports (Y −330) ══════════════════════════════
```
IN LP X 360 / Y −330 (pick inside at Y 260) · OUT LP X 1650 / Y −330 (zone 2 X 1390–1910 / Y −650…−30, zone 1 Y 40…720) ·
well X 1650 / Y 960 · robot base X 1000 / Y 650 · PE drawer Y 1060–1180, ALU drawer Y 1440–1560, X 20–920
(origin at the left-front frame corner, `cad/out/parts.json`).

**Ports protrude 640 mm** out of the front wall on porches, so the OHT hoist drops straight onto them and an operator
can reach them without opening a guard. Nothing of the machine is above a port. Each port is joined to the inside by a
short tunnel (Z 860–1300) with an **SMC MY1H25 rodless shutter**, Schmersal BNS260 door switches and an E3Z through-beam,
so the inside stays a closed ISO 5 mini-environment and the robot never reaches outside.

## 3. Process (PLC steps in `FB_PackerSeq`, simulated live in `hmi/index.html`)

| Step | Action | Main hardware |
|---|---|---|
| 20 | OHT loads the FOUP on the IN port through the **E84 handshake**. Wait for presence, shuttle at port, both bag drawers locked and filled | Hokuyo DMS PIO, `FB_E84Port`, EE-SX672P ×3 |
| 25–27 | Read the carrier ID; in online remote, report it and wait for `PROCEED_WITH_CARRIER` | Omron V640 RFID, GEM gateway |
| 28 | **Shuttle in:** IN shutter opens, the kinematic plate rides 590 mm into the cell, shutter closes | SMC LEFS40 + JXCP1 (PROFINET), igus E2.1 chain, `FB_Shuttle` |
| 30–32 | **Octopus** takes an **ALU** bag from its drawer across the aisle and presents it to the bag head; bellows cups on short Loc-Line arms pull the mouth open | 8-arm octopus EOAT, 2 × Schmalz SCPSi IO-Link, double-sheet sensor |
| 34–36 | Octopus takes a **PE** bag from the other drawer and puts it inside the ALU mouth; PE mouth opened | same |
| 40–45 | Lift deck rises into the bags. Robot picks the FOUP off the shuttle by its top flange (back plate to +Y) and lowers it onto the deck; the shuttle returns to the port in the background | PGN-plus-P 125, V90 #1 |
| 50–54 | PE tuck, fold over the FOUP top, press | SMC CDQ2 / MSQB |
| 60–65 | Gather the ALU mouth, **snorkel nozzle** in, vacuum → N₂ fill × n → final soft vacuum | Piab P6010 ejector, SUS316L EP snorkel, N₂ valve, ISE20 |
| 70 | Impulse seal (nozzle out just before heat), cool under pressure | ROPEX RES-5010, jaw pressure ISE20 |
| 78–84 | Head up; lift brings the back plate to the applicator; print, apply, verify | Zebra ZE511 + tamp, DataMan 370 |
| 86–90 | **How the pack leaves the well:** wait for zone 1 free, lift to **900 mm** where the deck rollers are flush with zone 1, then the **roller-top lift (zone 0 MDR)** drives the pack out. No pusher, no robot | Interroll EC5000 in the deck + zone 1, `FB_OutTransfer` |
| 91 (background) | Zone 1 → OUT shutter opens → zone 2 carries the pack onto the port → shutter closes → `PackAtOutPort`; OHT unloads by E84 | MY1H25, zone sensors, E84 |
| 94 | Head down, fold paddles back, well ready | |

Nominal step times add up to about 62 s. Plan 80–100 s on the real machine until purge and seal are tuned.

**Label position on the back plate:** the back plate is the clear/white panel opposite the door. It has two vertical metal bars
and the carrier barcode at the lower left, so the label goes in the upper middle between the bars, clear of the barcode window.
Teach `LBL_X/LBL_Z` from your carrier drawing.

**Why the out port takes a roller pack and still works for OHT:** the bagged pack has no free flange for the OHT gripper.
Either use an OHT with a tray/bag gripper, or give the OUT port to a roller-deck AGV or a cart (both E84). The mechanics are the same.

![IN port, shuttle and shutter](cad/out/render_close_in_port.png)

## 3a. Moving parts, chains and dress packs (drawing sheet 6)

| Axis | Drive | Cable carrier |
|---|---|---|
| IN shuttle, travel 600 mm | SMC LEFS40 slider + JXCP1 step data (0 = OUTER, 1 = INNER) | igus E2.1 E2.15.040.038.0, R 38, 19 links |
| Well lift (roller-top deck, 5 rollers, MDR in roller 3) | V90 PN + 1FL6044 with brake, ball screw | igus E2.1 E2.15.040.035.0, R 35, travel 460 |
| Bag head Z | V90 PN + 1FL6044 with brake | igus E2.1 E2.15.050.035.0, R 35, travel 560 |
| Robot | FANUC CRX-20iA/L | igus **triflex R TRCF.65** dress pack with retraction system (air, IO-Link, fibre, 24 V) |
| Shutters IN / OUT | SMC MY1H25 rodless | fixed piping |
| Zones 0 / 1 / 2 | Interroll EC5000 24 V + DriveControl 20 | fixed cable |

## 3b. Octopus gripper and bag drawers

* **Octopus EOAT** on the side of the gripper: 8 Loc-Line ESD 1/4" arms on an elliptic hub (outer 300 × 170 mm, inner 170 × 95 mm),
  each ending in a **Schmalz SPB2 silicone-free bellows cup**. Two vacuum zones (A outer, B inner) on two **SCPSi IO-Link ejectors**
  read in kPa by the PLC (`EOAT_VacA_kPa`, `EOAT_VacB_kPa`, pick OK above 45 kPa). An ultrasonic double-sheet sensor and a fibre
  "bag present" sensor check every pick; a double pick is shaken back onto the stack and retried (ALID 31).
* **Two sections for two bags:** PE drawer and ALU drawer face each other across a 260 mm aisle, so the octopus reaches both stacks
  without moving the other. Each is a 50-bag stack on Accuride 9301 slides, with a fixed end plate inside and a door on the left wall.
* **Top-up without stopping:** press REFILL (or the drawer button) → the robot is kept out of that side (DCS), the **AZM40** lock opens,
  the green LED lights → pull the drawer out through the left wall, top up, push in → it locks and the cycle carries on.
  Low stack (<5) is ALID 25, empty is ALID 16. Sensors: drawer closed, in place, stack present, stack empty, request button.

![octopus EOAT](cad/out/render_close_eoat.png)
![bag drawers](cad/out/render_close_drawers.png)

## 3c. Piping and materials (drawing sheet 7)

| Line | Medium | Material |
|---|---|---|
| CDA main drop | 0.5–0.6 MPa | SUS304 1/2" to the ball valve and FRL, then SMC TU clean-series PU |
| CDA to head, shutters, label, robot | | PU 8/5, 6/4 through the E2 chains and triflex R |
| N₂ main | 0.2 MPa PN₂ | **SUS316L EP 1/4"**, VCR/Swagelok, orbital-welded |
| N₂ to head | | **PFA 1/4"** through the head chain |
| Snorkel | vac + N₂ | SUS316L EP tube with a sintered SUS tip, PU 10/6.5 antistatic for vacuum |
| Vacuum exhaust | | PU 10/6.5 → exhaust cleaner → fab exhaust duct |
| House vacuum (option) | | SUS304 1/2" → SMC VXS |

Bags: PE inner 840 × 760 mm antistatic, ALU outer 880 × 820 mm (PET/AL/PE laminate). Cups and seals in contact with the bag are
silicone-free. All lengths are in `parts.json` → `pipes`.

## 3d. Sensors (drawing sheet 8)

56 sensors are placed in the model (`parts.json` → `sensors`) and wired in `electrical/io_map.csv`: carrier placement ×3 and presence
on each port, E84 PIO, shuttle home/out/in, tunnel through-beams, shutter open/closed, robot pick zone, drawer closed/in place/stack
present/empty/request, octopus vacuum ×2 + double sheet + bag present, bag mouth open ×2, lift deck pack-on-deck and pack-at-exit,
zone 1 entry/end, zone 2 entry/mid, seal jaw pressure, N₂ flow, label back-face and verify, port E-stops.

## 4. Online control (SECS/GEM)

```
 fab host / MES ── HSMS TCP 5000 ──► GEM gateway IPC (-A80) ── S7 PUT/GET ──► S7-1200 DB100 "DB_HOST"
                                         └── ZPL TCP 9100 ──► Zebra ZE511 label engine
```
* **Control state:** ONLINE-REMOTE / ONLINE-LOCAL / OFFLINE (S1F15/S1F17). In remote, the local START button is locked and every carrier waits at step 27 for the host.
* **Remote commands (S2F41):** `START`, `STOP` (end of cycle), `PAUSE`, `RESUME`, `ABORT`, `RESET`, `PP_SELECT(PPID)`,
  `PROCEED_WITH_CARRIER(CARRIERID, LOTID, LABEL)`, `CANCEL_CARRIER(CARRIERID)`. HCACK 2 when not remote or not in the right state; HCACK 3 when the CARRIERID does not match the RFID read (E87-style verification).
* **Status variables:** 3001 ProcessState, 3002 PackCount, 3003/3004 input/output port state (E87: out of service / blocked / ready to load / ready to unload), 3005 step, 3006 PPID.
* **Events (S6F11):** carrier arrived / ID read / waiting for host / removed, bags opened, PE folded, ALU sealed (with final vacuum and seal temperature), label applied / verified, pack at output port / removed, every E84 transfer start / complete. Full list: `online/events.csv`.
* **Alarms (S5F1):** ALID = PLC alarm bit + 1, texts in `plc/alarms.csv`.
* **Label:** the host's LOTID and LABEL text go into the ZPL (carrier ID as Code 128, lot, date, "PE inner + ALU outer"). The DataMan checks the printed barcode against the RFID ID.
* **PLC interface:** `DB_HOST` is non-optimized with fixed offsets (`plc/AFP_Host.scl` ↔ `online/afp_plc_link.py`). Commands use sequence numbers with acknowledges; events go through a 16-slot ring buffer. Enable *PUT/GET communication* in the CPU protection settings and put the gateway on the plant side of the XB216 only.
* **Tested:** `online/host_test.py` runs the gateway against the PLC simulator with a real secsgem host over HSMS: online, SV read, PP_SELECT, START, wrong-ID refusal, PROCEED, label applied, pack at output port, AGV removal, CANCEL with E84 give-back, STOP. All checks pass.

HMI simulator (`hmi/index.html`), online remote, split view (plan + section), purge running:

![hmi](docs/hmi_screenshot.png)

## 5. Load ports and E84

* **Heights:** the carrier seat on the input kinematic plate and the roller tops of the output port are both 900 mm above the floor (SEMI E15.1). Levelling feet give ±15 mm, the kinematic plate ±10 mm.
* **E84 PIO:** Hokuyo DMS optical transceivers: input LP one on the top for OHT and one at the front for AGV, both on the same PLC I/O through a changeover relay (OHT or AGV mode, chosen on the HMI, so only one vehicle type is served at a time), output LP one at the front for AGV. Inputs VALID, CS_0, CS_1, TR_REQ, BUSY, COMPT, CONT; outputs L_REQ, U_REQ, READY, HO_AVBL, ES (on SM1221 / SM1222 slots 7–8, terminals -X6).
* **`FB_E84Port`** (passive side): L_REQ/U_REQ → TR_REQ → READY → BUSY → carrier sensed → L_REQ/U_REQ off → BUSY/TR_REQ off + COMPT → READY off. TP1–TP5 timers, VALID/link-loss check, HO_AVBL dropped on error, ES driven from the safety relay through the PNOZ EF outputs.
* **Interlocks:** the robot never reaches a port. The shuttle only moves with its shutter open and the tunnel beam clear; a shutter only closes with the tunnel clear. During an E84 transfer the shuttle is held at the port (`R_ShuttleLock` to the robot). Each porch has its own E-stop; the shutters are the operator guard (BNS260 switches in the safety chain), so the light curtains of Rev B are gone.
* **Output port:** zone 2 rollers seat the pack against the end sensor; rollers stop during the vehicle's BUSY phase. `FB_OutTransfer` only opens the OUT shutter when zone 2 is empty.

---

## 6. Mechanical design

### 6.1 Frame (2020 profile)
* Rings at Z = 80 (bottom), 780 (bed), 1520 (mid, left out of the two load-port openings), 2060 (top). Posts at X = 0 / 700 / 1300 / 1980 front and rear.
* **Bed:** doubled 2020 cross members under a 10 mm aluminium tooling plate (deck 810). Both load-port stands sit on the bed to their 900 mm surface.
* **Guards:** 6 mm static-dissipative polycarbonate; lower skin 3 mm ACM. The front wall is closed except for the two shutter tunnels; the left wall has the two drawer doors (AZM40 locks).
* **Engineering limit of 2020:** fine for guarding, fixtures, the bag head (on its own linear module and a 2020 gantry) and a 9 kg carrier on a braced bed; **not** stiff enough for a 20 kg cobot, so the robot sits on a **separate welded steel pedestal anchored to the floor**. For seismic qualification (SEMI S2 §17) add X-bracing or 4040 corner posts.

### 6.2 Robot selection ("crane arm")
Payload: carrier 9 kg + EOAT ≈ 3.8 kg (PGN-plus-P 125 ≈ 2.1 kg, fingers, plate, bag paddle) = **12.8 kg**. Keep ≥ 30 % margin for dynamics and the offset centre of gravity, so choose a **20 kg** class arm. The reach needed from the pedestal to the input LP / well / magazines is ≤ 1000 mm.

| Option | Payload / reach | Why |
|---|---|---|
| **FANUC CRX-20iA/L** (selected) | 20 kg / 1418 mm | Collaborative, DCS safety zones, PROFINET option, widely supported in Asia |
| Universal Robots UR20 | 20 kg / 1750 mm | More reach; large ecosystem |
| Doosan H2017 | 20 kg / 1700 mm | Alternative cobot |
| Stäubli TX2-90 (cleanroom) | 14–20 kg | Industrial cleanroom arm; this is what cts uses in its commercial FOSB bagger |

**Gantry alternative.** If your fab prefers it, build an overhead Cartesian gantry from 3 HIWIN/MISUMI linear modules (X 1400, Y 600, Z 400 with brake) on 4040 profile. It is cheaper, but it needs more of the frame and has no DCS. The cobot was chosen so that one arm can do both the bag handling and the carrier handling.

Check the cleanroom class of the arm you choose against your area (ISO 4–5). The FFUs keep the mini-environment at positive pressure.

### 6.3 End effector
SCHUNK PGN-plus-P 125 with two machined fingers whose hooks close **under the SEMI E47.1 top robotic flange** (form fit, PEEK pads). The octopus (section 3b) sits on the side of the gripper and handles the bags; J6 chooses between them. Draw the finger profile from your carrier vendor's flange drawing.

### 6.4 Motors and drivers
| Axis / actuator | Motor / actuator | Driver / control |
|---|---|---|
| Robot (6 axes) | FANUC CRX-20iA/L | R-30iB Mini Plus, PROFINET I-device |
| Well Z-lift (≈ 17 kg) | Siemens 1FL6044 0.4 kW **with brake** + MISUMI LX3010 / HIWIN KK86 lead 10 | SINAMICS V90 PN #1, TO_PositioningAxis `Axis_ZLift`, STO |
| Bag-head Z (≈ 15 kg) | 1FL6044 0.4 kW with brake + linear module | SINAMICS V90 PN #2, `Axis_Head`, STO |
| Output LP rollers (2 zones) | Interroll RollerDrive EC5000 24 V | DriveControl 20 |
| ALU / PE openers, tuckers, fold paddles, hold-down, clamp, nozzle, jaws, seal cooling, nozzle blow, 2 shutters | SMC MXQ, CDQ2, MSQB, CQ2, MY1H25 | SY3000 manifold + EX260-SPN1 |
| IN shuttle | SMC LEFS40 | JXCP1 PROFINET step data |
| Octopus vacuum | 2 × Schmalz SCPSi | IO-Link via ET 200SP CM 4xIO-Link |
| Snorkel vacuum | Piab P6010 | valve island |
| Vacuum | SMC ZK2 (ALU and PE cups), ZH13 (bag) | valve island |
| Sealing heat | impulse band 640 × 5 mm | ROPEX RES-5010 |

Z-lift check: 167 N × 0.01 m / (2π × 0.9) ≈ 0.30 N·m static, ≈ 0.35 N·m with 1 m/s² — well inside 1.27 N·m rated. The brakes hold both axes on power loss.

---

## 7. Control system and safety

* **PLC:** CPU 1215C with all 8 signal-module slots used (-A2…-A9, incl. E84 and the Rev C port signals) + CM1241 (RFID). The new drawer, octopus, deck and N₂ signals sit on an **ET 200SP (-A40)** with DI/DQ and a CM 4xIO-Link for the two SCPSi ejectors. Map: `electrical/io_map.csv`.
* **PROFINET:** robot, 2 × V90, valve island, barcode verifier; SCALANCE XB216; the GEM gateway IPC and the label printer on the plant side.
* **SCL import (TIA V18+):** tag table → external sources in the order `AFP_Types_and_Blocks.scl`, `AFP_Host.scl`, `AFP_Main.scl` → *Generate blocks from source* → create `Axis_ZLift` and `Axis_Head` → set DB100 not optimized → compile.
* **Safety (PNOZmulti 2 + EF 8DI4DO):** E-stops incl. one per porch, AZM201 guard locking, both shutters closed/safe (`SAF_InShutterSafe`, `SAF_OutShutterSafe`), drawer locks AZM40, FANUC DCS zones (aisle side limited while a drawer is out), STO to both V90, safe contactors for valves and heater, safety exhaust on the main air, E84 ES outputs. Target PL d / Cat 3; verify per ISO 12100, ISO 13849-2, ISO 10218-2, SEMI S2/S8.

## 8. Fab integration (sheet 4 of the CAD PDF)
| Item | Value |
|---|---|
| Footprint | 2000 × 1600 frame + 640 mm porches. OHT rail centred over Y −330 (both ports). Keep ≥ 1000 mm clear on the left for the drawers and 700 mm behind for service |
| Utilities | 230 VAC 1~ 4 kVA · CDA 0.5–0.6 MPa (~200 NL/min peak) · PN₂ 0.2 MPa (~50 NL per cycle) · LAN for HSMS · exhaust for ejectors |
| OHT | input LP centre under the OHT rail; the frame top is open above it; teach the OHT drop height to the 900 mm seat |
| Cleanliness | 2 FFU H14 (kept off the OHT drop zone), ISO class 5 inside at +5…10 Pa, ionizer at the bag head |
| Mass | ≈ 600 kg; check the pedestal point load with fab civil |

## 9. Build plan
1. Order long-lead items: robot, 2 × V90 + motors, ROPEX, PNOZmulti, Hokuyo DMS, FFUs, gateway IPC.
2. Frame from `cut_list.csv` → pedestal (anchored, no contact with the frame) → bed plate → stations at the `parts.json` positions → bag head + gantry → both load ports, set to 900 ± 0.5 mm with a height gauge on the kinematic pins / roller tops.
3. Panel build to the electrical PDF.
4. Commissioning: I/O check → robot DCS + payload + teach (octopus bag picks, shuttle pick) → servo tuning → E84 loop-back test with an E84 tester, then with the OHT/AGV vendor → PE fold and ALU seal trials (peel test, 20-pack leak-down) → label placement on the back plate → `host_test.py` against the real PLC (`--remote-host`), then the fab host's GEM acceptance test.
5. FAT/SAT: cycle time, 100 dry cycles, 50 wafer-dummy cycles, every safety function, particle test (ISO 5).

> **Rev C is a concept design.** Confirm carrier dimensions, flange and back-plate label area with your carrier vendor, the bag sizes with your bag supplier, and the GEM message set and E84 options with your fab automation team. A qualified engineer must check the frame, electrical and safety design against your fab's rules.

## 10. References
* Entegris A300 FOUP datasheet (25-wafer carrier envelope 426 × 355 × 338 mm, 5.4 kg empty): https://www.entegris.com/content/dam/product-assets/a300foups/datasheet-a300foups.pdf
* Entegris Spectra FOUP datasheet (4.2 kg empty / 7.3 kg loaded): https://www.entegris.com/content/dam/product-assets/spectrafoups/datasheet-spectrafoups.pdf
* SEMI E47.1 FOUP mechanical specification: https://store-us.semi.org/products/e04701-semi-e47-1-mechanical-specification-for-foups-used-to-transport-and-store-300-mm-wafers
* FANUC CRX-20iA/L datasheet (20 kg, 1418 mm, 41 kg): https://www.fanucamerica.com/products/robot/crx-20ia-l
* Commercial reference cells: cts AutoBagging Tool (Stäubli robots, RFID, vacuum test) https://www.automate.org/robotics/case-studies/fully-automated-fosb-bagging-with-cleanroom-robots/boa · SHUZ TUNG wafer-shipper packing machine https://industry.meettaiwan.com/smartmachinery/en-us/product/detail/SHUZ-TUNG-Wafer-Shippers-Automatic-Packing-Machine-SUP · ABB FOSB packing/unpacking https://new.abb.com/news/detail/95783/cstmr-the-fully-automated-fosb-packingunpacking-solution-for-the-semiconductor-industry
