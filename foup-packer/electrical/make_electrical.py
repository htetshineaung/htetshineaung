"""
Electrical design generator for the Auto FOUP Packer.

The I/O list below is the single source of truth. Running this script writes:
  io_map.csv                 every I/O point: address, tag, device, terminal, wire no.
  plc_tags_TIA.csv           tag table (Name;Path;DataType;LogicalAddress;Comment)
  FOUP_Packer_Electrical_A3.pdf
        1  Power distribution (230 VAC single line)
        2  24 VDC distribution & protection
        3  Safety circuit (PNOZmulti 2)
        4  Network topology (PROFINET / Ethernet)
        5+ PLC I/O wiring sheets (generated from the I/O list)
        last  Cabinet layout (DIN rails, ducts) 800x600
Device tags follow IEC 81346 style: =CELL+CAB-A1 (PLC), -Q (breakers),
-T (PSU), -K (relays/safety), -X (terminals), -B (sensors), -Y (valves).
"""
import csv
import datetime
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
DATE = datetime.date.today().isoformat()

# ------------------------------------------------------------------- I/O list
# (address, tag, description, device tag, device / part, signal type)
IO = [
    # ---- CPU 1215C DC/DC/DC onboard DI (-A1)
    ("%I0.0", "IN_Present", "Input LP: carrier present", "-B101", "Omron E3Z-LS81 (BGS)", "DI PNP"),
    ("%I0.1", "IN_Placed1", "Input LP: placement pin 1", "-B102", "Omron EE-SX672P slot sensor", "DI PNP"),
    ("%I0.2", "IN_Placed2", "Input LP: placement pin 2", "-B103", "Omron EE-SX672P slot sensor", "DI PNP"),
    ("%I0.3", "IN_Placed3", "Input LP: placement pin 3", "-B104", "Omron EE-SX672P slot sensor", "DI PNP"),
    ("%I0.4", "DRW_PE_InPlace", "PE drawer fully home (slide end)", "-B201", "Omron E2E-X5E1", "DI PNP"),
    ("%I0.5", "MAG_PE_Low", "PE stack low (<5 bags, follower)", "-B202", "Omron E2E-X5E1", "DI PNP"),
    ("%I0.6", "HEAD_ALU_Detect", "Bag head: ALU bag mouth detected", "-B301", "Keyence FS-N41P + FU-35FA", "DI PNP"),
    ("%I0.7", "WELL_CarrierIn", "Bag well: carrier on lift platform", "-B302", "Omron E3Z-LS81", "DI PNP"),
    ("%I1.0", "Z0_PackOnDeck", "Roller-top lift: pack on deck", "-B501", "Omron E3Z-LS81", "DI PNP"),
    ("%I1.1", "Z0_PackAtExit", "Roller-top lift: pack at -Y exit edge", "-B502", "Omron E3Z-R61 retro", "DI PNP"),
    ("%I1.2", "OUT_Z2_Mid", "Output port zone 2: pack mid-zone (approach slow-down)", "-B601", "Omron E3Z-R61 retro", "DI PNP"),
    ("%I1.3", "OUT_Seated", "Output LP: pack seated at front stopper", "-B602", "Omron E3Z-R61 retro", "DI PNP"),
    ("%I1.4", "SEAL_JawOpen", "Sealer jaws open", "-B401", "SMC D-M9PL", "DI PNP"),
    ("%I1.5", "SEAL_JawClosed", "Sealer jaws closed", "-B402", "SMC D-M9PL", "DI PNP"),
    # ---- SM1221 DI16 (-A2) slot 2
    ("%I2.0", "NOZ_Retracted", "Vac/N2 nozzle retracted", "-B403", "SMC D-M9PL", "DI PNP"),
    ("%I2.1", "NOZ_Extended", "Vac/N2 nozzle in ALU bag", "-B404", "SMC D-M9PL", "DI PNP"),
    ("%I2.2", "ALUO_A_Retracted", "ALU opener A retracted", "-B303", "SMC D-M9PL (MXQ16)", "DI PNP"),
    ("%I2.3", "ALUO_A_Extended", "ALU opener A extended", "-B304", "SMC D-M9PL (MXQ16)", "DI PNP"),
    ("%I2.4", "ALUO_B_Retracted", "ALU opener B retracted", "-B305", "SMC D-M9PL (MXQ16)", "DI PNP"),
    ("%I2.5", "ALUO_B_Extended", "ALU opener B extended", "-B306", "SMC D-M9PL (MXQ16)", "DI PNP"),
    ("%I2.6", "CLAMP_Open", "ALU gather clamp open", "-B307", "SMC D-M9PL", "DI PNP"),
    ("%I2.7", "CLAMP_Closed", "ALU gather clamp closed", "-B308", "SMC D-M9PL", "DI PNP"),
    ("%I3.0", "ALU_CupVacOK", "ALU opener cups vacuum OK", "-B309", "SMC ZSE20B-N (OUT1)", "DI PNP"),
    ("%I3.1", "ROPEX_AlarmNC", "ROPEX sealer controller OK (NC alarm)", "-A41", "ROPEX RES-5010 ALARM out", "DI"),
    ("%I3.2", "ROPEX_Ready", "ROPEX ready / calibrated", "-A41", "ROPEX RES-5010", "DI"),
    ("%I3.3", "LBL_Ready", "Label applicator ready", "-A61", "Zebra ZE511 + applicator I/F", "DI"),
    ("%I3.4", "LBL_Done", "Label applied (tamp home)", "-A61", "applicator", "DI"),
    ("%I3.5", "LBL_Error", "Label printer/applicator error", "-A61", "applicator", "DI"),
    ("%I3.6", "CDA_PressOK", "CDA pressure >= 0.45 MPa", "-B901", "SMC ISE20B-P", "DI PNP"),
    ("%I3.7", "N2_PressOK", "N2 pressure >= 0.15 MPa", "-B902", "SMC ISE20B-P", "DI PNP"),
    # ---- SM1221 DI16 (-A3) slot 3
    ("%I4.0", "SAF_OK", "Safety controller: all safety OK (status)", "-K10", "Pilz PNOZmulti 2 status", "DI"),
    ("%I4.1", "SAF_DoorsLocked", "Service doors closed & locked", "-K10", "PNOZmulti status", "DI"),
    ("%I4.2", "SAF_InShutterSafe", "Input port shutter closed & locked (safe)", "-K10", "PNOZmulti status (BNS260 -B13)", "DI"),
    ("%I4.3", "PB_Start", "Push button START (green, lit)", "-S11", "Schneider XB5AW33B5", "DI"),
    ("%I4.4", "PB_Stop", "Push button STOP (NC)", "-S12", "Schneider XB5AA42", "DI"),
    ("%I4.5", "PB_Reset", "Push button RESET (blue, lit)", "-S13", "Schneider XB5AW36B5", "DI"),
    ("%I4.6", "SW_Auto", "Mode selector AUTO", "-S14", "Schneider XB5AG03 key 3-pos", "DI"),
    ("%I4.7", "SW_Manual", "Mode selector MANUAL", "-S14", "Schneider XB5AG03 key 3-pos", "DI"),
    ("%I5.0", "OUT_M1_Err", "Output MDR zone 1 (inside) error", "-A51", "Interroll DriveControl 20", "DI"),
    ("%I5.1", "OUT_M2_Err", "Output MDR zone 2 (port) error", "-A52", "Interroll DriveControl 20", "DI"),
    ("%I5.2", "FFU1_Alarm", "FFU 1 alarm (NC)", "-M71", "FFU EC fan alarm relay", "DI"),
    ("%I5.3", "FFU2_Alarm", "FFU 2 alarm (NC)", "-M72", "FFU EC fan alarm relay", "DI"),
    ("%I5.4", "CAB_TempOK", "Cabinet thermostat OK", "-B81", "Rittal SK 3110 thermostat", "DI"),
    ("%I5.5", "PSU_DCOK", "24V PSUs DC-OK + CBM no trip", "-T1/-F20", "MEAN WELL DR-UPS / Phoenix CBM", "DI"),
    ("%I5.6", "SAF_OutShutterSafe", "Output port shutter closed & locked (safe)", "-K10", "PNOZmulti status (BNS260 -B14)", "DI"),
    ("%I5.7", "KEY_AMHS_Auto", "Port access key: AMHS (E84) auto / manual", "-S15", "Schneider XB5AG21 key", "DI"),
    # ---- SM1221 DI16 (-A6) slot 6 : PE fold, magazines, output LP
    ("%I6.0", "DRW_ALU_InPlace", "ALU drawer fully home (slide end)", "-B203", "Omron E2E-X5E1", "DI PNP"),
    ("%I6.1", "MAG_ALU_Low", "ALU stack low (<5 bags, follower)", "-B204", "Omron E2E-X5E1", "DI PNP"),
    ("%I6.2", "HEAD_PE_Detect", "Bag head: PE bag mouth detected", "-B310", "Keyence FS-N41P + FU-35FA", "DI PNP"),
    ("%I6.3", "PE_CupVacOK", "PE opener cups vacuum OK", "-B311", "SMC ZSE20B-N", "DI PNP"),
    ("%I6.4", "PEO_Retracted", "PE openers retracted", "-B312", "SMC D-M9PL (MXQ8)", "DI PNP"),
    ("%I6.5", "PEO_Extended", "PE openers extended (mouth open)", "-B313", "SMC D-M9PL (MXQ8)", "DI PNP"),
    ("%I6.6", "TUCK_Home", "PE short-side tuckers home", "-B314", "SMC D-M9PL", "DI PNP"),
    ("%I6.7", "TUCK_Work", "PE short-side tuckers tucked", "-B315", "SMC D-M9PL", "DI PNP"),
    ("%I7.0", "FOLD_Home", "PE long-side fold paddles home", "-B316", "SMC D-M9PL (MSQB)", "DI PNP"),
    ("%I7.1", "FOLD_Work", "PE long-side fold paddles folded", "-B317", "SMC D-M9PL (MSQB)", "DI PNP"),
    ("%I7.2", "HD_Up", "PE hold-down plate up", "-B318", "SMC D-M9PL", "DI PNP"),
    ("%I7.3", "HD_Down", "PE hold-down plate down (fold pressed)", "-B319", "SMC D-M9PL", "DI PNP"),
    ("%I7.4", "LBL_BackFace", "Pack back-plate face at label position", "-B320", "Keyence LR-ZB250CP", "DI PNP"),
    ("%I7.5", "OUT_StopperUp", "Output LP stopper up", "-B603", "SMC D-M9PL", "DI PNP"),
    ("%I7.6", "OUT_StopperDown", "Output LP stopper down", "-B604", "SMC D-M9PL", "DI PNP"),
    ("%I7.7", "SPARE_I77", "spare", "", "", "DI"),
    # ---- SM1221 DI16 (-A7) slot 7 : SEMI E84 from active equipment (OHT / AGV)
    ("%I8.0", "IN_E84_VALID", "Input LP E84 VALID", "-A84", "Hokuyo DMS (input LP)", "DI E84"),
    ("%I8.1", "IN_E84_CS_0", "Input LP E84 CS_0", "-A84", "Hokuyo DMS", "DI E84"),
    ("%I8.2", "IN_E84_CS_1", "Input LP E84 CS_1", "-A84", "Hokuyo DMS", "DI E84"),
    ("%I8.3", "IN_E84_TR_REQ", "Input LP E84 TR_REQ", "-A84", "Hokuyo DMS", "DI E84"),
    ("%I8.4", "IN_E84_BUSY", "Input LP E84 BUSY", "-A84", "Hokuyo DMS", "DI E84"),
    ("%I8.5", "IN_E84_COMPT", "Input LP E84 COMPT", "-A84", "Hokuyo DMS", "DI E84"),
    ("%I8.6", "IN_E84_CONT", "Input LP E84 CONT", "-A84", "Hokuyo DMS", "DI E84"),
    ("%I8.7", "IN_E84_Link", "Input LP PIO link OK (GO signal)", "-A84", "Hokuyo DMS GO", "DI E84"),
    ("%I9.0", "OUT_E84_VALID", "Output LP E84 VALID", "-A85", "Hokuyo DMS (output LP)", "DI E84"),
    ("%I9.1", "OUT_E84_CS_0", "Output LP E84 CS_0", "-A85", "Hokuyo DMS", "DI E84"),
    ("%I9.2", "OUT_E84_CS_1", "Output LP E84 CS_1", "-A85", "Hokuyo DMS", "DI E84"),
    ("%I9.3", "OUT_E84_TR_REQ", "Output LP E84 TR_REQ", "-A85", "Hokuyo DMS", "DI E84"),
    ("%I9.4", "OUT_E84_BUSY", "Output LP E84 BUSY", "-A85", "Hokuyo DMS", "DI E84"),
    ("%I9.5", "OUT_E84_COMPT", "Output LP E84 COMPT", "-A85", "Hokuyo DMS", "DI E84"),
    ("%I9.6", "OUT_E84_CONT", "Output LP E84 CONT", "-A85", "Hokuyo DMS", "DI E84"),
    ("%I9.7", "OUT_E84_Link", "Output LP PIO link OK (GO signal)", "-A85", "Hokuyo DMS GO", "DI E84"),
    # ---- SM1221 DI16 (-A9) slot 9 : Rev C port shutters, tunnels, output zones
    ("%I10.0", "IN_ShutterOpen", "Input port shutter fully open", "-B701", "SMC D-M9PL (MY1H25)", "DI PNP"),
    ("%I10.1", "IN_ShutterClosed", "Input port shutter closed", "-B702", "SMC D-M9PL (MY1H25)", "DI PNP"),
    ("%I10.2", "IN_TunnelClear", "Input tunnel through-beam clear", "-B703", "Omron E3Z-T61 pair", "DI PNP"),
    ("%I10.3", "IN_StageOut", "Input stage at OUTER (port) position", "-B704", "SMC LEFS40 auto switch", "DI PNP"),
    ("%I10.4", "IN_StageIn", "Input stage at INNER (pick) position", "-B705", "SMC LEFS40 auto switch", "DI PNP"),
    ("%I10.5", "OUT_ShutterOpen", "Output port shutter fully open", "-B711", "SMC D-M9PL (MY1H25)", "DI PNP"),
    ("%I10.6", "OUT_ShutterClosed", "Output port shutter closed", "-B712", "SMC D-M9PL (MY1H25)", "DI PNP"),
    ("%I10.7", "OUT_TunnelClear", "Output tunnel through-beam clear", "-B713", "Omron E3Z-T61 pair", "DI PNP"),
    ("%I11.0", "OUT_Z1_Entry", "Output zone 1 entry (pack on zone 1)", "-B605", "Omron E3Z-R61", "DI PNP"),
    ("%I11.1", "OUT_Z1_End", "Output zone 1 end (pack at shutter)", "-B606", "Omron E3Z-R61", "DI PNP"),
    ("%I11.2", "OUT_Z2_Entry", "Output zone 2 entry (pack leaving tunnel)", "-B607", "Omron E3Z-R61", "DI PNP"),
    ("%I11.3", "IN_ClampHook", "Input stage carrier clamp locked", "-B706", "SMC D-M9PL", "DI PNP"),
    ("%I11.4", "IN_PortEStop", "Input port E-stop not pressed (status)", "-K10", "PNOZmulti status", "DI"),
    ("%I11.5", "OUT_PortEStop", "Output port E-stop not pressed (status)", "-K10", "PNOZmulti status", "DI"),
    ("%I11.6", "SPARE_I116", "spare", "", "", "DI"),
    ("%I11.7", "SPARE_I117", "spare", "", "", "DI"),
    # ---- ET 200SP remote station (-A40, PROFINET) near the drawers / bag head: drawers, EOAT, exit, sealing
    ("%I20.0", "DRW_PE_Closed", "PE refill drawer closed & locked", "-B801", "Schmersal AZM40 (status)", "DI PNP"),
    ("%I20.1", "DRW_ALU_Closed", "ALU refill drawer closed & locked", "-B802", "Schmersal AZM40 (status)", "DI PNP"),
    ("%I20.2", "DRW_PE_Request", "PE drawer refill request button", "-S801", "Schneider XB5AW (lit)", "DI"),
    ("%I20.3", "DRW_ALU_Request", "ALU drawer refill request button", "-S802", "Schneider XB5AW (lit)", "DI"),
    ("%I20.4", "MAG_PE_Empty", "PE stack empty (follower at face)", "-B803", "Omron E2E-X5E1", "DI PNP"),
    ("%I20.5", "MAG_ALU_Empty", "ALU stack empty (follower at face)", "-B804", "Omron E2E-X5E1", "DI PNP"),
    ("%I20.6", "EOAT_BagPresent", "Octopus gripper: bag on cups", "-B805", "Keyence FS-N41P + FU-35FA", "DI PNP"),
    ("%I20.7", "EOAT_DoubleBag", "Octopus gripper: two bags picked", "-B806", "ultrasonic double-sheet (P+F UDC)", "DI PNP"),
    ("%I21.0", "EOAT_CarrierPresent", "EOAT hooks: FOUP flange present", "-B807", "Omron E2E-X3D1", "DI PNP"),
    ("%I21.1", "Z0_MDR_Err", "Roller-top lift MDR error", "-A53", "Interroll DriveControl 20", "DI"),
    ("%I21.2", "SEAL_PressOK", "Sealer jaw pressure OK", "-B407", "SMC ISE20", "DI PNP"),
    ("%I21.3", "N2_FlowOK", "N2 flow in range (switch out)", "-B406", "SMC PFMB7201 OUT1", "DI PNP"),
    ("%I21.4", "MAG_PE_Present", "PE bags present at face (fibre)", "-B201", "Keyence FU-77 + FS-N41P", "DI PNP"),
    ("%I21.5", "MAG_ALU_Present", "ALU bags present at face (fibre)", "-B203", "Keyence FU-77 + FS-N41P", "DI PNP"),
    ("%I21.6", "LIFT_DeckClear", "Lift deck path clear above well", "-B808", "Omron E3Z-T61", "DI PNP"),
    ("%I21.7", "SPARE_I217", "spare", "", "", "DI"),
    ("%Q20.0", "DRW_PE_Unlock", "PE drawer solenoid unlock", "-B801", "AZM40 lock input", "DQ"),
    ("%Q20.1", "DRW_ALU_Unlock", "ALU drawer solenoid unlock", "-B802", "AZM40 lock input", "DQ"),
    ("%Q20.2", "DRW_PE_LED_Refill", "PE drawer andon: REFILL (amber)", "-P801", "Patlite LED bar", "DQ"),
    ("%Q20.3", "DRW_ALU_LED_Refill", "ALU drawer andon: REFILL (amber)", "-P802", "Patlite LED bar", "DQ"),
    ("%Q20.4", "DRW_PE_LED_Open", "PE drawer andon: OK TO OPEN (green)", "-P801", "Patlite LED bar", "DQ"),
    ("%Q20.5", "DRW_ALU_LED_Open", "ALU drawer andon: OK TO OPEN (green)", "-P802", "Patlite LED bar", "DQ"),
    ("%Q20.6", "Z0_Run", "Roller-top lift MDR run", "-A53", "DriveControl 20 START", "DQ"),
    ("%Q20.7", "Z0_Dir", "Roller-top lift MDR direction", "-A53", "DriveControl 20 DIR", "DQ"),
    # ---- CPU onboard DQ (-A1)
    ("%Q0.0", "TWR_Red", "Signal tower red", "-P1", "Patlite LR6-302WJBW", "DQ"),
    ("%Q0.1", "TWR_Amber", "Signal tower amber", "-P1", "Patlite LR6", "DQ"),
    ("%Q0.2", "TWR_Green", "Signal tower green", "-P1", "Patlite LR6", "DQ"),
    ("%Q0.3", "TWR_Buzzer", "Signal tower buzzer", "-P1", "Patlite LR6", "DQ"),
    ("%Q0.4", "LMP_Start", "START button lamp", "-S11", "", "DQ"),
    ("%Q0.5", "LMP_Reset", "RESET button lamp", "-S13", "", "DQ"),
    ("%Q0.6", "ROPEX_Start", "ROPEX START (heat impulse)", "-A41", "RES-5010 ST", "DQ"),
    ("%Q0.7", "ROPEX_Reset", "ROPEX RESET", "-A41", "RES-5010 RS", "DQ"),
    ("%Q1.0", "DOOR_LockReq", "Request guard locking (AZM201)", "-K10", "PNOZmulti input (lock request)", "DQ"),
    ("%Q1.1", "ION_On", "Ionizer ON", "-A73", "SMC IZS42", "DQ"),
    # ---- SM1222 DQ16 (-A4) slot 4
    ("%Q2.0", "OUT_M1_Run", "Output MDR zone 1 (inside) run", "-A51", "DriveControl 20 START", "DQ"),
    ("%Q2.1", "OUT_M1_Dir", "Output MDR zone 1 direction", "-A51", "DriveControl 20 DIR", "DQ"),
    ("%Q2.2", "OUT_M2_Run", "Output MDR zone 2 (port) run", "-A52", "DriveControl 20 START", "DQ"),
    ("%Q2.3", "OUT_M2_Dir", "Output MDR zone 2 direction", "-A52", "DriveControl 20 DIR", "DQ"),
    ("%Q2.4", "LBL_Start", "Label print & apply start", "-A61", "applicator START", "DQ"),
    ("%Q2.5", "LBL_Reset", "Label applicator reset", "-A61", "applicator RESET", "DQ"),
    ("%Q2.6", "IN_LED_Load", "Input LP LED: READY TO LOAD", "-P21", "Patlite LED", "DQ"),
    ("%Q2.7", "IN_LED_Busy", "Input LP LED: BUSY / DO NOT TOUCH", "-P22", "Patlite LED", "DQ"),
    ("%Q3.0", "FFU_Enable", "FFU enable (via relay -K71)", "-K71", "Finder 38.51 relay", "DQ"),
    ("%Q3.1", "CAB_Light", "Cell LED light", "-E1", "24V LED bar", "DQ"),
    ("%Q3.2", "OUT_LED_Unload", "Output LP LED: READY TO UNLOAD", "-P23", "Patlite LED", "DQ"),
    ("%Q3.3", "OUT_LED_Busy", "Output LP LED: BUSY", "-P24", "Patlite LED", "DQ"),
    ("%Q3.4", "IN_LED_Auto", "Input LP LED: AMHS (E84) mode", "-P25", "Patlite LED", "DQ"),
    ("%Q3.5", "OUT_LED_Auto", "Output LP LED: AMHS (E84) mode", "-P26", "Patlite LED", "DQ"),
    ("%Q3.6", "SPARE_Q36", "spare", "", "", "DQ"),
    ("%Q3.7", "SPARE_Q37", "spare", "", "", "DQ"),
    # ---- SM1222 DQ16 (-A8) slot 8 : SEMI E84 to active equipment
    ("%Q4.0", "IN_E84_L_REQ", "Input LP E84 L_REQ", "-A84", "Hokuyo DMS", "DQ E84"),
    ("%Q4.1", "IN_E84_U_REQ", "Input LP E84 U_REQ", "-A84", "Hokuyo DMS", "DQ E84"),
    ("%Q4.2", "IN_E84_READY", "Input LP E84 READY", "-A84", "Hokuyo DMS", "DQ E84"),
    ("%Q4.3", "IN_E84_HO_AVBL", "Input LP E84 HO_AVBL", "-A84", "Hokuyo DMS", "DQ E84"),
    ("%Q4.4", "IN_E84_ES", "Input LP E84 ES (ON = no emergency)", "-A84", "Hokuyo DMS (via -K10 safe out)", "DQ E84"),
    ("%Q4.5", "OUT_E84_L_REQ", "Output LP E84 L_REQ", "-A85", "Hokuyo DMS", "DQ E84"),
    ("%Q4.6", "OUT_E84_U_REQ", "Output LP E84 U_REQ", "-A85", "Hokuyo DMS", "DQ E84"),
    ("%Q4.7", "OUT_E84_READY", "Output LP E84 READY", "-A85", "Hokuyo DMS", "DQ E84"),
    ("%Q5.0", "OUT_E84_HO_AVBL", "Output LP E84 HO_AVBL", "-A85", "Hokuyo DMS", "DQ E84"),
    ("%Q5.1", "OUT_E84_ES", "Output LP E84 ES (ON = no emergency)", "-A85", "Hokuyo DMS (via -K10 safe out)", "DQ E84"),
    ("%Q5.2", "SPARE_Q52", "spare", "", "", "DQ"),
    ("%Q5.3", "SPARE_Q53", "spare", "", "", "DQ"),
    ("%Q5.4", "SPARE_Q54", "spare", "", "", "DQ"),
    ("%Q5.5", "SPARE_Q55", "spare", "", "", "DQ"),
    ("%Q5.6", "SPARE_Q56", "spare", "", "", "DQ"),
    ("%Q5.7", "SPARE_Q57", "spare", "", "", "DQ"),
    # ---- SM1231 AI4 (-A5) slot 5
    ("%IW96", "AI_NozzleVac", "ALU bag pressure -101..0 kPa (1-5 V)", "-B405", "SMC PSE543A-R06 + PSE200", "AI 0-10V"),
    ("%IW98", "AI_N2Flow", "N2 flow 0-50 L/min (1-5 V)", "-B406", "SMC PFMB7501", "AI 0-10V"),
    ("%IW100", "AI_SealTemp", "ROPEX actual temperature 0-10 V", "-A41", "RES-5010 analog out", "AI 0-10V"),
    ("%IW102", "AI_CDAPress", "CDA pressure 0-1 MPa (1-5 V)", "-B901", "SMC ISE20B-P analog", "AI 0-10V"),
    # ---- SMC EX260-SPN1 valve island (PROFINET, -A30), 32 outputs, 16 stations
    ("%Q100.0", "Y_ALUO_A_Ext", "ALU opener A extend", "-Y301", "SMC SY3220 (double)", "PN valve"),
    ("%Q100.1", "Y_ALUO_A_Ret", "ALU opener A retract", "-Y301", "SMC SY3220", "PN valve"),
    ("%Q100.2", "Y_ALUO_B_Ext", "ALU opener B extend", "-Y302", "SMC SY3220", "PN valve"),
    ("%Q100.3", "Y_ALUO_B_Ret", "ALU opener B retract", "-Y302", "SMC SY3220", "PN valve"),
    ("%Q100.4", "Y_ALUCupVac", "ALU opener cups vacuum (ZK2)", "-Y303", "SMC SY3120", "PN valve"),
    ("%Q100.5", "Y_ALUCupBlow", "ALU opener cups blow-off", "-Y303", "SMC SY3120", "PN valve"),
    ("%Q100.6", "Y_Clamp_Close", "ALU gather clamp close", "-Y305", "SMC SY3220", "PN valve"),
    ("%Q100.7", "Y_Clamp_Open", "ALU gather clamp open", "-Y305", "SMC SY3220", "PN valve"),
    ("%Q101.0", "Y_Noz_Ext", "Nozzle extend", "-Y401", "SMC SY3220", "PN valve"),
    ("%Q101.1", "Y_Noz_Ret", "Nozzle retract", "-Y401", "SMC SY3220", "PN valve"),
    ("%Q101.2", "Y_NozVac", "Snorkel vacuum (Piab P6010 multistage ejector)", "-Y402", "SMC SY3120", "PN valve"),
    ("%Q101.3", "Y_NozN2", "Nozzle N2 purge", "-Y403", "SMC VX2 clean 2-port (via relay)", "PN valve"),
    ("%Q101.4", "Y_Jaw_Close", "Sealer jaws close", "-Y404", "SMC SY3220", "PN valve"),
    ("%Q101.5", "Y_Jaw_Open", "Sealer jaws open", "-Y404", "SMC SY3220", "PN valve"),
    ("%Q101.6", "Y_SealCool", "Sealer jaw cooling air", "-Y501", "SMC SY3120", "PN valve"),
    ("%Q101.7", "Y_NozBlow", "Snorkel filter blow-off (clean pulse)", "-Y502", "SMC SY3120", "PN valve"),
    ("%Q102.0", "Y_PEO_Ext", "PE openers extend (open mouth)", "-Y306", "SMC SY3220", "PN valve"),
    ("%Q102.1", "Y_PEO_Ret", "PE openers retract", "-Y306", "SMC SY3220", "PN valve"),
    ("%Q102.2", "Y_PECupVac", "PE opener cups vacuum (ZK2)", "-Y307", "SMC SY3120", "PN valve"),
    ("%Q102.3", "Y_PECupBlow", "PE opener cups blow-off", "-Y307", "SMC SY3120", "PN valve"),
    ("%Q102.4", "Y_Tuck_Work", "PE tuckers tuck", "-Y308", "SMC SY3220", "PN valve"),
    ("%Q102.5", "Y_Tuck_Home", "PE tuckers home", "-Y308", "SMC SY3220", "PN valve"),
    ("%Q102.6", "Y_Fold_Work", "PE fold paddles fold", "-Y309", "SMC SY3220", "PN valve"),
    ("%Q102.7", "Y_Fold_Home", "PE fold paddles home", "-Y309", "SMC SY3220", "PN valve"),
    ("%Q103.0", "Y_HD_Down", "PE hold-down plate down", "-Y310", "SMC SY3220", "PN valve"),
    ("%Q103.1", "Y_HD_Up", "PE hold-down plate up", "-Y310", "SMC SY3220", "PN valve"),
    ("%Q103.2", "Y_OutStop_Up", "Output LP stopper up", "-Y601", "SMC SY3220", "PN valve"),
    ("%Q103.3", "Y_OutStop_Down", "Output LP stopper down", "-Y601", "SMC SY3220", "PN valve"),
    ("%Q103.4", "Y_InShutter_Open", "Input port shutter open (up)", "-Y701", "SMC SY3320 (MY1H25)", "PN valve"),
    ("%Q103.5", "Y_InShutter_Close", "Input port shutter close (down)", "-Y701", "SMC SY3320 (MY1H25)", "PN valve"),
    ("%Q103.6", "Y_OutShutter_Open", "Output port shutter open (up)", "-Y702", "SMC SY3320 (MY1H25)", "PN valve"),
    ("%Q103.7", "Y_OutShutter_Close", "Output port shutter close (down)", "-Y702", "SMC SY3320 (MY1H25)", "PN valve"),
]

# robot handshake over PROFINET (FANUC R-30iB Mini Plus PROFINET I-device, 8 bytes each way)
ROBOT_IO = [
    ("%Q200.0", "R_Enable", "PLC->Robot: enable / UOP *IMSTP,*HOLD,*SFSPD"),
    ("%Q200.1", "R_Start", "PLC->Robot: cycle start (rising edge)"),
    ("%Q200.2", "R_Reset", "PLC->Robot: fault reset"),
    ("%Q200.3", "R_Pause", "PLC->Robot: hold"),
    ("%Q200.4", "R_ShuttleLock", "PLC->Robot: shuttle moving / not at INNER, do NOT enter pick zone"),
    ("%QB201", "R_JobNo", "PLC->Robot: job (1 ALU bag, 2 PE bag, 3 home, 5 carrier into PE)"),
    ("%I200.0", "R_Ready", "Robot->PLC: ready for job (CMDENBL)"),
    ("%I200.1", "R_Busy", "Robot->PLC: job running"),
    ("%I200.2", "R_JobDone", "Robot->PLC: job done (echo in IB201)"),
    ("%I200.3", "R_AtHome", "Robot->PLC: at home position (DCS ref pos)"),
    ("%I200.4", "R_InLPZone", "Robot->PLC: TCP in input pick zone (inside, above shuttle)"),
    ("%I200.5", "R_InWellZone", "Robot->PLC: TCP in bag-head zone"),
    ("%I200.6", "R_GripClosed", "Robot->PLC: gripper closed & carrier detected"),
    ("%I200.7", "R_Alarm", "Robot->PLC: robot fault"),
    ("%IB201", "R_JobEcho", "Robot->PLC: finished job number"),
    ("%I202.0", "R_VacA_Req", "Robot->PLC: octopus zone A suction ON"),
    ("%I202.1", "R_VacB_Req", "Robot->PLC: octopus zone B suction ON"),
    ("%I202.2", "R_Blow_Req", "Robot->PLC: octopus blow-off (release bag)"),
    ("%Q202.0", "R_VacA_OK", "PLC->Robot: zone A vacuum >= threshold"),
    ("%Q202.1", "R_VacB_OK", "PLC->Robot: zone B vacuum >= threshold"),
    ("%Q202.2", "R_BagOK", "PLC->Robot: one bag on cups (present, not double)"),
    ("%Q202.3", "R_DrawerOK", "PLC->Robot: both drawers closed+locked (aisle may be entered)"),
]

# IO-Link via ET 200SP CM 4xIO-Link (-A40.5): octopus gripper ejectors give vacuum level + diagnostics
IOLINK_IO = [
    ("%IW30", "EOAT_VacA_kPa", "SCPSi zone A (4 inner/mouth cups): vacuum x0.1 kPa"),
    ("%IB32", "EOAT_VacA_Status", "SCPSi zone A: bit0 part present (H2), bit1 leakage warning, bit2 condition monitor"),
    ("%IW34", "EOAT_VacB_kPa", "SCPSi zone B (4 outer/body cups): vacuum x0.1 kPa"),
    ("%IB36", "EOAT_VacB_Status", "SCPSi zone B: status bits as zone A"),
    ("%QB30", "EOAT_VacA_Cmd", "SCPSi zone A: bit0 suction, bit1 blow-off"),
    ("%QB31", "EOAT_VacB_Cmd", "SCPSi zone B: bit0 suction, bit1 blow-off"),
]

# Rev C: input shuttle = SMC LEFS40 slider + JXCP1 step-motor controller (PROFINET, 4 bytes out / 4 bytes in, step-data mode)
SHUTTLE_IO = [
    ("%Q210.0", "SH_SVON", "PLC->JXCP1: servo ON"),
    ("%Q210.1", "SH_Drive", "PLC->JXCP1: DRIVE (start step data)"),
    ("%Q210.2", "SH_Reset", "PLC->JXCP1: alarm reset"),
    ("%Q210.3", "SH_Setup", "PLC->JXCP1: return to origin"),
    ("%Q210.4", "SH_Hold", "PLC->JXCP1: HOLD"),
    ("%QB211", "SH_StepNo", "PLC->JXCP1: step no. 0 = OUTER (port), 1 = INNER (pick)"),
    ("%I210.0", "SH_Ready", "JXCP1->PLC: SVRE servo ready"),
    ("%I210.1", "SH_Busy", "JXCP1->PLC: BUSY moving"),
    ("%I210.2", "SH_InPos", "JXCP1->PLC: INP in position"),
    ("%I210.3", "SH_SetonDone", "JXCP1->PLC: SETON origin done"),
    ("%I210.4", "SH_Alarm", "JXCP1->PLC: ALARM (active)"),
    ("%IB211", "SH_StepEcho", "JXCP1->PLC: OUT step echo"),
]

# terminal / wire numbering
rows = []
module_of = {}
for addr, tag, desc, dev, part, sig in IO:
    if addr.startswith("%I2") and len(addr.split(".")[0]) == 4 or addr.startswith("%Q2") and len(addr.split(".")[0]) == 4:
        mod, slot = "-A40", "ET 200SP (-A40) DI16/DQ16 remote"
    elif addr.startswith("%I0") or addr.startswith("%I1."):
        mod, slot = "-A1", "CPU 1215C onboard DI"
    elif addr.startswith("%I2") or addr.startswith("%I3"):
        mod, slot = "-A2", "SM1221 DI16 (slot 2)"
    elif addr.startswith("%I4") or addr.startswith("%I5"):
        mod, slot = "-A3", "SM1221 DI16 (slot 3)"
    elif addr.startswith("%I6") or addr.startswith("%I7"):
        mod, slot = "-A6", "SM1221 DI16 (slot 6)"
    elif addr.startswith("%I8") or addr.startswith("%I9"):
        mod, slot = "-A7", "SM1221 DI16 E84 (slot 7)"
    elif addr.startswith("%I10") or addr.startswith("%I11"):
        mod, slot = "-A9", "SM1221 DI16 (slot 9)"
    elif addr.startswith("%Q4") or addr.startswith("%Q5"):
        mod, slot = "-A8", "SM1222 DQ16 E84 (slot 8)"
    elif addr.startswith("%Q0") or addr.startswith("%Q1."):
        mod, slot = "-A1", "CPU 1215C onboard DQ"
    elif addr.startswith("%Q2") or addr.startswith("%Q3"):
        mod, slot = "-A4", "SM1222 DQ16 (slot 4)"
    elif addr.startswith("%IW"):
        mod, slot = "-A5", "SM1231 AI4 (slot 5)"
    else:
        mod, slot = "-A30", "SMC EX260-SPN1 valve island"
    module_of.setdefault(slot, []).append((addr, tag, desc, dev, part, sig))
for slot, pts in module_of.items():
    for i, (addr, tag, desc, dev, part, sig) in enumerate(pts):
        if "valve" in sig:
            term, wire = f"SY3000 stn {i // 2 + 1} sol {'A' if i % 2 == 0 else 'B'}", "manifold"
        else:
            xb = "-X6" if "E84" in sig else {"DI": "-X2", "DQ": "-X3", "AI": "-X4"}[sig.split()[0][:2]]
            term = f"{xb}:{len([r for r in rows if r['terminal'].startswith(xb)]) + 1}"
            wire = f"W{addr.strip('%').replace('.', '_')}"
        rows.append(dict(address=addr, tag=tag, description=desc, module=slot, terminal=term, wire_no=wire,
                         device_tag=dev, device_part=part, signal=sig))
with open(os.path.join(HERE, "io_map.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
    for addr, tag, desc in ROBOT_IO:
        w.writerow(dict(address=addr, tag=tag, description=desc, module="FANUC R-30iB Mini Plus PROFINET",
                        terminal="PN", wire_no="", device_tag="-A20", device_part="FANUC PROFINET option",
                        signal="PN robot"))
    for addr, tag, desc in IOLINK_IO:
        w.writerow(dict(address=addr, tag=tag, description=desc, module="ET 200SP CM 4xIO-Link (-A40.5)",
                        terminal="IO-Link", wire_no="", device_tag="-A41/-A42", device_part="Schmalz SCPSi",
                        signal="IO-Link"))
    for addr, tag, desc in SHUTTLE_IO:
        w.writerow(dict(address=addr, tag=tag, description=desc, module="SMC JXCP1 PROFINET",
                        terminal="PN", wire_no="", device_tag="-A35", device_part="SMC JXCP1 + LEFS40",
                        signal="PN shuttle"))
with open(os.path.join(HERE, "plc_tags_TIA.csv"), "w", newline="") as f:
    f.write("Name;Path;Data Type;Logical Address;Comment\n")
    for r in rows:
        dt = "Int" if r["address"].startswith("%IW") else "Bool"
        f.write(f"{r['tag']};IO_{r['module'][:6].strip()};{dt};{r['address']};{r['description']}\n")
    for addr, tag, desc in ROBOT_IO:
        dt = "Byte" if "B" in addr[:3] else "Bool"
        f.write(f"{tag};Robot_IF;{dt};{addr};{desc}\n")
    for addr, tag, desc in IOLINK_IO:
        dt = "Int" if "W" in addr[:3] else "Byte"
        f.write(f"{tag};IOLink_EOAT;{dt};{addr};{desc}\n")
    for addr, tag, desc in SHUTTLE_IO:
        dt = "Byte" if "B" in addr[:3] else "Bool"
        f.write(f"{tag};Shuttle_IF;{dt};{addr};{desc}\n")
print("io points:", len(rows), "robot signals:", len(ROBOT_IO))


# ------------------------------------------------------------------- drawing helpers
def sheet(title, no, total):
    fig = plt.figure(figsize=(16.54, 11.69))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 420)
    ax.set_ylim(0, 297)
    ax.axis("off")
    ax.add_patch(Rectangle((5, 5), 410, 287, fill=False, lw=1.3))
    ax.add_patch(Rectangle((255, 5), 160, 22, fill=False, lw=1))
    ax.plot([255, 415], [16, 16], "k", lw=0.6)
    ax.plot([365, 365], [5, 27], "k", lw=0.6)
    ax.text(257, 21.5, "AUTO FOUP PACKER - ELECTRICAL", fontsize=9, weight="bold", va="center")
    ax.text(257, 10.5, title, fontsize=8.5, va="center")
    ax.text(367, 21.5, "DWG AFP-E01 REV C", fontsize=7.5, va="center")
    ax.text(367, 10.5, f"SHEET {no}/{total}  {DATE}", fontsize=7.5, va="center")
    for i in range(8):  # column grid
        ax.text(5 + 410 / 8 * (i + 0.5), 289, str(i + 1), fontsize=6, ha="center", color="gray")
    return fig, ax


def blk(ax, x, y, w, h, text, fc="#eef3fb", fs=6.5, ec="k"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4", fc=fc, ec=ec, lw=0.8))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs)


def line(ax, pts, color="k", lw=0.9, ls="-"):
    xs, ys = zip(*pts)
    ax.plot(xs, ys, color=color, lw=lw, ls=ls)


def label(ax, x, y, t, fs=5.8, color="k", ha="left", rot=0):
    ax.text(x, y, t, fontsize=fs, color=color, ha=ha, va="center", rotation=rot)


io_slots = list(module_of.items())
n_io_sheets = sum((len(p) + 15) // 16 for _, p in io_slots)
TOTAL = 4 + n_io_sheets + 1
pdf = PdfPages(os.path.join(HERE, "FOUP_Packer_Electrical_A3.pdf"))

# ---------------- 1 power distribution
fig, ax = sheet("POWER DISTRIBUTION 230 VAC 1~ (single line)", 1, TOTAL)
L, Nn, PE = 255, 249, 243
blk(ax, 12, 236, 38, 26, "FAB SUPPLY\n230 VAC 1~ 50/60 Hz\n32 A, TN-S\n(3.5 kVA load)", fc="#fff4e0")
line(ax, [(50, 256), (395, 256)], "k", 1.3); label(ax, 52, 259, "L1  (BK 2.5 mm2)")
line(ax, [(50, 250), (395, 250)], "#1f5fbf", 1.3); label(ax, 52, 253, "N  (BU 2.5 mm2)")
line(ax, [(50, 244), (395, 244)], "#2e8b57", 1.3); label(ax, 52, 247, "PE (GNYE 4 mm2)")
blk(ax, 60, 262, 34, 14, "-Q0 Main switch\nABB OT40F3 / lockable\nEMO via -K0 shunt", fc="#ffe8e8")
branches = [
    ("-Q1  C16 1P+N", "-A20 FANUC\nR-30iB Mini Plus\n230V 1~ ~1.2 kVA"),
    ("-Q2  C10 1P+N", "-U10 V90 PN 0.4kW\nwell Z-lift\n+ filter -Z10"),
    ("-Q9  C10 1P+N", "-U11 V90 PN 0.4kW\nbag-head Z\n+ filter -Z11"),
    ("-Q3  C10 1P+N", "-T1 MEAN WELL\nSDR-480-24\n24V 20A LOGIC"),
    ("-Q4  C16 1P+N", "-T2 MEAN WELL\nSDR-960-24\n24V 40A POWER"),
    ("-Q5  C10 1P+N", "-T41 ROPEX\nimpulse transf.\n+ RES-5010 + LF"),
    ("-Q6  C6 1P+N", "-M71/-M72 FFU\n2x EC fan\n230V ~150W ea"),
    ("-Q7  C10 1P+N", "-A61 Zebra ZE511\n+ -A80 GEM IPC\n+ HMI"),
    ("-Q8  C6 1P+N", "-E2 cabinet fan\n+ light + 230V\nservice socket"),
]
for i, (q, load) in enumerate(branches):
    x = 100 + i * 33
    for yy, col in ((256, "k"), (250, "#1f5fbf")):
        ax.plot(x + (0 if col == "k" else 3), yy, "o", ms=2.5, color=col)
    line(ax, [(x, 256), (x, 200)], "k")
    line(ax, [(x + 3, 250), (x + 3, 200)], "#1f5fbf")
    line(ax, [(x + 6, 244), (x + 6, 150)], "#2e8b57", 0.8, "--")
    blk(ax, x - 4, 205, 14, 14, "", fc="white")
    label(ax, x + 3, 225, q, fs=5.5, ha="center")
    blk(ax, x - 10, 150, 28, 45, load, fs=5.6, fc="#eef3fb")
label(ax, 12, 130, (
    "NOTES\n"
    "1  Cable sizes: branch 1.5 mm2 H07V-K / 2.5 mm2 for Q1,Q4; PE >= phase conductor. Cabinet per IEC 60204-1 / UL 508A.\n"
    "2  -K0 EMO: main contactor (Schneider LC1D18 + aux) de-energised by the EMO / E-stop category 0 chain and by fab EMO input.\n"
    "3  Drive -U10: use shielded motor & encoder cables (Siemens 6FX3002-5CK01 / 6FX3002-2CT20), 360 deg shield clamp.\n"
    "4  RCD: if fab requires, type B 300 mA (drives) on Q2/Q4; type A 30 mA on service socket Q8.\n"
    "5  Impulse sealer: ROPEX transformer sized by RESISTRON calculation (heat band 640 x 5 mm, ~ 400 VA); line filter LF-xx480.\n"
    "6  Surge protection: Phoenix VAL-MS 230 on incoming. Power quality logging per SEMI F47 (voltage sag immunity) - add UPS DR-UPS40 on 24V logic.\n"
    "7  Phase-to-load mapping to be confirmed against fab facility drawing; for 3~400V supply replace -Q0 by 4P and split loads per phase."),
      fs=6.2)
pdf.savefig(fig); plt.close(fig)

# ---------------- 2 24 VDC distribution
fig, ax = sheet("24 VDC DISTRIBUTION & ELECTRONIC PROTECTION", 2, TOTAL)
blk(ax, 15, 225, 40, 30, "-T1 SDR-480-24\n24 V 20 A LOGIC\n+ -G1 DR-UPS40\n+ 24V 7Ah battery", fc="#e8f6e8")
blk(ax, 15, 150, 40, 30, "-T2 SDR-960-24\n24 V 40 A POWER\n(actuators, MDR)", fc="#e8f6e8")
blk(ax, 75, 225, 45, 30, "-F20 Phoenix CBM E8 24DC\n8-ch electronic breaker\n(logic)", fc="#fff8dc")
blk(ax, 75, 150, 45, 30, "-F30 Phoenix CBM E4 24DC\n4-ch electronic breaker\n(power, switched by -K11/-K12)", fc="#fff8dc")
line(ax, [(55, 240), (75, 240)]); line(ax, [(55, 165), (75, 165)])
logic = ["1L+ PLC CPU + SM (4 A)", "2L+ PNOZmulti 2 + safety devices (2 A)", "3L+ sensors field -X2 (4 A)",
         "4L+ PROFINET switch, RFID, barcode, JXCP1 logic (2 A)", "5L+ valve island EX260 logic US1 (2 A)",
         "6L+ DQ supply 2L+/3L+ of PLC (4 A)", "7L+ HMI panel (2 A)", "8L+ spare (2 A)"]
power = ["11L+ valve island US2 (SAFE: via -K11/-K12) (4 A)", "12L+ MDR zone 1+2 DriveControl 20 (2x 5 A)",
         "13L+ V90 24V control + brake (3 A)", "14L+ signal tower, LED lighting, ionizer (3 A)",
         "15L+ JXCP1 shuttle motor power (SAFE via -K11/-K12) (3 A)",
         "16L+ ET 200SP -A40: drawers, AZM40 locks, EOAT, zone 0 MDR (6 A)"]
for i, t in enumerate(logic):
    y = 262 - i * 7
    line(ax, [(120, 240), (135, 240), (135, y), (150, y)])
    label(ax, 152, y, t)
for i, t in enumerate(power):
    y = 178 - i * 7
    line(ax, [(120, 165), (135, 165), (135, y), (150, y)])
    label(ax, 152, y, t)
blk(ax, 280, 145, 60, 40, "-K11 / -K12  PNOZ safe contactors\n(Siemens 3RT2016-1BB41 + 3RH2911\nmirror contacts to PNOZ feedback)\nswitch 11L+ valve power (pneumatic\nsafe energy-off with -Y900 dump valve)",
    fc="#ffe8e8", fs=6)
line(ax, [(250, 178), (280, 178)], "r", 1, "--")
label(ax, 15, 120, (
    "0 V: all PSU 0 V bonded to PE at ONE point (-X0:PE) - PELV per IEC 60204-1 6.4.\n"
    "Wire colours: 24 V DC = dark blue (DBU) +, 0 V = blue/white; safety 24 V = orange stripe; PE = GNYE.\n"
    "PSU sizing (worst case): logic ~ 11 A of 20 A, power ~ 24 A of 40 A (2x MDR EC5000 50W peak 3.5 A ea, valves, V90 brake).\n"
    "DC-OK of -T1/-T2 and CBM group alarm wired in series to %I5.5 PSU_DCOK."), fs=6.5)
pdf.savefig(fig); plt.close(fig)

# ---------------- 3 safety
fig, ax = sheet("SAFETY CIRCUIT - Pilz PNOZmulti 2 m B0 + m EF 8DI4DO  (PL d / Cat 3)", 3, TOTAL)
blk(ax, 170, 120, 80, 130, "-K10\nPilz PNOZmulti 2\nm B0 (base)\n+ PNOZ m EF 8DI4DO\n\nconfigured with\nPNOZmulti Configurator\n\nsafety functions:\nSF1 E-stop -> Cat 0/1\nSF2 Guard locking\nSF3 Port shutters\n  BNS260 + robot\n  DCS zone\nSF4 Safe energy-off\n  pneumatics / STO",
    fc="#ffe8e8", fs=7)
ins = [("-S1 E-stop FRONT (HMI) 2NC", "I0/I1 + T0/T1 pulse"), ("-S2 E-stop REAR 2NC", "I2/I3"),
       ("-S3 E-stop ROBOT TP (via R-30iB EES out)", "I4/I5"),
       ("-B11/-B12 Schmersal AZM201 door 1/2 (OSSD)", "I6/I7 / I8/I9"),
       ("-B13/-B14 BNS260 shutter IN / OUT + -S4/-S5 port E-stops", "I10/I11 + EF I0..I3"),
       ("FANUC DCS: TCP NOT in input-LP zone (2ch)", "I12/I13"),
       ("-S13 RESET (monitored, falling edge)", "I14"),
       ("-K11/-K12 + -K0 feedback (EDM)", "I15")]
for i, (a, b) in enumerate(ins):
    y = 245 - i * 15
    blk(ax, 15, y - 5, 95, 10, a, fc="#f5f5f5", fs=6)
    line(ax, [(110, y), (170, y)], "#d2691e", 1)
    label(ax, 113, y + 2.5, b, fs=5.5, color="#d2691e")
outs = [("O0/O1 (2ch) -> FANUC R-30iB Mini Plus EES1/EES2\n(external E-stop, Cat 1 controlled stop)", 240),
        ("O2/O3 (2ch) -> V90 -U10 + -U11 STO1/STO2", 215),
        ("O4 -> -K11/-K12 safe contactors -> 11L+ valves\n + -Y900 SMC VP soft-start/dump valve", 190),
        ("O5 (2ch) -> -K0 main/EMO contactor coil chain (Cat 0)", 165),
        ("O6 -> AZM201 locks;  EF O0/O1 -> E84 ES of input /\noutput LP (AMHS stops when cell E-stop)", 145),
        ("semiconductor outputs status O7..: SAF_OK, DoorsLocked,\nShutterSafe -> PLC %I4.0..%I4.2, %I5.6", 125)]
for t, y in outs:
    line(ax, [(250, y), (290, y)], "#d2691e", 1)
    blk(ax, 290, y - 7, 118, 14, t, fc="#f5f5f5", fs=6)
label(ax, 15, 95, (
    "SAFETY CONCEPT (to be validated by ISO 12100 risk assessment, ISO 13849-1/-2 verification with SISTEMA)\n"
    "- Cobot is NOT used collaboratively at full speed with a 9 kg carrier: the cell is fully guarded; operator access only at the load port.\n"
    "- Rev C: both load ports protrude 640 mm OUTSIDE the guard. Carriers pass through tunnels closed by vertical shutters (ESD PC,\n"
    "  SMC MY1H25 rodless, BNS260 coded switch -> PNOZ). Robot DCS pick zone is inside the guard: shutter open AND robot in zone = Stop Cat 1.\n"
    "  The shutter opens only for the shuttle / pack transit (stage and pack fill the opening); the shuttle drive is SAFE-powered (11L+/15L+).\n"
    "- FANUC DCS Position/Speed Check limits robot to the cell volume; joint position check keeps EOAT out of the load-port opening plane.\n"
    "- Service doors (rear) use AZM201 guard locking; unlock only when robot at standstill (DCS standstill) and lift STO active.\n"
    "- Pneumatics: SMC VP546 safe dump valve + soft-start on the main air; vertical-load cylinders use check-valve holding (no drop on dump).\n"
    "- Z-lift axis: motor holding brake + V90 STO; SBC handled by drive brake control.  Impulse sealer: heater power removed by -K11/-K12.\n"
    "- Required PL: E-stop PL d, guard locking PL d, shutter interlock PL d (BNS260 + PNOZ).  SEMI S2 / S8 / S10 assessment before fab release."),
      fs=6.3)
pdf.savefig(fig); plt.close(fig)

# ---------------- 4 network
fig, ax = sheet("NETWORK TOPOLOGY - PROFINET RT + plant Ethernet", 4, TOTAL)
blk(ax, 170, 215, 70, 30, "-A1 SIMATIC S7-1200\nCPU 1215C DC/DC/DC\n6ES7215-1AG40-0XB0\nPROFINET IO-controller\nOPC UA server", fc="#e0ecff", fs=7)
blk(ax, 170, 160, 70, 25, "-A90 SCALANCE XB216\nunmanaged switch 16x RJ45", fc="#f0f0f0", fs=7)
line(ax, [(205, 215), (205, 185)], "#2a7", 1.5)
devs = [("-A20 FANUC R-30iB\nMini Plus PROFINET\nI-device (CRX)", 10),
        ("-U10 V90 PN well\nZ-lift, tel. 3\nTO_PositioningAxis", 55),
        ("-U11 V90 PN bag\nhead Z, tel. 3\nTO_PositioningAxis", 100),
        ("-A30 SMC EX260\n-SPN1, SY3000\n16 stn / 32 sol", 145),
        ("-A62 Cognex\nDataMan 370\nlabel verify", 190),
        ("-A61 Zebra ZE511\nTCP 9100 ZPL\n(back-plate label)", 235),
        ("-A70 HMI Unified\nMTP700 / web HMI", 280),
        ("-A63 Omron V640\nRFID (E99) via\nCM1241 RS-232", 325),
        ("-A80 GEM gateway\nIPC NIC1 (cell)\nS7 PUT/GET DB100", 370),
        ("-A35 SMC JXCP1\nshuttle LEFS40\nPROFINET 4/4 B", 415),
        ("-A40 ET 200SP\nDI16 DQ16 +\nCM 4xIO-Link", 460)]
for k, (t, _) in enumerate(devs):
    x = 4 + k * 37.6
    blk(ax, x, 95, 35, 28, t, fs=4.6)
    line(ax, [(x + 17.5, 123), (x + 17.5, 140), (205, 140), (205, 160)], "#2a7", 1.0)
blk(ax, 300, 205, 108, 42, "FAB HOST / MES (online control)\n-A80 GEM gateway NIC2 = HSMS (SEMI E37)\npassive, port 5000, device ID 1\nSECS/GEM E30: control state, remote cmds,\nevents, alarms, SVs; E87 carrier ID verify;\nE84 hand-off states reported per port", fc="#fff4e0", fs=6.2)
line(ax, [(240, 230), (320, 230)], "#c60", 1.2, "--")
label(ax, 15, 70, (
    "IP PLAN (example, PROFINET subnet 192.168.10.0/24)\n"
    "  .1 CPU  .10 R-30iB  .11 V90 lift  .12 EX260  .13 DataMan  .14 ZE511  .15 V90 head  .16 JXCP1  .17 ET200SP  .20 HMI  .30 GEM IPC (NIC1)\n"
    "  Host network: GEM IPC NIC2 on the fab tool LAN (IP from fab); CPU: enable PUT/GET, DB100 DB_HOST non-optimized.\n"
    "Cabling: PROFINET Cat5e/Cat6 shielded green (Siemens FC TP), max 100 m; robot & drive cables segregated from 230 VAC in ducts.\n"
    "MES: keep the cell on its own VLAN; only the HMI-PC / gateway is dual-homed. Time sync via NTP from fab.\n"
    "RFID: SEMI E99 carrier ID reader. If the fab uses Brooks/Hermos E99 readers, use its Ethernet/RS-232 variant instead of Omron V640."),
      fs=6.5)
pdf.savefig(fig); plt.close(fig)

# ---------------- I/O sheets
sh = 5
for slot, pts in io_slots:
    for k in range(0, len(pts), 16):
        chunk = pts[k:k + 16]
        fig, ax = sheet(f"PLC I/O - {slot}  ({k + 1}-{k + len(chunk)})", sh, TOTAL)
        sh += 1
        blk(ax, 15, 30, 40, 250, slot.replace(" (", "\n("), fc="#e0ecff", fs=7)
        is_out = "DQ" in slot or "valve" in slot
        for i, (addr, tag, desc, dev, part, sig) in enumerate(chunk):
            y = 272 - i * 15.3
            r = next(rr for rr in rows if rr["address"] == addr)
            label(ax, 57, y + 2.5, addr, fs=6, color="#1f3f8f")
            line(ax, [(55, y), (130, y)], "#1f3f8f", 1)
            ax.add_patch(Rectangle((130, y - 3), 14, 6, fc="white", ec="k", lw=0.6))
            label(ax, 137, y, r["terminal"].split(" ")[0] if "SY" not in r["terminal"] else "PN", fs=5, ha="center")
            line(ax, [(144, y), (215, y)], "#1f3f8f", 1)
            label(ax, 150, y + 2.5, r["wire_no"], fs=5.5, color="gray")
            if "valve" in sig:
                ax.add_patch(Rectangle((215, y - 4), 12, 8, fc="#cde", ec="k", lw=0.6))
                label(ax, 221, y, "Y", fs=6, ha="center")
            elif is_out:
                ax.add_patch(plt.Circle((221, y), 4, fc="#ffd", ec="k", lw=0.6))
            elif sig.startswith("AI"):
                ax.add_patch(Rectangle((215, y - 4), 12, 8, fc="#efe", ec="k", lw=0.6))
                label(ax, 221, y, "~", fs=7, ha="center")
            else:
                ax.add_patch(Rectangle((215, y - 4), 12, 8, fc="#fef", ec="k", lw=0.6))
                label(ax, 221, y, "PNP" if "PNP" in sig else "NO", fs=4.5, ha="center")
            label(ax, 232, y + 2.5, f"{dev}  {tag}", fs=6.2)
            label(ax, 232, y - 2.5, f"{desc}  [{part}]", fs=5.3, color="#444")
            if not is_out and not sig.startswith("AI") and "valve" not in sig:
                label(ax, 395, y + 2.5, "BN +24V / BU 0V / BK sig", fs=4.6, color="gray")
        label(ax, 57, 20, ("3-wire PNP sensors: BN=+24V (3L+ via -X2 bridge), BU=0V, BK=signal.  DI common 1M = 0V.  "
                           "DQ: transistor sourcing 0.5 A; inductive loads with freewheel diode.  AI: 0-10 V, shielded."
                           if "valve" not in slot else
                           "Valve island: US1 = logic 24V (5L+), US2 = valve power 24V from safe 11L+ (-K11/-K12)."),
              fs=6)
        pdf.savefig(fig)
        plt.close(fig)

# ---------------- cabinet layout
fig, ax = sheet("CABINET LAYOUT - Rittal AE 1280.500 (800 x 600 x 300) mounting plate", TOTAL, TOTAL)
ox, oy, sc = 40, 40, 0.38   # mm -> sheet units
ax.add_patch(Rectangle((ox, oy), 760 * sc, 560 * sc, fc="#f4f4f4", ec="k", lw=1.2))
def comp(x, y, w, h, t, fc="#dfe9f7"):
    ax.add_patch(Rectangle((ox + x * sc, oy + y * sc), w * sc, h * sc, fc=fc, ec="k", lw=0.6))
    ax.text(ox + (x + w / 2) * sc, oy + (y + h / 2) * sc, t, fontsize=4.8, ha="center", va="center")
for yy in (505, 375, 245, 115):  # ducts 40x60
    comp(10, yy, 740, 40, "", fc="#cfcfcf")
for xx in (10, 710):
    comp(xx, 10, 40, 535, "", fc="#cfcfcf")
comp(60, 410, 60, 90, "-Q0\nmain\nswitch", "#ffd6d6")
comp(125, 410, 60, 90, "-K0\nEMO\ncontactor", "#ffd6d6")
comp(190, 410, 200, 90, "-Q1..-Q9 MCBs\n+ -F1 SPD", "#ffe9c6")
comp(395, 410, 160, 90, "-T1 SDR-480  -T2 SDR-960\n24V PSUs", "#d6f5d6")
comp(560, 410, 145, 90, "-G1 DR-UPS40\n+ -F20/-F30 CBM", "#d6f5d6")
comp(60, 280, 95, 90, "-A1 CPU 1215C\n+ CM1241", "#cfe0ff")
comp(158, 280, 250, 90, "-A2 DI16 -A3 DI16 -A4 DQ16 -A5 AI4\n-A6 DI16 -A7 DI16(E84) -A8 DQ16(E84)\n-A9 DI16 (shutters) + -A35 JXCP1\nremote: -A40 ET 200SP (drawers/EOAT)", "#cfe0ff")
comp(412, 280, 150, 90, "-K10 PNOZmulti 2\n+ EF 8DI4DO", "#ffd6d6")
comp(566, 280, 70, 90, "-A90\nswitch", "#eeeeee")
comp(640, 280, 65, 90, "-K71\n-K72\nrelays", "#fff1b8")
comp(60, 150, 140, 90, "-U10 V90 PN\nwell Z + -Z10", "#e6dcff")
comp(205, 150, 140, 90, "-U11 V90 PN\nhead Z + -Z11", "#e6dcff")
comp(350, 150, 130, 90, "-A41 ROPEX RES-5010\n+ -T41 transformer", "#ffd6d6")
comp(485, 150, 120, 90, "-K11/-K12\nsafe contactors", "#fff1b8")
comp(610, 150, 95, 90, "-X6 E84\nterminals\n(2 ports)", "#f0e0ff")
comp(60, 55, 645, 55, "-X0 PE | -X1 230V | -X2 DI field | -X3 DQ field | -X4 AI | -X5 safety | -X6 E84 PIO  (Phoenix PT 2.5 push-in)",
     "#fafafa")
label(ax, 345, 230, (
    "CABINET NOTES\n"
    "- Enclosure IP54, door with HMI cut-out optional;\n"
    "  thermal: ~140 W dissipation -> filter fan Rittal\n"
    "  SK 3238 + outlet filter, or mount in clean\n"
    "  sub-fab area if allowed.\n"
    "- Cable entry: Icotek KEL-DPZ split cable entry\n"
    "  plate (bottom), robot cables via own gland.\n"
    "- 24V and 230V in separate ducts; drive motor\n"
    "  cable shield clamped on EMC bar at entry.\n"
    "- Spare space >= 20 % on DIN rails.\n"
    "- Label all wires with wire no. (io_map.csv)\n"
    "  using heat-shrink markers both ends.\n"
    "- Panel builder to provide: schematic in EPLAN,\n"
    "  terminal plan, cable list, FAT checklist."), fs=6.4)
pdf.savefig(fig); plt.close(fig)
pdf.close()
print("sheets:", TOTAL)
