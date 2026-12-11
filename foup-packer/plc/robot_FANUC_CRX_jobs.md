# FANUC CRX-20iA/L job programs (R-30iB Mini Plus), Rev C

Use these as the specification for the TP programs (write them on the tablet TP or in ROBOGUIDE).
The PLC handshake is in `AFP_Types_and_Blocks.scl` → `FB_Robot`; the job calls are in `AFP_Main.scl`
(steps 10, 30, 34, 45).

**Rev C changes:** the robot never leaves the guarded cell. The input carrier is brought IN by the shuttle
stage (pick at the inner position). Bags are picked with the 8-cup **octopus** gripper from two refill drawers
that face each other across a picking aisle. The output pack leaves the well on the roller-top lift, so the
robot never touches the output side.

Cell coordinates (frame origin = left-front frame corner, floor level, mm; see `cad/parts.json`):

| Item | X | Y | Z |
|---|---|---|---|
| Robot base (J1 axis) | 1000 | 650 | 810 (deck) |
| Input shuttle INNER pick: kinematic plate centre (carrier seat 900) | 360 | 260 | 900 |
| Input shuttle OUTER (OHT/AGV/operator hand-off, outside the guard) | 360 | −330 | 900 |
| PE drawer stack, picking face **+Y** at Y 1173 | 30–910 | 1150–1173 | 915–1675 (mouth up) |
| ALU drawer stack, picking face **−Y** at Y 1447 | 30–910 | 1447–1470 | 915–1735 (mouth up) |
| Picking aisle between the drawers | 20–920 | 1180–1440 | — |
| Bag well centre / bag head | 1650 | 960 | ALU cups 1200, PE cups 950 |
| Label applicator (tamps toward −Y onto the back plate) | 1650 | ≈1240 | 1070 |

## I/O mapping (PROFINET I-device)
| Robot signal | PLC address | Meaning |
|---|---|---|
| DI[101] | %Q200.0 R_Enable | enable (wired to UOP *IMSTP, *HOLD, *SFSPD logic) |
| DI[102] | %Q200.1 R_Start | start the job (rising edge) |
| DI[103] | %Q200.2 R_Reset | fault reset |
| DI[104] | %Q200.3 R_Pause | hold |
| DI[105] | %Q200.4 R_ShuttleLock | shuttle not at INNER or moving: **do not enter the pick zone** |
| DI[106] | %Q202.0 R_VacA_OK | octopus zone A (4 inner cups) vacuum ≥ threshold |
| DI[107] | %Q202.1 R_VacB_OK | octopus zone B (4 outer cups) vacuum ≥ threshold |
| DI[108] | %Q202.2 R_BagOK | exactly one bag on the cups (present AND NOT double) |
| DI[109] | %Q202.3 R_DrawerOK | both drawers closed + locked (aisle may be entered) |
| GI[1] (8 bit) | %QB201 R_JobNo | job number |
| DO[101] | %I200.0 R_Ready | CMDENBL & no job running |
| DO[102] | %I200.1 R_Busy | job running |
| DO[103] | %I200.2 R_JobDone | job finished (stays on until R_Start goes low) |
| DO[104] | %I200.3 R_AtHome | at HOME (DCS reference position) |
| DO[105] | %I200.4 R_InLPZone | TCP in the input pick zone (DCS safe output also to the PNOZmulti) |
| DO[106] | %I200.5 R_InWellZone | TCP in bag-head zone |
| DO[107] | %I200.6 R_GripClosed | gripper closed and carrier detected |
| DO[108] | %I200.7 R_Alarm | robot fault |
| DO[109] | %I202.0 R_VacA_Req | octopus zone A suction ON |
| DO[110] | %I202.1 R_VacB_Req | octopus zone B suction ON |
| DO[111] | %I202.2 R_Blow_Req | octopus blow-off (release) |
| GO[1] | %IB201 R_JobEcho | number of the finished job |
| RO[1]/RO[2] | EE connector | gripper valve open/close (SMC SY3220 on the arm) |
| RI[1]/RI[2] | EE connector | gripper open/closed (PGN-plus-P MMS 22 sensors) |

The octopus ejectors (2 × Schmalz SCPSi, IO-Link) are driven by the PLC on the robot's request, so their
vacuum level and leak diagnostics reach the HMI and host as well.

## EOAT (dual tool on J6)
- **Carrier side** (pointing −Z): SCHUNK PGN-plus-P 125 with flange hooks for the SEMI E47.1 top flange,
  plus an inductive sensor that sees the flange.
- **Bag side** (pointing sideways, +X of the tool flange): **octopus gripper**.
  - Hub: Al 6061 anodized, with a 2-zone manifold.
  - Arms: 8 × Loc-Line ESD 1/4" ball-and-socket arms. Set them once at commissioning, then lock them.
  - Cups: 8 × 1.5-fold bellows cups, Ø30, each with a flow-restrictor valve.
    - Zone A = 4 inner cups, close to the bag mouth.
    - Zone B = 4 outer cups, spread 600 mm across the bag width.
  - Sensors: fibre sensor "bag on cups" and an ultrasonic double-sheet fork on the hub.
- J6 turns ±90° to switch between the carrier tool and the bag tool.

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

## JOB 1 `JOB_BAG_ALU`: outer ALU bag from the ALU drawer to the bag-head ALU openers (PLC step 30)
1. `WAIT DI[109 DrawerOK]=ON`. J P[HOME] → J P[AISLE_TOP]: octopus vertical, cups facing **−Y**
   (toward the ALU stack), 200 mm above the aisle.
2. L P[ALU_APPROACH] down into the aisle, cups 40 mm from the stack face, the zone A cups 60 mm under
   the bag mouth.
3. DO[109] + DO[110] suction ON. L toward −Y at 80 mm/s until DI[106] and DI[107] are ON or the force
   exceeds 8 N (the bellows absorb ±10 mm).
4. **Peel:** L +Y 15 mm slowly (the separation fingers hold the second bag), then up 40 mm.
   - Check `DI[108 BagOK]`. If OFF (no bag or double bag):
     - DO[111] blow-off back onto the stack;
     - R[20] retry counter; after 3 retries UALM "bag pick".
5. L up out of the aisle at ≤ 300 mm/s (a big bag flaps), then J to P[ALU_PRESENT]:
   - bag mouth edge up, in the plane of the ALU head cups (Z 1200);
   - the head cups switch on after 2 s in step 30.
6. WAIT 0.5 s, then DO[109]/DO[110] OFF with a 150 ms DO[111] blow-off pulse. L P[ALU_CLEAR] → P[HOME].

## JOB 2 `JOB_BAG_PE`: inner PE bag from the PE drawer into the open ALU bag (PLC step 34)
Same as job 1, with these differences:
- Cups face **+Y**, toward the PE stack.
- P[PE_PRESENT] is 250 mm lower (PE cups at Z 950), **inside** the open ALU mouth.
- Go straight down through the ALU mouth at ≤ 150 mm/s and keep the cups ≥ 30 mm from the ALU film.

The PLC opens the PE mouth in step 36.

## JOB 5 `JOB_CARRIER`: shuttle INNER → into the PE bag, back plate turned to the label side (PLC step 45)
1. `WAIT DI[105 ShuttleLock]=OFF` (stage at INNER, stopped, shutter closed behind it).
2. J P[HOME] → J P[PICK_APPROACH] (100 mm above the top flange at X 360 / Y 260) → L P[PICK] 150 mm/s, FINE.
3. RO[1] gripper close (hooks under the E47.1 top flange). Wait RI[2] closed and carrier detected.
4. L P[PICK_LIFT] +15 mm slowly (clear the kinematic pins), then +200 mm. DO[105 InLPZone] OFF once clear.
   The PLC then sends the empty stage back out for the next OHT drop.
5. J P[WELL_APPROACH]: carrier over the well, **rotated about Z** so the **back plate faces +Y**, toward
   the label applicator. The back plate is the clear plate with the two vertical metal bars.
   - Keep the carrier level (max tilt 5°).
   - Keep acceleration ≤ 0.3 g: while the door is on, only the cassette teeth hold the wafers.
6. L P[WELL_PLACE] 80 mm/s straight down through both open mouths onto the roller deck of the lift
   (LiftReceive). Contact stop at 15 N.
7. RO[2] gripper open, L P[WELL_CLEAR] +250 mm, J P[HOME].

## JOB 3 `JOB_HOME`
Go to HOME from any taught area through safe via-points (CRX "Home" plugin or position registers).
If the TCP is in the aisle or the pick zone, leave it upward first.

## Teach / DCS settings
- **Payload**:
  - PAYLOAD[1] = carrier 9 kg + EOAT 4.6 kg (with the octopus);
  - PAYLOAD[2] = EOAT + ALU bag 4.8 kg.
  - Run payload identification.
- **DCS**:
  - Cartesian position check (cell box), so the robot never reaches through a port tunnel.
  - A user model for the pick zone drives a safe output to the PNOZmulti. Robot in the zone AND the input
    shutter not closed = Stop Cat 1.
  - A user model for the picking aisle: speed ≤ 250 mm/s inside it, because a drawer may be opened next to
    the robot.
  - Speed limit 1000 mm/s with the carrier gripped.
  - Joint limits.
- The robot never enters the output side: the roller-top lift and zones 1/2 move the pack.
- The collaborative contact stop stays enabled. The cell is guarded, so normal speed is allowed inside.
