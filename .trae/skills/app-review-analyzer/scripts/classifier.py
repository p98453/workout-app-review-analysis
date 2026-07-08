"""
链路2: 认知提取与聚类 — 数据清洗 + 关键词分类

独立模块，零外部依赖。支持中英文双语关键词规则匹配。

用法:
    from scripts.classifier import clean_and_classify
    classified = clean_and_classify(reviews)
"""
import re
from datetime import datetime, timezone


# ═══════════════════════════════════════════════════════════════
# 关键词规则库 (7大类 + praise/other 兜底)
# ═══════════════════════════════════════════════════════════════

KEYWORD_RULES = {
    "pricing_complaint": {
        "zh": ["付费", "收费", "要钱", "太贵", "不值", "会员", "订阅",
               "subscri", "花钱", "premium", "价格", "月费", "年费"],
        "en": ["subscription", "premium", "price", "expensive", "pay",
               "money", "cost", "overpriced"],
    },
    "content_issue": {
        "zh": ["下载失败", "打不开", "闪退", "crash", "bug", "错误",
               "卡住", "不能", "无法", "没有", "无", "缺少", "加载",
               "黑屏", "白屏", "卡顿", "死机"],
        "en": ["crash", "bug", "error", "fail", "broken", "not working",
               "missing", "freeze", "stuck", "glitch"],
    },
    "feature_request": {
        "zh": ["希望", "建议", "需要", "增加", "添加", "加入", "新增",
               "能不能", "可否", "wish", "please add"],
        "en": ["wish", "please add", "suggest", "need", "want",
               "would like", "feature request"],
    },
    "language_issue": {
        "zh": ["英文", "中文", "language", "翻译", "translation",
               "看不懂", "外文"],
        "en": ["language", "translation", "english", "chinese",
               "localization", "locale"],
    },
    "ux_issue": {
        "zh": ["横屏", "界面", "难用", "设计", "confusing", "ugly",
               "布局", "用户体验", "交互", "导航"],
        "en": ["confusing", "ui", "ux", "design", "ugly", "layout",
               "navigation", "usability", "interface"],
    },
    "video_guide_request": {
        "zh": ["视频", "动画", "tutorial", "demo", "示范", "教学",
               "教程", "跟练"],
        "en": ["video", "tutorial", "demo", "animation", "walkthrough", "guide"],
    },
    "subscription_issue": {
        "zh": ["取消订阅", "自动续费", "refund", "billing", "扣费",
               "取消不了", "退款", "扣款", "乱收费"],
        "en": ["cancel subscription", "auto renew", "refund", "billing",
               "charge", "unsubscribe"],
    },
}


# ═══════════════════════════════════════════════════════════════
# 数据清洗
# ═══════════════════════════════════════════════════════════════

def clean_reviews(reviews: list[dict]) -> list[dict]:
    """清洗: 去重、空内容过滤、字段标准化"""
    seen_ids = set()
    cleaned = []

    for r in reviews:
        rid = r.get("review_id", "")
        content = (r.get("content", "") or "").strip()
        title = (r.get("title", "") or "").strip()

        # 空内容过滤
        if not content and not title:
            continue
        # 去重
        if rid and rid in seen_ids:
            continue
        seen_ids.add(rid)

        cleaned.append({
            "review_id": rid,
            "author": (r.get("author", "") or "").strip(),
            "rating": max(1, min(5, int(r.get("rating", 3)))),
            "title": title,
            "content": content,
            "date": r.get("date", ""),
            "version": r.get("version", ""),
            "vote_sum": int(r.get("vote_sum", 0)),
            "vote_count": int(r.get("vote_count", 0)),
            "source": r.get("source", "unknown"),
        })

    return cleaned


# ═══════════════════════════════════════════════════════════════
# 评论分类
# ═══════════════════════════════════════════════════════════════

def classify_review(review: dict) -> dict:
    """对单条评论进行情感分析、问题类型识别、紧急度评分"""
    rating = review["rating"]
    full_text = (review.get("title", "") + " " + review.get("content", "")).lower()

    # 1. 情感分析 (基于评分)
    sentiment = "negative" if rating <= 2 else ("neutral" if rating == 3 else "positive")

    # 2. 问题类型匹配
    issue_types = []
    for issue_type, keywords in KEYWORD_RULES.items():
        all_kw = keywords.get("zh", []) + keywords.get("en", [])
        if any(kw in full_text for kw in all_kw):
            issue_types.append(issue_type)

    # 兜底
    if not issue_types:
        issue_types = ["praise"] if sentiment == "positive" else ["other"]

    # 3. 紧急度评分
    score = 0
    if rating <= 1: score += 3
    elif rating == 2: score += 2
    elif rating == 3: score += 1

    critical_types = {"pricing_complaint", "content_issue", "subscription_issue"}
    if any(t in critical_types for t in issue_types):
        score += 2

    vote_count = review.get("vote_count", 0)
    if vote_count > 5: score += 2
    elif vote_count > 0: score += 1

    urgency = ("critical" if score >= 5 else
               "high" if score >= 3 else
               "medium" if score >= 1 else "low")

    return {
        **review,
        "sentiment": sentiment,
        "issue_types": issue_types,
        "urgency": urgency,
        "urgency_score": score,
    }


def clean_and_classify(reviews: list[dict]) -> list[dict]:
    """链路2: 清洗 + 分类 (一站式)"""
    cleaned = clean_reviews(reviews)
    return [classify_review(r) for r in cleaned]


# ═══════════════════════════════════════════════════════════════
# 统计工具
# ═══════════════════════════════════════════════════════════════

def compute_stats(classified: list[dict]) -> dict:
    total = len(classified)
    sentiments = {"positive": 0, "neutral": 0, "negative": 0}
    ratings = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    issues = {}

    for r in classified:
        sentiments[r["sentiment"]] += 1
        ratings[r["rating"]] += 1
        for t in r["issue_types"]:
            issues[t] = issues.get(t, 0) + 1

    return {
        "total": total,
        "average_rating": round(sum(k * v for k, v in ratings.items()) / max(total, 1), 2),
        "sentiment_distribution": sentiments,
        "rating_distribution": ratings,
        "issue_distribution": dict(sorted(issues.items(), key=lambda x: -x[1])),
    }


# ═══════════════════════════════════════════════════════════════
# CLI 自测
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import json, sys
    from pathlib import Path

    # 加载缓存数据
    cache = Path(__file__).resolve().parent.parent / "assets" / "sample_reviews.json"
    if cache.exists():
        with open(cache, "r", encoding="utf-8") as f:
            data = json.load(f)
        reviews = data.get("reviews", data) if isinstance(data, dict) else data
    else:
        print("缓存文件不存在，使用示例数据")
        reviews = [
            {"review_id": "1", "author": "用户A", "rating": 1, "title": "太贵了",
             "content": "会员订阅太贵了，不值得付费"},
            {"review_id": "2", "author": "用户B", "rating": 5, "title": "很好用",
             "content": "非常适合在家健身，希望增加更多视频教程"},
            {"review_id": "3", "author": "用户C", "rating": 2, "title": "闪退",
             "content": "更新后经常闪退，体验很差"},
        ]

    classified = clean_and_classify(reviews)
    stats = compute_stats(classified)

    print(f"=== Classifier 自测 ===\n")
    print(f"总评论: {stats['total']} | 均分: {stats['average_rating']}")
    print(f"情感: {stats['sentiment_distribution']}")
    print(f"问题分布: {json.dumps(stats['issue_distribution'], ensure_ascii=False)}\n")

    for r in classified[:5]:
        print(f"  [{r['rating']}★] {r['sentiment']:8s} "
              f"{','.join(r['issue_types']):30s} "
              f"紧急度:{r['urgency']:8s} | {r['title'][:40]}")