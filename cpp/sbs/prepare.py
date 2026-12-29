"""Stage only the offline battle engine from a pinned external source."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import re
import tarfile

BASE = Path(__file__).resolve().parent
PREFIX = "DeepSee-R-Training-17235/engine/"
DATABASE = "scripts/data/processed/seer_unity.sqlite"
DB_HASH = "cc3d2cf48661290d38ca42eab1b36bbd53db10141f757cb29612c6560e2ff9b5"
PACKAGE_HASH = "ad1e7856a246ca7b5dd41ba71866a5929855d7b00257ca0d888b19823f205cfb"
SOURCE_HASH = "f3e25ccda1f2bacdd1f436cd42ffa1c722b87f42e55f300131c263a2d66315f9"
SOURCE = re.compile(
    r"(?:src/(?:db|effects|entities|fsm|primitives|utils)/[\w-]+\.cpp"
    r"|src/server/legal_actions\.cpp|include/server/(?:legal_actions|output_json)\.h"
    r"|include/(?!(?:server|net|thread_pool)/)(?:[\w-]+/)*[\w-]+\.(?:h|hpp)"
    r"|resources/[\w-]+\.h|resources/(?:moves|soul|suit)_lib/(?:[\w-]+/)*[\w-]+\.(?:cpp|h|hpp)"
    r"|third_party/nlohmann/json\.hpp)", re.ASCII)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fingerprint(sources: dict[str, bytes]) -> str:
    lines = (f"{name} {sha(sources[name])}\n" for name in sorted(sources))
    return sha("".join(lines).encode("ascii"))


def unpack(stream) -> dict[str, bytes]:
    """Read regular engine inputs into memory. Never extract paths from a tar file."""
    files = {}
    with tarfile.open(fileobj=stream, mode="r|gz") as archive:
        for entry in archive:
            if not entry.name.startswith(PREFIX):
                continue
            name = entry.name[len(PREFIX):]
            if name != DATABASE and not SOURCE.fullmatch(name):
                continue
            cap = 8585216 if name == DATABASE else 1024 * 1024
            if (not entry.isfile() or not 0 < entry.size <= cap or name in files
                    or len(files) >= 1400):
                raise ValueError(f"unexpected archive member {name}")
            with archive.extractfile(entry) as member:
                files[name] = member.read()
    return files


def local(engine: Path, database: Path) -> dict[str, bytes]:
    engine = engine.resolve(strict=True)
    files = {}
    for path in engine.rglob("*"):
        name = path.relative_to(engine).as_posix()
        if SOURCE.fullmatch(name):
            if path.is_symlink() or not path.resolve().is_relative_to(engine):
                raise ValueError(f"unexpected upstream path {name}")
            files[name] = path.read_bytes()
    files[DATABASE] = database.read_bytes()
    return files


def verify(inputs: dict[str, bytes]) -> None:
    if sha(inputs.get(DATABASE, b"")) != DB_HASH:
        raise ValueError("unexpected database, use the 17235 package")
    sources = {name: data.replace(b"\r\n", b"\n")
               for name, data in inputs.items() if name != DATABASE}
    if fingerprint(sources) != SOURCE_HASH:
        raise ValueError("unexpected upstream source, use the pinned revision")
    inputs.update(sources)


def stage(dest: Path, files: dict[str, bytes]) -> None:
    # A stale C++ file or header can change plugin registration and include resolution.
    marker = dest / ".astra-sbs"
    if dest.is_symlink() or dest.resolve() != dest.absolute():
        raise ValueError("use a dedicated build directory without links")
    if dest.exists():
        if any(dest.iterdir()) and (not marker.is_file() or marker.is_symlink()
                                   or marker.read_bytes() != b"generated\n"):
            raise ValueError("choose a fresh output directory")
        for path in dest.rglob("*"):
            if path.is_symlink() or path.resolve() != path.absolute():
                raise ValueError("link in generated sources")
            if path != marker and not path.is_dir() and path.relative_to(dest).as_posix() not in files:
                raise ValueError(f"unexpected build input {path.name}, use a fresh directory")
    else:
        dest.mkdir(parents=True)
    if not marker.exists():
        marker.write_bytes(b"generated\n")
    for name, data in files.items():
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists() or target.read_bytes() != data:
            # Replace our generated copy without modifying another hard link.
            from tempfile import NamedTemporaryFile
            with NamedTemporaryFile(dir=target.parent, delete=False) as out:
                out.write(data)
            Path(out.name).replace(target)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--archive", type=Path)
    group.add_argument("--engine", type=Path)
    parser.add_argument("--database", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.archive:
        if args.database:
            parser.error("--database is only for --engine")
        with args.archive.open("rb") as raw:
            digest = hashlib.sha256()
            for block in iter(lambda: raw.read(1024 * 1024), b""):
                digest.update(block)
            if digest.hexdigest() != PACKAGE_HASH:
                raise ValueError("unexpected archive SHA-256")
            raw.seek(0)
            sources = unpack(raw)
    else:
        if not args.database:
            parser.error("--engine requires --database")
        sources = local(args.engine, args.database)
    verify(sources)
    print(f"Verified {len(sources) - 1} upstream sources and database")
    overrides = BASE / "engine"
    for path in overrides.rglob("*"):
        if path.is_dir():
            continue
        name = path.relative_to(overrides).as_posix()
        if not SOURCE.fullmatch(name) or path.is_symlink():
            raise ValueError(f"invalid engine file {name}")
        sources[name] = path.read_bytes()
    stage(args.output, sources)
    print(f"Staged {len(sources) - 1} C++ inputs")


if __name__ == "__main__":
    main()
