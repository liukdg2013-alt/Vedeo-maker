"""tests/test_secrets.py — _secrets.get() 单元测试."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock


class TestSecretsGet(unittest.TestCase):
    def setUp(self):
        # 隔离 .env 路径, 每个测试用临时目录
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_get_from_environ(self):
        """os.environ 优先."""
        from tools import _secrets
        with mock.patch.object(_secrets, "_ENV_FILE",
                               Path(self.tmp.name) / "nonexistent.env"):
            with mock.patch.dict(os.environ, {"FOO": "bar"}, clear=False):
                self.assertEqual(_secrets.get("FOO"), "bar")

    def test_get_from_env_file(self):
        """.env 文件 fallback."""
        from tools import _secrets
        env_file = Path(self.tmp.name) / ".env"
        env_file.write_text("BAZ=qux\n# 注释忽略\nEMPTY=\n", encoding="utf-8")
        with mock.patch.object(_secrets, "_ENV_FILE", env_file):
            with mock.patch.dict(os.environ, {}, clear=True):
                self.assertEqual(_secrets.get("BAZ"), "qux")
                self.assertEqual(_secrets.get("EMPTY"), "")

    def test_required_raises(self):
        """required=True + 没找到 → raise RuntimeError."""
        from tools import _secrets
        with mock.patch.object(_secrets, "_ENV_FILE",
                               Path(self.tmp.name) / "nonexistent.env"):
            with mock.patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(RuntimeError) as ctx:
                    _secrets.get("MISSING_KEY", required=True)
                self.assertIn("MISSING_KEY", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
