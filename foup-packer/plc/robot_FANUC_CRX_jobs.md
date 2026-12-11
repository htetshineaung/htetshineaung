# FANUC CRX-20iA/L job programs (R-30iB Mini Plus), Rev B

Use these as the specification for the TP programs (write them on the tablet TP or in ROBOGUIDE).
The PLC handshake is in `AFP_Types_and_Blocks.scl` → `FB_Robot`; the job calls are in `AFP_Main.scl`
(steps 10, 30, 34, 45).

Cell coordinates (frame origin = left-front frame corner, floor level, mm; see `cad/parts.json`):

| Item | X | Y | Z |
|---|---|---|---|
| Robot base (J1 axis) | 1000 | 900 | 810 (deck) |
| Input LP kinematic plate centre (carrier seat 900) | 360 | 400 | 900 |
| PE bag magazine (front file) | 150–1100 | 1290–1410 | stack top ≈ 900 |
| ALU bag magazine (rear file) | 150–1100 | 1440–1560 | stack top ≈ 900 |
| Bag well centre / bag head | 1650 | 960 | ALU cups 1200, PE cups 950 |
| Label applicator (tamps toward −Y onto the back plate) | 1650 | ≈1240 | 1070 |

## I/O mapping (PROFINET I-device, 8 bytes in / 8 bytes out)
| Robot signal | PLC address | Meaning |
|---|---|---|
| DI[101] | %Q200.0 R_Enable | enable (wired to UOP *IMSTP, *HOLD, *SFSPD logic) |
| DI[102] | %Q200.1 R_Start | start the job (rising edge) |
| DI[103] | %Q200.2 R_Reset | fault reset |
| DI[104] | %Q200.3 R_Pause | hold |
| DI[105] | %Q200.4 R_E84Lock | input LP E84 hand-off active: **do not enter the LP zone** |
| GI[1] (8 bit) | %QB201 R_JobNo | job number |
| DO[101] | %I200.0 R_Ready | CMDENBL & no job running |
| DO[102] | %I200.1 R_Busy | job running |
| DO[103] | %I200.2 R_JobDone | job finished (stays on until R_Start goes low) |
| DO[104] | %I200.3 R_AtHome | at HOME (DCS reference position) |
| DO[105] | %I200.4 R_InLPZone | TCP in input-LP zone (also a DCS safe output to the PNOZmulti) |
| DO[106] | %I200.5 R_InWellZone | TCP in bag-head zone |
| DO[107] | %I200.6 R_GripClosed | gripper closed and carrier detected |
| DO[108] | %I200.7 R_Alarm | robot fault |
| GO[1] | %IB201 R_JobEcho | number of the finished job |
| RO[1]/RO[2] | EE connector | gripper valve open/close (SMC SY3220 on the arm) |
| RO[3] | EE connector | bag vacuum cups (SMC ZK2 ejector on the EOAT) |
| RI[1]/RI[2] | EE connector | gripper open/closed (PGN-plus-P MMS 22 sensors) |
| RI[3] | EE connector | bag vacuum OK |

The EOAT is the SCHUNK PGN-plus-P 125 with flange hooks for the SEMI E47.1 top flange, plus a 4-cup
bag paddle (ZP3 Ø20 cups) on the side of the gripper body. J6 turns 90° to choose between them.

## Main program `PNS0001` / `MAIN`
```
1: LBL[1]
2:  DO[101 Ready]=ON
3:  WAIT DI[102 Start]=ON
4:  DO[101 Ready]=OFF ; DO[102 Busy]=ON
5:  R[1]=GI[1]
6:  SELECT R[1]=1,CALL JOB_BAG_ALU
7:         =2,CALL JOB_BAG_PE
8:         =3,CALL JOB_HOME
9:         =5,CALL JOB_CARRIER
10:       ELSE,UALM[1]
11: GO[1]=R[1] ; DO[102 Busy]=OFF ; DO[103 Done]=ON
12: WAIT DI[102 Start]=OFF
13: DO[103 Done]=OFF
14: JMP LBL[1]
```

## JOB 1 `JOB_BAG_ALU`: outer ALU bag from the rear magazine to the bag-head ALU openers (PLC step 30)
1. J P[HOME] → L P[ALU_MAG_APPROACH] above the rear file. The stack height comes from R[11] (count) or a
   touch-down search with the CRX force sensor.
2. RO[3] vacuum ON, go down until RI[3] is ON or force > 10 N, lift 30 mm slowly (peel one bag).
3. Move to P[ALU_PRESENT]: bag mouth edge up, in the plane of the ALU opener cups (Z 1200).
   The PLC switches the head cups on (`Y_ALUCupVac`) after 2 s in step 30.
4. WAIT 0.5 s, RO[3] OFF + blow-off, L P[ALU_CLEAR] → P[HOME]. The PLC opens the mouth in step 32.

## JOB 2 `JOB_BAG_PE`: inner PE bag into the open ALU bag (PLC step 34)
Same as job 1 from the front file (R[12] count), but P[PE_PRESENT] is 250 mm lower (PE cups at Z 950),
**inside** the open ALU mouth. Approach straight down through the ALU mouth at ≤ 150 mm/s and keep the
paddle ≥ 30 mm from the ALU film. The PLC opens the PE mouth in step 36.

## JOB 5 `JOB_CARRIER`: input LP → into the PE bag, back plate turned to the label side (PLC step 45)
1. `WAIT DI[105 E84Lock]=OFF` before leaving HOME (an OHT/AGV hand-off may be running on the input LP).
2. J P[HOME] → J P[LP_APPROACH] (100 mm above the top flange) → L P[LP_PICK] 150 mm/s, FINE.
3. RO[1] gripper close (hooks under the E47.1 top flange). Wait RI[2] closed and carrier detected.
4. L P[LP_LIFT] +15 mm slowly (clear the kinematic pins), then +200 mm. DO[105 InLPZone] OFF once clear.
5. J P[WELL_APPROACH]: carrier over the well, **rotated 180° about Z** (J6) from its load-port orientation,
   so the door faces −Y and the **back plate faces +Y toward the label applicator**.
   Keep the carrier level (max tilt 5°) and the acceleration ≤ 0.3 g: the wafers are only held by the cassette
   teeth while the door is on.
6. L P[WELL_PLACE] 80 mm/s straight down through both open mouths onto the lift platform (LiftReceive 330 mm).
   Contact stop at 15 N.
7. RO[2] gripper open, L P[WELL_CLEAR] +250 mm, J P[HOME].

## JOB 3 `JOB_HOME`
Go to HOME from any taught area through safe via-points (CRX "Home" plugin or position registers).
If DI[105 E84Lock] is ON and the TCP is in the LP zone, leave the zone upward first.

## Teach / DCS settings
- **Payload**: PAYLOAD[1] = carrier 9 kg + EOAT 3.8 kg; PAYLOAD[2] = EOAT + bag 4.0 kg. Run payload identification.
- **DCS**: Cartesian position check (cell box). A user model for the input-LP zone drives the safe output
  to the PNOZmulti (muting of the input curtain while the robot is in the zone is **not** allowed while
  E84Lock is on). Speed limit 1000 mm/s with the carrier gripped. Joint limits.
- The output LP is never entered by the robot: the pusher moves the pack onto it.
- The collaborative contact stop stays enabled, but the cell is guarded, so normal speed is allowed inside the fence.
