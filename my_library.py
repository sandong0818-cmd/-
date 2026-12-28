# -*- coding: utf-8 -*-
"""我的自有片库 —— TVBox / 影视仓 Python 源。

只读取你自己提供的 manifest.json（你拥有或已获授权内容的直链清单），
不抓取任何第三方站点。

ext 的三种写法（在 tvbox.json 的 sites[].ext 里填）：
  1. "./manifest.json"                    与本文件同目录的清单（相对路径）
  2. "https://你的域名/manifest.json"      绝对地址
  3. {"manifest": "https://…/manifest.json", "name": "我的片库"}
"""

import json
import urllib.request

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    _BaseSpider = globals().get("Spider") if isinstance(globals().get("Spider"), type) else object


def _clean(text):
    # TVBox 用 $ 分隔集名与地址、# 分隔集数，这两个字符不能出现在集名里
    return str(text or "").replace("$", " ").replace("#", " ").strip()


# 仅当 ext 里 demo_fallback=true 且清单加载失败时使用，避免测试时一片空白
_DEMO_MANIFEST = {
    "categories": [{"id": "demo", "name": "演示"}],
    "items": [
        {
            "id": "demo-big-buck-bunny",
            "title": "大雄兔 Big Buck Bunny（开源演示片）",
            "category": "demo",
            "category_name": "演示",
            "remarks": "MP4 直链演示",
            "description": "Blender 基金会开源电影，用来验证线路能不能正常播放。",
            "episodes": [
                {
                    "name": "正片",
                    "url": "https://archive.org/download/BigBuckBunny_124/Content/big_buck_bunny_720p_surround.mp4",
                }
            ],
        },
        {
            "id": "demo-hls",
            "title": "HLS 测试流（m3u8 演示）",
            "category": "demo",
            "category_name": "演示",
            "remarks": "m3u8 演示",
            "description": "公开的 HLS 测试流。",
            "episodes": [
                {"name": "Mux 测试流", "url": "https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8"},
                {
                    "name": "Apple 测试流",
                    "url": "https://devstreaming-cdn.apple.com/videos/streaming/examples/img_bipbop_adv_example_fmp4/master.m3u8",
                },
            ],
        },
    ],
}


class Spider(_BaseSpider):
    NAME = "我的片库"

    def __init__(self):
        self._manifest_url = ""
        self._manifest = None
        self._name = self.NAME
        self._demo_fallback = False

    # ---------------- 生命周期 ----------------
    def getName(self):
        return self._name

    def init(self, extend=""):
        cfg = {}
        if isinstance(extend, dict):
            cfg = extend
        elif isinstance(extend, str) and extend.strip():
            text = extend.strip()
            if text.startswith("{"):
                try:
                    cfg = json.loads(text)
                except Exception:
                    cfg = {}
            else:
                cfg = {"manifest": text}
        if isinstance(cfg, dict):
            self._manifest_url = str(cfg.get("manifest") or cfg.get("url") or "")
            if cfg.get("name"):
                self._name = str(cfg["name"])
            self._demo_fallback = bool(cfg.get("demo_fallback"))
            if isinstance(cfg.get("items"), list):  # ext 里直接内嵌清单
                self._manifest = cfg
        return None

    # ---------------- 清单加载 ----------------
    def _load(self):
        if self._manifest is not None:
            return self._manifest
        data = {}
        if self._manifest_url:
            text = ""
            fetch = getattr(self, "fetch", None)
            if callable(fetch):  # 优先用宿主的请求通道（处理重定向/证书更稳）
                try:
                    resp = fetch(self._manifest_url, headers={"User-Agent": "Mozilla/5.0"})
                    text = getattr(resp, "text", "") or ""
                    if not text and getattr(resp, "content", None):
                        text = resp.content.decode("utf-8", "replace")
                except Exception:
                    text = ""
            if not text:
                try:
                    req = urllib.request.Request(
                        self._manifest_url, headers={"User-Agent": "Mozilla/5.0"}
                    )
                    with urllib.request.urlopen(req, timeout=10) as resp:
                        text = resp.read().decode("utf-8", "replace")
                except Exception:
                    text = ""
            try:
                data = json.loads(text) if text else {}
            except Exception:
                data = {}
        if not isinstance(data, dict):
            data = {}
        if not data.get("items") and self._demo_fallback:
            data = dict(_DEMO_MANIFEST)
        data.setdefault("categories", [{"id": "all", "name": "全部"}])
        data.setdefault("items", [])
        self._manifest = data
        return data

    def _items(self):
        items = self._load().get("items") or []
        return [it for it in items if isinstance(it, dict) and it.get("title")]

    def _categories(self):
        cats = self._load().get("categories") or []
        cats = [c for c in cats if isinstance(c, dict) and c.get("id")]
        if not any(str(c["id"]) == "all" for c in cats):
            cats = [{"id": "all", "name": "全部"}] + cats
        return cats

    @staticmethod
    def _vod(item, detail=False):
        vod = {
            "vod_id": str(item.get("id") or item.get("title")),
            "vod_name": str(item.get("title") or ""),
            "vod_pic": str(item.get("poster") or ""),
            "vod_remarks": str(item.get("remarks") or ""),
            "vod_year": str(item.get("year") or ""),
            "vod_area": str(item.get("area") or ""),
            "type_id": str(item.get("category") or "all"),
            "type_name": str(item.get("category_name") or ""),
        }
        if detail:
            episodes = item.get("episodes") or []
            parts = []
            for ep in episodes:
                if isinstance(ep, dict) and ep.get("url"):
                    parts.append("%s$%s" % (_clean(ep.get("name") or "正片"), str(ep["url"]).strip()))
                elif isinstance(ep, str) and ep.strip():
                    parts.append("正片$%s" % ep.strip())
            vod.update(
                {
                    "vod_content": str(item.get("description") or ""),
                    "vod_actor": str(item.get("actor") or ""),
                    "vod_director": str(item.get("director") or ""),
                    "vod_play_from": str(item.get("play_from") or "我的片库"),
                    "vod_play_url": "#".join(parts),
                }
            )
        return vod

    # ---------------- TVBox 接口 ----------------
    def homeContent(self, filter=True):
        classes = [
            {"type_id": str(c["id"]), "type_name": str(c.get("name") or c["id"])}
            for c in self._categories()
        ]
        return {"class": classes, "filters": {}, "list": [self._vod(it) for it in self._items()[:30]]}

    def homeVideoContent(self):
        return {"list": [self._vod(it) for it in self._items()[:30]]}

    def categoryContent(self, tid, pg="1", filter=True, extend=None):
        tid = str(tid or "all")
        items = self._items()
        if tid != "all":
            items = [it for it in items if str(it.get("category") or "all") == tid]
        try:
            page = max(1, int(pg))
        except Exception:
            page = 1
        per_page = 30
        total = len(items)
        page_count = max(1, (total + per_page - 1) // per_page)
        chunk = items[(page - 1) * per_page : page * per_page]
        return {
            "page": page,
            "pagecount": page_count,
            "limit": per_page,
            "total": total,
            "list": [self._vod(it) for it in chunk],
        }

    def detailContent(self, ids):
        wanted = [str(i) for i in (ids or [])]
        by_id = {str(it.get("id") or it.get("title")): it for it in self._items()}
        out = [self._vod(by_id[i], detail=True) for i in wanted if i in by_id]
        return {"list": out}

    def searchContent(self, key, quick=False, pg="1"):
        keyword = str(key or "").strip().lower()
        if not keyword:
            return {"page": 1, "pagecount": 1, "limit": 30, "total": 0, "list": []}
        hits = [
            it
            for it in self._items()
            if keyword in str(it.get("title") or "").lower()
            or keyword in str(it.get("description") or "").lower()
        ]
        return {
            "page": 1,
            "pagecount": 1,
            "limit": 30,
            "total": len(hits),
            "list": [self._vod(it) for it in hits[:30]],
        }

    def playerContent(self, flag, id, vipFlags=None):
        url = str(id or "").strip()
        if not url:
            return {"parse": 0, "jx": 0, "playUrl": "", "url": "", "msg": "空地址"}
        return {"parse": 0, "jx": 0, "playUrl": "", "url": url, "header": {}}


spider = Spider
