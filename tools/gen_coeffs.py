import json, os
from emu import APO, design
apo = APO()
prof = json.load(open(os.environ.get('ICE_PROFILES', 'profiles.json')))
NAMES = ["War Room", "Battlefield", "Multimedia", "Action", "Soundspace", "Off"]
RATES = [44100, 48000, 88200, 96000]
out = {}
for o in ("speaker", "headphone", "lineout"):
    out[o] = []
    for pi, p in enumerate(prof[o]):
        entry = {"name": NAMES[pi], "peq_enable": p[15], "gain": p[217], "params": {}, "bands": {}}
        for ch, base in (("L", 16), ("R", 66)):
            bands = []
            for k in range(10):
                en, typ, f, g, q = p[base + 5*k: base + 5*k + 5]
                bands.append(dict(enable=en, type=int(typ), f=f, g=g, q=q))
            entry["params"][ch] = bands
            entry["bands"][ch] = {}
            for fs in RATES:
                co = []
                for b in bands:
                    if b["enable"] == 1.0 and p[15] == 1.0 and b["type"] != 0:
                        d = design(apo, b["type"], b["f"], b["g"], b["q"], float(fs))
                        co.append([d["arg8"], d["arg9"], d["arg10"], d["arg6"], d["arg7"]])
                    elif b["enable"] == 1.0 and p[15] == 1.0 and b["type"] == 0:
                        co.append([b["g"], 0, 0, 0, 0])
                entry["bands"][ch][fs] = co
        out[o].append(entry)
json.dump(out, open('ice_coeffs.json', 'w'), indent=1)
for o in out:
    for e in out[o]:
        print(o, e["name"], "PEQ", e["peq_enable"], "gain %.2f dB" % (20*__import__('math').log10(e["gain"])),
              "active bands L:", len(e["bands"]["L"][48000]), "R:", len(e["bands"]["R"][48000]))
