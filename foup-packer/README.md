# Auto FOUP / FOSB packer: design package (Rev A, concept)

This is a robot cell that takes a 300 mm FOUP/FOSB from a SEMI-height load port and puts it into a moisture-barrier bag.
It then evacuates the bag, purges it with N₂, impulse-seals it, labels it, verifies the label and sends the pack out on a conveyor.
The cell body is **20×20 mm aluminium profile**. Every motion part is a **catalogue product** (cobot, gripper, linear module, servo, cylinders, MDR conveyor).
The only custom parts are plates, the gripper fingers and the bag-well box.

![iso](cad/out/render_iso_front.png)

| | |
|---|---|
| Frame (W×D×H) | 1800 × 1400 × 2080 mm (+280 FFU) · 79 profile members, 67.7 m of 2020 |
| Carrier envelope | 426 × 355 × 338 mm, ≤ 9 kg loaded (25 × 300 mm wafers) |
| Load-port height | 900 mm (SEMI E15.1), 3-pin kinematic plate (SEMI E57) |
| Robot | FANUC CRX-20iA/L, 20 kg / 1418 mm, on its own floor-anchored steel pedestal |
| Target cycle | 60–90 s per carrier (≈ 40–60 per hour) |
| Control | Siemens S7-1200 (CPU 1215C) on PROFINET, V90 PN servo, SMC EX260 valve island, Pilz PNOZmulti 2 safety |
| HMI | Siemens Unified Comfort 7″ or a panel PC (web HMI simulator: `hmi/index.html`) |

---

## 1. Files

| Folder | File | What it is |
|---|---|---|
| `cad/` | `foup_packer_cad.py` | Parametric CadQuery model. Change the parameters at the top and re-run. |
| `cad/out/` | `foup_packer_assembly.step` | Coloured STEP assembly (178 bodies). Open it in SolidWorks, Fusion 360, Inventor, NX or FreeCAD. |
| | `frame_only.step` | The 2020 frame only, to send to the profile supplier |
| | `foup_packer_assembly.stl` / `.glb` | Mesh for viewers, VR, fab-layout tools |
| | `FOUP_Packer_Drawings_A3.pdf` | 4 sheets: GA 3-view, isometric, frame + cut list, fab footprint and utilities |
| | `FOUP_Packer_layout.dxf` | 2D top/front/side outlines by layer, 1:1 mm (drop it into the fab AutoCAD layout) |
| | `cut_list.csv`, `cut_list_detail.csv` | Profile cut list (lengths/qty) and the position of every member |
| | `render_*.png` | Shaded renders |
| `electrical/` | `FOUP_Packer_Electrical_A3.pdf` | 12 sheets: power, 24 V, safety, network, I/O wiring per module, cabinet layout |
| | `io_map.csv` | 88 wired/PROFINET I/O + 14 robot signals: address, tag, terminal, wire no., device |
| | `plc_tags_TIA.csv` | PLC tag table for TIA Portal |
| `plc/` | `AFP_Types_and_Blocks.scl`, `AFP_Main.scl` | S7-1200 SCL sources: recipe UDT, cylinder FB, servo FB, robot handshake FB, main sequence, OB1 |
| | `alarms.csv` | Alarm texts and operator actions (HMI alarm list) |
| | `robot_FANUC_CRX_jobs.md` | Robot TP job specification and PROFINET signal map |
| `hmi/` | `index.html` | Operator GUI simulator (overview mimic, sequence, trend, manual, recipe, alarms, I/O) |
| `docs/` | `BOM.csv` | Bill of materials: 71 lines, manufacturer and part number |

To regenerate everything:
```bash
pip install cadquery matplotlib ezdxf trimesh vtk      # + libosmesa6 for headless renders
python3 cad/foup_packer_cad.py && python3 cad/make_drawings.py
python3 electrical/make_electrical.py
```

---

## 2. Process

```
 OHT/AGV/operator ──► [1 LOAD PORT] ──robot──► [3 BAG WELL] ──► [4 SEAL] ──► [5 PUSH] ──► [6 LABEL+VERIFY] ──► [7 OUT]
                         RFID/E99                ▲ bag from [2 MAGAZINE] (robot vacuum cups)
```
| Step (PLC) | Action | Main hardware |
|---|---|---|
| 20 | Carrier placed. Wait until 3 placement sensors + presence are on and the curtain is clear for 2 s | Omron EE-SX672P ×3, E3Z-LS81 |
| 25 | Read the carrier ID (and optionally check in with MES) | Omron V640 RFID (SEMI E99) |
| 30 | Robot picks one bag from the magazine and drapes it into the well | CRX + EOAT vacuum cups |
| 35 | Slides + cups pull the bag mouth open | SMC MXQ16 ×2, ZP3 cups, ZK2 |
| 40–45 | Lift goes to the receive height. Robot picks the carrier by its **top robotic flange** and lowers it into the bag onto the lift platform | SCHUNK PGN-plus-P 125 + hook fingers, V90 + linear module |
| 50–55 | Lift goes to the seal height. Cups release, clamp gathers the bag mouth | SMC clamp |
| 60–67 | Nozzle goes into the bag mouth: evacuate → N₂ fill, × n cycles → final soft vacuum | SMC ZH13 ejector, N₂ valve, PSE543 sensor |
| 70 | Jaws close, impulse heat (ROPEX), cool under pressure, nozzle withdrawn just before heat | ROPEX RES-5010, CQ2B32 ×2 |
| 80–87 | Lift raises the pack to conveyor level, rodless pusher moves it onto the MDR conveyor | SMC CY3B25-500, Interroll EC5000 |
| 90–92 | Print & apply the label, then verify the barcode | Zebra ZE511 + applicator, Cognex DataMan 370 |
| 95 | Convey to the unload position, count the pack, report to MES | |

For **double bagging**, use pre-nested bag-in-bag sets (inner PE + outer MBB) in the magazine. Never grip a carrier through film.

---

## 3. Mechanical design

### 3.1 Frame (2020 profile)
* Ring frames at Z = 80 (bottom), 780 (bed), 1450 (mid), 2060 (top). Vertical posts at X = 0/600/1200/1780 front and rear, plus side mid-posts.
* **Bed:** 2020 cross members are doubled, with stringers every ≤ 600 mm, under a 10 mm aluminium tooling plate. All station bases bolt to the plate, not to bare profile.
* **Guards:** 6 mm static-dissipative polycarbonate in the profile slots. The lower skin is 3 mm ACM. The left front bay is open from 800 to 1490 mm for the load port, protected by a type 4 light curtain.
* Joints: MISUMI HBLFSN5 brackets + HNTT5 post-assembly nuts. Fit gussets at the bed corners. Bond every member to PE with grounding T-nuts (ESD, SEMI S2).
* **Engineering limit of 2020:** it is fine for guarding, fixtures and a static 9 kg carrier on a braced bed. It is **not** stiff enough to carry a 20 kg-class cobot: reaction moments reach several hundred N·m when it stops. So the robot sits on a **separate welded steel pedestal anchored to the fab floor**, coming up through a gap in the bed. If your fab needs seismic qualification (SEMI S2 §17), add X-bracing to the rear and side bays, or upgrade the four corner posts to 4040.

### 3.2 Robot selection ("crane arm")
Payload: carrier 9 kg + EOAT ≈ 3.5 kg (PGN-plus-P 125 ≈ 2.1 kg, fingers, plate, cups) = **12.5 kg**. Keep ≥ 30 % margin for dynamics and the offset centre of gravity, so choose a **20 kg** class arm. The reach needed from the pedestal to the load port / well / magazine is ≤ 1000 mm.

| Option | Payload / reach | Why |
|---|---|---|
| **FANUC CRX-20iA/L** (selected) | 20 kg / 1418 mm | Collaborative, DCS safety zones, PROFINET option, widely supported in Asia |
| Universal Robots UR20 | 20 kg / 1750 mm | More reach; large ecosystem |
| Doosan H2017 | 20 kg / 1700 mm | Alternative cobot |
| Stäubli TX2-90 (cleanroom) | 14–20 kg | Industrial cleanroom arm; this is what cts uses in its commercial FOSB bagger |

**Gantry alternative.** If your fab prefers it, build an overhead Cartesian gantry from 3 HIWIN/MISUMI linear modules (X 1400, Y 600, Z 400 with brake) on 4040 profile. It is cheaper, but it needs more of the frame and has no DCS. The cobot was chosen so that one arm can do both the bag handling and the carrier handling.

Check the cleanroom class of the arm you choose against your area (ISO 4–5). The FFUs keep the mini-environment at positive pressure.

### 3.3 End effector
SCHUNK PGN-plus-P 125 with two machined fingers. Each finger has a hook that closes **under the SEMI E47.1 top robotic flange**, so the carrier is held by form, not by friction. PEEK pads touch the flange. MMS 22 sensors give open/closed. Two ZP3 vacuum cups on the side of the gripper pick the bags. Draw the finger profile from your carrier vendor's flange drawing (Entegris / Shin-Etsu Polymer / Miraial).

### 3.4 Motors and drivers
| Axis / actuator | Motor / actuator | Driver / control |
|---|---|---|
| Robot (6 axes) | FANUC CRX-20iA/L | R-30iB Mini Plus, PROFINET I-device |
| Bag-well Z lift (400 mm, ≈ 20 kg) | Siemens 1FL6044 0.4 kW **with brake**, MISUMI LX3010 / HIWIN KK86 lead 10 + 2 support guides | SINAMICS V90 PN, telegram 3, S7-1200 TO_PositioningAxis, STO from the PNOZmulti |
| Output conveyor (2 zones) | Interroll RollerDrive EC5000 24 V | DriveControl 20 (digital start/dir/error) |
| Bag opener, clamp, nozzle, jaws, pusher | SMC MXQ, CQ2, CY3B (pneumatic, reed switches) | SY3000 manifold + EX260-SPN1 PROFINET |
| Vacuum | SMC ZK2 (cups), ZH13 (bag) ejectors | valve island |
| Sealing heat | Impulse heat band 640 × 5 mm | ROPEX RESISTRON RES-5010 (closed-loop temperature) |

Servo sizing check, Z lift: m = 9 + 8 (platform/well parts) ≈ 17 kg; holding force ≈ 167 N. With lead 10 mm and η = 0.9, the static torque is 167 × 0.01 / (2π × 0.9) ≈ **0.30 N·m**. Accelerating at 1 m/s² adds about 10 %, giving ≈ 0.35 N·m. That is well inside the 1FL6044's 1.27 N·m rated torque. The brake holds the load on power loss.

---

## 4. Control system

* **PLC:** S7-1200 CPU 1215C DC/DC/DC + 2× SM1221 DI16 + SM1222 DQ16 + SM1231 AI4 + CM1241 (RFID). The full map is in `electrical/io_map.csv` and on electrical sheets 5–11.
* **PROFINET:** robot, V90 servo, valve island, barcode verifier. The label printer is on TCP. The HMI talks to the PLC over S7/OPC UA.
* **Program structure (SCL):**
  * `FB_PackerSeq`: the step chain above (steps 0–95, plus 900 alarm), analog scaling, the alarm word, tower lamp logic.
  * `FB_Cylinder`: auto/manual, feedback monitoring, timeout alarm.
  * `FB_ZLift`: MC_Power / Home / MoveAbsolute / Jog / Reset wrapper.
  * `FB_Robot`: job-number handshake (Start → Busy → Done + echo).
  * `DB_HMI`: every HMI command, the recipe (`UDT_Recipe`), status, statistics and alarm bits.
* **Import into TIA Portal (V18+):** add the tag table → add both `.scl` files as external sources → *Generate blocks from source* → create the technology object `Axis_ZLift` → compile.
* **HMI screens:** Overview (cell mimic, step, values, vacuum trend), Manual, Recipe, Alarms, I/O. `hmi/index.html` runs the same step chain as a simulator, so you can review the GUI with operators before the hardware exists. Rebuild it in WinCC Unified with the same layout, or host it on a panel PC.
* **Fab host (optional):**
  * S7-1200 OPC UA server → MES gateway.
  * For full SEMI compliance: SECS/GEM (E30), E87 carrier management and E84 hand-off. This needs a PC-side GEM driver.
  * If an OHT or AGV delivers carriers, an **E84 optical PIO** (Hokuyo DMS) is also needed at the load port.

### Safety (summary, see electrical sheet 3)
* Pilz PNOZmulti 2 handles: E-stops (front, rear, robot TP), AZM201 guard locking on the rear doors, the SICK deTec4 curtain at the load port, and the FANUC DCS zone signal.
* **Curtain muting:** the curtain trips the cell only while the robot TCP is inside the load-port zone (DCS safe output). Operators and AGVs can load while the robot works elsewhere.
* **Energy removal on stop:**

  | Function | Stop category | Removed by |
  |---|---|---|
  | Robot | Cat 1 (EES) | PNOZmulti → robot EES input |
  | Lift | STO + brake | PNOZmulti → V90 STO |
  | Valves and sealer heater | Cat 0 | safe contactors |
  | Main air | dumped | SMC safety exhaust valve |

* Target PL d / Cat 3. Before release, run the ISO 12100 risk assessment, verify to ISO 13849-2 (SISTEMA), and assess against ISO 10218-2 and SEMI S2/S8.

---

## 5. Fab integration (sheet 4 of the CAD PDF)
| Item | Value |
|---|---|
| Footprint | 1800 × 1400 frame. Keep 800 mm in front (operator/AGV), 700 mm behind (service), 500 mm on the left side |
| Utilities | 230 VAC 1~ 3.5 kVA · CDA 0.5–0.6 MPa (~150 NL/min peak) · PN₂ 0.2 MPa (~50 NL per cycle) · LAN · exhaust for the ejectors |
| Cleanliness | 2× FFU H14 gives ISO 14644-1 class 5 inside at +5…10 Pa. Use ESD-safe panels and an ionizer over the well |
| Mass | ≈ 520 kg; check the pedestal point load with fab civil |

---

## 6. Build plan
1. **Order long-lead items first:** robot (8–16 weeks), ROPEX, V90/motor, PNOZmulti, the FFUs.
2. **Frame:** order cut and tapped 2020 from `cut_list.csv` (MISUMI does cut-to-length and end tapping). Assemble the bottom ring → posts → bed (doubled) → mid/top rings → plates. Square the frame to ≤ 1 mm per metre diagonal.
3. **Pedestal:** set and anchor it, level ±0.1 mm/m, then fit the frame around it with no contact (5 mm gap + gasket).
4. **Mechanics:** fit the stations on the bed plate using the positions in `parts.json`/STEP. Then the bag well and lift, the sealer gantry, the conveyor and the labeller.
5. **Panel build:** have it built to the electrical PDF. Wire numbers come from `io_map.csv`; ask the panel shop for an EPLAN conversion.
6. **Commissioning:**
   1. I/O check against the map.
   2. Robot: DCS zones and payload ID, then teach the points.
   3. Servo: tune with V-ASSISTANT; set homing and soft limits.
   4. Process: sealing trials (temperature/time against peel test). Measure vacuum leak-down on 20 packs.
7. **FAT/SAT:** check cycle time, 100 dry cycles, 50 wafer-dummy cycles, every safety function validated, then a particle test inside the cell (ISO 5).

> **Rev A is a concept design.** Before ordering: confirm the carrier dimensions and flange geometry with your carrier vendor, swap the simplified envelopes for vendor STEP files, and have a qualified engineer check the frame, electrical and safety design against your fab's rules.

## 7. References
* Entegris A300 FOUP datasheet (25-wafer carrier envelope 426 × 355 × 338 mm, 5.4 kg empty): https://www.entegris.com/content/dam/product-assets/a300foups/datasheet-a300foups.pdf
* Entegris Spectra FOUP datasheet (4.2 kg empty / 7.3 kg loaded): https://www.entegris.com/content/dam/product-assets/spectrafoups/datasheet-spectrafoups.pdf
* SEMI E47.1 FOUP mechanical specification: https://store-us.semi.org/products/e04701-semi-e47-1-mechanical-specification-for-foups-used-to-transport-and-store-300-mm-wafers
* FANUC CRX-20iA/L datasheet (20 kg, 1418 mm, 41 kg): https://www.fanucamerica.com/products/robot/crx-20ia-l
* Commercial reference cells: cts AutoBagging Tool (Stäubli robots, RFID, vacuum test) https://www.automate.org/robotics/case-studies/fully-automated-fosb-bagging-with-cleanroom-robots/boa · SHUZ TUNG wafer-shipper packing machine https://industry.meettaiwan.com/smartmachinery/en-us/product/detail/SHUZ-TUNG-Wafer-Shippers-Automatic-Packing-Machine-SUP · ABB FOSB packing/unpacking https://new.abb.com/news/detail/95783/cstmr-the-fully-automated-fosb-packingunpacking-solution-for-the-semiconductor-industry
