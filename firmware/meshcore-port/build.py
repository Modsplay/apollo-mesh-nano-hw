#!/usr/bin/env python3
"""Build MeshCore for Apollo Mesh Nano (Apollo3) with arduino-cli and the SparkFun Apollo3 core.

    python3 firmware/meshcore-port/build.py                      # companion over serial (default env)
    python3 firmware/meshcore-port/build.py --env apollo_mesh_nano_companion_ble
    python3 firmware/meshcore-port/build.py --meshcore ~/src/MeshCore   # use your own checkout
    python3 firmware/meshcore-port/build.py --port /dev/ttyUSB0          # build and upload

What it does:
 1. Gets MeshCore at the pinned commit (MESHCORE_COMMIT) into ~/.cache/apollo-mesh-nano/, unless --meshcore.
 2. Copies it to .build/meshcore, applies meshcore.patch, and adds this port's files
    (src/helpers/apollo3, variants/apollo_mesh_nano, plus board_pins.h and battery.h).
 3. Reads build flags and the source filter from MeshCore's platformio.ini and the variant's, like PlatformIO would.
 4. Builds patched copies of Adafruit BusIO and ArduinoBLE (static-passkey pairing) in .build/libraries.
 5. Lays the filtered sources out as an Arduino sketch and compiles it with arduino-cli.
 6. Checks the image ends below the filesystem (0xE0000) and writes .build/out/<env>.bin.
"""
import argparse, os, re, shutil, subprocess, sys, glob

HERE = os.path.dirname(os.path.abspath(__file__))
FW = os.path.dirname(HERE)
FQBN = "SparkFun:apollo3:sfe_artemis_module"
APP_BASE, FS_BASE = 0x10000, 0xE0000
CACHE = os.path.expanduser("~/.cache/apollo-mesh-nano/meshcore")
MESHCORE_URL = "https://github.com/meshcore-dev/MeshCore.git"
ARDUINOBLE_VERSION = "2.1.1"


def run(cmd, **kw):
    line = " ".join(cmd) if isinstance(cmd, list) else cmd
    print("+", line if len(line) < 160 else line[:157] + "...", flush=True)
    r = subprocess.run(cmd, **kw)
    if r.returncode:
        sys.exit(f"FAILED ({r.returncode}): {line[:80]}")
    return r


def apply_patch(patch, cwd):
    # Inside a git checkout (this repo), `git apply` would resolve paths against the outer repository and
    # silently skip every file under the ignored .build/ folder. Stop it looking above cwd.
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=os.path.dirname(os.path.abspath(cwd)))
    run(["git", "apply", "--verbose", "--directory=.", patch], cwd=cwd, env=env,
        stdout=subprocess.DEVNULL)


def get_meshcore(commit):
    if not os.path.isdir(os.path.join(CACHE, ".git")):
        os.makedirs(CACHE, exist_ok=True)
        run(["git", "init", "-q", CACHE])
        run(["git", "-C", CACHE, "remote", "add", "origin", MESHCORE_URL])
    have = subprocess.run(["git", "-C", CACHE, "rev-parse", "-q", "--verify", commit + "^{commit}"],
                          capture_output=True).returncode == 0
    if not have:
        run(["git", "-C", CACHE, "fetch", "-q", "--depth", "1", "origin", commit])
    run(["git", "-C", CACHE, "checkout", "-q", "--force", commit])
    return CACHE


# ---- platformio.ini, enough of it: sections, multi-line values, ${section.key}, extends ----
def read_ini(paths):
    secs, cur, key = {}, None, None
    for p in paths:
        for raw in open(p):
            line = re.split(r"\s;", raw.rstrip("\n"))[0] if not raw.lstrip().startswith(";") else ""
            if not line.strip():
                continue
            m = re.match(r"\[(.+)\]\s*$", line.strip())
            if m:
                cur = secs.setdefault(m.group(1), {}); key = None; continue
            if line[0] in " \t" and key:
                cur[key].append(line.strip()); continue
            m = re.match(r"([\w.]+)\s*=\s*(.*)$", line.strip())
            if m and cur is not None:
                key = m.group(1); cur[key] = [m.group(2).strip()] if m.group(2).strip() else []
    return secs


def ini_get(secs, sec, key, depth=0):
    if depth > 20:
        raise RuntimeError("ini recursion")
    s = secs.get(sec, {})
    if key not in s:
        ext = s.get("extends")
        return ini_get(secs, ext[0], key, depth + 1) if ext else []
    out = []
    for v in s[key]:
        for tok in re.split(r"(\$\{[\w.]+\.\w+\})", v):
            m = re.match(r"\$\{([\w.]+)\.(\w+)\}$", tok)
            if m:
                out.extend(ini_get(secs, m.group(1), m.group(2), depth + 1))
            elif tok.strip():
                out.append(tok.strip())
    return out


def flags_from(items, root):
    """build_flags -> compiler args. -D NAME=V / -DNAME=V / -I path (relative to the MeshCore root)."""
    toks = []
    for it in items:
        toks += re.findall(r"""-[DI]\s*(?:'[^']*'|"[^"]*"|\S)+|\S+""", it)
    out = []
    for t in toks:
        t = re.sub(r"^(-[DI])\s+", r"\1", t)
        if t.startswith("-I"):
            p = t[2:]
            if "$PROJECT_PACKAGES_DIR" in p:
                continue
            out.append("-I" + (p if os.path.isabs(p) else os.path.join(root, p)))
        elif t.startswith("-D"):
            out.append(t.replace("'", ""))   # -D X='"str"' -> -DX="str"
        elif t in ("-w",) or t.startswith("-W"):
            out.append(t)
    return out


def select_sources(filters, srcdir):
    """PlatformIO build_src_filter (+<pattern> / -<pattern>, relative to src/) -> list of source files.
    A glob matches within one folder level; a plain folder means everything under it."""
    def expand(pat):
        full = os.path.normpath(os.path.join(srcdir, pat))
        if any(c in pat for c in "*?["):
            hits = glob.glob(full)
        elif os.path.isdir(full):
            hits = glob.glob(os.path.join(full, "**", "*"), recursive=True)
        else:
            hits = [full]
        return {os.path.normpath(h) for h in hits if os.path.isfile(h) and h.endswith((".c", ".cpp"))}
    chosen = set()
    for f in filters:
        for m in re.finditer(r"([+-])<([^>]+)>", f):
            hit = expand(m.group(2))
            chosen = chosen | hit if m.group(1) == "+" else chosen - hit
    return sorted(chosen)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", default="apollo_mesh_nano_companion_serial")
    ap.add_argument("--meshcore", help="a MeshCore checkout to use instead of the pinned commit")
    ap.add_argument("--port", help="upload to this serial port after building")
    a = ap.parse_args()

    commit = open(os.path.join(HERE, "MESHCORE_COMMIT")).read().split()[0]
    src_mc = os.path.abspath(a.meshcore) if a.meshcore else get_meshcore(commit)

    B = os.path.join(HERE, ".build")
    tree = os.path.join(B, "meshcore")
    shutil.rmtree(tree, ignore_errors=True)
    shutil.copytree(src_mc, tree, ignore=shutil.ignore_patterns(".git", ".pio"))
    apply_patch(os.path.join(HERE, "meshcore.patch"), tree)
    shutil.copytree(os.path.join(HERE, "src"), os.path.join(tree, "src"), dirs_exist_ok=True)
    shutil.copytree(os.path.join(HERE, "variants"), os.path.join(tree, "variants"), dirs_exist_ok=True)
    var = os.path.join(tree, "variants", "apollo_mesh_nano")
    shutil.copy(os.path.join(FW, "bringup", "lora_ping", "board_pins.h"), var)
    shutil.copy(os.path.join(FW, "common", "battery.h"), var)
    shutil.copy(os.path.join(FW, "bringup", "lora_ping", "radiolib_apollo3.h"), var)

    secs = read_ini([os.path.join(tree, "platformio.ini"), os.path.join(var, "platformio.ini")])
    env = "env:" + a.env
    if env not in secs:
        sys.exit(f"unknown env {a.env}; have: {[s[4:] for s in secs if s.startswith('env:apollo')]}")
    flags = flags_from(ini_get(secs, env, "build_flags"), tree)
    flags += ["-I" + os.path.join(tree, "src"), "-I" + os.path.join(tree, "lib", "ed25519"),
              "-include", os.path.join(var, "radiolib_apollo3.h")]
    # Assert messages embed __FILE__: keep the builder's home folder and username out of the image.
    # GCC checks the last-given map first, so general before specific.
    home = os.path.expanduser("~")
    flags += ["-fmacro-prefix-map=" + home + "=~",
              "-fmacro-prefix-map=" + os.path.join(home, ".arduino15") + "=arduino15",
              "-fmacro-prefix-map=" + os.path.join(home, "Arduino") + "=Arduino",
              "-fmacro-prefix-map=" + B + "=build"]
    sources = select_sources(ini_get(secs, env, "build_src_filter"), os.path.join(tree, "src"))
    # libraries PlatformIO would compile from file:// lib_deps and lib/ (arduino-cli only compiles sketch + registry libs)
    # Adafruit_LittleFS wrapper only: the core's mbed-os archive already links littlefs v1.7 (lfs_*), the same
    # version and lfs_config as MeshCore's copy, so compiling that copy too would define every lfs_* twice.
    sources += glob.glob(os.path.join(tree, "arch", "stm32", "Adafruit_LittleFS_stm32", "src", "*.cpp"))
    sources += glob.glob(os.path.join(tree, "lib", "ed25519", "*.c"))

    # Arduino sketch: <name>.ino plus src/ (compiled recursively), each source mirrored under src/ by its tree path.
    name = "meshcore_" + a.env
    sk = os.path.join(B, name)
    shutil.rmtree(sk, ignore_errors=True)
    os.makedirs(os.path.join(sk, "src"))
    open(os.path.join(sk, name + ".ino"), "w").write("// MeshCore " + a.env + ": all code is under src/ (generated by build.py)\n")
    for s in sources:
        rel = os.path.relpath(s, tree)
        dst = os.path.join(sk, "src", rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy(s, dst)
    # Headers stay in the MeshCore tree (one copy of each, or #pragma once can't dedupe them). A copied source's
    # quoted includes fall back to -I, so put each source's own tree folder on the include path.
    flags += sorted({"-I" + os.path.dirname(s) for s in sources} - set(flags))
    print(f"{len(sources)} source files, {len(flags)} flags")

    # Adafruit BusIO (pulled in by RTClib) calls Wire.write(0), ambiguous on this core: build a fixed copy.
    libs = os.path.join(B, "libraries")
    shutil.rmtree(libs, ignore_errors=True)
    busio_src = os.path.expanduser("~/Arduino/libraries/Adafruit_BusIO")
    busio = os.path.join(libs, "Adafruit_BusIO")
    shutil.copytree(busio_src, busio)
    p = os.path.join(busio, "Adafruit_I2CDevice.cpp")
    txt = open(p).read()
    if "_wire->write(0);" in txt:
        open(p, "w").write(txt.replace("_wire->write(0);", "_wire->write((uint8_t)0);"))

    # ArduinoBLE 2.1.1 pairs only by numeric comparison: build a copy with static-passkey entry added,
    # so the BLE companion enforces its PIN (arduinoble-passkey.patch, see README.md).
    ble_src = os.path.expanduser("~/Arduino/libraries/ArduinoBLE")
    ver = re.search(r"^version=(\S+)", open(os.path.join(ble_src, "library.properties")).read(), re.M).group(1)
    if ver != ARDUINOBLE_VERSION:
        sys.exit(f"ArduinoBLE {ver} installed; arduinoble-passkey.patch is for {ARDUINOBLE_VERSION}:"
                 f" arduino-cli lib install ArduinoBLE@{ARDUINOBLE_VERSION}")
    ble = os.path.join(libs, "ArduinoBLE")
    shutil.copytree(ble_src, ble)
    apply_patch(os.path.join(HERE, "arduinoble-passkey.patch"), ble)

    fl = " ".join(f if " " not in f else f"'{f}'" for f in flags)
    out = os.path.join(B, "out", a.env)
    cmd = ["arduino-cli", "compile", "--clean", "--fqbn", FQBN, "--output-dir", out, "--libraries", libs,
           "--build-property", "compiler.cxx.extra_flags=" + fl,
           "--build-property", "compiler.c.extra_flags=" + fl, sk]
    if a.port:
        cmd += ["--upload", "--port", a.port]
    run(cmd)

    bins = glob.glob(os.path.join(out, "*.bin"))
    size = os.path.getsize(bins[0])
    end = APP_BASE + size
    print(f"image {size} bytes, ends at 0x{end:05X}; filesystem starts at 0x{FS_BASE:05X} "
          f"({(FS_BASE - end) // 1024} KB to spare)")
    if end > FS_BASE:
        sys.exit("ERROR: the image runs into the LittleFS area")
    shutil.copy(bins[0], os.path.join(B, "out", a.env + ".bin"))


if __name__ == "__main__":
    main()
