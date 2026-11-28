"""Package native SML2 CMake output without private inputs or player data."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import zipfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
HEADER_SHA256 = "8e3026688714974305af0a18ea644bbe09a6ecf50b1675797bdba9074e910ba4"
DONOR_SHA256 = "1dd604a91b9ee99ef381cc795da3ae28c72d04ba9de78b355df829e56ce49c46"


def require(value, message):
    if not value:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(path, *args):
    return subprocess.check_output(["git", "-C", str(path), *args], text=True).strip()


def prepare_data(archive, output):
    names = {"sml2_color_data.hpp", "sml2_color_data.json"}
    with zipfile.ZipFile(archive) as source:
        require(set(source.namelist()) == names and len(source.infolist()) == 2,
                "Presentation archive must contain exactly the frozen header and manifest at its root")
        require(all(item.file_size <= 16 * 1024 * 1024 and not item.is_dir()
                    and not stat.S_ISLNK(item.external_attr >> 16) for item in source.infolist()),
                "Invalid presentation archive member")
        header = source.read("sml2_color_data.hpp")
        meta = json.loads(source.read("sml2_color_data.json"))
        require(hashlib.sha256(header).hexdigest() == HEADER_SHA256
                and meta["header_sha256"] == HEADER_SHA256 and meta["format"] == 18
                and meta["original_rom_sha256"] == "42045a1642f77b568534ab85b9db93c8a33d2b95c38ae84c987f497e8d52f97f"
                and meta["dx_rom_sha256"] == DONOR_SHA256,
                "Presentation archive differs from the qualified native data")
        output.mkdir(parents=True, exist_ok=False)
        for name in names:
            (output / name).write_bytes(source.read(name))


def copy(source, target):
    require(source.is_file(), "Required package input is missing: " + str(source))
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    require(digest(source) == digest(target), "Copied package input differs")


def runtime_closure(stage, runtime, tools):
    # SDL may load ANGLE dynamically; PE imports alone cannot establish closure.
    pending = [stage / "gbcllr-run.exe"]
    dynamic = ["SDL2.dll", "libEGL.dll", "libGLESv2.dll", "zlib1.dll",
               "libgcc_s_seh-1.dll", "libstdc++-6.dll", "libwinpthread-1.dll"]
    licensed = {name.lower() for name in dynamic} | {"libcrypto-3-x64.dll"}
    dynamic += [p.name for p in runtime.glob("*.dll")]
    system = Path(os.environ["WINDIR"]) / "System32"
    copied = set()

    def include(name):
        if name.lower() in copied:
            return
        source = next((root / name for root in (runtime, tools) if (root / name).is_file()), None)
        require(source is not None, "Missing runtime DLL: " + name)
        target = stage / name
        copy(source, target)
        copied.add(name.lower())
        pending.append(target)

    for name in dynamic:
        include(name)
    while pending:
        imports = subprocess.check_output([str(tools / "objdump.exe"), "-p", str(pending.pop())], text=True)
        for name in re.findall(r"DLL Name:\s*(\S+)", imports):
            if name.lower().startswith(("api-ms-win-", "ext-ms-win-")) or (system / name).is_file():
                continue
            include(name)
    require(copied <= licensed, "A transitive runtime DLL needs an explicit license mapping: "
            + ", ".join(sorted(copied - licensed)))


def notices(stage, engine, build, tools):
    files = {
        "gbcllr-LICENSE.txt": engine / "LICENSE",
        "gbcllr-THIRD_PARTY.md": engine / "THIRD_PARTY.md",
        "SameBoy.txt": engine / "third_party/sameboy/LICENSE",
        "rbengine.txt": engine / "third_party/rbengine/LICENSE",
        "recomp-ui.txt": engine / "third_party/recomp-ui/LICENSE",
        "Dear-ImGui.txt": engine / "third_party/recomp-ui/src/third_party/imgui/LICENSE.txt",
        "fonts-NOTICE.md": engine / "third_party/recomp-ui/assets/common/fonts/NOTICE.md",
        "images-NOTICE.md": engine / "third_party/recomp-ui/assets/common/img/NOTICE.md",
        "boxart-NOTICE.md": ROOT / "assets/boxart/README.md",
        "SML2DX-readme.txt": ROOT / "recomp/patches/SML2DX_readme.txt",
        "recomp-net.txt": engine / "third_party/recomp-net/LICENSE",
        "Boost.txt": engine / "third_party/boost-context/LICENSE_1_0.txt",
        "libjuice.txt": build / "_deps/libjuice-src/LICENSE",
    }
    for name in ("mod", "persistence", "diagnostics"):
        files["recomp-" + name + "-core.txt"] = engine / "external/shared-cores" / ("recomp-" + name + "-core") / "LICENSE"
    for name, source in files.items():
        copy(source, stage / "licenses" / name)
    for family in ("SDL2", "angleproject", "gcc-libs", "winpthreads", "zlib", "openssl"):
        folder = tools.parent / "share/licenses" / family
        require(folder.is_dir() and any(folder.iterdir()), "Missing runtime license directory: " + family)
        for source in folder.rglob("*"):
            if source.is_file():
                copy(source, stage / "licenses/runtime" / family / source.relative_to(folder))


def guard(stage, original):
    raw = original.read_bytes()
    forbidden = {".gb", ".gbc", ".sgb", ".rom", ".bin", ".iso", ".chd", ".cue",
                 ".sfc", ".smc", ".sav", ".rtc", ".hpp", ".cpp", ".inc"}
    blocked = {"rom.cfg", "desktop.cfg", "runtime_prefs.ini", "imgui.ini", "keybinds.ini"}
    for path in stage.rglob("*"):
        if not path.is_file():
            continue
        require(path.suffix.lower() not in forbidden and ".state" not in path.name.lower()
                and path.name.lower() not in blocked, "Private input/player data in package: " + path.name)
        data = path.read_bytes()
        require(not (32768 <= len(data) <= 8 * 1024 * 1024
                     and zlib.crc32(data) == zlib.crc32(raw)), "Original image disguised as a package file")


def package(args):
    for name in ("build", "engine", "rom", "tools", "output"):
        setattr(args, name, getattr(args, name).resolve())
    manifest = json.loads((ROOT / "games.json").read_text())
    expected = manifest["games"]["sml2"]["sha256"]
    require(digest(args.rom) == expected, "Use the exact original image recorded in games.json")
    require(re.fullmatch(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?", args.version), "Invalid release version")
    require(git(args.engine, "rev-parse", "HEAD") == manifest["engine_revision"], "Engine source does not match the consumer pin")
    require(not git(args.engine, "status", "--porcelain", "--untracked-files=no"), "Engine source has unqualified tracked changes")
    program = json.loads((args.build / "engine/program/program.json").read_text())
    cartridges = program.get("cartridges", [program])
    require(len(cartridges) == 1 and cartridges[0]["sha256"] == expected,
            "Native release producer must compile only SML2 as its primary image")
    cache = (args.build / "CMakeCache.txt").read_text()
    root = re.search(r"^GBCLLR_ROOT:PATH=(.+)$", cache, re.M)
    data = re.search(r"^GBCLLR_SML2_COLOR_DATA:PATH=(.+)$", cache, re.M)
    require(root and Path(root[1]).resolve() == args.engine, "Build uses a different engine checkout")
    require(data and digest(Path(data[1]) / "sml2_color_data.hpp") == HEADER_SHA256,
            "Build does not use the qualified presentation data")
    for key, value in {"GBCLLR_HLE_ONLY": "ON", "GBCLLR_TIMER_SERVICE": "ELAPSED",
                       "GBCLLR_DISPLAY_SERVICE": "FRAME", "GBCLLR_PRESENTATION_SAMPLER": "HLE",
                       "GBCLLR_AUDIO_SERVICE": "OPERATION_DMG", "GBCLLR_NETPLAY": "ON", "GBCLLR_ICE": "ON"}.items():
        require(re.search(r"^" + key + r":[^=]+=" + value + r"$", cache, re.M), "Unqualified native build option: " + key)
    slug = "SuperMarioLand2Recomp-windows-x64-v" + args.version
    args.output.mkdir(parents=True, exist_ok=True)
    stage = args.output / slug
    stage.mkdir(exist_ok=False)
    runtime = args.build / "engine"
    copy(runtime / "gbcllr-run.exe", stage / "gbcllr-run.exe")
    require(expected.encode() in (stage / "gbcllr-run.exe").read_bytes(), "Runtime omits the expected original-image identity")
    for folder in ("fonts", "img"):
        shutil.copytree(runtime / "assets" / folder, stage / "assets" / folder)
    require(digest(stage / "assets/img/boxart.tga") == digest(ROOT / "assets/boxart/sml2.tga"), "Wrong title artwork")
    copy(runtime / "assets/mods/sml2-adaptive.gbmod", stage / "assets/mods/sml2-adaptive.gbmod")
    for name in ("Play.cmd", "Play.ps1"):
        copy(runtime / name, stage / name)
    # Source-build launchers read this deliberately input-free release config.
    (stage / "play.json").write_text(json.dumps(dict(runner="gbcllr-run.exe",
        arguments=["--model", "dmg", "--window"], compiler_dir="."), indent=2) + "\n")
    (stage / "README.txt").write_text("Super Mario Land 2: 6 Golden Coins\n\n"
        "Open Play.cmd and choose your original game image in the launcher. No firmware is required.\n"
        "Esc opens Mods and settings. Fresh profiles use Fit to screen and native color presentation.\n"
        "Native saves/settings use your per-game player profile; preserve it when updating.\n"
        "Save states are specific to this build. Images, firmware and player data are not included.\n")
    runtime_closure(stage, runtime, args.tools)
    notices(stage, args.engine, args.build, args.tools)
    guard(stage, args.rom)
    verify = args.output / (slug + "-verify")
    shutil.copytree(stage, verify)
    env = dict(os.environ, PATH=str(Path(os.environ["WINDIR"]) / "System32"))
    result = subprocess.run([str(verify / "gbcllr-run.exe"), "--rom", str(args.rom),
        "--model", "dmg", "--frames", "1", "--mod-package", str(verify / "assets/mods/sml2-adaptive.gbmod")],
        cwd=verify, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    require(result.returncode == 0, "Clean-PATH native startup failed: " + result.stdout)
    stats = json.loads(result.stdout.splitlines()[-1])
    require(stats["native"] > 0 and stats["fallback"] == 0, "Package startup did not stay native")
    records = {p.relative_to(stage).as_posix(): digest(p) for p in stage.rglob("*") if p.is_file()}
    (stage / "build.json").write_text(json.dumps(dict(engine=manifest["engine_revision"],
        consumer=git(ROOT, "rev-parse", "HEAD"), original_sha256=expected,
        native_header_sha256=HEADER_SHA256, files=records), indent=2) + "\n")
    archive = args.output / (slug + ".zip")
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as output:
        for path in stage.rglob("*"):
            if path.is_file():
                output.write(path, slug + "/" + path.relative_to(stage).as_posix())
    with zipfile.ZipFile(archive) as output:
        require(output.testzip() is None, "Archive CRC failed")
        require(len(output.namelist()) == len(records) + 1, "Archive entry count differs")
        require(all("\\" not in name and ".." not in Path(name).parts for name in output.namelist()), "Nonportable archive path")
        for name, expected_hash in records.items():
            require(hashlib.sha256(output.read(slug + "/" + name)).hexdigest() == expected_hash, "Archived payload differs")
    print(json.dumps(dict(archive=str(archive), sha256=digest(archive), binary_sha256=digest(stage / "gbcllr-run.exe"),
                          native_startup=dict(native=stats["native"], fallback=stats["fallback"]))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("prepare-data")
    prepare.add_argument("--archive", type=Path, required=True)
    prepare.add_argument("--output", type=Path, required=True)
    release = sub.add_parser("package")
    for name in ("build", "engine", "rom", "tools", "output"):
        release.add_argument("--" + name, type=Path, required=True)
    release.add_argument("--version", required=True)
    args = parser.parse_args()
    if args.command == "prepare-data":
        prepare_data(args.archive, args.output)
    else:
        package(args)
