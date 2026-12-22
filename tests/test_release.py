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
        self.assertNotIn("https://", guide)
        for program in release.compile_examples():
            self.assertIn(f"{program}.lake", guide)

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
        files = {"example": b"input"}
        manifest = {"sha256": {"example": release.digest(files["example"])}}
        files["manifest.json"] = json.dumps(manifest).encode()
        with TemporaryDirectory() as folder:
            path = Path(folder) / "demo.zip"
            (path.parent / "local").write_bytes(b"unrelated")
            release.write(files, path)
            first = path.read_bytes()
            with ZipFile(path) as z:
                self.assertEqual(set(z.namelist()), set(files))
            release.write(files, path)
            self.assertEqual(first, path.read_bytes())
            with self.assertRaisesRegex(ValueError, "checksum"):
                release.write(dict(files, example=b"replacement"), path)
