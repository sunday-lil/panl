"""BaiduDiskProvider（我的网盘）流程测试。"""

from __future__ import annotations

import unittest

from panl.errors import NotFound
from panl.providers import by_name
from panl.providers.base import Ctx

from panl.tests.test_flows import Route, sess


class TestBaiduDisk(unittest.TestCase):
    def routes(self, has_file=True, metas_ok=True):
        listing = {"errno": 0, "list": ([
            {"server_filename": "a.rar", "isdir": 0, "size": 266000000,
             "path": "/a.rar", "fs_id": 995101615479559, "md5": "abc"},
        ] if has_file else [])}
        return [
            Route("GET", "api/gettemplatevariable", {"errno": 0, "result": {"bdstoken": "tok123"}}),
            Route("GET", "api/list", listing),
            Route("GET", "api/filemetas",
                  {"errno": 0, "info": [{"dlink": "https://d.pcs.baidu.com/file/x?fid=1"}]}
                  if metas_ok else {"errno": 2}),
        ]

    def test_resolve_returns_dlink(self):
        s = sess(self.routes(), provider_cookies={"baidu": {"BDUSS": "fake"}})
        share = by_name("baidudisk").resolve("baidudisk:/a.rar", None, Ctx(session=s))
        self.assertEqual(len(share.files), 1)
        f = share.files[0]
        self.assertEqual(f.name, "a.rar")
        self.assertEqual(f.size, 266000000)
        self.assertEqual(f.download_url, "https://d.pcs.baidu.com/file/x?fid=1")
        # 关键：dlink 必须配 netdisk UA，否则百度返回 sign error
        self.assertTrue(f.headers["User-Agent"].startswith("netdisk;"))

    def test_missing_file_raises_notfound(self):
        s = sess(self.routes(has_file=False), provider_cookies={"baidu": {"BDUSS": "fake"}})
        with self.assertRaises(NotFound):
            by_name("baidudisk").resolve("baidudisk:/a.rar", None, Ctx(session=s))

    def test_url_form_with_fragment_path(self):
        s = sess(self.routes(), provider_cookies={"baidu": {"BDUSS": "fake"}})
        share = by_name("baidudisk").resolve(
            "https://pan.baidu.com/disk/main#/index?path=%2Fa.rar", None, Ctx(session=s))
        self.assertEqual(share.files[0].name, "a.rar")


if __name__ == "__main__":
    unittest.main()
