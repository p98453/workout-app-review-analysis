"""评论分类模块

分类方法：
1. 关键词规则匹配（先行，快速）
2. 评分情感分析
3. LLM 深度分类（可选，需配置 API）
"""
import json
from collections import Counter
from pathlib import Path

from backend.config import config
from backend.utils.text_utils import extract_keywords


# 关键词分类规则
KEYWORD_RULES = {
    "pricing_complaint": [
        "会员", "付费", "要钱", "骗钱", "订阅", "subscription",
        "premium", "charge", "refund", "expensive", "price", "cost",
        "free trial", "cancel", "money", "购买", "收费", "价格",
    ],
    "content_issue": [
        "下载失败", "无法下载", "download", "loading", "卡",
        "crash", "闪退", "bug", "error", "错误", "不行",
        "doesn't work", "broken", "freeze", "stuck", "无法使用",
    ],
    "feature_request": [
        "希望", "建议", "要是", "如果能", "wish", "need",
        "want", "please add", "should have", "would be nice",
        "add", "缺少", "没有", "增加", "添加",
    ],
    "language_issue": [
        "英文", "中文", "语言", "翻译", "language",
        "translation", "localization", "locale",
    ],
    "ux_issue": [
        "横屏", "界面", "难用", "复杂", "confusing",
        "hard to use", "difficult", "navigation", "设计",
        "layout", "UI", "UX",
    ],
    "video_guide_request": [
        "视频", "动画", "video", "animation", "demo",
        "示范", "教程", "tutorial", "guide",
    ],
    "subscription_issue": [
        "取消订阅", "自动续费", "auto renew", "cancel subscription",
        "退款", "refund", "billing", "charged",
    ],
}


async def classify_reviews(cleaned_reviews: list[dict], progress_callback=None) -> list[dict]:
    """对评论进行多维度分类"""
    if progress_callback:
        await progress_callback("classify", 10, f"开始分类 {len(cleaned_reviews)} 条评论...")

    classified = []
    total = len(cleaned_reviews)

    for i, review in enumerate(cleaned_reviews):
        content = review.get("content", "")
        title = review.get("title", "")
        rating = review.get("rating", 0)
        full_text = f"{title} {content}"

        # 1. 情感分类
        if rating <= 2:
            sentiment = "negative"
        elif rating == 3:
            sentiment = "neutral"
        else:
            sentiment = "positive"

        # 2. 关键词分类
        issue_types = extract_keywords(full_text, KEYWORD_RULES)
        if not issue_types:
            if sentiment == "positive":
                issue_types = ["praise"]
            else:
                issue_types = ["other"]

        # 3. 紧急程度
        urgency = _calculate_urgency(rating, issue_types, review)

        classified.append({
            **review,
            "sentiment": sentiment,
            "issue_types": issue_types,
            "urgency": urgency,
        })

        if progress_callback and i % max(1, total // 10) == 0:
            pct = 10 + int((i / total) * 80)
            await progress_callback("classify", pct, f"分类中... {i+1}/{total}")

    # 保存分类结果
    output_path = config.OUTPUT_DIR / "classified_reviews.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(classified, f, ensure_ascii=False, indent=2)

    if progress_callback:
        await progress_callback("classify", 100, "评论分类阶段完成")

    return classified


def _calculate_urgency(rating: int, issue_types: list[str], review: dict) -> str:
    """计算紧急程度"""
    score = 0

    # 低评分 = 高紧急
    if rating <= 1:
        score += 3
    elif rating == 2:
        score += 2
    elif rating == 3:
        score += 1

    # 关键问题类型
    critical_types = {"pricing_complaint", "content_issue", "subscription_issue"}
    if any(t in critical_types for t in issue_types):
        score += 2

    # 投票数
    vote_count = review.get("vote_count", 0)
    if vote_count > 5:
        score += 2
    elif vote_count > 0:
        score += 1

    if score >= 5:
        return "critical"
    elif score >= 3:
        return "high"
    elif score >= 1:
        return "medium"
    return "low"