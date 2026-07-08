"""数据清洗模块"""
import json
from pathlib import Path

from backend.config import config
from backend.utils.text_utils import clean_text, detect_language, generate_dedupe_key


async def clean_reviews(reviews: list[dict], progress_callback=None) -> list[dict]:
    """清洗评论数据

    处理步骤：
    1. 去重
    2. 字段标准化
    3. 空值过滤
    4. 语言检测
    5. 文本清洗
    """
    if progress_callback:
        await progress_callback("clean", 10, f"开始清洗 {len(reviews)} 条评论...")

    # Step 1: 去重
    seen_keys = set()
    deduped = []
    for r in reviews:
        key = generate_dedupe_key(
            r.get("title", ""), r.get("content", ""), r.get("author", "")
        )
        if key not in seen_keys:
            seen_keys.add(key)
            deduped.append(r)

    if progress_callback:
        await progress_callback("clean", 30, f"去重完成，剩余 {len(deduped)} 条")

    # Step 2-5: 标准化、清洗、语言检测
    cleaned = []
    for r in deduped:
        content = clean_text(r.get("content", ""))
        title = clean_text(r.get("title", ""))

        # 过滤空内容
        if not content.strip():
            continue

        lang = detect_language(content)

        cleaned.append({
            "review_id": r.get("review_id", ""),
            "author": r.get("author", "").strip(),
            "rating": int(r.get("rating", 0)),
            "title": title,
            "content": content,
            "version": r.get("version", ""),
            "date": r.get("date", ""),
            "country": r.get("country", ""),
            "vote_sum": int(r.get("vote_sum", 0)),
            "vote_count": int(r.get("vote_count", 0)),
            "language": lang,
            "source": r.get("source", "rss_feed"),
        })

    if progress_callback:
        await progress_callback("clean", 70, f"清洗完成，有效评论 {len(cleaned)} 条")

    # 保存清洗后数据
    cleaned_path = config.CLEANED_DIR / "cleaned_reviews.json"
    cleaned_path.parent.mkdir(parents=True, exist_ok=True)
    with open(cleaned_path, "w", encoding="utf-8") as f:
        json.dump(cleaned, f, ensure_ascii=False, indent=2)

    if progress_callback:
        await progress_callback("clean", 100, "数据清洗阶段完成")

    return cleaned