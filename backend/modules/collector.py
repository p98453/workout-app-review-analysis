"""链路1: 数据采集与验证模块 (v2.0)

聚焦 CN App Store，多源并行采集 + 数据健康度评估。

数据来源（按优先级）：
1. Playwright 浏览器爬虫 - 爬取 CN App Store 评论页面 DOM
2. iTunes CN RSS Feed API - 结构化评论数据
3. agent-browser CLI - 备选浏览器采集方案
4. 本地缓存数据 - 最终兜底

v2.0 新增: 数据健康度评估（数量、新鲜度、评分分布）
"""
import json
import asyncio
import subprocess
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path

from backend.config import config
from backend.utils.rss_client import RSSClient
from backend.utils.playwright_scraper import scrape_reviews_playwright


async def collect_reviews(app_url: str, progress_callback=None, use_cache: bool = False) -> dict:
    """链路1: 从 CN App Store 收集评论数据 + 数据健康度评估

    Args:
        app_url: App Store 应用链接
        progress_callback: 进度回调函数 (chain, percent, message)
        use_cache: 是否跳过在线采集，直接使用缓存数据

    Returns:
        {
            "reviews": [...],
            "metadata": {...},
            "source_info": {...},
            "health_report": {...}  # v2.0 新增
        }
    """
    config.ensure_dirs()

    # 解析 URL
    app_id, country = _parse_url(app_url)
    # v2.0: 强制使用 CN 区
    display_country = "cn"

    if progress_callback:
        await progress_callback("collect", 5, f"链路1: 正在连接 CN App Store... App ID: {app_id}")

    # 获取 App 元数据
    if progress_callback:
        await progress_callback("collect", 10, "正在获取 App 元数据...")

    client = RSSClient()
    try:
        metadata = await client.fetch_app_metadata(app_id, "cn")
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
        # ===== 在线采集: Playwright (CN) + CN RSS 并行 =====
        if progress_callback:
            await progress_callback("collect", 20, "并行启动多源数据采集 (CN区)...")

        async def collect_playwright():
            """Playwright 爬取 CN 商店"""
            nonlocal all_reviews
            try:
                pw_reviews = await scrape_reviews_playwright(
                    app_id=app_id,
                    country="cn",
                    max_scrolls=config.PLAYWRIGHT_MAX_SCROLLS,
                    progress_callback=None,
                )
                if pw_reviews:
                    sources_used.append("playwright_cn")
                    all_reviews.extend(pw_reviews)
                    print(f"[Collector] Playwright (CN): {len(pw_reviews)} 条")
                else:
                    print(f"[Collector] Playwright (CN): 0 条")
            except Exception as e:
                print(f"[Collector] Playwright 失败: {e}")

        async def collect_cn_rss():
            """CN RSS Feed 采集"""
            nonlocal all_reviews
            try:
                rss_client = RSSClient()
                try:
                    reviews = await rss_client.fetch_reviews(
                        app_id, "cn", max_pages=config.MAX_REVIEW_PAGES
                    )
                    if reviews:
                        sources_used.append("rss_cn")
                        all_reviews.extend(reviews)
                        print(f"[Collector] CN RSS: {len(reviews)} 条")
                    else:
                        print(f"[Collector] CN RSS: 0 条")
                finally:
                    await rss_client.close()
            except Exception as e:
                print(f"[Collector] CN RSS 失败: {e}")

        # 并行执行
        await asyncio.gather(
            collect_playwright(),
            collect_cn_rss(),
            return_exceptions=True,
        )

        if progress_callback:
            await progress_callback("collect", 65, f"在线采集完成，共 {len(all_reviews)} 条...")

        # ===== 兜底: 缓存数据 =====
        if not all_reviews:
            if progress_callback:
                await progress_callback("collect", 75, "在线采集为空，加载本地缓存数据...")
            cached = _load_cache()
            if cached:
                sources_used.append("cache_fallback")
                all_reviews = cached
                print(f"[Collector] Cache (fallback): {len(cached)} 条")
        elif len(all_reviews) < 20:
            if progress_callback:
                await progress_callback("collect", 75, f"在线数据较少({len(all_reviews)}条)，补充缓存数据...")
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
        await progress_callback("collect", 85, f"去重完成，共 {len(unique_reviews)} 条有效评论")

    # ===== v2.0 新增: 数据健康度评估 =====
    health_report = _assess_data_health(unique_reviews)

    if progress_callback:
        health_msg = _format_health_message(health_report)
        await progress_callback("collect", 90, health_msg)

    # 保存原始数据
    raw_path = config.RAW_DIR / "raw_reviews.json"
    with open(raw_path, "w", encoding="utf-8") as f:
        json.dump(unique_reviews, f, ensure_ascii=False, indent=2)

    meta_path = config.RAW_DIR / "app_metadata.json"
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, ensure_ascii=False, indent=2)

    # 保存健康度报告
    health_path = config.RAW_DIR / "health_report.json"
    with open(health_path, "w", encoding="utf-8") as f:
        json.dump(health_report, f, ensure_ascii=False, indent=2)

    source_info = {
        "data_source": "CN App Store (Playwright + iTunes RSS Feed)",
        "target_url": config.TARGET_URL,
        "sources_used": sources_used,
        "total_collected": len(unique_reviews),
        "limitations": [
            "仅采集中国区 (CN) App Store 评论",
            "RSS Feed 最多获取 500 条评论 (10页 × 50条)",
            "仅包含有文字内容的评论，纯打分不包含",
            "新评论有约 24 小时延迟",
        ],
    }

    if progress_callback:
        await progress_callback("collect", 100, "链路1: 数据采集与验证完成")

    return {
        "reviews": unique_reviews,
        "metadata": metadata,
        "source_info": source_info,
        "health_report": health_report,
    }


def _assess_data_health(reviews: list[dict]) -> dict:
    """v2.0: 数据健康度评估

    评估维度:
    1. 数据量是否足够 (>= MIN_REVIEWS_FOR_ANALYSIS)
    2. 数据新鲜度 (最近 MAX_REVIEW_AGE_DAYS 天内的评论占比)
    3. 评分分布是否合理
    """
    total = len(reviews)
    now = datetime.now(timezone.utc)
    cutoff_date = now - timedelta(days=config.MAX_REVIEW_AGE_DAYS)

    # 评分分布
    rating_dist = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    fresh_count = 0
    date_range = {"earliest": None, "latest": None}

    for r in reviews:
        rating = int(r.get("rating", 0))
        if 1 <= rating <= 5:
            rating_dist[rating] += 1

        date_str = r.get("date", "")
        if date_str:
            try:
                # 尝试多种日期格式
                for fmt in [
                    "%Y-%m-%dT%H:%M:%S%z",
                    "%Y-%m-%dT%H:%M:%S-%H:%M",
                    "%Y-%m-%d",
                ]:
                    try:
                        d = datetime.strptime(date_str, fmt)
                        if d.tzinfo is None:
                            d = d.replace(tzinfo=timezone.utc)
                        break
                    except ValueError:
                        continue
                else:
                    continue

                if d > cutoff_date:
                    fresh_count += 1

                if date_range["latest"] is None or d > date_range["latest"]:
                    date_range["latest"] = d
                if date_range["earliest"] is None or d < date_range["earliest"]:
                    date_range["earliest"] = d
            except Exception:
                pass

    # 计算健康度指标
    avg_rating = sum(k * v for k, v in rating_dist.items()) / max(total, 1)
    fresh_ratio = fresh_count / max(total, 1)
    negative_ratio = (rating_dist[1] + rating_dist[2]) / max(total, 1)

    # 健康度判定
    issues = []
    warnings = []

    if total < config.MIN_REVIEWS_FOR_ANALYSIS:
        issues.append({
            "type": "insufficient_data",
            "severity": "warning",
            "message": f"评论数量不足: {total} 条 < {config.MIN_REVIEWS_FOR_ANALYSIS} 条 (最低分析阈值)",
            "recommendation": "建议等待更多评论积累后再进行分析，当前结果仅供参考",
        })

    if fresh_ratio < 0.5:
        warnings.append({
            "type": "stale_data",
            "severity": "info",
            "message": f"近{config.MAX_REVIEW_AGE_DAYS}天内评论占比仅 {fresh_ratio:.0%}，数据可能过时",
            "recommendation": "较旧评论对当前版本决策参考价值有限",
        })

    if negative_ratio < 0.05 and total >= 30:
        warnings.append({
            "type": "low_negative_ratio",
            "severity": "info",
            "message": f"负面评论占比仅 {negative_ratio:.0%}，问题发现可能不充分",
            "recommendation": "可考虑扩大采集范围以发现更多潜在问题",
        })

    health_status = "good" if not issues else ("warning" if not any(i["severity"] == "error" for i in issues) else "poor")

    return {
        "status": health_status,
        "total_reviews": total,
        "fresh_reviews": fresh_count,
        "fresh_ratio": round(fresh_ratio, 3),
        "rating_distribution": rating_dist,
        "average_rating": round(avg_rating, 2),
        "negative_ratio": round(negative_ratio, 3),
        "date_range": {
            "earliest": date_range["earliest"].isoformat() if date_range["earliest"] else None,
            "latest": date_range["latest"].isoformat() if date_range["latest"] else None,
        },
        "issues": issues,
        "warnings": warnings,
        "thresholds": {
            "min_reviews": config.MIN_REVIEWS_FOR_ANALYSIS,
            "max_age_days": config.MAX_REVIEW_AGE_DAYS,
        },
    }


def _format_health_message(health: dict) -> str:
    """格式化健康度报告为可读消息"""
    status_emoji = {"good": "✅", "warning": "⚠️", "poor": "❌"}
    emoji = status_emoji.get(health["status"], "❓")
    msg = f"{emoji} 数据健康度: {health['status']} | "
    msg += f"共 {health['total_reviews']} 条, "
    msg += f"均分 {health['average_rating']}, "
    msg += f"新鲜度 {health['fresh_ratio']:.0%}"
    if health["issues"]:
        msg += f" | {len(health['issues'])} 个问题"
    return msg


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
    id_match = re.search(r"/id(\d+)", url)
    app_id = id_match.group(1) if id_match else config.APP_ID

    country_match = re.search(r"apps\.apple\.com/([a-z]{2})/", url)
    country = country_match.group(1) if country_match else "cn"

    return app_id, country