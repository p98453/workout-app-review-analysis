"""iTunes RSS Feed API 客户端"""
import asyncio
import httpx
from typing import Optional

from backend.config import config


class RSSClient:
    """Apple iTunes RSS Feed 客户端

    数据来源：Apple 公开的 iTunes RSS Feed API
    接口文档：https://developer.apple.com/library/archive/documentation/AudioVideo/Conceptual/iTuneSearchAPI/

    局限性：
    1. 每页最多返回 50 条评论，最多翻 10 页（共 500 条/国家）
    2. 仅返回有文字内容的评论（纯打分不包含）
    3. 新评论有约 24 小时延迟
    4. 部分国家/地区的 RSS Feed 可能返回空数据
    """

    def __init__(self, client: Optional[httpx.AsyncClient] = None):
        self._client = client
        self._own_client = False

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=30.0)
            self._own_client = True
        return self._client

    async def close(self):
        if self._own_client and self._client:
            await self._client.aclose()
            self._client = None

    async def fetch_reviews(
        self, app_id: str, country: str = "us", max_pages: int = 10
    ) -> list[dict]:
        """从 RSS Feed 获取评论数据

        Args:
            app_id: App Store 应用 ID
            country: 国家代码 (us, cn, jp, etc.)
            max_pages: 最大翻页数 (1-10)

        Returns:
            评论数据列表
        """
        client = await self._get_client()
        all_reviews = []

        for page in range(1, max_pages + 1):
            url = config.RSS_BASE_URL.format(
                country=country, page=page, app_id=app_id
            )
            try:
                resp = await client.get(url)
                resp.raise_for_status()
                data = resp.json()

                entries = data.get("feed", {}).get("entry", [])
                if not entries:
                    break  # 无更多数据

                for entry in entries:
                    review = self._parse_entry(entry, country)
                    all_reviews.append(review)

                # 速率限制
                await asyncio.sleep(config.REQUEST_INTERVAL_SEC)

            except httpx.HTTPStatusError as e:
                if e.response.status_code == 404:
                    break  # 页面不存在，停止翻页
                raise
            except Exception as e:
                # 记录错误但继续尝试下一页
                print(f"[RSS] Page {page} error: {e}")
                await asyncio.sleep(2.0)
                continue

        return all_reviews

    def _parse_entry(self, entry: dict, country: str) -> dict:
        """解析单条 RSS entry 为标准化格式"""
        return {
            "review_id": entry.get("id", {}).get("label", ""),
            "author": entry.get("author", {}).get("name", {}).get("label", ""),
            "rating": int(entry.get("im:rating", {}).get("label", 0)),
            "title": entry.get("title", {}).get("label", ""),
            "content": entry.get("content", {}).get("label", ""),
            "version": entry.get("im:version", {}).get("label", ""),
            "date": entry.get("updated", {}).get("label", ""),
            "country": country,
            "vote_sum": int(entry.get("im:voteSum", {}).get("label", 0)),
            "vote_count": int(entry.get("im:voteCount", {}).get("label", 0)),
            "source": "rss_feed",
        }

    async def fetch_app_metadata(self, app_id: str, country: str = "us") -> dict:
        """获取 App 元数据（通过 iTunes Lookup API）"""
        client = await self._get_client()
        url = config.LOOKUP_URL.format(app_id=app_id, country=country)

        resp = await client.get(url)
        resp.raise_for_status()
        data = resp.json()

        results = data.get("results", [])
        if not results:
            return {}

        app = results[0]
        return {
            "app_id": app.get("trackId", app_id),
            "app_name": app.get("trackName", ""),
            "developer": app.get("artistName", ""),
            "category": app.get("primaryGenreName", ""),
            "average_rating": app.get("averageUserRating", 0),
            "rating_count": app.get("userRatingCount", 0),
            "current_version": app.get("version", ""),
            "current_version_release_date": app.get("currentVersionReleaseDate", ""),
            "price": app.get("formattedPrice", "Free"),
            "description": app.get("description", ""),
            "bundle_id": app.get("bundleId", ""),
        }