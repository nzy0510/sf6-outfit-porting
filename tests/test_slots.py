"""Small table fixtures, built in memory. No game or Blender installation needed."""
import contextlib
import io
import json
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path

from tools import check_slots as slots


def mock_mesh():
    # Only exercise the material fields. This byte array is not a playable model.
    block = bytearray(640)

    def write(offset, fmt, *values):
        struct.pack_into("<" + fmt, block, offset, *values)

    write(0, "4sII", b"MESH", 230403828, len(block))
    write(20, "H", 2)
    write(32, "Q", 160)
    write(112, "Q", 512)
    write(144, "Q", 528)
    write(160, "BB", 2, 2)
    write(216, "Q", 224)
    write(224, "QQ", 256, 384)
    for start in (256, 384):
        write(start, "B", 1)
        write(start + 8, "Q", start + 16)
        write(start + 16, "Q", start + 32)
        write(start + 33, "B", 1)
        write(start + 48, "B", 0)
    write(512, "HH", 1, 0)
    write(528, "QQ", 560, 568)
    write(560, "5s", b"Boot")
    write(568, "5s", b"Skin")
    return block


def mock_mdf():
    block = bytearray(216)
    struct.pack_into("<4sHH", block, 0, b"MDF\0", 1, 2)
    for i, (name, stored) in enumerate([("Boot", 0x8621364C), ("Skin", 0x6624FD04)]):
        struct.pack_into("<QI", block, 16 + 100 * i, len(block), stored)
        block.extend((name + "\0").encode("utf-16-le"))
    return block


class SlotTests(unittest.TestCase):
    def test_different_orders_and_unused_slot(self):
        names, lods = slots.read_mesh(mock_mesh())
        self.assertEqual(names, ["Skin", "Boot"])
        self.assertEqual(lods, [[0], [0]])
        report = slots.compare(names, slots.read_mdf(mock_mdf()), lods)
        self.assertTrue(report["passed"])
        self.assertEqual(report["unused_mesh_slots"], ["Boot"])

    def test_differences_both_directions(self):
        report = slots.compare(["Skin", "A"], ["Skin", "B"], [[0]])
        self.assertEqual(len(report["issues"]), 2)
        self.assertFalse(report["passed"])

    def test_duplicates_and_empty_names(self):
        for table in (["Skin", "Skin"], [""], ["  "]):
            with self.subTest(table=table):
                self.assertFalse(slots.compare(table, table, [[0]])["passed"])

    def test_last_lod(self):
        mesh = mock_mesh()
        mesh[384 + 48] = 2
        names, lods = slots.read_mesh(mesh)
        report = slots.compare(names, slots.read_mdf(mock_mdf()), lods)
        self.assertIn("LOD 1 part 0", report["issues"][0])

    def test_invalid_index_types(self):
        for idx in (-1, True, 0.5):
            self.assertFalse(slots.compare(["x"], ["x"], [[idx]])["passed"])

    def test_broken_hash(self):
        mdf = mock_mdf()
        mdf[24] ^= 1
        with self.assertRaisesRegex(ValueError, "name hash"):
            slots.read_mdf(mdf)

    def test_bad_layout_or_pointer(self):
        for offset in (4, 8, 32, 512, 528):
            mesh = mock_mesh()
            mesh[offset] ^= 0xff
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                slots.read_mesh(mesh)

    def test_short_file(self):
        with self.assertRaises(ValueError):
            slots.read_mdf(mock_mdf()[:24])
        with self.assertRaises(ValueError):
            slots.read_mesh(b"MESH")

    def test_json_examples(self):
        root = Path(__file__).resolve().parents[1] / "examples" / "slots"
        for case, code in [("fixed", 0), ("missing", 1), ("stale-index", 0)]:
            with contextlib.redirect_stdout(io.StringIO()) as log:
                status = slots.main(["--example", str(root / (case + ".json"))])
            self.assertEqual(status, code)
            if case == "stale-index":
                report = json.loads(log.getvalue())[0]
                # In bounds but still points to Boot. A human needs to know the intention.
                self.assertEqual(report["mesh"][report["lods"][1][0]], "Boot")

    def archive(self, entries):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "candidate.zip"
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for name, content in entries.items():
                z.writestr(name, content)
        return path

    def test_zip_variants(self):
        path = self.archive({"root/a" + slots.MESH: mock_mesh(),
                             "root/a" + slots.MDF: mock_mdf(),
                             "root/a_v01" + slots.MDF: mock_mdf()})
        reports = slots.check_zip(path)
        self.assertEqual(len(reports), 2)
        self.assertTrue(all(r["passed"] for r in reports))

    def test_do_not_borrow_other_directory(self):
        path = self.archive({"a" + slots.MESH: mock_mesh(), "other/a" + slots.MDF: mock_mdf()})
        with self.assertRaisesRegex(ValueError, "no paired MDF"):
            slots.check_zip(path)

    def test_empty_and_unsupported(self):
        for entries in ({}, {"x.mesh.999": mock_mesh()},
                        {"a" + slots.MESH: mock_mesh(), "a.mdf2.32": mock_mdf()}):
            with self.subTest(entries=list(entries)), self.assertRaises(ValueError):
                slots.check_zip(self.archive(entries))

    def test_damaged_zip_returns_incomplete(self):
        path = self.archive({"a" + slots.MESH: mock_mesh(), "a" + slots.MDF: mock_mdf()})
        data = bytearray(path.read_bytes())
        name_size, extra_size = struct.unpack_from("<HH", data, 26)
        data[30 + name_size + extra_size] |= 6  # reserved DEFLATE block type
        path.write_bytes(data)
        with contextlib.redirect_stderr(io.StringIO()) as log:
            self.assertEqual(slots.main(["--zip", str(path)]), 2)
        self.assertIn("INCOMPLETE", log.getvalue())

    def test_repeated_path(self):
        path = self.archive({"Dir/A" + slots.MESH: mock_mesh(), "dir\\a" + slots.MESH: mock_mesh()})
        with self.assertRaisesRegex(ValueError, "duplicate member"):
            slots.check_zip(path)


if __name__ == "__main__":
    unittest.main()
