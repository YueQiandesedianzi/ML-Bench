"""The reviewed tutorial does not authorize other videos or later revisions."""
import hashlib
import unittest

from scripts.privacy_check import scan


class TutorialPrivacyTests(unittest.TestCase):
    def test_only_reviewed_standalone_tutorial(self):
        path = "docs/assets/bench-v5-tg.mp4"
        other = "docs/assets/another.mp4"
        video = b"\x00\x00\x00 ftypisom" + bytes(20)
        digest = hashlib.sha256(video).hexdigest()
        approved = {path: digest, other: digest}
        self.assertTrue(scan(path, video, approved))
        self.assertFalse(scan(path, video, {}))
        self.assertFalse(scan(path, video + b"changed", approved))
        self.assertFalse(scan(other, video, approved))
        self.assertFalse(scan(path, video, approved, inside=True))
        self.assertFalse(scan(path, b"bad", {path: hashlib.sha256(b"bad").hexdigest()}))
