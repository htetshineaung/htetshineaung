# Auto FOUP packer: design package (Rev B, concept)

A robot cell that takes a 300 mm FOUP from an **input load port**, packs it in **two layers**
(inner PE bag folded over the carrier, then an outer aluminium moisture-barrier bag that is evacuated,
N₂-purged and impulse-sealed), **prints a label and sticks it on the bag over the FOUP back plate**,
and hands the pack out on an **output load port**.
Both load ports have their carrier surface at **900 mm above the floor** and talk **SEMI E84** to OHT / AGV.
The cell is **online controllable** from the fab host through **SECS/GEM (E30) over HSMS (E37)**.

The body is **20×20 mm aluminium profile**. Every motion part is a **catalogue product** (cobot, gripper,
linear modules, servos, cylinders, MDR rollers). The only custom parts are plates, gripper fingers and brackets.

![iso](cad/out/render_iso_front.png)

| | |
|---|---|
| Frame (W×D×H) | 2000 × 1600 × 2000 mm (+280 FFU) · 93 profile members, 81.9 m of 2020 |
| Carrier envelope | 426 × 355 × 338 mm, ≤ 9 kg loaded (25 × 300 mm wafers) |
| Input load port | 900 mm, 3-pin kinematic plate (SEMI E57), RFID (E99), E84 optical PIO for OHT (top) and AGV (front) |
| Output load port | 900 mm, MDR roller deck with stopper, E84 PIO for AGV (roller-deck AGV or operator) |
| Packing | PE inner bag → fold → ALU outer bag → vacuum / N₂ purge × n → impulse seal → label on back plate → verify |
| Robot | FANUC CRX-20iA/L, 20 kg / 1418 mm, on its own floor-anchored steel pedestal |
| Target cycle | 80–100 s per carrier (≈ 36–45 per hour) |
| Control | Siemens S7-1200 (CPU 1215C), 2 × V90 PN servo, SMC EX260 valve island, Pilz PNOZmulti 2 safety |
| Online | SECS/GEM gateway IPC (HSMS passive, port 5000), E87-style carrier ID verification, 24 collection events, 28 alarms |
| HMI | Siemens Unified Comfort 7″ or a panel PC (web HMI simulator: `hmi/index.html`) |

---

## 1. Files

| Folder | File | What it is |
|---|---|---|
| `cad/` | `foup_packer_cad.py` | Parametric CadQuery model. Change the parameters at the top and re-run. |
| `cad/out/` | `foup_packer_assembly.step` | Coloured STEP assembly (228 bodies). Open in SolidWorks, Fusion 360, Inventor, NX or FreeCAD. |
| | `frame_only.step` | The 2020 frame only, for the profile supplier |
| | `foup_packer_assembly.stl` / `.glb` | Mesh for viewers, VR, fab-layout tools |
| | `FOUP_Packer_Drawings_A3.pdf` | 5 sheets: GA 3-view with the 900 mm port heights, isometric, frame + cut list, fab footprint / utilities / interfaces, packing storyboard |
| | `FOUP_Packer_layout.dxf` | 2D top/front/side outlines by layer, 1:1 mm (drop it into the fab AutoCAD layout) |
| | `cut_list.csv`, `cut_list_detail.csv` | Profile cut list and the position of every member |
| | `parts.json`, `render_*.png` | Key station coordinates; shaded renders |
| `electrical/` | `FOUP_Packer_Electrical_A3.pdf` | 16 sheets: power, 24 V, safety (2 curtains, 2 STO), network incl. GEM gateway, I/O wiring per module incl. E84, cabinet layout |
| | `io_map.csv` | 152 wired/PROFINET I/O + 15 robot signals: address, tag, terminal, wire no., device |
| | `plc_tags_TIA.csv` | PLC tag table for TIA Portal |
| `plc/` | `AFP_Types_and_Blocks.scl` | Recipe UDT, `FB_Cylinder`, `FB_ZLift`, `FB_Robot`, **`FB_E84Port`** |
| | `AFP_Host.scl` | `DB_HOST` (DB100, fixed offsets for the gateway) + `FC_PushEvent` |
| | `AFP_Main.scl` | `DB_HMI`, `FB_PackerSeq` (Rev B step chain, both E84 ports, host commands), OB1 |
| | `alarms.csv` | Alarm bits / ALIDs, texts and operator actions |
| | `robot_FANUC_CRX_jobs.md` | Robot jobs 1/2/3/5, PROFINET signal map, DCS |
| `online/` | `afp_gem_gateway.py` | SECS/GEM equipment (secsgem): SVs, DVs, CEs, alarms, remote commands, ZPL label to the printer |
| | `afp_plc_link.py` | DB100 link over S7 PUT/GET (python-snap7) + `SimPLC` simulator |
| | `host_test.py` | End-to-end test: a host goes online, starts, proceeds / cancels carriers, waits for the packs |
| | `events.csv`, `variables.csv` | CEID / SVID / DVID list for the fab host integration team |
| `hmi/` | `index.html` | Operator GUI simulator (mimic, sequence, E84 lamps, host panel, manual, recipe, alarms, I/O) |
| `docs/` | `BOM.csv` | Bill of materials: 78 lines, manufacturer and part number |

Regenerate / test:
```bash
pip install cadquery matplotlib ezdxf trimesh vtk      # + libosmesa6 for headless renders
python3 cad/foup_packer_cad.py && python3 cad/make_drawings.py
python3 electrical/make_electrical.py
pip install -r online/requirements.txt && (cd online && python3 host_test.py)   # prints RESULT: PASS
```

---

## 2. Cell layout (top view, AMHS / operator side at the front)

```
  rear  ┌──────────────────────────────────────────────────────────────┐
        │ [ALU bag magazine ]                       [label applicator] │
        │ [PE  bag magazine ]                          │ tamps −Y      │
        │                                              ▼               │
        │                    (cobot)           [ WELL + BAG HEAD ]     │
        │                                              │ pusher −Y     │
        │  [INPUT LP 900]                       [OUTPUT LP 900, rollers]│
  front └──────────────────────────────────────────────────────────────┘
          E84: OHT (top) + AGV        light curtains        E84: AGV
```
Input LP centre X 360 / Y 400; output LP X 1390–1910 / Y 30–570; well X 1650 / Y 960; robot base X 1000 / Y 900
(origin at the left-front frame corner, `cad/out/parts.json`). The frame top above the input LP is left open for the OHT hoist.

## 3. Process (PLC steps in `FB_PackerSeq`)

| Step | Action | Main hardware |
|---|---|---|
| 20 | Input LP: OHT/AGV loads the FOUP through the **E84 handshake** (or an operator places it in manual mode). Wait for 3 placement + presence, curtain clear 2 s | Hokuyo DMS PIO, `FB_E84Port`, Omron EE-SX672P ×3 |
| 25 | Read the carrier ID | Omron V640 RFID (E99) |
| 27 | **Online remote:** report the ID to the host and wait for `PROCEED_WITH_CARRIER` (pack) or `CANCEL_CARRIER` (carrier given back by an E84 unload) | GEM gateway |
| 30–32 | Robot takes an **ALU** bag from the rear magazine and presents it to the bag head. ALU openers pull the mouth open at Z 1200 | CRX + bag paddle, SMC MXQ16 ×2 |
| 34–36 | Robot takes a **PE** bag from the front magazine and presents it **inside the ALU mouth**. PE openers (250 mm lower) open it | SMC MXQ8 ×2 |
| 40–45 | Lift to receive. Robot picks the FOUP by its top flange, **turns it 180°** so the back plate faces the labeller (+Y), and lowers it through both mouths onto the lift | PGN-plus-P 125, V90 #1 |
| 50–59 | **PE fold:** lift to fold level, release the PE mouth, tuckers fold the short sides, paddles fold the long sides over the FOUP top, hold-down presses the fold | SMC CDQ2B / MSQB |
| 60–67 | **ALU seal:** lift below the seal line, release and gather the ALU mouth, nozzle in, evacuate → N₂ fill × n → final soft vacuum | SMC ZH13, N₂ valve, PSE543 |
| 70–75 | Impulse seal (nozzle withdrawn just before heat), cool under pressure, open | ROPEX RES-5010, CQ2B32 ×2 |
| 78–84 | Bag head up (V90 #2). Lift brings the back-plate face to the tamp pad. Print + **apply the label on the bag over the back plate**, verify the barcode | Zebra ZE511 + tamp applicator, Cognex DataMan 370 |
| 86–94 | Wait for a free output LP, lift to the 900 mm deck, push onto the rollers, convey to the stopper, report `PackAtOutPort`. The AGV unloads by E84 | SMC CY3B25, Interroll EC5000 |

Why the order works: both bags hang open on one vertically moving **bag head** (ALU outer at 1200 mm, PE inner 250 mm lower inside it).
The PE fold is done while the ALU mouth is still held open, so the robot never has to grip a bagged carrier.
The head then rises clear for labelling and eject.

Why the output port is a roller port: once bagged, the FOUP top flange is covered by film, so an OHT cannot pick it.
The pack leaves on a roller-deck AGV or a cart at 900 mm.

---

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

HMI simulator (`hmi/index.html`), Online remote, carrier being labelled on its back plate:

![hmi](docs/hmi_screenshot.png)

## 5. Load ports and E84

* **Heights:** the carrier seat on the input kinematic plate and the roller tops of the output port are both 900 mm above the floor (SEMI E15.1). Levelling feet give ±15 mm, the kinematic plate ±10 mm.
* **E84 PIO:** Hokuyo DMS optical transceivers: input LP one on the top for OHT and one at the front for AGV, both on the same PLC I/O through a changeover relay (OHT or AGV mode, chosen on the HMI, so only one vehicle type is served at a time), output LP one at the front for AGV. Inputs VALID, CS_0, CS_1, TR_REQ, BUSY, COMPT, CONT; outputs L_REQ, U_REQ, READY, HO_AVBL, ES (on SM1221 / SM1222 slots 7–8, terminals -X6).
* **`FB_E84Port`** (passive side): L_REQ/U_REQ → TR_REQ → READY → BUSY → carrier sensed → L_REQ/U_REQ off → BUSY/TR_REQ off + COMPT → READY off. TP1–TP5 timers, VALID/link-loss check, HO_AVBL dropped on error, ES driven from the safety relay through the PNOZ EF outputs.
* **Interlocks:** while an input-LP transfer is active the PLC sets `R_E84Lock` and the robot job 5 waits outside the LP zone; the light curtain at each port is the operator guard, and the E84 sequence is only enabled in AMHS mode (key switch + HMI).
* **Output port:** stopper up while the pusher and rollers seat the pack, stopper down and rollers running during the AGV's BUSY phase.

---

## 6. Mechanical design

### 6.1 Frame (2020 profile)
* Rings at Z = 80 (bottom), 780 (bed), 1520 (mid, left out of the two load-port openings), 2060 (top). Posts at X = 0 / 700 / 1300 / 1980 front and rear.
* **Bed:** doubled 2020 cross members under a 10 mm aluminium tooling plate (deck 810). Both load-port stands sit on the bed to their 900 mm surface.
* **Guards:** 6 mm static-dissipative polycarbonate; lower skin 3 mm ACM. The front has two openings (input LP and output LP), each with a type 4 light curtain.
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
SCHUNK PGN-plus-P 125 with two machined fingers whose hooks close **under the SEMI E47.1 top robotic flange** (form fit, PEEK pads). A 4-cup bag paddle on the side of the gripper handles the bags; J6 chooses between them. Draw the finger profile from your carrier vendor's flange drawing.

### 6.4 Motors and drivers
| Axis / actuator | Motor / actuator | Driver / control |
|---|---|---|
| Robot (6 axes) | FANUC CRX-20iA/L | R-30iB Mini Plus, PROFINET I-device |
| Well Z-lift (≈ 17 kg) | Siemens 1FL6044 0.4 kW **with brake** + MISUMI LX3010 / HIWIN KK86 lead 10 | SINAMICS V90 PN #1, TO_PositioningAxis `Axis_ZLift`, STO |
| Bag-head Z (≈ 15 kg) | 1FL6044 0.4 kW with brake + linear module | SINAMICS V90 PN #2, `Axis_Head`, STO |
| Output LP rollers (2 zones) | Interroll RollerDrive EC5000 24 V | DriveControl 20 |
| ALU / PE openers, tuckers, fold paddles, hold-down, clamp, nozzle, jaws, pusher, stopper | SMC MXQ, CDQ2, MSQB, CQ2, CY3B | SY3000 20-station manifold + EX260-SPN1 |
| Vacuum | SMC ZK2 (ALU and PE cups), ZH13 (bag) | valve island |
| Sealing heat | impulse band 640 × 5 mm | ROPEX RES-5010 |

Z-lift check: 167 N × 0.01 m / (2π × 0.9) ≈ 0.30 N·m static, ≈ 0.35 N·m with 1 m/s² — well inside 1.27 N·m rated. The brakes hold both axes on power loss.

---

## 7. Control system and safety

* **PLC:** CPU 1215C + 4 × SM1221 DI16 (one for E84) + 2 × SM1222 DQ16 (one for E84) + SM1231 AI4 + CM1241 (RFID). Map: `electrical/io_map.csv`.
* **PROFINET:** robot, 2 × V90, valve island, barcode verifier; SCALANCE XB216; the GEM gateway IPC and the label printer on the plant side.
* **SCL import (TIA V18+):** tag table → external sources in the order `AFP_Types_and_Blocks.scl`, `AFP_Host.scl`, `AFP_Main.scl` → *Generate blocks from source* → create `Axis_ZLift` and `Axis_Head` → set DB100 not optimized → compile.
* **Safety (PNOZmulti 2 + EF 8DI4DO):** E-stops, AZM201 guard locking, two deTec4 curtains (one per port), FANUC DCS zone signal, STO to both V90, safe contactors for valves and heater, safety exhaust on the main air, E84 ES outputs. The input curtain is only muted by the robot's DCS zone when no E84 transfer is active. Target PL d / Cat 3; verify per ISO 12100, ISO 13849-2, ISO 10218-2, SEMI S2/S8.

## 8. Fab integration (sheet 4 of the CAD PDF)
| Item | Value |
|---|---|
| Footprint | 2000 × 1600 frame. Keep the AMHS / AGV lane in front (≥ 1000 mm), 700 mm behind for service |
| Utilities | 230 VAC 1~ 4 kVA · CDA 0.5–0.6 MPa (~200 NL/min peak) · PN₂ 0.2 MPa (~50 NL per cycle) · LAN for HSMS · exhaust for ejectors |
| OHT | input LP centre under the OHT rail; the frame top is open above it; teach the OHT drop height to the 900 mm seat |
| Cleanliness | 2 FFU H14 (kept off the OHT drop zone), ISO class 5 inside at +5…10 Pa, ionizer at the bag head |
| Mass | ≈ 600 kg; check the pedestal point load with fab civil |

## 9. Build plan
1. Order long-lead items: robot, 2 × V90 + motors, ROPEX, PNOZmulti, Hokuyo DMS, FFUs, gateway IPC.
2. Frame from `cut_list.csv` → pedestal (anchored, no contact with the frame) → bed plate → stations at the `parts.json` positions → bag head + gantry → both load ports, set to 900 ± 0.5 mm with a height gauge on the kinematic pins / roller tops.
3. Panel build to the electrical PDF.
4. Commissioning: I/O check → robot DCS + payload + teach (jobs 1/2/3/5) → servo tuning → E84 loop-back test with an E84 tester, then with the OHT/AGV vendor → PE fold and ALU seal trials (peel test, 20-pack leak-down) → label placement on the back plate → `host_test.py` against the real PLC (`--remote-host`), then the fab host's GEM acceptance test.
5. FAT/SAT: cycle time, 100 dry cycles, 50 wafer-dummy cycles, every safety function, particle test (ISO 5).

> **Rev B is a concept design.** Confirm carrier dimensions, flange and back-plate label area with your carrier vendor, the bag sizes with your bag supplier, and the GEM message set and E84 options with your fab automation team. A qualified engineer must check the frame, electrical and safety design against your fab's rules.

## 10. References
* Entegris A300 FOUP datasheet (25-wafer carrier envelope 426 × 355 × 338 mm, 5.4 kg empty): https://www.entegris.com/content/dam/product-assets/a300foups/datasheet-a300foups.pdf
* Entegris Spectra FOUP datasheet (4.2 kg empty / 7.3 kg loaded): https://www.entegris.com/content/dam/product-assets/spectrafoups/datasheet-spectrafoups.pdf
* SEMI E47.1 FOUP mechanical specification: https://store-us.semi.org/products/e04701-semi-e47-1-mechanical-specification-for-foups-used-to-transport-and-store-300-mm-wafers
* FANUC CRX-20iA/L datasheet (20 kg, 1418 mm, 41 kg): https://www.fanucamerica.com/products/robot/crx-20ia-l
* Commercial reference cells: cts AutoBagging Tool (Stäubli robots, RFID, vacuum test) https://www.automate.org/robotics/case-studies/fully-automated-fosb-bagging-with-cleanroom-robots/boa · SHUZ TUNG wafer-shipper packing machine https://industry.meettaiwan.com/smartmachinery/en-us/product/detail/SHUZ-TUNG-Wafer-Shippers-Automatic-Packing-Machine-SUP · ABB FOSB packing/unpacking https://new.abb.com/news/detail/95783/cstmr-the-fully-automated-fosb-packingunpacking-solution-for-the-semiconductor-industry
