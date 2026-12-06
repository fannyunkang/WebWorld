import errno
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import Mock, patch

from bench import Episode


class FramePublicationTest(TestCase):
    def test_only_identical_fresh_captures_share_a_published_file(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)
            page = Mock()
            page.screenshot.side_effect = [b"first", b"first", b"changed"]
            ep = Episode(page, path, profile_first_frame=True)
            ep.saved_frames = {}
            for index in (1,2,3):
                ep.photo(index)
            self.assertEqual(page.screenshot.call_count,3)
            self.assertTrue((path/"01.jpg").samefile(path/"02.jpg"))
            self.assertFalse((path/"01.jpg").samefile(path/"03.jpg"))
            self.assertEqual((path/"03.jpg").read_bytes(),b"changed")
            self.assertEqual([r["mode"] for r in ep.frame_timings],["write","link","write"])
            self.assertFalse(list(path.glob("*.part")))

    def test_failed_replace_keeps_source_and_allows_retry(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)
            page = Mock()
            page.screenshot.return_value = b"same"
            ep = Episode(page,path,profile_first_frame=True)
            ep.saved_frames = {}
            ep.photo(1)
            with patch.object(Path,"replace",side_effect=PermissionError("busy")):
                with self.assertRaises(PermissionError):
                    ep.photo(2)
            self.assertFalse((path/"02.part").exists())
            self.assertFalse((path/"02.jpg").exists())
            ep.photo(2)
            self.assertEqual((path/"01.jpg").read_bytes(),b"same")
            self.assertTrue((path/"01.jpg").samefile(path/"02.jpg"))

    def test_unavailable_links_fall_back_to_an_independent_copy(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)
            page = Mock()
            page.screenshot.return_value = b"full JPEG payload"
            ep = Episode(page,path,profile_first_frame=True)
            ep.saved_frames = {}
            ep.photo(1)
            with patch("bench.os.link",side_effect=OSError(errno.EXDEV,"unavailable")):
                ep.photo(2)
            self.assertEqual(ep.frame_timings[-1]["mode"],"fallback")
            self.assertEqual((path/"01.jpg").read_bytes(),(path/"02.jpg").read_bytes())
            self.assertFalse((path/"01.jpg").samefile(path/"02.jpg"))


if __name__ == "__main__":
    main()
