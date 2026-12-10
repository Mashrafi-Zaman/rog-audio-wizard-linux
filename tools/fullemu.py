"""Run the complete ICEsound render chain (init -> configure -> per-sample process) in Unicorn.

This is the reference ("ground truth") used to verify the C port.
"""
import json
import struct
import numpy as np
from emu import APO
from unicorn.x86_const import UC_X86_REG_RAX

KSNODETYPE = {  # endpoint types, as stored in the tuning file
    "speaker": "dff21ce1-f70f-11d0-b917-00a0c9223196",
    "headphone": "dff21ce2-f70f-11d0-b917-00a0c9223196",
    "lineout": "dff21fe3-f70f-11d0-b917-00a0c9223196",
}


def guid_bytes(s):
    import uuid
    return uuid.UUID(s).bytes_le


class Chain:
    def __init__(self, output="speaker", profile=4, fs=48000.0, mode=1, params=None):
        self.apo = apo = APO()
        mu = apo.mu
        self.mu = mu
        prof = json.load(open(__import__("os").environ.get("ICE_PROFILES", "profiles.json")))
        p = params if params is not None else prof[output][profile]
        A = apo.alloc
        self.obj = A(0x92000)
        self.chan = self.obj + 0xB8
        self.P = A(0x2000)
        self.S = A(0x40000)
        self.W = A(0x40000)
        self.C = A(0x4000)
        self.R = A(0x4000)
        self.F = self.obj + 0x748
        self.Y = A(0x40000)
        self.G = A(0x40)
        self.frame = A(0x100)
        mu.mem_write(self.P, struct.pack("<1078f", *p) + b"\0" * (0x2000 - 4312))
        # channel maps: slot0 = L (index 0), slot1 = R (index 1), everything else absent
        # exactly what the APO builds for a stereo (mask 0x3) stream: constructor defaults
        # (slots 0-2 = 0, rest -1) + 0x18004e290(mask=3)
        inmap = [0, 1, 0, 0] + [-1] * 8
        outmap = [0, 1] + [-1] * 10
        mu.mem_write(self.chan + 0x1A8, struct.pack("<12i", *inmap))
        mu.mem_write(self.chan + 0x1D8, struct.pack("<12i", *outmap))
        mu.mem_write(self.chan + 0x1A0, struct.pack("<Q", self.C))
        for off, val in ((0x91910, self.P), (0x91920, self.S), (0x91928, self.W),
                         (0x91930, self.C), (0x91940, self.R)):
            mu.mem_write(self.obj + off, struct.pack("<Q", val))
        mu.mem_write(self.S + 0x20, struct.pack("<f", fs))
        mu.mem_write(self.G, guid_bytes(KSNODETYPE[output]))
        # init(chanmap, work, state, r9, ctx)
        apo.call(0x1800843F0, int_args=(self.chan, self.W, self.S, self.R), stack_args=[self.C])
        mu.mem_write(self.S + 0x20, struct.pack("<f", fs))
        # configure(&guid, params, state, r9, flags, &guid, mode)
        apo.call(0x180084E80, int_args=(self.G, self.P, self.S, self.R),
                 stack_args=[self.F, self.G, mode])
        self.fs = fs

    def process(self, x):
        """x: (n, 2) float array -> (n, 2) output from the original ICEsound code."""
        mu = self.mu
        out = np.zeros_like(x, dtype=np.float64)
        for i in range(len(x)):
            mu.mem_write(self.frame, struct.pack("<12f", float(x[i, 0]), float(x[i, 1]), *([0.0] * 10)))
            self.apo.call(0x180085A70, int_args=(self.chan, self.frame, self.S, self.R),
                          stack_args=[self.W, self.Y])
            out[i] = struct.unpack("<2f", mu.mem_read(self.frame, 8))
        return out


if __name__ == "__main__":
    import sys
    c = Chain("speaker", int(sys.argv[1]) if len(sys.argv) > 1 else 4)
    print("imports during setup:", sorted(set(n for n, _ in c.apo.import_log)))
    imp = np.zeros((64, 2)); imp[0] = 0.01
    y = c.process(imp)
    print("first outputs L:", np.round(y[:12, 0] / 0.01, 5))
    print("first outputs R:", np.round(y[:12, 1] / 0.01, 5))
