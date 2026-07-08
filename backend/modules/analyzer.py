"""问题分析模块

从分类评论中提炼具体问题和改进方向。
分析结果可追溯到原始评论。
"""
import json
from collections import Counter, defaultdict
from pathlib import Path

from backend.config import config


async def analyze_reviews(
    classified_reviews: list[dict],
    metadata: dict,
    progress_callback=None,
) -> dict:
    """分析评论数据，提炼问题和改进方向"""
    if progress_callback:
        await progress_callback("analyze", 10, "开始分析评论数据...")

    total = len(classified_reviews)

    # 1. 基础统计
    rating_dist = Counter(r["rating"] for r in classified_reviews)
    sentiment_dist = Counter(r["sentiment"] for r in classified_reviews)
    issue_type_dist = Counter()
    for r in classified_reviews:
        for t in r.get("issue_types", []):
            issue_type_dist[t] += 1

    avg_rating = (
        sum(r["rating"] for r in classified_reviews) / total if total > 0 else 0
    )

    if progress_callback:
        await progress_callback("analyze", 30, "正在聚合问题...")

    # 2. 问题聚合 - 按问题类型分组
    issues_by_type = defaultdict(list)
    for r in classified_reviews:
        for issue_type in r.get("issue_types", []):
            if issue_type not in ("praise",):
                issues_by_type[issue_type].append(r)

    # 3. 提炼具体问题
    problems = []
    for issue_type, reviews in issues_by_type.items():
        if not reviews:
            continue

        # 计算严重度
        negative_count = sum(1 for r in reviews if r["sentiment"] == "negative")
        negative_ratio = negative_count / len(reviews) if reviews else 0
        avg_rating_issue = sum(r["rating"] for r in reviews) / len(reviews) if reviews else 0
        severity = (negative_ratio * 0.5) + ((len(reviews) / total) * 0.3) + ((1 / max(avg_rating_issue, 1)) * 0.2)

        # 收集代表性评论
        source_reviews = []
        for r in sorted(reviews, key=lambda x: x["rating"])[:5]:
            source_reviews.append({
                "review_id": r["review_id"],
                "author": r["author"],
                "rating": r["rating"],
                "title": r["title"],
                "content": r["content"][:300],
                "date": r["date"],
            })

        # 生成问题标题和描述
        title, description = _generate_problem_description(issue_type, reviews)

        problems.append({
            "issue_type": issue_type,
            "title": title,
            "description": description,
            "count": len(reviews),
            "percentage": round(len(reviews) / total * 100, 1) if total > 0 else 0,
            "avg_rating": round(avg_rating_issue, 2),
            "negative_ratio": round(negative_ratio, 2),
            "severity": round(severity, 3),
            "source_reviews": source_reviews,
        })

    # 按严重度排序
    problems.sort(key=lambda x: x["severity"], reverse=True)

    if progress_callback:
        await progress_callback("analyze", 60, "正在生成趋势分析...")

    # 4. 版本趋势分析
    version_stats = defaultdict(lambda: {"count": 0, "ratings": [], "issues": Counter()})
    for r in classified_reviews:
        v = r.get("version", "unknown")
        version_stats[v]["count"] += 1
        version_stats[v]["ratings"].append(r["rating"])
        for t in r.get("issue_types", []):
            version_stats[v]["issues"][t] += 1

    version_trends = []
    for v, stats in sorted(version_stats.items(), reverse=True)[:10]:
        version_trends.append({
            "version": v,
            "review_count": stats["count"],
            "avg_rating": round(sum(stats["ratings"]) / len(stats["ratings"]), 2) if stats["ratings"] else 0,
            "top_issues": stats["issues"].most_common(3),
        })

    if progress_callback:
        await progress_callback("analyze", 80, "正在生成分析报告...")

    # 5. 构建分析报告
    report = {
        "summary": {
            "total_reviews": total,
            "average_rating": round(avg_rating, 2),
            "app_name": metadata.get("app_name", ""),
            "current_version": metadata.get("current_version", ""),
            "rating_distribution": dict(rating_dist),
            "sentiment_distribution": dict(sentiment_dist),
            "issue_type_distribution": dict(issue_type_dist.most_common(10)),
        },
        "problems": problems,
        "version_trends": version_trends,
        "top_positive_themes": _extract_positive_themes(classified_reviews),
        "data_limitations": [
            "评论数据来自 Apple iTunes RSS Feed API，仅包含有文字内容的评论",
            "美国商店 RSS Feed 可能返回空数据，已尝试中国商店作为补充",
            "最多获取 500 条评论，可能无法覆盖全部用户反馈",
            "纯打分（无文字）的评论不包含在分析中",
        ],
    }

    # 保存分析报告
    output_path = config.OUTPUT_DIR / "analysis_report.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    if progress_callback:
        await progress_callback("analyze", 100, "问题分析阶段完成")

    return report


def _generate_problem_description(issue_type: str, reviews: list[dict]) -> tuple[str, str]:
    """根据问题类型和评论生成标题和描述"""
    templates = {
        "pricing_complaint": (
            "付费模式引发用户不满",
            f"共 {len(reviews)} 位用户对应用的付费/订阅模式表达了不满，"
            f"包括认为免费内容太少、会员价格过高、自动续费等问题。"
            f"需要重新评估免费与付费内容的平衡。",
        ),
        "content_issue": (
            "内容下载与技术问题",
            f"共 {len(reviews)} 位用户报告了内容下载失败、应用卡顿、闪退等技术问题。"
            f"这些问题直接影响用户体验，需要优先修复。",
        ),
        "feature_request": (
            "用户期望的功能改进",
            f"共 {len(reviews)} 位用户提出了功能改进建议，"
            f"包括增加视频指导、横屏支持、社交功能等。",
        ),
        "language_issue": (
            "语言本地化不足",
            f"共 {len(reviews)} 位用户反馈了语言相关问题，"
            f"主要是非英语用户遇到界面语言障碍。需要加强多语言支持。",
        ),
        "ux_issue": (
            "用户体验与界面问题",
            f"共 {len(reviews)} 位用户反馈了界面和交互体验方面的问题，"
            f"包括横屏不支持、导航复杂等。",
        ),
        "video_guide_request": (
            "缺少视频/动画指导",
            f"共 {len(reviews)} 位用户希望增加视频或动画演示，"
            f"以帮助正确完成训练动作。",
        ),
        "subscription_issue": (
            "订阅管理问题",
            f"共 {len(reviews)} 位用户遇到了订阅相关问题，"
            f"包括取消订阅困难、自动续费未预期、退款问题等。",
        ),
        "other": (
            "其他用户反馈",
            f"共 {len(reviews)} 条评论涉及其他方面的反馈，需要进一步分析。",
        ),
    }
    return templates.get(issue_type, (f"{issue_type} 相关问题", f"共 {len(reviews)} 条相关评论"))


def _extract_positive_themes(reviews: list[dict]) -> list[dict]:
    """提取正面评价主题"""
    positive = [r for r in reviews if r["sentiment"] == "positive"]
    themes = Counter()
    theme_reviews = defaultdict(list)

    positive_keywords = {
        "易用性": ["easy", "simple", "方便", "简单", "容易", "好用", "上手"],
        "效果好": ["result", "lost", "weight", "减", "瘦", "效果", "shape", "tone"],
        "内容丰富": ["variety", "range", "多种", "丰富", "options", "选择"],
        "时间灵活": ["minute", "short", "quick", "分钟", "短", "快", "busy"],
        "设计好": ["design", "layout", "设计", "界面", "clean", "beautiful"],
        "免费好用": ["free", "免费", "affordable"],
    }

    for r in positive:
        text = (r.get("title", "") + " " + r.get("content", "")).lower()
        for theme, keywords in positive_keywords.items():
            if any(kw.lower() in text for kw in keywords):
                themes[theme] += 1
                if len(theme_reviews[theme]) < 2:
                    theme_reviews[theme].append({
                        "review_id": r["review_id"],
                        "content": r["content"][:200],
                    })

    return [
        {"theme": theme, "count": count, "examples": theme_reviews[theme]}
        for theme, count in themes.most_common(5)
    ]