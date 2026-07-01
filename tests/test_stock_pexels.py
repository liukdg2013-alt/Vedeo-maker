"""tests/test_stock_pexels.py — stock_pexels 单元 + 集成测试."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import stock_pexels


class TestPexelsSearch(unittest.TestCase):
    @mock.patch("urllib.request.urlopen")
    @mock.patch.object(stock_pexels, "_get_api_key")
    def test_search_success(self, mock_key, mock_urlopen):
        mock_key.return_value = "test-key"
        mock_resp = mock.MagicMock()
        mock_resp.read.return_value = json.dumps({
            "page": 1, "per_page": 2,
            "videos": [
                {"id": 1, "width": 1920, "height": 1080, "duration": 5,
                 "video_files": [{"id": 10, "width": 1920, "height": 1080,
                                   "link": "https://x.com/v.mp4",
                                   "file_type": "video/mp4"}]},
            ],
        }).encode("utf-8")
        mock_resp.__enter__ = mock.Mock(return_value=mock_resp)
        mock_resp.__exit__ = mock.Mock(return_value=False)
        mock_urlopen.return_value = mock_resp

        result = stock_pexels._pexels_search("palace", per_page=2)
        self.assertIsNotNone(result)
        self.assertEqual(len(result["videos"]), 1)
        # 验证 Authorization header
        req = mock_urlopen.call_args[0][0]
        self.assertIn("Authorization", req.headers)
        self.assertEqual(req.headers["Authorization"], "test-key")

    @mock.patch("urllib.request.urlopen")
    @mock.patch.object(stock_pexels, "_get_api_key")
    def test_search_401_raises(self, mock_key, mock_urlopen):
        mock_key.return_value = "bad-key"
        mock_urlopen.side_effect = Exception("HTTP Error 401: Unauthorized")

        with self.assertRaises(RuntimeError) as ctx:
            stock_pexels._pexels_search("palace")
        self.assertIn("401", str(ctx.exception))


class TestSelectVideoFile(unittest.TestCase):
    def test_prefers_9_16(self):
        video = {"video_files": [
            {"id": 1, "width": 1920, "height": 1080, "fps": 30,
             "file_type": "video/mp4", "size": 4000000},
            {"id": 2, "width": 1080, "height": 1920, "fps": 30,
             "file_type": "video/mp4", "size": 4000000},
        ]}
        result = stock_pexels._select_video_file(video)
        self.assertEqual(result["id"], 2)  # 9:16 优先

    def test_fallback_1920x1080(self):
        video = {"video_files": [
            {"id": 1, "width": 1920, "height": 1080, "fps": 30,
             "file_type": "video/mp4", "size": 4000000},
        ]}
        result = stock_pexels._select_video_file(video)
        self.assertEqual(result["id"], 1)

    def test_filters_non_mp4(self):
        video = {"video_files": [
            {"id": 1, "width": 1920, "height": 1080, "fps": 30,
             "file_type": "image/jpeg", "size": 4000000},
        ]}
        self.assertIsNone(stock_pexels._select_video_file(video))

    def test_empty_video_files(self):
        self.assertIsNone(stock_pexels._select_video_file({"video_files": []}))


class TestPexelsDownload(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())  # noqa: F821
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp))

    @mock.patch("urllib.request.urlopen")
    def test_download_success(self, mock_urlopen):
        # mock 返回 1KB mp4 内容
        mock_resp = mock.MagicMock()
        mock_resp.read.return_value = b"\x00" * 1024
        mock_resp.__enter__ = mock.Mock(return_value=mock_resp)
        mock_resp.__exit__ = mock.Mock(return_value=False)
        mock_urlopen.return_value = mock_resp

        target = self.tmp / "test.mp4"
        result = stock_pexels._pexels_download(
            "https://x.com/v.mp4", target
        )
        self.assertEqual(result, target)
        self.assertTrue(target.exists())
        self.assertEqual(target.stat().st_size, 1024)

    @mock.patch("urllib.request.urlopen")
    def test_download_404_raises(self, mock_urlopen):
        mock_urlopen.side_effect = Exception("HTTP 404")

        target = self.tmp / "test.mp4"
        with self.assertRaises(RuntimeError) as ctx:
            stock_pexels._pexels_download("https://x.com/deleted.mp4", target)
        self.assertIn("404", str(ctx.exception))
        self.assertFalse(target.exists())  # 不留半成品


if __name__ == "__main__":
    unittest.main()
