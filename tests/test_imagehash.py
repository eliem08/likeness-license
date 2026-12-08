"""Perceptual photo matching: copies of a registered photo are found, other photos are not (fixtures made with
Pillow; see tests/fixtures)."""

import contextlib
import io
import os
import tempfile
import unittest

from likeness_license.__main__ import main
from likeness_license.core import LicenseError, Registry, Terms
from likeness_license.imagehash import MATCH_BITS, ImageError, dhash, distance

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
COPIES = ("photo.png", "photo-small.jpg", "photo-brighter.jpg", "photo-cropped.png", "photo-gray.jpg")


def read(name):
    with open(os.path.join(FIX, name), "rb") as fh:
        return fh.read()


class HashTests(unittest.TestCase):
    def test_copies_match_and_other_photos_do_not(self):
        base = dhash(read("photo.jpg"))
        for name in COPIES:
            self.assertLessEqual(distance(base, dhash(read(name))), MATCH_BITS, name)
        for name in ("other.jpg", "other2.png"):
            self.assertGreater(distance(base, dhash(read(name))), 20, name)

    def test_unsupported_formats_say_so(self):
        with self.assertRaisesRegex(ImageError, "progressive"):
            dhash(read("photo-progressive.jpg"))
        with self.assertRaisesRegex(ImageError, "only JPEG and PNG"):
            dhash(b"GIF89a....")
        with self.assertRaises(ImageError):
            dhash(read("photo.jpg")[:3000])  # cut off


class RegistryTests(unittest.TestCase):
    def test_match_and_dispute(self):
        reg = Registry(b"k")
        terms = Terms({"advertising"}, {"worldwide"}, 365)
        reg.register("ana", [read("photo.jpg")], "face", terms)
        owner, how = reg.match(read("photo-small.jpg"))
        self.assertEqual(owner, "ana")
        self.assertIn("a copy of a registered photo", how)
        self.assertEqual(reg.match(read("photo.jpg")), ("ana", "the exact file"))
        self.assertEqual(reg.match(read("other.jpg"))[0], None)
        with self.assertRaisesRegex(LicenseError, "a copy of the same photo"):
            reg.register("mallory", [read("photo-brighter.jpg")], "face", terms)
        reg.register("ben", [read("other.jpg")], "face", terms)  # a different photo is fine

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = os.path.join(tmp, "l.json")

            def cli(*argv):
                out = io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                    code = main([*argv, "--store", store])
                return code, out.getvalue()

            code, out = cli(
                "owner-register", "ana", os.path.join(FIX, "photo.jpg"), "--kind", "face", "--uses", "advertising"
            )
            self.assertIn("copies of this photo", out)
            code, out = cli("whose", os.path.join(FIX, "photo-cropped.png"))
            self.assertEqual(code, 0)
            self.assertRegex(out, r"registered to ana: matches a copy of a registered photo \(\d+ of 64 bits differ\)")
            self.assertEqual(cli("whose", os.path.join(FIX, "other2.png"))[0], 1)


if __name__ == "__main__":
    unittest.main()
