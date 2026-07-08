"""文本处理工具"""
import re
import hashlib
from typing import Optional


def clean_text(text: str) -> str:
    """清洗文本：移除特殊字符、多余空格、HTML 标签"""
    if not text:
        return ""
    # 移除 HTML 标签
    text = re.sub(r"<[^>]+>", "", text)
    # 移除多余空白
    text = re.sub(r"\s+", " ", text)
    # 移除首尾空白
    text = text.strip()
    return text


def detect_language(text: str) -> str:
    """简易语言检测（基于字符集判断）

    注意：这是轻量级检测，不依赖第三方库。
    对于混合语言评论，返回主要语言。
    """
    if not text:
        return "unknown"

    # 统计中文字符
    chinese_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
    # 统计英文字符
    english_chars = len(re.findall(r"[a-zA-Z]", text))

    total = chinese_chars + english_chars
    if total == 0:
        return "unknown"

    if chinese_chars / total > 0.3:
        return "zh"
    return "en"


def generate_dedupe_key(title: str, content: str, author: str) -> str:
    """生成去重键"""
    raw = f"{title}|{content}|{author}"
    return hashlib.md5(raw.encode()).hexdigest()


def extract_keywords(text: str, keyword_dict: dict) -> list[str]:
    """基于关键词字典提取匹配的分类标签"""
    matched = []
    text_lower = text.lower()
    for category, keywords in keyword_dict.items():
        for kw in keywords:
            if kw.lower() in text_lower:
                matched.append(category)
                break
    return matched


def truncate_text(text: str, max_len: int = 200) -> str:
    """截断文本"""
    if len(text) <= max_len:
        return text
    return text[:max_len] + "..."