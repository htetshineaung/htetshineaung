# FANUC CRX-20iA/L job programs (R-30iB Mini Plus)

Use these as the specification for the TP programs (write them on the tablet TP or in ROBOGUIDE).
The PLC handshake is described in `AFP_Types_and_Blocks.scl` → `FB_Robot`.

## I/O mapping (PROFINET I-device, 8 bytes in / 8 bytes out)
| Robot signal | PLC address | Meaning |
|---|---|---|
| DI[101] | %Q200.0 R_Enable | enable (wired to UOP *IMSTP, *HOLD, *SFSPD logic) |
| DI[102] | %Q200.1 R_Start | start the job (rising edge) |
| DI[103] | %Q200.2 R_Reset | fault reset |
| GI[1] (8 bit) | %QB201 R_JobNo | job number |
| DO[101] | %I200.0 R_Ready | CMDENBL & no job running |
| DO[102] | %I200.1 R_Busy | job running |
| DO[103] | %I200.2 R_JobDone | job finished (stays on until R_Start goes low) |
| DO[104] | %I200.3 R_AtHome | at HOME (DCS reference position) |
| DO[105] | %I200.4 R_InLPZone | TCP in load-port zone (also as a DCS safe output to PNOZmulti) |
| DO[106] | %I200.5 R_InWellZone | TCP in bag-well zone |
| DO[107] | %I200.6 R_GripClosed | gripper closed and carrier detected |
| DO[108] | %I200.7 R_Alarm | robot fault |
| GO[1] | %IB201 R_JobEcho | number of the finished job |
| RO[1]/RO[2] | EE connector | gripper valve open/close (SMC SY3220 on the arm) |
| RO[3] | EE connector | bag vacuum cups (SMC ZK2 ejector on the EOAT) |
| RI[1]/RI[2] | EE connector | gripper open/closed (PGN-plus-P MMS 22 sensors) |
| RI[3] | EE connector | bag vacuum OK |

## Main program `PNS0001` / `MAIN`
```
1: LBL[1]
2:  DO[101 Ready]=ON
3:  WAIT DI[102 Start]=ON
4:  DO[101 Ready]=OFF ; DO[102 Busy]=ON
5:  R[1]=GI[1]
6:  SELECT R[1]=1,CALL JOB_BAG
7:         =2,CALL JOB_CARRIER
8:         =3,CALL JOB_HOME
9:        ELSE,UALM[1]
10: GO[1]=R[1] ; DO[102 Busy]=OFF ; DO[103 Done]=ON
11: WAIT DI[102 Start]=OFF
12: DO[103 Done]=OFF
13: JMP LBL[1]
```

## JOB_BAG: take a bag from the magazine and drape it into the well
1. J P[HOME] → L P[MAG_APPROACH] (above the stack; the stack height comes from a counter in R[10] or a touch-down search with the CRX force sensor).
2. RO[3] vacuum ON, go down until RI[3] is ON or the force goes above 10 N, then lift 30 mm slowly (peel the bag off the stack).
3. Move over the well with the bag mouth edge first, L P[WELL_DRAPE] 100 mm/s. The well cups and slides open the mouth (PLC step 35).
4. Wait for DI[PLC bag open], then RO[3] OFF and blow off. L P[WELL_CLEAR] → P[HOME].

## JOB_CARRIER: load port → bag well
1. J P[HOME] → J P[LP_APPROACH] (100 mm above the top flange) → L P[LP_PICK] 150 mm/s, FINE.
2. RO[1] gripper close (the hooks go under the SEMI E47.1 top robotic flange). Wait until RI[2] closed and carrier detected.
3. L P[LP_LIFT] +15 mm slowly (to clear the kinematic pins), then +200 mm.
4. J P[WELL_APPROACH] (carrier centred over the open bag, door facing +Y).
   Keep the carrier level (max tilt 5°) and the acceleration ≤ 0.3 g: the wafers are not clamped by the door.
5. L P[WELL_PLACE] 80 mm/s down onto the lift platform (at LiftReceive). Use a CRX contact stop at 15 N.
6. RO[2] gripper open, L P[WELL_CLEAR] +250 mm, then J P[HOME].

## JOB_HOME: go to HOME from any taught area through safe via-points (use the CRX "Home" plugin or position registers).

## Double bagging
Do not try to grip a bagged carrier through the film. Load pre-nested bag-in-bag sets (inner PE + outer MBB) into the magazine.
One evacuate/seal then closes both bags together. For two separate seals, add a second well and sealer (option).

## Teach / DCS settings
- **Payload**: PAYLOAD[1] = carrier 9 kg + EOAT 3.5 kg; centre of gravity from the CAD model; run the payload identification.
- **DCS**: Cartesian position check (cell box), an Lp-zone user model that drives the safe output to the PNOZmulti, a speed limit of 1000 mm/s when the carrier is gripped, and the joint limits.
- **Collaborative** contact stop stays enabled, but the cell is guarded, so normal speed is allowed inside the fence.
