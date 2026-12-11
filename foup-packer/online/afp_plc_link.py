"""PLC link for the FOUP packer GEM gateway.

Reads / writes DB_HOST (DB100, non-optimized) of the S7-1200 over S7 PUT/GET.
Byte offsets mirror plc/AFP_Host.scl - change both together.

Two back-ends share one interface:
  * PlcLink  - real CPU through python-snap7 (CPU: Protection & Security ->
               "Permit access with PUT/GET communication" must be ticked)
  * SimPLC   - in-memory DB100 plus a small model of the packing sequence,
               for testing the gateway / host without hardware.
"""
from __future__ import annotations

import struct
import threading
import time

DB_NO = 100
DB_SIZE = 156

# ---- offsets (see plc/AFP_Host.scl) --------------------------------------
O_CMD_CODE, O_CMD_SEQ, O_RECIPE = 0, 2, 4
O_HOSTBITS = 6            # .0 OnlineRemote  .1 LinkOK
O_PROC_SEQ, O_PROC_ACT = 8, 10
O_LBL_LOT, O_LBL_TEXT = 12, 38        # String[24] -> 26 bytes
O_GW_HB = 64
O_STEP, O_MODE, O_COUNT = 68, 70, 72
O_CARRIER = 76                        # String[20] -> 22 bytes
O_INPORT, O_OUTPORT = 98, 100
O_ALARMS = 102
O_PLC_HB = 106
O_VAC, O_SEALT = 108, 112
O_FLAGS = 116             # .0 InCarrier .1 OutPack .2 IDReadDone .3 WaitingHost .4 InE84 .5 OutE84
O_EVT_IDX, O_EVT_BUF = 118, 120
O_CMD_ACK, O_PROC_ACK = 152, 154
EVT_SLOTS = 16

CMD = {"START": 1, "STOP": 2, "PAUSE": 3, "RESUME": 4, "ABORT": 5, "RESET": 6, "PP_SELECT": 7}
MODE_TEXT = {0: "IDLE", 1: "AUTO", 2: "MANUAL", 3: "HOMING", 4: "PAUSED", 9: "ALARM"}
PORT_TEXT = {0: "OUT_OF_SERVICE", 1: "TRANSFER_BLOCKED", 2: "READY_TO_LOAD", 3: "READY_TO_UNLOAD"}


# ---- S7 big-endian helpers --------------------------------------------------
def get_int(b, o):
    return struct.unpack_from(">h", b, o)[0]


def set_int(b, o, v):
    struct.pack_into(">h", b, o, int(v))


def get_dint(b, o):
    return struct.unpack_from(">i", b, o)[0]


def set_dint(b, o, v):
    struct.pack_into(">i", b, o, int(v))


def get_dword(b, o):
    return struct.unpack_from(">I", b, o)[0]


def set_dword(b, o, v):
    struct.pack_into(">I", b, o, int(v) & 0xFFFFFFFF)


def get_real(b, o):
    return struct.unpack_from(">f", b, o)[0]


def set_real(b, o, v):
    struct.pack_into(">f", b, o, float(v))


def get_bit(b, o, bit):
    return bool(b[o] >> bit & 1)


def set_bit(b, o, bit, v):
    b[o] = (b[o] | (1 << bit)) if v else (b[o] & ~(1 << bit) & 0xFF)


def get_string(b, o):
    n = min(b[o + 1], b[o])
    return bytes(b[o + 2:o + 2 + n]).decode("ascii", "replace")


def set_string(b, o, maxlen, s):
    data = s.encode("ascii", "replace")[:maxlen]
    b[o] = maxlen
    b[o + 1] = len(data)
    b[o + 2:o + 2 + maxlen] = data.ljust(maxlen, b"\0")


class _Base:
    """Common decode / encode on top of read_db() / write_db()."""

    def __init__(self):
        self._lock = threading.Lock()
        self._cmd_seq = 0
        self._proc_seq = 0
        self._gw_hb = 0

    # back-end hooks
    def read_db(self, start, size) -> bytearray:
        raise NotImplementedError

    def write_db(self, start, data: bytes):
        raise NotImplementedError

    # ---- status ---------------------------------------------------------
    def status(self) -> dict:
        with self._lock:
            b = self.read_db(0, DB_SIZE)
        return {
            "step": get_int(b, O_STEP),
            "mode": get_int(b, O_MODE),
            "pack_count": get_dint(b, O_COUNT),
            "carrier_id": get_string(b, O_CARRIER),
            "in_port": get_int(b, O_INPORT),
            "out_port": get_int(b, O_OUTPORT),
            "alarm_word": get_dword(b, O_ALARMS),
            "plc_hb": get_int(b, O_PLC_HB),
            "vac_final_kpa": round(get_real(b, O_VAC), 1),
            "seal_temp_c": round(get_real(b, O_SEALT), 1),
            "in_carrier": get_bit(b, O_FLAGS, 0),
            "out_pack": get_bit(b, O_FLAGS, 1),
            "id_read_done": get_bit(b, O_FLAGS, 2),
            "waiting_host": get_bit(b, O_FLAGS, 3),
            "in_e84_active": get_bit(b, O_FLAGS, 4),
            "out_e84_active": get_bit(b, O_FLAGS, 5),
            "evt_idx": get_int(b, O_EVT_IDX),
            "evt_buf": [get_int(b, O_EVT_BUF + 2 * i) for i in range(EVT_SLOTS)],
            "cmd_ack": get_int(b, O_CMD_ACK),
            "proc_ack": get_int(b, O_PROC_ACK),
            "label_lot": get_string(b, O_LBL_LOT),
            "label_text": get_string(b, O_LBL_TEXT),
        }

    # ---- writes ---------------------------------------------------------
    def send_command(self, name: str, recipe_no: int = 0):
        b = bytearray(6)
        self._cmd_seq = (self._cmd_seq % 30000) + 1
        set_int(b, 0, CMD[name])
        set_int(b, 2, self._cmd_seq)
        set_int(b, 4, recipe_no)
        with self._lock:
            # code + recipe first, then the sequence number that triggers the PLC
            self.write_db(O_CMD_CODE, b[0:2])
            self.write_db(O_RECIPE, b[4:6])
            self.write_db(O_CMD_SEQ, b[2:4])
        return self._cmd_seq

    def send_proceed(self, proceed: bool, lot: str = "", label: str = ""):
        b = bytearray(52)
        set_string(b, 0, 24, lot)
        set_string(b, 26, 24, label)
        a = bytearray(2)
        set_int(a, 0, 1 if proceed else 2)
        s = bytearray(2)
        self._proc_seq = (self._proc_seq % 30000) + 1
        set_int(s, 0, self._proc_seq)
        with self._lock:
            self.write_db(O_LBL_LOT, b)
            self.write_db(O_PROC_ACT, a)
            self.write_db(O_PROC_SEQ, s)
        return self._proc_seq

    def set_host_state(self, online_remote: bool, link_ok: bool):
        self._gw_hb = (self._gw_hb + 1) % 30000
        flags = bytearray(1)
        set_bit(flags, 0, 0, online_remote)
        set_bit(flags, 0, 1, link_ok)
        hb = bytearray(2)
        set_int(hb, 0, self._gw_hb)
        with self._lock:
            self.write_db(O_HOSTBITS, flags)
            self.write_db(O_GW_HB, hb)

    def close(self):
        pass


class PlcLink(_Base):
    """Real S7-1200 via snap7 (rack 0, slot 1 for S7-1200)."""

    def __init__(self, ip: str, rack: int = 0, slot: int = 1):
        super().__init__()
        import snap7  # imported here so the simulator works without the native lib

        self._cli = snap7.client.Client()
        self._cli.connect(ip, rack, slot)
        b = self.read_db(0, DB_SIZE)       # continue the PLC's sequence counters
        self._cmd_seq = get_int(b, O_CMD_SEQ)
        self._proc_seq = get_int(b, O_PROC_SEQ)

    def read_db(self, start, size):
        return bytearray(self._cli.db_read(DB_NO, start, size))

    def write_db(self, start, data):
        self._cli.db_write(DB_NO, start, bytearray(data))

    def close(self):
        self._cli.disconnect()


class SimPLC(_Base):
    """DB100 in memory + a time-scaled model of FB_PackerSeq (Rev B steps).

    speed: simulation speed factor (10 = a 60 s cycle runs in 6 s).
    Carriers are 'delivered' to the input LP every `arrival_s` seconds by a fake
    OHT (E84 handshake modelled by a short transfer time) and taken from the
    output LP by a fake AGV.
    """

    # step: (duration s at speed 1, text, events pushed when the step ends)
    SEQ = [
        (25, 1.0, "Reading carrier ID", [1002]),
        (28, 2.5, "Shuttle in: carrier through shutter tunnel", []),
        (30, 4.0, "Robot: ALU bag to head", []),
        (32, 1.5, "Open ALU mouth", [1011]),
        (34, 4.0, "Robot: PE bag into ALU bag", []),
        (36, 1.5, "Open PE mouth", [1012]),
        (40, 1.5, "Lift to receive", []),
        (45, 6.0, "Robot: carrier into PE bag", [1004, 1013]),
        (50, 1.0, "Lift to fold level", []),
        (54, 2.0, "PE tuck / fold / press", [1020]),
        (60, 1.0, "Lift to seal level", []),
        (64, 1.5, "Gather + nozzle", []),
        (65, 14.0, "Vacuum / N2 purge", []),
        (70, 5.0, "Impulse seal", [1030]),
        (78, 1.5, "Head up", []),
        (80, 1.5, "Lift to label (back plate)", []),
        (82, 4.0, "Print & apply label", [1040]),
        (84, 1.0, "Verify barcode", [1041]),
        (86, 0.5, "Wait output zone 1 free", []),
        (88, 2.0, "Lift to 900 mm (deck rollers flush with zone 1)", []),
        (90, 3.0, "Roller-top lift drives pack out to zone 1", []),
        (91, 3.0, "Zone 1 -> shutter -> zone 2 port (background transfer)", [1050]),
        (94, 2.0, "Reset well", []),
    ]

    def __init__(self, speed: float = 10.0, arrival_s: float = 20.0, carriers=None):
        super().__init__()
        self.db = bytearray(DB_SIZE)
        set_string(self.db, O_LBL_LOT, 24, "")
        set_string(self.db, O_LBL_TEXT, 24, "")
        set_string(self.db, O_CARRIER, 20, "")
        self.speed = speed
        self.arrival_s = arrival_s
        self.carriers = list(carriers or ["FOUP%04d" % i for i in range(1, 1000)])
        self.label_log = []           # (carrier, lot, text) printed labels
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()
        self._agv_t = threading.Thread(target=self._agv, daemon=True)
        self._agv_t.start()

    def read_db(self, start, size):
        return bytearray(self.db[start:start + size])

    def write_db(self, start, data):
        self.db[start:start + len(data)] = data

    def close(self):
        self._stop.set()
        self._t.join(2)

    # ---- model -----------------------------------------------------------
    def _push(self, ceid):
        idx = get_int(self.db, O_EVT_IDX)
        set_int(self.db, O_EVT_BUF + 2 * (idx % EVT_SLOTS), ceid)
        set_int(self.db, O_EVT_IDX, (idx + 1) % 30000)

    def _sleep(self, s):
        end = time.time() + s / self.speed
        while time.time() < end:
            if self._stop.is_set():
                raise SystemExit
            self._tick()
            time.sleep(0.02)

    def _tick(self):
        """PLC scan work that happens every cycle: heartbeat + host commands."""
        with self._lock:
            set_int(self.db, O_PLC_HB, (get_int(self.db, O_PLC_HB) + 1) % 30000)
            seq = get_int(self.db, O_CMD_SEQ)
            if seq != get_int(self.db, O_CMD_ACK):
                set_int(self.db, O_CMD_ACK, seq)
                if get_bit(self.db, O_HOSTBITS, 0) and get_bit(self.db, O_HOSTBITS, 1):
                    self._pending.append(get_int(self.db, O_CMD_CODE))

    def _set(self, **kw):
        with self._lock:
            for k, v in kw.items():
                if k == "step":
                    set_int(self.db, O_STEP, v)
                elif k == "mode":
                    if v != get_int(self.db, O_MODE):
                        set_int(self.db, O_MODE, v)
                        self._push(1070)
                elif k == "in_port":
                    set_int(self.db, O_INPORT, v)
                elif k == "out_port":
                    set_int(self.db, O_OUTPORT, v)
                elif k == "in_carrier":
                    set_bit(self.db, O_FLAGS, 0, v)
                elif k == "out_pack":
                    set_bit(self.db, O_FLAGS, 1, v)
                elif k == "id_done":
                    set_bit(self.db, O_FLAGS, 2, v)
                elif k == "waiting":
                    set_bit(self.db, O_FLAGS, 3, v)
                elif k == "in_e84":
                    set_bit(self.db, O_FLAGS, 4, v)
                elif k == "out_e84":
                    set_bit(self.db, O_FLAGS, 5, v)
                elif k == "carrier":
                    set_string(self.db, O_CARRIER, 20, v)
                elif k == "evt":
                    for c in v:
                        self._push(c)

    def _agv(self):
        """Fake AGV: picks the sealed pack from the output LP (E84 unload)."""
        while not self._stop.is_set():
            if get_bit(self.db, O_FLAGS, 1):
                time.sleep(6 / self.speed)
                self._set(out_e84=True, evt=[1062])
                time.sleep(3 / self.speed)
                self._set(out_e84=False, out_pack=False, out_port=1, evt=[1063, 1051])
            time.sleep(0.05)

    def _remote(self):
        return get_bit(self.db, O_HOSTBITS, 0) and get_bit(self.db, O_HOSTBITS, 1)

    def _run(self):
        self._pending = []
        running = paused = stop_req = False
        next_arrival = time.time() + 2 / self.speed
        try:
            self._set(mode=0, step=0, in_port=2, out_port=1)
            while not self._stop.is_set():
                self._tick()
                # host commands
                while self._pending:
                    c = self._pending.pop(0)
                    if c == 1 and not running:
                        running, stop_req = True, False
                        self._set(mode=3, step=10)
                        self._sleep(3)
                        self._set(mode=1, step=20)
                    elif c == 2:
                        stop_req = True
                    elif c == 3:
                        paused = True
                    elif c == 4:
                        paused = False
                    elif c == 5:
                        self._set(evt=[1080])
                        running = False
                        self._set(mode=0, step=0)
                    elif c == 6:
                        pass
                # fake OHT delivers a carrier
                if (running and get_int(self.db, O_STEP) == 20 and not get_bit(self.db, O_FLAGS, 0)
                        and time.time() > next_arrival and self.carriers):
                    self._set(in_e84=True, in_port=1, evt=[1060])
                    self._sleep(4)
                    self._set(in_e84=False, in_carrier=True, evt=[1061])
                if not running or paused:
                    if running:
                        self._set(mode=4)
                    time.sleep(0.02)
                    continue
                self._set(mode=1)
                if get_int(self.db, O_STEP) == 20:
                    if stop_req:
                        running = False
                        self._set(mode=0, step=0)
                        continue
                    if get_bit(self.db, O_FLAGS, 0):
                        self._cycle()
                        next_arrival = time.time() + self.arrival_s / self.speed
                time.sleep(0.02)
        except SystemExit:
            return

    def _cycle(self):
        cid = self.carriers.pop(0)
        self._set(step=25, id_done=False, carrier="", evt=[1001])
        for step, dur, _text, evts in self.SEQ:
            self._set(step=step)
            if step == 25:
                self._sleep(dur)
                self._set(carrier=cid, id_done=True, evt=evts)
                if self._remote():
                    self._set(step=27, waiting=True, evt=[1003])
                    while True:            # wait ProceedWithCarrier / CancelCarrier
                        self._sleep(0.5)
                        with self._lock:
                            ps = get_int(self.db, O_PROC_SEQ)
                            if ps != get_int(self.db, O_PROC_ACK):
                                set_int(self.db, O_PROC_ACK, ps)
                                act = get_int(self.db, O_PROC_ACT)
                                break
                    self._set(waiting=False)
                    if act != 1:           # cancelled: give the carrier back by E84 unload
                        self._set(step=20, in_port=3)
                        self._sleep(4)
                        self._set(in_e84=True, evt=[1060])
                        self._sleep(4)
                        self._set(in_e84=False, in_carrier=False, in_port=2, evt=[1063, 1004])
                        return
                    self._set(evt=[1010])
                continue
            if step == 45:
                self._set(in_carrier=False, in_port=2)
            if step == 65:
                with self._lock:
                    set_real(self.db, O_VAC, -40.3)
            if step == 70:
                with self._lock:
                    set_real(self.db, O_SEALT, 181.5)
            if step == 82:
                self.label_log.append((cid, get_string(self.db, O_LBL_LOT), get_string(self.db, O_LBL_TEXT)))
            if step == 86:
                while get_bit(self.db, O_FLAGS, 1):
                    self._sleep(0.5)
            self._sleep(dur)
            if step == 91:
                self._set(out_pack=True, out_port=3)
            self._set(evt=evts)
        with self._lock:
            set_dint(self.db, O_COUNT, get_dint(self.db, O_COUNT) + 1)
        self._set(step=20)
