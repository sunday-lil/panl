"""百度网盘「自己的网盘」直链提取。

适用场景：分享链接走不通 / 需要转存后取链 / 想给自己网盘里的文件出直链。

支持两种输入：
  baidudisk:/电影/a.mp4                        （自定义 scheme + 绝对路径）
  https://pan.baidu.com/disk/main#/index?path=/电影/a.mp4

关键实现要点（实测结论）：
  1. 全程必须用 netdisk UA（`netdisk;15.0.0;jack;Windows 11`）
     —— /api/filemetas 和 dlink 下载用的 UA 必须一致，否则 dlink 返回
        {"error_code":31362,"error_msg":"sign error"}
  2. bdstoken 从 /api/gettemplatevariable 取
  3. /api/list 列出父目录，用文件名精确匹配拿到 fs_id（不依赖 fs_id 输入）
  4. /api/filemetas?dlink=1 返回 dlink，带 Range 头可直接分段下载
"""

from __future__ import annotations

import json
import os
from urllib.parse import parse_qs, quote, unquote, urlparse

from ..errors import AuthRequired, NotFound, ParseError, ProviderError
from ..models import Entry, Share
from ..net import Session
from .base import Ctx, Provider

UA_NETDISK = os.environ.get(
    "PANL_BAIDU_UA", "netdisk;15.0.0;jack;Windows 11;netdisk"
)
_BASE = "https://pan.baidu.com"


def _api_headers(session: Session, provider: str) -> dict[str, str]:
    hdr = {"User-Agent": UA_NETDISK}
    ck = session.cookie_str(provider)
    if ck:
        hdr["Cookie"] = ck
    return hdr


class BaiduDiskProvider(Provider):
    name = "baidudisk"
    label = "百度网盘（我的网盘）"
    stability = "experimental"
    needs_cookie = True
    cookie_hint = "python -m panl cookie set baidu BDUSS=..."

    def match(self, url: str) -> bool:
        if url.startswith("baidudisk:"):
            return True
        u = urlparse(url)
        return (u.netloc.endswith("pan.baidu.com") and u.path.startswith("/disk"))

    # ------------------------------------------------------------------
    @staticmethod
    def _path_of(url: str) -> str:
        if url.startswith("baidudisk:"):
            raw = url[len("baidudisk:"):]
            return unquote(raw) if raw.startswith("/") else "/" + unquote(raw)
        u = urlparse(url)
        q = parse_qs(u.fragment.split("?", 1)[-1] if "?" in u.fragment else "")
        p = (q.get("path") or [None])[0] or (q.get("dir") or [None])[0]
        if not p:
            raise ParseError("URL 里找不到 path 参数", detail="形如 ...#/index?path=/电影/a.mp4")
        return unquote(p)

    # ------------------------------------------------------------------
    def _bdstoken(self, s: Session, ctx: Ctx) -> str:
        if not s.has_cookie(self.name) and not s.has_cookie("baidu"):
            raise AuthRequired(
                "需要 BDUSS 才能访问自己的网盘",
                detail="浏览器登录 pan.baidu.com → 复制 BDUSS → python -m panl cookie set baidu BDUSS=...",
            )
        r = s.get(
            f"{_BASE}/api/gettemplatevariable",
            provider="baidu",
            params={
                "clienttype": "0",
                "app_id": "250528",
                "web": "1",
                "fields": '["bdstoken"]',
            },
            headers=_api_headers(s, "baidu"),
        )
        data = self.need_json(r, "gettemplatevariable")
        tok = (data.get("result") or {}).get("bdstoken")
        if not tok:
            raise AuthRequired(
                "拿不到 bdstoken：BDUSS 可能已过期",
                detail="重新登录浏览器后更新 cookie",
            )
        return tok

    # ------------------------------------------------------------------
    def resolve(self, url: str, pwd: str | None, ctx: Ctx) -> Share:
        path = self._path_of(url)
        s = ctx.session
        tok = self._bdstoken(s, ctx)

        parent, _, name = path.rstrip("/").rpartition("/")
        parent = parent or "/"

        r = s.get(
            f"{_BASE}/api/list",
            provider="baidu",
            params={
                "order": "name",
                "desc": "0",
                "showempty": "0",
                "web": "1",
                "page": "1",
                "num": "1000",
                "dir": parent,
                "channel": "chunlei",
                "app_id": "250528",
                "clienttype": "0",
                "bdstoken": tok,
            },
            headers=_api_headers(s, "baidu"),
        )
        data = self.need_json(r, "list")
        if data.get("errno"):
            raise ProviderError(f"列目录失败 errno={data.get('errno')}", detail=json.dumps(data, ensure_ascii=False)[:200])

        target = None
        for it in data.get("list") or []:
            if (it.get("server_filename") or "") == name:
                target = it
                break
        if not target:
            raise NotFound(f"网盘里找不到文件：{name}", detail=f"目录 {parent} 共 {len(data.get('list') or [])} 项")
        if target.get("isdir"):
            raise ParseError("目标是文件夹；请指定具体文件路径")

        fs_id = target.get("fs_id")
        dlink = self._dlink(s, tok, target.get("path") or path)
        entries = [
            Entry(
                name=name,
                size=target.get("size"),
                download_url=dlink,
                path=parent,
                file_id=str(fs_id or ""),
                headers={"User-Agent": UA_NETDISK},
                extra={"md5": target.get("md5")},
            )
        ]
        return Share(provider=self.name, share_id=str(fs_id or name), title=name, entries=entries)

    # ------------------------------------------------------------------
    def _dlink(self, s: Session, tok: str, path: str) -> str | None:
        target = json.dumps([path], ensure_ascii=False)
        r = s.get(
            f"{_BASE}/api/filemetas",
            provider="baidu",
            params={
                "target": target,
                "dlink": "1",
                "web": "5",
                "app_id": "250528",
                "channel": "chunlei",
                "clienttype": "0",
                "bdstoken": tok,
            },
            headers=_api_headers(s, "baidu"),
        )
        data = self.need_json(r, "filemetas")
        if data.get("errno"):
            raise ProviderError(f"取直链失败 errno={data.get('errno')}", detail=json.dumps(data, ensure_ascii=False)[:200])
        info = (data.get("info") or [{}])[0]
        return info.get("dlink") or None
