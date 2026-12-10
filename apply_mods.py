#!/usr/bin/env python3
"""
Redmi 12C (codename: earth) camera mod for the apktool-decoded MIUI camera
(com.android.camera 5.1.001110.5).

What it changes (and only this):
  1. Pro mode   - com/mi/device/Earth.smali
       o0OO000()  false -> true   (Pro photo + manual ISO/shutter/contrast/...)
       oo0oO0()   false -> true   (Pro video sub-gate)
  2. Overheat   - ActivityBase$ActivityHandler.smali
       message 3 (thermal stage 1) used to open CameraExitHintDialogFragment
       and call finish() after 3 s. It now does nothing. Thermal mitigations
       that already exist (flash off, night algo off, front-cam limits) stay.

Optional, experimental (off by default):
  --enable FLAG[,FLAG...]   also flip other Earth.smali boolean flags to true.

Usage:
  python3 apply_mods.py "Camera (1)"
  python3 apply_mods.py "Camera (1)" --enable o00o0000
  python3 apply_mods.py "Camera (1)" --revert     # not supported; use git/original zip

Safe to run twice (idempotent). Aborts without writing if a target does not
look exactly like the expected original.
"""
import argparse
import pathlib
import re
import sys

EARTH = "smali_classes3/com/mi/device/Earth.smali"
HANDLER = "smali/com/android/camera/ActivityBase$ActivityHandler.smali"

PRO_FLAGS = ["o0OO000", "oo0oO0"]


def die(msg):
    print(f"[ERROR] {msg}", file=sys.stderr)
    sys.exit(1)


def set_bool(text, method, value):
    """Make `public <method>()Z` return the constant `value` (0/1)."""
    pat = re.compile(
        r"(\.method public " + re.escape(method) + r"\(\)Z\n"
        r"    \.locals 0\n\n"
        r"    const/4 p0, )0x([01])(\n\n    return p0\n\.end method)"
    )
    m = pat.search(text)
    if not m:
        die(f"Earth.{method}() not found in the expected 'const/4 p0, 0xN; return p0' form")
    if m.group(2) == str(value):
        return text, False
    return pat.sub(lambda mm: mm.group(1) + f"0x{value}" + mm.group(3), text, count=1), True


def patch_earth(root, flags):
    p = root / EARTH
    if not p.is_file():
        die(f"missing {p}")
    text = p.read_text(encoding="utf-8")
    changed = []
    for f in flags:
        text, did = set_bool(text, f, 1)
        changed.append((f, did))
    p.write_text(text, encoding="utf-8")
    return changed


def patch_thermal_exit(root):
    p = root / HANDLER
    if not p.is_file():
        die(f"missing {p}")
    text = p.read_text(encoding="utf-8")
    m = re.search(r"(    :pswitch_9\n)(.*?)(    goto :goto_1\n)", text, re.S)
    if not m:
        die("ActivityHandler :pswitch_9 block not found")
    body = m.group(2)
    if "CameraExitHintDialogFragment" not in body:
        return False  # already patched
    # Sanity: this is the thermal branch.
    if "onThermalNotification finish activity after 3 seconds" not in body:
        die("pswitch_9 is not the thermal-exit branch; refusing to patch")
    new = m.group(1) + m.group(3)
    p.write_text(text[: m.start()] + new + text[m.end():], encoding="utf-8")
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", help="apktool project folder (contains AndroidManifest.xml)")
    ap.add_argument("--enable", default="", help="comma-separated extra Earth flags to set true (experimental)")
    args = ap.parse_args()

    root = pathlib.Path(args.root)
    if not (root / "AndroidManifest.xml").is_file() or not (root / "apktool.yml").is_file():
        die(f"{root} does not look like an apktool project")

    extra = [x.strip() for x in args.enable.split(",") if x.strip()]
    for x in extra:
        if not re.fullmatch(r"[A-Za-z0-9_]+", x):
            die(f"bad flag name: {x}")

    res = patch_earth(root, PRO_FLAGS + extra)
    for f, did in res:
        print(f"[earth] {f}() -> true  ({'changed' if did else 'already true'})")
    did = patch_thermal_exit(root)
    print(f"[thermal] forced exit dialog removed ({'changed' if did else 'already patched'})")
    print("done")


if __name__ == "__main__":
    main()
