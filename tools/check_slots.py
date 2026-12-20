"""Read-only SF6 character material-slot checks. Python 3.10+, no dependencies."""
from __future__ import annotations

import argparse
import json
import re
import struct
import sys
import zipfile
import zlib
from collections import Counter
from pathlib import Path

MESH = ".mesh.230110883"
MDF = ".mdf2.31"
MAX_BYTES = 256 * 1024 * 1024
MASK = 0xFFFFFFFF


def name_hash(name: str) -> int:
    """MurmurHash3 x86_32 on UTF-16LE, seed 0xffffffff, no terminator."""
    data = name.encode("utf-16-le")

    def rotate(x, n):
        return ((x << n) | (x >> (32 - n))) & MASK

    h = MASK
    for start in range(0, len(data), 4):
        chunk = data[start:start + 4]
        word = int.from_bytes(chunk, "little")
        word = rotate(word * 0xCC9E2D51 & MASK, 15)
        h ^= word * 0x1B873593 & MASK
        if len(chunk) == 4:
            h = (rotate(h, 13) * 5 + 0xE6546B64) & MASK
    h ^= len(data)
    h = (h ^ (h >> 16)) * 0x85EBCA6B & MASK
    h = (h ^ (h >> 13)) * 0xC2B2AE35 & MASK
    return h ^ (h >> 16)


class Reader:
    def __init__(self, raw):
        self.raw = raw

    def at(self, fmt, offset):
        if offset < 0 or offset + struct.calcsize("<" + fmt) > len(self.raw):
            raise ValueError(f"truncated table at byte {offset}")
        return struct.unpack_from("<" + fmt, self.raw, offset)

    def pointer(self, offset):
        address, = self.at("Q", offset)
        if not 0 < address < len(self.raw):
            raise ValueError(f"invalid pointer at byte {offset}")
        return address

    def string(self, offset, wide=False):
        width = 2 if wide else 1
        for end in range(offset, min(offset + 4096, len(self.raw)), width):
            if self.raw[end:end + width] == bytes(width):
                return self.raw[offset:end].decode("utf-16-le" if wide else "utf-8")
        raise ValueError(f"missing terminator or oversized name at byte {offset}")


def read_mesh(raw):
    """Main LOD table only. Follow the slot remap before reading material names."""
    r = Reader(raw)
    magic, layout, size = r.at("4sII", 0)
    if magic != b"MESH" or layout not in (220705151, 230403828) or size != len(raw):
        raise ValueError("unrecognized MESH header, internal version or declared size")
    names_total, = r.at("H", 20)
    main, remap, names = (r.pointer(i) for i in (32, 112, 144))
    count, slots = r.at("BB", main)
    if not count or not slots:
        raise ValueError("empty main LOD or slot table")
    materials = []
    for index in r.at(f"{slots}H", remap):
        if index >= names_total:
            raise ValueError(f"material name index {index} >= {names_total}")
        materials.append(r.string(r.pointer(names + 8 * index)))

    lods = []
    table = r.pointer(main + 56)
    for level in range(count):
        lod = r.pointer(table + 8 * level)
        num_groups, = r.at("B", lod)
        groups = r.pointer(lod + 8)
        indices = []
        for group_id in range(num_groups):
            group = r.pointer(groups + 8 * group_id)
            parts, = r.at("B", group + 1)
            # This layout uses a 16-byte group header and 24 bytes per part.
            for part in range(parts):
                index, = r.at("B23x", group + 16 + part * 24)
                indices.append(index)
        lods.append(indices)
    return materials, lods


def read_mdf(raw):
    r = Reader(raw)
    magic, version, count = r.at("4sHH", 0)
    end = 16 + 100 * count
    if magic != b"MDF\0" or version != 1 or not count or end > len(raw):
        raise ValueError("unrecognized or truncated MDF2.31 header")
    slots = []
    for i in range(count):
        offset, stored = r.at("QI", 16 + 100 * i)
        if not end <= offset < len(raw):
            raise ValueError(f"invalid MDF name offset at slot {i}")
        name = r.string(offset, wide=True)
        if name_hash(name) != stored:
            raise ValueError(f"MDF slot {i}: bad name hash for {name!r}")
        slots.append(name)
    return slots


def compare(mesh, mdf, lods):
    """Compare complete tables. Keep unused slots distinct from missing slots."""
    issues = []
    for label, names in (("MESH", mesh), ("MDF", mdf)):
        if not isinstance(names, list) or not all(isinstance(s, str) for s in names):
            raise ValueError(f"{label} must be a list of names")
        if not names or any(not n.strip() for n in names):
            issues.append(f"{label}: empty list or empty name")
        duplicates = sorted(n for n, count in Counter(names).items() if count > 1)
        if duplicates:
            issues.append(f"{label}: duplicate names {duplicates}")
    if len(mesh) != len(mdf):
        issues.append(f"slot counts differ: {len(mesh)} vs {len(mdf)}")
    for label, missing in (("MESH", set(mdf) - set(mesh)), ("MDF", set(mesh) - set(mdf))):
        if missing:
            issues.append(f"missing from {label}: {sorted(missing)}")
    if not isinstance(lods, list) or not lods:
        raise ValueError("expected a nonempty list of LODs")
    used = set()
    for i, parts in enumerate(lods):
        if not isinstance(parts, list) or not parts:
            raise ValueError(f"LOD {i} must have at least one material index")
        for j, index in enumerate(parts):
            if type(index) is not int or not 0 <= index < len(mesh):
                issues.append(f"LOD {i} part {j}: invalid material index {index!r}")
            else:
                used.add(index)
    return {
        "scope": "material slots and main LOD index bounds only",
        "mesh": mesh, "mdf": mdf, "lods": lods,
        "unused_mesh_slots": [s for i, s in enumerate(mesh) if i not in used],
        "issues": issues, "passed": not issues,
    }


def local(path, suffix):
    if not path.name.lower().endswith(suffix):
        raise ValueError(f"expected {suffix} file")
    if path.stat().st_size > MAX_BYTES:
        raise ValueError(f"file larger than {MAX_BYTES} bytes")
    return path.read_bytes()


def check_zip(path):
    """Only read MESH and matching MDF members. Never extract the archive."""
    with zipfile.ZipFile(path) as archive:
        entries = {}
        for info in archive.infolist():
            if info.is_dir():
                continue
            key = info.filename.replace("\\", "/").lower()
            if key in entries:
                raise ValueError(f"duplicate member path: {key}")
            entries[key] = info
        meshes = [name for name in entries if ".mesh." in name]
        if not meshes:
            raise ValueError("no MESH in archive; cannot check material pairs")
        if len(meshes) > 256:
            raise ValueError("please check a smaller archive or use explicit pairs")
        remaining = 2 * 1024**3

        def read(name):
            nonlocal remaining
            entry = entries[name]
            remaining -= entry.file_size
            if entry.file_size > MAX_BYTES or remaining < 0:
                raise ValueError("material check read limit exceeded")
            return archive.read(entry)

        results = []
        for name in meshes:
            if not name.endswith(MESH):
                raise ValueError(f"unsupported MESH suffix: {name}")
            stem = name[:-len(MESH)]
            match = re.compile(re.escape(stem) + r"(?:_v[0-9]{2})?\.mdf2\.[0-9]+")
            candidates = [s for s in entries if match.fullmatch(s)]
            if not candidates:
                raise ValueError(f"{name}: no paired MDF in ZIP; check actual dependency separately")
            mats, lods = read_mesh(read(name))
            for other in candidates:
                if not other.endswith(MDF):
                    raise ValueError(f"unsupported MDF suffix: {other}")
                report = compare(mats, read_mdf(read(other)), lods)
                results.append({"mesh_path": name, "mdf_path": other, **report})
        return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--example", type=Path, metavar="JSON", help="synthetic tables")
    source.add_argument("--pair", type=Path, nargs=2, metavar=("MESH", "MDF"))
    source.add_argument("--zip", type=Path, metavar="ZIP", help="same-directory pairs")
    args = parser.parse_args(argv)
    try:
        if args.example:
            obj = json.loads(args.example.read_text(encoding="utf-8-sig"))
            if not isinstance(obj, dict) or set(obj) != {"mesh", "mdf", "lods"}:
                raise ValueError("expected exactly mesh, mdf and lods")
            reports = [compare(**obj)]
        elif args.pair:
            mesh, mdf = args.pair
            names, levels = read_mesh(local(mesh, MESH))
            reports = [compare(names, read_mdf(local(mdf, MDF)), levels)]
        else:
            reports = check_zip(args.zip)
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, zlib.error, EOFError) as exc:
        print(f"INCOMPLETE: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(reports, ensure_ascii=False, indent=2))
    return 0 if all(r["passed"] for r in reports) else 1


if __name__ == "__main__":
    sys.exit(main())
