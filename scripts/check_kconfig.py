#!/usr/bin/env python3
"""Fail on CONFIG_ names that no Kconfig file of this repo's Zephyr version defines.

    python scripts/check_kconfig.py                  every tracked and new file
    python scripts/check_kconfig.py FILE...          only these files
    python scripts/check_kconfig.py --show NAME...   where Zephyr defines NAME

A build rejects an unknown name in a .conf, but not one in a comment, a doc or C code.
Exit code 0 is clean, 1 is an unknown name, 2 means nothing could be checked.
"""
import argparse
import difflib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOW = ROOT / "scripts" / "kconfig-allow.txt"
SUFFIXES = {".conf", ".c", ".h", ".cpp", ".hpp", ".md", ".yaml", ".yml", ".cmake", ".overlay",
            ".dts", ".dtsi", ".robot", ".resc", ".py", ".sh", ".json"}
USE = re.compile(r"\bCONFIG_([A-Za-z0-9_]+)")
DEFINITION = re.compile(r"^(.+?):(\d+):\s*(?:menu)?config\s+([A-Za-z0-9_]+)\s*$")
# find, because the grep in the mcp/filesystem image has no --include.
LIST = (r"find . -name 'Kconfig*' -type f -exec "
        r"grep -HnE '^[[:space:]]*(menu)?config[[:space:]]+[A-Za-z0-9_]+[[:space:]]*$' {} +")
# The build generates these from the board, the devicetree and the module list.
GENERATED = re.compile(r"^(DT_HAS_\w+_ENABLED|ZEPHYR_\w+_MODULE|BOARD_\w+|TOOLCHAIN_\w+)$")


class CannotCheck(Exception):
    pass


def run(command):
    try:
        proc = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise CannotCheck(f"{command[0]} did not run: {error}")
    # find passes on grep's exit code when one batch has no match, so the output decides.
    if not proc.stdout:
        raise CannotCheck(proc.stderr.strip()[-300:] or f"{command[0]} printed nothing")
    return proc.stdout


def version():
    """The Zephyr version zephyr-tree serves, so .mcp.json stays the one place that sets it."""
    found = re.search(r"/sdks/(v[\d.]+)/zephyr", (ROOT / ".mcp.json").read_text(encoding="utf-8"))
    if not found:
        raise CannotCheck("no /sdks/<version>/zephyr path in .mcp.json")
    return found.group(1)


def parse(listing):
    symbols = {}
    for line in listing.splitlines():
        match = DEFINITION.match(line)
        # Names that only a Zephyr sample or test defines do not exist for an app.
        if match and not re.match(r"(\./)?zephyr/(samples|tests)/", match.group(1)):
            symbols.setdefault(match.group(3), []).append(f"{match.group(1).removeprefix('./')}:{match.group(2)}")
    return symbols


def zephyr_symbols():
    """Name to places, from ZEPHYR_BASE in a container, else from the zephyr-sdks volume."""
    base = os.environ.get("ZEPHYR_BASE")
    if base:
        # The workspace above zephyr/ also holds the modules, which define names too.
        return parse(run(["sh", "-c", f"cd '{base}/..' && {LIST}"]))
    wanted = version()
    cache = ROOT / ".cache" / f"kconfig-{wanted}.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    symbols = parse(run(["docker", "run", "--rm", "--mount", "type=volume,src=zephyr-sdks,dst=/sdks,readonly",
                         "--entrypoint", "sh", "mcp/filesystem", "-c", f"cd /sdks/{wanted} && {LIST}"]))
    if len(symbols) < 10000:  # v4.4.0 has over 20,000, so this is an incomplete volume
        raise CannotCheck(f"only {len(symbols)} names found for {wanted}, is the zephyr-sdks volume complete?")
    cache.parent.mkdir(exist_ok=True)
    cache.write_text(json.dumps(symbols), encoding="utf-8")
    return symbols


def repo_files():
    # In a CI container the checkout belongs to another user, which git refuses by default.
    listing = run(["git", "-c", f"safe.directory={ROOT.as_posix()}", "-C", str(ROOT), "ls-files", "-co", "--exclude-standard"])
    return [ROOT / name for name in listing.splitlines()]


def wanted_file(path):
    return path.is_file() and (path.suffix in SUFFIXES or path.name == "CMakeLists.txt"
                               or path.name.startswith("Kconfig"))


def allowed():
    lines = ALLOW.read_text(encoding="utf-8").splitlines() if ALLOW.exists() else []
    return {line.split()[0].removeprefix("CONFIG_") for line in lines if line.strip() and not line.startswith("#")}


def is_known(name, known):
    if name in known or GENERATED.match(name):
        return True
    # CONFIG_GPIO_* in a sentence leaves GPIO_ behind.
    return name.endswith("_") and any(symbol.startswith(name) for symbol in known)


def unknown_names(paths, known):
    for path in paths:
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            for name in USE.findall(line):
                if not is_known(name, known):
                    yield path, number, name


def show(names, symbols):
    missing = False
    for name in (n.removeprefix("CONFIG_") for n in names):
        # Boards and SoCs only override a default. The real definition has the type and the help.
        places = sorted(symbols.get(name, []), key=lambda p: ("defconfig" in p, p))
        missing |= not places
        print(f"CONFIG_{name}: " + (", ".join(places[:5]) if places else "not defined in this Zephyr version"))
    return 1 if missing else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("names", nargs="*", metavar="FILE")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    try:
        symbols = zephyr_symbols()
        if args.show:
            return show(args.names, symbols)
        files = repo_files()
    except CannotCheck as error:
        print(f"check_kconfig: NOT CHECKED. {error}", file=sys.stderr)
        return 2

    own = {name for path in files if path.name.startswith("Kconfig") and path.is_file()
           for name in re.findall(r"^\s*(?:menu)?config\s+(\w+)", path.read_text(encoding="utf-8"), re.M)}
    known = set(symbols) | own | allowed()
    paths = [Path(name).resolve() for name in args.names] or files
    found = list(unknown_names([p for p in paths if wanted_file(p)], known))
    for path, number, name in found:
        where = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path
        close = difflib.get_close_matches(name, known, n=3, cutoff=0.8)
        hint = f" Close names: {', '.join('CONFIG_' + c for c in close)}." if close else ""
        print(f"{where}:{number}: CONFIG_{name} is not defined in this Zephyr version.{hint}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
