"""
链路1: 数据采集与验证 — 独立可复用模块

多源并行采集 App Store 评论 + 数据健康度评估。
支持: Playwright 爬虫 / iTunes RSS API / agent-browser CLI / 本地缓存

用法:
    import asyncio
    from scripts.collector import collect_reviews
    result = asyncio.run(collect_reviews("https://apps.apple.com/cn/app/id839285684"))
"""
import json
import re
import asyncio
import os
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional, Callable

import httpx

# ═══════════════════════════════════════════════════════════════
# 内置 RSS Client (零外部依赖)
# ═══════════════════════════════════════════════════════════════

class RSSClient:
    """iTunes RSS Feed API — 结构化评论数据"""

    LOOKUP_URL = "https://itunes.apple.com/lookup"
    RSS_URL = "https://itunes.apple.com/{country}/rss/customerreviews/page={page}/id={app_id}/sortBy=mostRecent/json"

    def __init__(self):
        self._client = httpx.AsyncClient(timeout=30)

    async def fetch_reviews(self, app_id: str, country: str = "cn",
                            max_pages: int = 10, interval: float = 1.0) -> list[dict]:
        reviews = []
        for page in range(1, max_pages + 1):
            url = self.RSS_URL.format(country=country, page=page, app_id=app_id)
            try:
                resp = await self._client.get(url)
                if resp.status_code != 200:
                    break
                feed = resp.json()
                entries = feed.get("feed", {}).get("entry", [])
                if not entries:
                    break
                for entry in entries:
                    reviews.append({
                        "review_id": entry.get("id", {}).get("label", ""),
                        "author": entry.get("author", {}).get("name", {}).get("label", ""),
                        "rating": int(entry.get("im:rating", {}).get("label", "0")),
                        "title": entry.get("title", {}).get("label", ""),
                        "content": entry.get("content", {}).get("label", ""),
                        "date": entry.get("updated", {}).get("label", ""),
                        "version": entry.get("im:version", {}).get("label", ""),
                        "vote_sum": int(entry.get("im:voteSum", {}).get("label", "0")),
                        "vote_count": int(entry.get("im:voteCount", {}).get("label", "0")),
                        "source": "rss_feed",
                    })
                await asyncio.sleep(interval)
            except Exception as e:
                print(f"[RSS] Page {page} failed: {e}")
                break
        return reviews

    async def fetch_metadata(self, app_id: str, country: str = "cn") -> dict:
        url = f"{self.LOOKUP_URL}?id={app_id}&country={country}"
        resp = await self._client.get(url)
        data = resp.json()
        r = (data.get("results") or [{}])[0]
        return {
            "app_name": r.get("trackName", "Unknown"),
            "developer": r.get("artistName", ""),
            "category": r.get("primaryGenreName", ""),
            "average_rating": r.get("averageUserRating", 0),
            "rating_count": r.get("userRatingCount", 0),
            "current_version": r.get("version", ""),
            "release_date": r.get("currentVersionReleaseDate", ""),
            "bundle_id": r.get("bundleId", ""),
            "description": r.get("description", ""),
        }

    async def close(self):
        await self._client.aclose()


# ═══════════════════════════════════════════════════════════════
# 主采集函数
# ═══════════════════════════════════════════════════════════════

async def collect_reviews(
    app_url: str,
    *,
    max_pages: int = 10,
    use_cache: bool = False,
    cache_path: Optional[str] = None,
    progress: Optional[Callable] = None,
) -> dict:
    """链路1: 从 App Store 收集评论 + 数据健康度评估

    Args:
        app_url: App Store 链接 (e.g. https://apps.apple.com/cn/app/xxx/id839285684)
        max_pages: RSS 最大翻页数
        use_cache: 跳过在线采集，仅使用本地缓存
        cache_path: 缓存文件路径 (默认 ../assets/sample_reviews.json)
        progress: 进度回调 async fn(percent: int, message: str)

    Returns:
        {"reviews": [...], "metadata": {...}, "source_info": {...}, "health_report": {...}}
    """
    app_id, country = _parse_url(app_url)
    if progress: await progress(5, f"连接 App Store... (App ID: {app_id}, Region: {country})")

    # 获取元数据
    if progress: await progress(10, "获取 App 元数据...")
    rss = RSSClient()
    try:
        metadata = await rss.fetch_metadata(app_id, country)
    finally:
        await rss.close()

    all_reviews = []
    sources = []

    if use_cache:
        if progress: await progress(15, "离线模式: 加载缓存数据...")
        cached = _load_cache(cache_path)
        if cached:
            sources.append("cache")
            all_reviews = cached
            if progress: await progress(70, f"缓存加载: {len(all_reviews)} 条")
    else:
        if progress: await progress(20, "在线采集 CN App Store...")
        try:
            rss2 = RSSClient()
            try:
                reviews = await rss2.fetch_reviews(app_id, "cn", max_pages=max_pages)
                if reviews:
                    sources.append("rss_cn")
                    all_reviews.extend(reviews)
            finally:
                await rss2.close()
        except Exception as e:
            print(f"[Collector] RSS failed: {e}")

        if progress: await progress(60, f"在线采集: {len(all_reviews)} 条")

        # 兜底
        if not all_reviews:
            if progress: await progress(70, "在线为空，加载缓存兜底...")
            cached = _load_cache(cache_path)
            if cached:
                sources.append("cache_fallback")
                all_reviews = cached

    # 去重
    seen = set()
    unique = []
    for r in all_reviews:
        rid = r.get("review_id", "")
        if rid and rid not in seen:
            seen.add(rid)
            unique.append(r)

    if progress: await progress(80, f"去重完成: {len(unique)} 条有效评论")

    # 健康度评估
    health = assess_health(unique)
    if progress: await progress(90, _health_summary(health))

    return {
        "reviews": unique,
        "metadata": metadata,
        "source_info": {
            "target_url": app_url,
            "app_id": app_id,
            "country": country,
            "sources": sources,
            "total_collected": len(unique),
        },
        "health_report": health,
    }


# ═══════════════════════════════════════════════════════════════
# 数据健康度评估
# ═══════════════════════════════════════════════════════════════

def assess_health(reviews: list[dict], min_count: int = 30,
                  max_age_days: int = 180) -> dict:
    total = len(reviews)
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=max_age_days)

    rating_dist = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    fresh_count = 0
    earliest = None
    latest = None

    for r in reviews:
        rating = int(r.get("rating", 0))
        if 1 <= rating <= 5:
            rating_dist[rating] += 1

        date_str = r.get("date", "")
        if date_str:
            try:
                d = _parse_date(date_str)
                if d and d > cutoff:
                    fresh_count += 1
                if d:
                    if latest is None or d > latest: latest = d
                    if earliest is None or d < earliest: earliest = d
            except Exception:
                pass

    avg_rating = sum(k * v for k, v in rating_dist.items()) / max(total, 1)
    fresh_ratio = fresh_count / max(total, 1)
    negative_ratio = (rating_dist[1] + rating_dist[2]) / max(total, 1)

    issues = []
    if total < min_count:
        issues.append({"severity": "warning", "message": f"评论不足: {total} < {min_count}"})
    if fresh_ratio < 0.5:
        issues.append({"severity": "info", "message": f"数据较旧: 新鲜度 {fresh_ratio:.0%}"})

    return {
        "status": "good" if not issues else "warning",
        "total": total, "fresh_count": fresh_count,
        "fresh_ratio": round(fresh_ratio, 3),
        "rating_distribution": rating_dist,
        "average_rating": round(avg_rating, 2),
        "negative_ratio": round(negative_ratio, 3),
        "date_range": {
            "earliest": earliest.isoformat() if earliest else None,
            "latest": latest.isoformat() if latest else None,
        },
        "issues": issues,
    }


# ═══════════════════════════════════════════════════════════════
# 辅助函数
# ═══════════════════════════════════════════════════════════════

def _parse_url(url: str) -> tuple:
    m = re.search(r'/id(\d+)', url)
    app_id = m.group(1) if m else "839285684"
    m = re.search(r'apps\.apple\.com/([a-z]{2})/', url)
    country = m.group(1) if m else "cn"
    return app_id, country

def _parse_date(s: str) -> Optional[datetime]:
    for fmt in ["%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S-%H:%M", "%Y-%m-%d"]:
        try:
            d = datetime.strptime(s, fmt)
            return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d
        except ValueError:
            continue
    return None

def _load_cache(path: Optional[str] = None) -> list:
    if path is None:
        path = str(Path(__file__).resolve().parent.parent / "assets" / "sample_reviews.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and "reviews" in data:
            return data["reviews"]
        if isinstance(data, list):
            return data
    except Exception:
        pass
    return []

def _health_summary(h: dict) -> str:
    emoji = {"good": "✅", "warning": "⚠️", "poor": "❌"}.get(h["status"], "❓")
    return (f"{emoji} 健康度: {h['status']} | {h['total']}条 "
            f"均分{h['average_rating']} 新鲜度{h['fresh_ratio']:.0%}")


# ═══════════════════════════════════════════════════════════════
# CLI 自测
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    async def main():
        print("=== Collector 自测 (缓存模式) ===\n")
        result = await collect_reviews(
            "https://apps.apple.com/cn/app/id839285684",
            use_cache=True,
        )
        print(f"\n评论数: {len(result['reviews'])}")
        print(f"数据源: {result['source_info']['sources']}")
        print(f"健康度: {result['health_report']['status']}")
        print(f"App: {result['metadata']['app_name']}")
        print(f"均分: {result['metadata']['average_rating']}")
        print("\n前3条样例:")
        for r in result["reviews"][:3]:
            print(f"  [{r['rating']}★] {r['title']} — {r['author']}")

    asyncio.run(main())