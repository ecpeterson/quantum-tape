"""The clip, complete recordings and files shipped together must agree."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from php import release


class ReleaseTests(unittest.TestCase):
    def test_offline_guide_follows_forward_programs(self):
        guide = release.guide()
        self.assertIn("## Two-panel Bell port", guide)
        self.assertIn("(walking-lake.html#lake=carry", guide)
        self.assertIn("(walking-lake.html#lake=cult&", guide)
        self.assertIn("(walking-lake.html#lake=cultRetry&", guide)
        self.assertNotIn("https://", guide)
        for program in release.compile_examples():
            self.assertIn(f"{program}.lake", guide)

    def test_cultivation_stimuli_and_cut_decisions(self):
        runs = {r["id"]: r for r in release.gallery()["runs"]}
        raw = release.describe(runs["dirRaw"])
        self.assertEqual((raw["supply"], raw["timing"]), ("raw", "standard"))
        self.assertNotIn("cultivation", raw)
        self.assertEqual(release.describe(runs["dirRetry"])["supply"], "distilled")
        first = release.describe(runs["cult"])
        r = runs["cultRetry"]
        retry = release.describe(r)
        for row in (first, retry):
            self.assertEqual(row["program"], "programs/direct-cultivated.lake")
            self.assertEqual((row["supply"], row["timing"]), ("cultivated", "fast"))
            c = row["cultivation"]
            self.assertEqual((c["layers"], c["reports"], c["detectors"]), (77, 304, 269))
        self.assertEqual(first["cultivation"]["attempts"][0]["residual"], [21, 22, 29, 30])
        rejected, accepted = retry["cultivation"]["attempts"]
        self.assertEqual((rejected["stop"], accepted["stop"]), (128, 256))
        self.assertEqual(rejected["faults"], [[8, 22, "Z"]])
        self.assertEqual(rejected["fired"], [8, 10, 31, 33, 88, 89, 90])
        self.assertFalse(rejected["accepted"])
        self.assertTrue(accepted["accepted"])
        r["cultivation"]["attempts"][0]["faults"].clear()
        self.assertNotEqual(retry["stimulus_sha256"], release.describe(r)["stimulus_sha256"])

    def test_embedded_cultivation_notices(self):
        page = release.walk_lake_view.render({})
        for name in ("NOTICE.md", "docs/msc-ls-LICENSE.txt"):
            self.assertIn(name, release.NOTICES)
            self.assertIn((release.ROOT / name).read_text(), page)

    def test_reject_stale_video_inputs(self):
        data = [b"video", b"viewer", b"script"]
        meta = dict(zip(("video", "viewer", "script"), map(release.digest, data)))
        meta.update(recording="dirRaw", frames=504, fps=12)
        release.check_video(meta, *data)
        for index, name in enumerate(("video", "viewer", "script")):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, f"stale {name}"):
                altered = data.copy()
                altered[index] += b"!"
                release.check_video(meta, *altered)
        with self.assertRaisesRegex(ValueError, "duration"):
            release.check_video(dict(meta, frames=503), *data)

    def test_zip_contains_only_named_files_and_checks_hashes(self):
        files = {name: (release.ROOT / name).read_bytes() for name in release.NOTICES}
        manifest = {"sha256": {k: release.digest(v) for k, v in files.items()}}
        files["manifest.json"] = json.dumps(manifest).encode()
        with TemporaryDirectory() as folder:
            path = Path(folder) / "demo.zip"
            (path.parent / "local").write_bytes(b"unrelated")
            release.write(files, path)
            first = path.read_bytes()
            with ZipFile(path) as z:
                self.assertEqual(set(z.namelist()), set(files))
                self.assertIn(b"Apache License", z.read("docs/msc-ls-LICENSE.txt"))
            release.write(files, path)
            self.assertEqual(first, path.read_bytes())
            with self.assertRaisesRegex(ValueError, "checksum"):
                release.write(dict(files, LICENSE=b"replacement"), path)
