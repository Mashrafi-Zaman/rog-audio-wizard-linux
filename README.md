<div align="center">

<img src="rog-audio-wizard.png" width="96" alt="ROG Audio Wizard icon">

# ROG Audio Wizard for Linux

**ASUS Audio Wizard (ICEpower ICEsound) speaker profiles on Linux, bit-exact with Windows.**

On Linux the speakers sound quiet and thin, and they distort above 100 %. This project brings back
the louder, cleaner Windows sound with the same six profiles: *War Room, Battlefield, Multimedia,
Action, Soundspace* and *Off*.

[![Release](https://img.shields.io/github/v/release/Mashrafi-Zaman/rog-audio-wizard-linux?style=flat-square&color=e3002b)](https://github.com/Mashrafi-Zaman/rog-audio-wizard-linux/releases/latest)
![PipeWire](https://img.shields.io/badge/PipeWire-filter--chain-4a86cf?style=flat-square)
![LADSPA](https://img.shields.io/badge/DSP-LADSPA%20(C)-555?style=flat-square)
![Accuracy](https://img.shields.io/badge/accuracy-bit--exact-brightgreen?style=flat-square)
[![License: MIT](https://img.shields.io/badge/License-MIT-green?style=flat-square)](LICENSE)

[**⬇ Download**](https://github.com/Mashrafi-Zaman/rog-audio-wizard-linux/releases/latest) · [Features](#features) · [Supported laptops](#supported-laptops) · [Install](#install) · [How it works](#how-it-works)

<img src="docs/screenshot.png" width="520" alt="ROG Audio Wizard GTK app">

</div>

---

## Why?

On Windows, ASUS Audio Wizard is only a front end. The real work happens inside the Realtek driver,
where **ICEpower's ICEsound APO** applies a per-laptop speaker tuning. It adds gain and filters out
the bass that the small speakers can't reproduce, which is why Windows sounds loud and clean.

Linux sends audio straight to the speakers with none of that processing. The result is low volume,
and raising it past 100 % only adds distortion.

**ROG Audio Wizard for Linux** runs the same processing on PipeWire, with the same coefficients and
the same float32 arithmetic.

## Features

- 🎧 **All six Audio Wizard profiles**, each with its exact Windows gain and EQ.
- 🎯 **Bit-exact.** The output matches ICEpower's original DSP code sample for sample. This was verified for every output and profile at 44.1, 48, 88.2 and 96 kHz.
- 🔀 **Follows your output.** Speaker, headphone and line-out each get their own tuning, and the switch is automatic when you plug in headphones.
- 🎧 **Built-in outputs only, like Windows.** Bluetooth, USB and HDMI audio are never processed.
  - A Bluetooth headset that connects becomes the output and plays the plain sound.
  - The app warns that Audio Wizard is off for that device, like the Windows message "only supported endpoints".
  - When the headset disconnects, sound goes back to the tuned speakers.
- 🛡️ **Optional clip protection.** A look-ahead limiter (off by default, as on Windows) for loud music at 100 % volume.
- 🪶 **Native and light.** A small C LADSPA plugin in a PipeWire filter-chain adds negligible CPU load and latency. No PulseAudio effects and no EasyEffects needed.
- 👤 **User-level install.** No `sudo` for the app itself. A systemd *user* service keeps it the default output.
- 🖥️ **GTK app and CLI.** Pick a profile with one click or script it.

<p align="center"><img src="docs/speaker-curves.png" width="760" alt="Speaker frequency response of each profile"></p>

| Speaker profile | Gain | What the EQ does |
|---|---|---|
| War Room    | +2 dB | 80 Hz high-pass, small mid dip |
| Battlefield | +4 dB | 100 Hz high-pass, +6 dB at 300 Hz |
| Multimedia  | +4 dB | 80 + 100 Hz high-pass, warm low-mids, bright top |
| Action      | +6 dB | 100 + 150 Hz high-pass, presence and treble lift |
| **Soundspace** | **+8 dB** | 150 + 200 Hz high-pass, strong presence and treble (the loudest) |
| Off         | −2 dB | no EQ |

## Supported laptops

The tuning is specific to the board. ICEsound selects it by the audio codec's **subsystem ID**, and
this release carries the tuning for **`0x104315E0`**, the Realtek ALC235 in the ROG Strix GL553VD.

| Status | Models |
|---|---|
| ✅ **Tested, bit-exact** | **ROG Strix GL553VD** (codec SSID `0x104315E0`) |
| 🟢 **Same mainboard, expected identical** | **FX553VD**, **ZX553VD**, FX53VD. These are regional versions of the GL553VD board. |
| 🟢 **Same driver package, very likely identical** | **GL553VE**, **FX553VE**. ASUS ships one audio driver package for the GL553VD and GL553VE. |
| 🟢 **Identical tuning record** | Any ASUS board whose codec SSID is **`0x10431420`**. Its record in ICEpower's database is byte-for-byte the same as the GL553VD's. |
| 🟡 **Runs, but with GL553VD tuning** | Other 2017 ROG / FX laptops with Audio Wizard, such as GL753VD/VE, FX753VD/VE and GL702VM. The app works, but their own speakers had a different tuning. |
| ❌ **Not applicable** | Laptops with Dolby Atmos / Sonic Studio or smart amplifiers (Cirrus, TI) instead of ICEsound |

> [!TIP]
> **Check your codec ID:**
> ```sh
> grep -m1 "Subsystem Id" /proc/asound/card*/codec#0
> ```
> `0x104315e0` or `0x10431420` means you're fully supported.
>
> If you have a different ICEsound laptop, `tools/extract_tuning.py` can pull *your* board's tuning
> from your Windows driver. Open an issue and we can add it.

## Install

Requires **PipeWire**, which is the default on Fedora, Arch, CachyOS, Manjaro, Ubuntu 22.10+, Mint 22+ and Pop!_OS 22.04+.

```sh
tar xzf rog-audio-wizard-linux-1.0.1.tar.gz
cd rog-audio-wizard
./install.sh        # as your normal user, NOT sudo
```

Open **ROG Audio Wizard** from the app menu and pick a profile. Your choice is remembered across reboots.

- The installer asks for your password only if it has to install Python GTK 3 or WirePlumber.
- It adds a **ROG Audio Wizard** output and makes it the default.

> [!NOTE]
> Keep the system volume at or below 100 %. Above that, PipeWire adds gain *before* the effects,
> which Windows never does.

**Command line:**

```sh
rog-audio-wizard-ctl status
rog-audio-wizard-ctl set-profile soundspace     # or 0-5, "war room", off …
rog-audio-wizard-ctl clip-protection on|off     # off = exactly like Windows
rog-audio-wizard-ctl setup                      # rebuild the PipeWire config
```

**Uninstall:** run `./uninstall.sh`. Sound goes straight to the speakers again.

## How it works

```
apps ─▶ [ROG Audio Wizard sink] ─▶ ice_wizard.so (LADSPA) ─▶ speakers / headphones
                                     │
                                     ├─ MFX: mid-band boost* → profile gain
                                     ├─ EFX: parametric EQ (float32 DF-II biquads)
                                     └─ clamp ±1.0  (or optional look-ahead limiter)
                                     * headphone/line-out Soundspace only
```

1. **Extract.** The tuning database `ICEsoundService.bin` in the Realtek driver is bzip2-compressed. The GL553VD record holds 4 outputs × 6 profiles × 1078 parameters.
2. **Emulate.** ICEpower's original `ICEsoundAPO64.dll` DSP code ran in an x86-64 emulator (Unicorn) to see exactly which blocks Windows 10/11 runs on a stereo endpoint.
   - It runs **MFX** (gain) and **EFX** (PEQ), then a hard clamp.
   - The limiter and bass blocks stay off unless there is an LFE output.
3. **Re-implement.** That chain became a small C plugin (`src/ice_wizard.c`). Every biquad coefficient comes from ICEpower's own filter-design routine, run in the emulator.
4. **Verify.** For all outputs and profiles at four sample rates, at quiet, loud and clipping levels, the difference from the original is **0** (−300 dB).

The reverse-engineering scripts are in [`tools/`](tools/). They need your own copy of the Windows
driver files and are **not** needed to use the app.

## Build from source

A prebuilt x86_64 `lib/ice_wizard.so` is included (glibc ≥ 2.29). To rebuild it:

```sh
make            # gcc, -ffp-contract=off -fno-fast-math for bit-exact float32
```

On other CPU architectures the installer compiles it automatically.

## Troubleshooting

<details>
<summary><code>status</code> says <code>filter_node=not running</code></summary>

Run `rog-audio-wizard-ctl setup`, then check `journalctl --user -u pipewire -b` for errors.
</details>

<details>
<summary>Sound bypasses the profiles</summary>

Pick **ROG Audio Wizard** as the output in your sound settings. The background service also re-selects it every few seconds.
</details>

<details>
<summary>Ubuntu 22.04 (PulseAudio)</summary>

Switch to PipeWire first:

```sh
sudo apt install pipewire-audio-client-libraries wireplumber pipewire-pulse
systemctl --user --now disable pulseaudio.service pulseaudio.socket
systemctl --user --now enable pipewire pipewire-pulse wireplumber
```

Log out and back in, then run `./install.sh`.
</details>

<details>
<summary>Loud music distorts at 100 %</summary>

Turn on **Clip protection** in the app, or run `rog-audio-wizard-ctl clip-protection on`.
It uses a look-ahead limiter with the tuning's own limiter ceiling (−0.45 dBFS) instead of hard clipping.
</details>

## See also

- [**ROG Fan Control**](https://github.com/Mashrafi-Zaman/rog-fan-control): the ROG Gaming Center fan slider for Windows and Linux, from the same author.

## Disclaimer

This is an unofficial project and isn't affiliated with or endorsed by ASUSTeK or ICEpower A/S.

- No ASUS, Realtek or ICEpower binaries are included.
- The filter coefficients were derived from the user's own installed driver for interoperability, so the same laptop sounds the same on Linux.
- "ASUS", "ROG", "Audio Wizard" and "ICEsound" are trademarks of their owners.

## License

[MIT](LICENSE) © 2026 Md. Mashrafi Zaman

<div align="center"><sub>If your speakers finally sound right on Linux, please give it a ⭐</sub></div>
