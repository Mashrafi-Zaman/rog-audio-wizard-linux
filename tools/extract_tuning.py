#!/usr/bin/env python3
"""Extract the ICEsound tuning for one laptop from the Realtek driver's ICEsoundService.bin.

usage: extract_tuning.py ICEsoundService.bin [SSID hex, default 104315E0] > profiles.json

File format (as found in the 2018 Realtek/ICEpower driver):
  [u32 decompressed size][bzip2 stream]  ->  sequence of records
  record: [u32 size]["ICE\\0"][u8 format][u32 SSID]...; format-2 records hold
          4 outputs x [16-byte KSNODETYPE GUID][u32 6] + 6 x ([u32 1078][1078 float32 params])
"""
import bz2, json, struct, sys

def main():
    data = open(sys.argv[1], "rb").read()
    raw = bz2.decompress(data[4:])
    ssid = int(sys.argv[2], 16) if len(sys.argv) > 2 else 0x104315E0
    at = raw.find(b"ICE\0\x02" + struct.pack("<I", ssid))
    if at < 0:
        sys.exit("SSID %08X not found" % ssid)
    rec = raw[at - 4:]
    names = ["speaker", "sub", "headphone", "lineout"]
    out, pos = {}, rec.find(struct.pack("<II", 6, 1078))
    for name in names:
        out[name] = [list(struct.unpack_from("<1078f", rec, pos + 8 + p * 1079 * 4)) for p in range(6)]
        pos += 16 + 4 + 6 * 1079 * 4
    json.dump(out, sys.stdout)

if __name__ == "__main__":
    main()
