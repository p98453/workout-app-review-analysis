"""
链路3: 战略博弈与规划 — 问题聚合 + 严重度评分 + 版本规划

独立模块，基于分类后的评论聚合问题并生成优先级排序。

用法:
    from scripts.analyzer import analyze
    report = analyze(classified_reviews, metadata)
"""
from typing import Optional


# ═══════════════════════════════════════════════════════════════
# 问题标题/描述模板
# ═══════════════════════════════════════════════════════════════

_ISSUE_TITLES = {
    "pricing_complaint": "用户对付费模式不满",
    "content_issue": "App 稳定性与内容加载问题",
    "feature_request": "用户期望增加新功能",
    "language_issue": "语言支持不足",
    "ux_issue": "用户体验与交互设计问题",
    "video_guide_request": "缺乏视频教程与示范",
    "subscription_issue": "订阅管理与取消体验差",
    "praise": "用户整体满意度较高",
    "other": "其他用户反馈",
}

_ISSUE_DESCRIPTIONS = {
    "pricing_complaint": "大量用户认为价格过高或付费模式不合理，可能导致用户流失",
    "content_issue": "用户反映崩溃、卡顿或内容加载失败等稳定性问题",
    "feature_request": "用户期望增加特定功能以提升使用体验",
    "language_issue": "部分用户因语言问题无法正常使用 App",
    "ux_issue": "用户反馈界面设计或交互流程存在不便",
    "video_guide_request": "缺乏视频操作教程，用户希望增加动画示范",
    "subscription_issue": "用户反馈订阅取消、自动续费或退款流程存在障碍",
    "praise": "用户整体对 App 功能和体验给予积极评价",
    "other": "其他未归类的用户反馈",
}


# ═══════════════════════════════════════════════════════════════
# 主分析函数
# ═══════════════════════════════════════════════════════════════

def analyze(classified: list[dict], metadata: Optional[dict] = None) -> dict:
    """链路3: 聚合问题，计算严重度，生成分析报告

    Args:
        classified: 已分类的评论列表 (含 sentiment / issue_types / urgency)
        metadata: App 元数据 (可选)

    Returns:
        {"summary": {...}, "problems": [...], "version_trends": [...]}
    """
    total = len(classified)

    # ── 按 issue_type 分组 ──
    groups = {}
    for r in classified:
        for issue_type in r.get("issue_types", []):
            if issue_type not in groups:
                groups[issue_type] = {"reviews": [], "ratings": [], "versions": {}}
            groups[issue_type]["reviews"].append(r)
            groups[issue_type]["ratings"].append(r["rating"])
            ver = r.get("version", "")
            if ver:
                groups[issue_type]["versions"][ver] = groups[issue_type]["versions"].get(ver, 0) + 1

    # ── 计算每个问题的严重度 ──
    problems = []
    for issue_type, data in groups.items():
        reviews = data["reviews"]
        count = len(reviews)
        negative_count = sum(1 for r in reviews if r.get("rating", 5) <= 2)
        negative_ratio = negative_count / max(count, 1)
        avg_rating = sum(data["ratings"]) / max(len(data["ratings"]), 1)
        percentage = count / max(total, 1)

        # 严重度公式: 负面比*0.5 + 占比*0.3 + 评分惩罚*0.2
        severity = min(1.0, (negative_ratio * 0.5) + (percentage * 0.3) +
                       (1 / max(avg_rating, 0.1) * 0.2))

        # 来源评论 (按紧急度排序取前3)
        sorted_revs = sorted(reviews, key=lambda r: r.get("urgency_score", 0), reverse=True)
        source_reviews = [{
            "review_id": r["review_id"],
            "author": r["author"],
            "rating": r["rating"],
            "title": r.get("title", ""),
            "content": r.get("content", "")[:200],
            "urgency": r.get("urgency", "low"),
        } for r in sorted_revs[:5]]

        problems.append({
            "issue_type": issue_type,
            "title": _ISSUE_TITLES.get(issue_type, issue_type),
            "description": _ISSUE_DESCRIPTIONS.get(issue_type, ""),
            "count": count,
            "percentage": round(percentage * 100, 1),
            "avg_rating": round(avg_rating, 1),
            "negative_ratio": round(negative_ratio, 2),
            "severity": round(severity, 2),
            "source_reviews": source_reviews,
        })

    # 按严重度降序
    problems.sort(key=lambda p: p["severity"], reverse=True)

    # ── 概要统计 ──
    rating_dist = _count_ratings(classified)
    sentiment_dist = _count_sentiments(classified)

    summary = {
        "total_reviews": total,
        "average_rating": round(sum(k * v for k, v in rating_dist.items()) / max(total, 1), 1),
        "rating_distribution": rating_dist,
        "sentiment_distribution": sentiment_dist,
        "problem_areas_count": len(problems),
        "top_problem": problems[0]["title"] if problems else "无",
        "severe_problems": sum(1 for p in problems if p["severity"] > 0.5),
        "metadata": metadata,
    }

    # ── 版本趋势 ──
    version_trends = _compute_version_trends(classified)

    return {
        "summary": summary,
        "problems": problems,
        "version_trends": version_trends,
    }


# ═══════════════════════════════════════════════════════════════
# 辅助函数
# ═══════════════════════════════════════════════════════════════

def _count_ratings(reviews: list[dict]) -> dict:
    d = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    for r in reviews:
        rating = r.get("rating", 0)
        if 1 <= rating <= 5:
            d[rating] += 1
    return d

def _count_sentiments(reviews: list[dict]) -> dict:
    d = {"positive": 0, "neutral": 0, "negative": 0}
    for r in reviews:
        s = r.get("sentiment", "neutral")
        if s in d:
            d[s] += 1
    return d

def _compute_version_trends(classified: list[dict]) -> list[dict]:
    """按版本统计评论趋势"""
    versions = {}
    for r in classified:
        ver = r.get("version", "unknown")
        if ver not in versions:
            versions[ver] = {"count": 0, "ratings": [], "negatives": 0}
        versions[ver]["count"] += 1
        versions[ver]["ratings"].append(r.get("rating", 3))
        if r.get("rating", 5) <= 2:
            versions[ver]["negatives"] += 1

    trends = []
    for ver, data in sorted(versions.items()):
        c = data["count"]
        trends.append({
            "version": ver,
            "review_count": c,
            "avg_rating": round(sum(data["ratings"]) / max(c, 1), 1),
            "negative_rate": round(data["negatives"] / max(c, 1), 2),
        })
    return trends


# ═══════════════════════════════════════════════════════════════
# CLI 自测
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import json
    from pathlib import Path

    # 简易分类模拟
    sample = [
        {"review_id": "r1", "author": "A", "rating": 1, "title": "贵",
         "content": "太贵了不值", "sentiment": "negative",
         "issue_types": ["pricing_complaint"], "urgency": "critical", "urgency_score": 5},
        {"review_id": "r2", "author": "B", "rating": 2, "title": "闪退",
         "content": "经常闪退", "sentiment": "negative",
         "issue_types": ["content_issue"], "urgency": "high", "urgency_score": 4},
        {"review_id": "r3", "author": "C", "rating": 5, "title": "好用",
         "content": "很好的App", "sentiment": "positive",
         "issue_types": ["praise"], "urgency": "low", "urgency_score": 0},
        {"review_id": "r4", "author": "D", "rating": 1, "title": "取消不了",
         "content": "无法取消订阅", "sentiment": "negative",
         "issue_types": ["subscription_issue"], "urgency": "critical", "urgency_score": 5},
    ]

    report = analyze(sample, {"app_name": "Test App", "average_rating": 3.5})
    print("=== Analyzer 自测 ===\n")
    print(f"概要: {json.dumps(report['summary'], ensure_ascii=False, indent=2)}\n")
    for p in report["problems"]:
        print(f"  {p['issue_type']}: 严重度={p['severity']:.2f} "
              f"({p['count']}条, {p['percentage']}%, 均分{p['avg_rating']})")