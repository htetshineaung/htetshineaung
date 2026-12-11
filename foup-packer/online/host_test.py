#!/usr/bin/env python3
"""End-to-end test: fab host <-HSMS-> GEM gateway <-> simulated PLC.

Starts the gateway with SimPLC on localhost, connects a secsgem host, then:
  1. reads SVs (S1F3)
  2. subscribes to the packer events (S2F33/35/37)
  3. sends START, waits for the carrier ID event, answers PROCEED_WITH_CARRIER
  4. checks a wrong CARRIERID is refused (E87 verification)
  5. waits for PackAtOutPort and OutPort_PackRemoved
  6. cancels the second carrier and waits for it to be given back
Exit code 0 = pass.

    python host_test.py [--port 5099] [--speed 20] [--remote-host 10.0.0.5 --remote-port 5000]
"""
from __future__ import annotations

import argparse
import logging
import queue
import sys
import threading
import time

import secsgem.common
import secsgem.gem
import secsgem.hsms

import afp_gem_gateway as gw
from afp_plc_link import SimPLC

EVENTS = [1001, 1002, 1003, 1004, 1010, 1013, 1020, 1030, 1040, 1041, 1050, 1051, 1063, 1070, 1102]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=5099)
    ap.add_argument("--speed", type=float, default=20.0)
    ap.add_argument("--remote-host", help="test a real gateway instead of a local simulated one")
    ap.add_argument("--timeout", type=float, default=90)
    a = ap.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(name)s %(levelname)s %(message)s")

    eq = plc = None
    if not a.remote_host:
        plc = SimPLC(speed=a.speed, arrival_s=10, carriers=["FOUP0001", "FOUP0002"])
        printer = gw.LabelPrinter(None)
        eq = gw.build(plc, printer, "127.0.0.1", a.port)
        eq.enable()
        threading.Thread(target=eq.poll_forever, daemon=True).start()

    hs = secsgem.hsms.HsmsSettings(address=a.remote_host or "127.0.0.1", port=a.port,
                                   connect_mode=secsgem.hsms.HsmsConnectMode.ACTIVE,
                                   device_type=secsgem.common.DeviceType.HOST)
    host = secsgem.gem.GemHostHandler(hs)
    evq: queue.Queue = queue.Queue()

    def on_ce(data):
        vals = {v["dvid"]: v["value"] for v in data["values"]}
        evq.put((int(data["ceid"].get() if hasattr(data["ceid"], "get") else data["ceid"]), vals))

    host.events.collection_event_received += on_ce
    host.enable()
    ok = True

    def check(cond, text):
        nonlocal ok
        print(("PASS " if cond else "FAIL ") + text)
        ok &= bool(cond)

    try:
        check(host.waitfor_communicating(10), "HSMS selected + S1F13 communicating")
        host.go_online()
        r = host.settings.streams_functions.decode(
            host.send_and_waitfor_response(host.stream_function(1, 3)([3001, 3002, 3003, 3004, 3005, 3006])))
        print("     SV ProcessState/PackCount/InPort/OutPort/Step/PPID =", r.get())
        check(len(r.get()) == 6, "S1F3 status variables")

        for ce in EVENTS:
            host.subscribe_collection_event(ce, [2001] if ce < 1070 else [])
        rep = host.send_remote_command("PP_SELECT", [["PPID", "PE+ALU_3PURGE"]])
        check(rep.HCACK.get() == 0, "PP_SELECT PE+ALU_3PURGE accepted")
        rep = host.send_remote_command("PP_SELECT", [["PPID", "NO_SUCH"]])
        check(rep.HCACK.get() == 3, "PP_SELECT unknown PPID refused (HCACK 3)")
        rep = host.send_remote_command("START", [])
        check(rep.HCACK.get() == 0, "START accepted")

        def wait(ceid, t=a.timeout):
            end = time.time() + t
            while time.time() < end:
                try:
                    c, v = evq.get(timeout=0.5)
                except queue.Empty:
                    continue
                print(f"     CE {c:4d} {eq.collection_events[c].name if eq else ''} {v}")
                if c == ceid:
                    return v
            return None

        v = wait(1003)
        check(v is not None, "carrier 1 waiting for host (CE 1003)")
        cid = v and v.get(2001)
        rep = host.send_remote_command("PROCEED_WITH_CARRIER",
                                       [["CARRIERID", "WRONG"], ["LOTID", "L1"], ["LABEL", "x"]])
        check(rep.HCACK.get() == 3, "PROCEED with wrong CARRIERID refused (E87 verify)")
        rep = host.send_remote_command("PROCEED_WITH_CARRIER",
                                       [["CARRIERID", cid], ["LOTID", "LOT-A123"], ["LABEL", "WIP HOLD: NONE"]])
        check(rep.HCACK.get() == 0, f"PROCEED_WITH_CARRIER {cid} accepted")
        check(wait(1040) is not None, "label applied on back plate (CE 1040)")
        check(wait(1050) is not None, "pack seated on output LP (CE 1050)")
        check(wait(1051) is not None, "pack removed by AGV (CE 1051)")

        v = wait(1003)
        check(v is not None, "carrier 2 waiting for host")
        rep = host.send_remote_command("CANCEL_CARRIER", [["CARRIERID", v and v.get(2001)]])
        check(rep.HCACK.get() == 0, "CANCEL_CARRIER accepted")
        check(wait(1004) is not None, "carrier 2 given back / removed (CE 1004)")
        rep = host.send_remote_command("STOP", [])
        check(rep.HCACK.get() == 0, "STOP accepted")
        r = host.settings.streams_functions.decode(
            host.send_and_waitfor_response(host.stream_function(1, 3)([3002])))
        check(r.get()[0] == 1, f"PackCount = {r.get()[0]}")
        if eq:
            check(len(eq.printer.sent) == 1 and "LOT-A123" in eq.printer.sent[0], "ZPL label sent with lot")
            check(plc.label_log and plc.label_log[0][1] == "LOT-A123", "PLC received label lot")
    finally:
        host.disable()
        if eq:
            eq.stop()
            eq.disable()
            plc.close()
    print("RESULT:", "PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
