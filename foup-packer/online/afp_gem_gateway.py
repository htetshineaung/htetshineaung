#!/usr/bin/env python3
"""SECS/GEM gateway for the auto FOUP packer (SEMI E30 GEM over E37 HSMS).

Runs on the gateway IPC (-A80) in the control cabinet:

    fab host / MES  <-- HSMS (TCP 5000, passive) -->  this gateway  <-- S7 PUT/GET -->  S7-1200 DB100
                                                          |
                                                          +-- ZPL over TCP 9100 --> Zebra ZE511 (label)

* Control state ONLINE-REMOTE / ONLINE-LOCAL / OFFLINE is mirrored to the PLC
  (DB_HOST.Host_OnlineRemote); the PLC refuses local START while remote.
* Collection events come from the PLC event ring (DB_HOST.EvtBuf) - see events.csv.
* Alarms: DB_HOST.AlarmWord bit n -> ALID n+1 (plc/alarms.csv), S5F1 set/clear.
* Remote commands (S2F41): START STOP PAUSE RESUME ABORT RESET PP_SELECT(PPID)
  PROCEED_WITH_CARRIER(CARRIERID, LOTID, LABEL)  CANCEL_CARRIER(CARRIERID)
  -> E87-style carrier ID verification: after the RFID read the PLC waits in
  step 27 until the host proceeds (pack) or cancels (carrier given back by E84).

Usage:
    python afp_gem_gateway.py --plc 192.168.0.10 --printer 192.168.0.40
    python afp_gem_gateway.py --sim            # simulated PLC, no hardware
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import logging
import os
import socket
import threading
import time

import secsgem.common
import secsgem.gem
import secsgem.hsms
import secsgem.secs
from secsgem.gem.control_state_machine import ControlState
from secsgem.secs.variables import F4, U1, U2, U4, String

from afp_plc_link import EVT_SLOTS, PlcLink, SimPLC

HERE = os.path.dirname(os.path.abspath(__file__))
ALARM_CSV = os.path.join(HERE, "..", "plc", "alarms.csv")
EVENT_CSV = os.path.join(HERE, "events.csv")

CE_ALARM_SET, CE_ALARM_CLEAR, CE_CMD_DONE = 1100, 1101, 1102

# HCACK (SEMI E5)
HCACK_OK, HCACK_BAD_CMD, HCACK_CANNOT_NOW, HCACK_BAD_PARAM, HCACK_LATER = 0, 1, 2, 3, 4

RCMDS = {
    "START": [], "STOP": [], "PAUSE": [], "RESUME": [], "ABORT": [], "RESET": [],
    "PP_SELECT": ["PPID"],
    "PROCEED_WITH_CARRIER": ["CARRIERID", "LOTID", "LABEL"],
    "CANCEL_CARRIER": ["CARRIERID"],
}
RECIPES = {"PE+ALU_DEFAULT": 1, "PE+ALU_2PURGE": 1, "PE+ALU_3PURGE": 2, "PE+ALU_NOLABEL": 3}

log = logging.getLogger("afp.gem")


def zpl_label(carrier: str, lot: str, text: str) -> str:
    """100 x 70 mm label at 300 dpi (ZE511 300 dpi head), applied on the back-plate face."""
    now = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    return (
        "^XA^PW1181^LL827^CI28\n"
        "^FO40,30^A0N,60,60^FDFOUP PACK - N2 / ALU SEALED^FS\n"
        f"^FO40,120^A0N,48,48^FDCarrier: {carrier}^FS\n"
        f"^FO40,180^A0N,48,48^FDLot: {lot}^FS\n"
        f"^FO40,240^A0N,40,40^FD{text}^FS\n"
        f"^FO40,300^A0N,36,36^FDPacked: {now}  PE inner + ALU outer^FS\n"
        f"^FO40,380^BY4^BCN,200,Y,N,N^FD{carrier}^FS\n"
        "^FO40,660^A0N,32,32^FDDO NOT OPEN OUTSIDE CLEANROOM^FS\n"
        "^XZ\n"
    )


class LabelPrinter:
    def __init__(self, host: str | None, port: int = 9100):
        self.host, self.port = host, port
        self.sent: list[str] = []

    def send(self, zpl: str):
        self.sent.append(zpl)
        if not self.host:
            log.info("label (no printer configured):\n%s", zpl)
            return
        with socket.create_connection((self.host, self.port), timeout=3) as s:
            s.sendall(zpl.encode("utf-8"))


class PackerEquipment(secsgem.gem.GemEquipmentHandler):
    MDLN = "AFP-2L"
    SOFTREV = "B.1"

    def __init__(self, settings, plc, printer: LabelPrinter):
        super().__init__(settings, initial_control_state="ONLINE", initial_online_control_state="REMOTE")
        self.plc = plc
        self.printer = printer
        self.st: dict = plc.status()
        self.ppid = "PE+ALU_DEFAULT"
        self.lot_id = ""
        self.label_text = ""
        self._evt_read = self.st["evt_idx"]
        self._alarm_word = 0
        self._stop = threading.Event()

        sv = self.status_variables
        sv[3001] = secsgem.gem.StatusVariable(3001, "ProcessState", "", U1)
        sv[3002] = secsgem.gem.StatusVariable(3002, "PackCount", "", U4)
        sv[3003] = secsgem.gem.StatusVariable(3003, "InPortState", "", U1)
        sv[3004] = secsgem.gem.StatusVariable(3004, "OutPortState", "", U1)
        sv[3005] = secsgem.gem.StatusVariable(3005, "CurrentStep", "", U2)
        sv[3006] = secsgem.gem.StatusVariable(3006, "PPID", "", String)

        dv = self.data_values
        dv[2001] = secsgem.gem.DataValue(2001, "CarrierID", String)
        dv[2002] = secsgem.gem.DataValue(2002, "LotID", String)
        dv[2003] = secsgem.gem.DataValue(2003, "VacFinal", F4)
        dv[2004] = secsgem.gem.DataValue(2004, "SealTemp", F4)
        dv[2005] = secsgem.gem.DataValue(2005, "LabelText", String)
        dv[2006] = secsgem.gem.DataValue(2006, "PackCount", U4)

        ce = self.collection_events
        with open(EVENT_CSV, newline="") as f:
            for row in csv.DictReader(f):
                ids = [int(x) for x in row["Report data (DVIDs)"].split()] if row["Report data (DVIDs)"] else []
                ids = [i for i in ids if i in dv]
                ce[int(row["CEID"])] = secsgem.gem.CollectionEvent(int(row["CEID"]), row["Name"], ids)
        ce[CE_ALARM_SET] = secsgem.gem.CollectionEvent(CE_ALARM_SET, "AlarmSet", [])
        ce[CE_ALARM_CLEAR] = secsgem.gem.CollectionEvent(CE_ALARM_CLEAR, "AlarmCleared", [])
        ce[CE_CMD_DONE] = secsgem.gem.CollectionEvent(CE_CMD_DONE, "RemoteCommandAccepted", [])

        with open(ALARM_CSV, newline="") as f:
            for row in csv.DictReader(f):
                alid = int(row["ALID"])
                code = 0x04 if row["class"] == "Error" else 0x07   # ALCD category: equipment safety / warning
                self.alarms[alid] = secsgem.gem.Alarm(alid, f"AL{alid:02d}", row["text"][:80], code,
                                                      CE_ALARM_SET, CE_ALARM_CLEAR)

        self.remote_commands.clear()
        for name, params in RCMDS.items():
            self.remote_commands[name] = secsgem.gem.RemoteCommand(name, name, params, CE_CMD_DONE)

    # ---- identification -------------------------------------------------
    def on_connection_closed(self, connection):
        super().on_connection_closed(connection)
        log.warning("HSMS connection closed")

    # ---- variables --------------------------------------------------------
    def on_sv_value_request(self, svid, status_variable):
        s, i = self.st, status_variable.svid
        val = {3001: s["mode"], 3002: s["pack_count"], 3003: s["in_port"], 3004: s["out_port"],
               3005: s["step"], 3006: self.ppid}[i]
        return status_variable.value_type(val)

    def on_dv_value_request(self, dvid, data_value):
        s, i = self.st, data_value.dvid
        val = {2001: s["carrier_id"], 2002: self.lot_id, 2003: s["vac_final_kpa"], 2004: s["seal_temp_c"],
               2005: self.label_text or s["carrier_id"], 2006: s["pack_count"]}[i]
        return data_value.value_type(val)

    # ---- remote commands (S2F41 -> S2F42) ----------------------------------
    def _on_s02f41(self, handler, message):
        fn = self.settings.streams_functions.decode(message)
        rcmd = fn.RCMD.get()
        params = {p["CPNAME"]: p["CPVAL"] for p in fn.PARAMS.get()}
        if rcmd not in RCMDS:
            ack = HCACK_BAD_CMD
        elif any(k not in RCMDS[rcmd] for k in params):
            ack = HCACK_BAD_PARAM
        elif self.control_state.current != ControlState.ONLINE_REMOTE:
            ack = HCACK_CANNOT_NOW
        else:
            ack = self._execute(rcmd, params)
        log.info("RCMD %s %s -> HCACK %d", rcmd, params, ack)
        reply = self.stream_function(2, 42)({"HCACK": ack, "PARAMS": []})
        if ack in (HCACK_OK, HCACK_LATER):
            threading.Timer(0.05, self.trigger_collection_events, [[CE_CMD_DONE]]).start()
        return reply

    def _execute(self, rcmd, p):
        s = self.st = self.plc.status()
        if rcmd == "START":
            if s["mode"] in (1, 3):
                return HCACK_CANNOT_NOW
            self.plc.send_command("START")
        elif rcmd in ("STOP", "PAUSE", "RESUME", "ABORT", "RESET"):
            self.plc.send_command(rcmd)
        elif rcmd == "PP_SELECT":
            ppid = p.get("PPID", "")
            if ppid not in RECIPES:
                return HCACK_BAD_PARAM
            if s["step"] not in (0, 20):
                return HCACK_CANNOT_NOW
            self.ppid = ppid
            self.plc.send_command("PP_SELECT", RECIPES[ppid])
        elif rcmd == "PROCEED_WITH_CARRIER":
            if not s["waiting_host"]:
                return HCACK_CANNOT_NOW
            if p.get("CARRIERID", s["carrier_id"]) != s["carrier_id"]:
                return HCACK_BAD_PARAM                  # E87 ID verification failed
            self.lot_id = p.get("LOTID", "")
            self.label_text = p.get("LABEL", "")[:24]
            self.printer.send(zpl_label(s["carrier_id"], self.lot_id, self.label_text))
            self.plc.send_proceed(True, self.lot_id, self.label_text)
        elif rcmd == "CANCEL_CARRIER":
            if not s["waiting_host"]:
                return HCACK_CANNOT_NOW
            self.plc.send_proceed(False)
        return HCACK_OK

    # ---- PLC polling ------------------------------------------------------
    def poll_forever(self, period=0.1):
        last_hb, hb_time = None, time.time()
        while not self._stop.is_set():
            try:
                self.st = s = self.plc.status()
            except Exception as e:                       # noqa: BLE001 - keep the gateway alive
                log.error("PLC read failed: %s", e)
                time.sleep(1)
                continue
            communicating = self.communication_state.current.name == "COMMUNICATING"
            remote = communicating and self.control_state.current == ControlState.ONLINE_REMOTE
            self.plc.set_host_state(remote, communicating)

            if s["plc_hb"] != last_hb:
                last_hb, hb_time = s["plc_hb"], time.time()
            elif time.time() - hb_time > 3:
                log.error("PLC heartbeat lost")

            # events from the ring buffer
            idx = s["evt_idx"]
            n = (idx - self._evt_read) % 30000
            if n > EVT_SLOTS:
                log.warning("event ring overrun: %d events lost", n - EVT_SLOTS)
                self._evt_read = (idx - EVT_SLOTS) % 30000
                n = EVT_SLOTS
            for _ in range(n):
                ceid = s["evt_buf"][self._evt_read % EVT_SLOTS]
                self._evt_read = (self._evt_read + 1) % 30000
                if ceid in self.collection_events:
                    log.info("CE %d %s carrier=%s step=%d", ceid, self.collection_events[ceid].name,
                             s["carrier_id"], s["step"])
                    if communicating:
                        self.trigger_collection_events([ceid])
                if ceid == 1002 and not remote:          # local mode: print with default text
                    self.lot_id, self.label_text = "", "LOCAL"
                    self.printer.send(zpl_label(s["carrier_id"], "-", "LOCAL"))

            # alarms
            word = s["alarm_word"]
            if word != self._alarm_word:
                for bit in range(32):
                    m = 1 << bit
                    if (word ^ self._alarm_word) & m and (bit + 1) in self.alarms:
                        try:
                            if word & m:
                                self.set_alarm(bit + 1)
                            else:
                                self.clear_alarm(bit + 1)
                        except Exception as e:           # noqa: BLE001
                            log.warning("alarm report failed: %s", e)
                self._alarm_word = word
            time.sleep(period)

    def stop(self):
        self._stop.set()


def build(plc, printer, address="0.0.0.0", port=5000):
    settings = secsgem.hsms.HsmsSettings(
        address=address, port=port,
        connect_mode=secsgem.hsms.HsmsConnectMode.PASSIVE,
        device_type=secsgem.common.DeviceType.EQUIPMENT,
    )
    eq = PackerEquipment(settings, plc, printer)
    return eq


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plc", help="S7-1200 IP address")
    ap.add_argument("--sim", action="store_true", help="use the simulated PLC")
    ap.add_argument("--speed", type=float, default=5.0, help="simulation speed factor")
    ap.add_argument("--printer", help="Zebra ZE511 IP (raw TCP 9100)")
    ap.add_argument("--address", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=5000)
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    if not a.sim and not a.plc:
        ap.error("give --plc IP or --sim")
    plc = SimPLC(speed=a.speed) if a.sim else PlcLink(a.plc)
    eq = build(plc, LabelPrinter(a.printer), a.address, a.port)
    eq.enable()
    log.info("HSMS passive on %s:%d, PLC %s", a.address, a.port, "SIM" if a.sim else a.plc)
    try:
        eq.poll_forever()
    except KeyboardInterrupt:
        pass
    finally:
        eq.disable()
        plc.close()


if __name__ == "__main__":
    main()
