"""数据采集模块

数据来源（并行采集）：
1. Playwright 浏览器爬虫 - 爬取 CN App Store 评论页面 DOM
2. iTunes US RSS Feed API - 获取美国商店评论数据
3. iTunes CN RSS Feed API - 降级方案
4. 本地缓存数据 - 最终兜底

局限性：
- Playwright 需安装 chromium 浏览器
- 国内 IP 只能访问中国商店（网页爬虫受限）
- RSS Feed 每国最多 500 条评论（10页 × 50条）
- 新评论有约 24 小时延迟
"""
import json
import asyncio
from pathlib import Path

from backend.config import config
from backend.utils.rss_client import RSSClient
from backend.utils.playwright_scraper import scrape_reviews_playwright


async def collect_reviews(app_url: str, progress_callback=None, use_cache: bool = False) -> dict:
    """从 App Store 收集评论数据（多源并行）

    Args:
        app_url: App Store 应用链接
        progress_callback: 进度回调函数 (stage, percent, message)
        use_cache: 是否跳过在线采集，直接使用缓存数据

    Returns:
        {"reviews": [...], "metadata": {...}, "source_info": {...}}
    """
    # 解析 URL
    app_id, country = _parse_url(app_url)
    display_country = country if country == "cn" else "cn"

    if progress_callback:
        await progress_callback("collect", 5, f"正在连接 App Store... App ID: {app_id}")

    # 获取 App 元数据（通过 iTunes Lookup API）
    if progress_callback:
        await progress_callback("collect", 10, "正在获取 App 元数据...")

    client = RSSClient()
    try:
        metadata = await client.fetch_app_metadata(app_id, country)
    finally:
        await client.close()

    all_reviews = []
    sources_used = []

    # ===== 离线模式: 跳过在线采集，直接使用缓存 =====
    if use_cache:
        if progress_callback:
            await progress_callback("collect", 15, "离线模式: 跳过在线采集，加载缓存数据...")
        cached = _load_cache()
        if cached:
            sources_used = ["cache"]
            all_reviews = cached
            if progress_callback:
                await progress_callback("collect", 80, f"缓存加载完成，共 {len(all_reviews)} 条评论")
        else:
            if progress_callback:
                await progress_callback("collect", 80, "缓存数据为空")
    else:
        # ===== 并行采集: Playwright (CN) + US RSS =====
        if progress_callback:
            await progress_callback("collect", 20, "并行启动多源数据采集...")

        async def collect_playwright():
            """Playwright 爬取 CN 商店"""
            nonlocal all_reviews
            try:
                pw_reviews = await scrape_reviews_playwright(
                    app_id=app_id,
                    country=display_country,
                    max_scrolls=config.PLAYWRIGHT_MAX_SCROLLS,
                    progress_callback=None,
                )
                if pw_reviews:
                    sources_used.append(f"playwright_{display_country}")
                    all_reviews.extend(pw_reviews)
                    print(f"[Collector] Playwright ({display_country}): {len(pw_reviews)} 条")
                else:
                    print(f"[Collector] Playwright ({display_country}): 0 条")
            except Exception as e:
                print(f"[Collector] Playwright 失败: {e}")

        async def collect_us_rss():
            """US RSS Feed 采集"""
            nonlocal all_reviews
            try:
                rss_client = RSSClient()
                try:
                    reviews = await rss_client.fetch_reviews(
                        app_id, "us", max_pages=config.MAX_REVIEW_PAGES
                    )
                    if reviews:
                        sources_used.append("rss_us")
                        all_reviews.extend(reviews)
                        print(f"[Collector] US RSS: {len(reviews)} 条")
                    else:
                        print(f"[Collector] US RSS: 0 条")
                finally:
                    await rss_client.close()
            except Exception as e:
                print(f"[Collector] US RSS 失败: {e}")

        # 并行执行 Playwright + US RSS
        await asyncio.gather(
            collect_playwright(),
            collect_us_rss(),
            return_exceptions=True,
        )

        if progress_callback:
            await progress_callback("collect", 65, f"第一轮采集完成，共 {len(all_reviews)} 条...")

        # ===== 降级: CN RSS =====
        if len(all_reviews) < 5:
            if progress_callback:
                await progress_callback("collect", 70, "数据不足，尝试 CN RSS Feed...")
            try:
                rss_client = RSSClient()
                try:
                    cn_reviews = await rss_client.fetch_reviews(
                        app_id, "cn", max_pages=config.MAX_REVIEW_PAGES
                    )
                    if cn_reviews:
                        sources_used.append("rss_cn")
                        all_reviews.extend(cn_reviews)
                        print(f"[Collector] CN RSS: {len(cn_reviews)} 条")
                finally:
                    await rss_client.close()
            except Exception as e:
                print(f"[Collector] CN RSS 失败: {e}")

        # ===== 兜底 + 补充: 缓存数据 =====
        if not all_reviews:
            if progress_callback:
                await progress_callback("collect", 80, "在线采集均为空，加载本地缓存数据...")
            cached = _load_cache()
            if cached:
                sources_used.append("cache")
                all_reviews = cached
                print(f"[Collector] Cache (fallback): {len(cached)} 条")
        elif len(all_reviews) < 20:
            # 在线数据不足，用缓存补充（去重后合并）
            if progress_callback:
                await progress_callback("collect", 80, f"在线数据较少({len(all_reviews)}条)，补充缓存数据...")
            cached = _load_cache()
            if cached:
                sources_used.append("cache_supplement")
                all_reviews.extend(cached)
                print(f"[Collector] Cache supplement: {len(cached)} 条追加")

    # 去重
    seen_ids = set()
    unique_reviews = []
    for r in all_reviews:
        rid = r.get("review_id", "")
        if rid and rid not in seen_ids:
            seen_ids.add(rid)
            unique_reviews.append(r)

    if progress_callback:
        await progress_callback("collect", 90, f"采集完成，共 {len(unique_reviews)} 条评论")

    # 保存原始数据
    raw_path = config.RAW_DIR / "raw_reviews.json"
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    with open(raw_path, "w", encoding="utf-8") as f:
        json.dump(unique_reviews, f, ensure_ascii=False, indent=2)

    meta_path = config.RAW_DIR / "app_metadata.json"
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, ensure_ascii=False, indent=2)

    source_info = {
        "data_source": "Playwright 浏览器爬虫 + iTunes RSS Feed API (多源并行)",
        "api_endpoint": "https://apps.apple.com/{country}/app/id{app_id}?see-all=reviews",
        "sources_used": sources_used,
        "total_collected": len(unique_reviews),
        "limitations": [
            "Playwright 爬取 CN App Store 评论页面",
            "US RSS Feed 获取美国商店评论",
            "国内 IP 网页爬虫只能访问中国商店",
            "RSS Feed 每国最多获取 500 条评论",
            "仅包含有文字内容的评论，纯打分不包含",
            "新评论有约 24 小时延迟",
        ],
    }

    if progress_callback:
        await progress_callback("collect", 100, "数据采集阶段完成")

    return {
        "reviews": unique_reviews,
        "metadata": metadata,
        "source_info": source_info,
    }


def _load_cache() -> list:
    """加载本地缓存数据"""
    cache_file = config.CACHE_DIR / "sample_reviews.json"
    if cache_file.exists():
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and "reviews" in data:
                return data["reviews"]
            if isinstance(data, list):
                return data
        except Exception:
            pass
    return []


def _parse_url(url: str) -> tuple[str, str]:
    """解析 App Store URL，提取 App ID 和国家代码"""
    import re

    # 提取 App ID
    id_match = re.search(r"/id(\d+)", url)
    app_id = id_match.group(1) if id_match else config.APP_ID

    # 提取国家代码
    country_match = re.search(r"apps\.apple\.com/([a-z]{2})/", url)
    country = country_match.group(1) if country_match else "us"

    return app_id, country