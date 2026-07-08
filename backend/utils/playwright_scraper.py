"""Playwright 浏览器爬虫 - 从 App Store 网页爬取评论

替代 RSS Feed API，直接解析页面 DOM 获取评论数据。
适用于 RSS API 返回空数据的情景（如中国商店）。

数据来源：App Store 产品评论页面
URL 格式: https://apps.apple.com/{country}/app/{app-name}/id{app_id}?see-all=reviews

DOM 结构（已验证，Svelte 固定类名）：
- 评论容器: .container.svelte-j9szs8
- 标题: h3.title.svelte-j9szs8
- 星级: ol.stars.svelte-1fdd9o7 (aria-label="N 星")
- 日期: time
- 作者: span.author.svelte-j9szs8
- 正文: p.content.svelte-1b6lxg0

局限性：
- 每次加载约 20 条评论，需滚动/点击加载更多
- 受 IP 限制，可能被重定向（国内 IP 只能访问中国商店）
- 需要安装 chromium 浏览器
"""
import asyncio
import json
import time

from backend.config import config


async def scrape_reviews_playwright(
    app_id: str,
    country: str = "cn",
    max_scrolls: int = None,
    progress_callback=None,
) -> list[dict]:
    """使用 Playwright 从 App Store 网页爬取评论

    Args:
        app_id: App Store 应用 ID
        country: 国家代码 (cn, us, etc.) - 默认 cn 因国内 IP 限制
        max_scrolls: 最大滚动次数（每次加载约 20 条），None 使用配置
        progress_callback: 进度回调

    Returns:
        标准化评论列表
    """
    if max_scrolls is None:
        max_scrolls = config.PLAYWRIGHT_MAX_SCROLLS

    # 使用 asyncio.to_thread 将同步 Playwright 操作放到线程中，避免
    # async_playwright 与 uvicorn 事件循环的兼容性问题
    return await asyncio.to_thread(
        _scrape_sync, app_id, country, max_scrolls, progress_callback
    )


def _scrape_sync(
    app_id: str,
    country: str,
    max_scrolls: int,
    progress_callback=None,
) -> list[dict]:
    """同步爬虫逻辑 - 在线程中运行"""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("[Playwright] 未安装，请运行: pip install playwright && python -m playwright install chromium")
        return []

    # 构建 URL
    review_url = f"https://apps.apple.com/{country}/app/id{app_id}?see-all=reviews"

    all_reviews_map = {}

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=config.PLAYWRIGHT_HEADLESS,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-dev-shm-usage",
            ],
        )
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
            locale="zh-CN" if country == "cn" else "en-US",
            viewport={"width": 1280, "height": 800},
        )
        page = context.new_page()

        try:
            page.goto(review_url, wait_until="domcontentloaded", timeout=30000)

            # 等待评论容器出现
            try:
                page.wait_for_selector(
                    ".container.svelte-j9szs8, .we-customer-ratings",
                    timeout=15000,
                )
            except Exception:
                content = page.content()
                if "此内容在您所在的地区不可用" in content or "item-not-available" in content:
                    print(f"[Playwright] 页面不可用: 地区限制 ({country})")
                    return []
                # 等待更长时间重试
                time.sleep(3)

            # 滚动加载更多评论
            for scroll_idx in range(max_scrolls):
                # 提取当前页面评论
                new_reviews = _extract_from_page(page, country)
                for r in new_reviews:
                    rid = r["review_id"]
                    if rid and rid not in all_reviews_map:
                        all_reviews_map[rid] = r

                if scroll_idx > 0 and not new_reviews:
                    break

                # 向下滚动
                page.evaluate("window.scrollBy(0, 2000)")
                time.sleep(config.PLAYWRIGHT_SCROLL_DELAY)

                # 尝试点击 "more" 按钮
                try:
                    more_btn = page.query_selector(
                        'button:has-text("更多"), button:has-text("More"), '
                        '.show-more, [data-testid="show-more"]'
                    )
                    if more_btn:
                        more_btn.click()
                        time.sleep(config.PLAYWRIGHT_SCROLL_DELAY)
                except Exception:
                    pass

        finally:
            browser.close()

    return list(all_reviews_map.values())


def _extract_from_page(page, country: str) -> list[dict]:
    """从当前页面 DOM 提取评论数据"""
    js_code = """
    (() => {
        const cards = document.querySelectorAll('.container.svelte-j9szs8');
        const results = [];

        Array.from(cards).forEach(card => {
            const reviewId = card.getAttribute('aria-labelledby')?.replace('review-', '').replace('-title', '') || '';
            if (!reviewId) return;

            const title = card.querySelector('h3.title.svelte-j9szs8')?.textContent?.trim() || '';
            const starsEl = card.querySelector('ol.stars.svelte-1fdd9o7');
            const ariaLabel = starsEl?.getAttribute('aria-label') || '';
            const rating = parseInt(ariaLabel.replace(/[^0-9]/g, '')) || 0;
            const date = card.querySelector('time')?.textContent?.trim() || '';
            const author = card.querySelector('span.author.svelte-j9szs8')?.textContent?.trim() || '';
            const content = card.querySelector('p.content.svelte-1b6lxg0')?.textContent?.trim() || '';

            results.push({
                review_id: reviewId,
                author: author,
                rating: rating,
                title: title,
                content: content,
                date: date
            });
        });

        return JSON.stringify(results);
    })()
    """

    try:
        raw_json = page.evaluate(js_code)
        raw_reviews = json.loads(raw_json)

        reviews = []
        for r in raw_reviews:
            reviews.append({
                "review_id": r["review_id"],
                "author": r["author"],
                "rating": r["rating"],
                "title": r["title"],
                "content": r["content"],
                "date": r["date"],
                "version": "",
                "country": country,
                "vote_sum": 0,
                "vote_count": 0,
                "source": "playwright",
            })

        return reviews
    except Exception as e:
        print(f"[Playwright] 页面提取失败: {e}")
        return []