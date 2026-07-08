"""配置管理 - 从 .env 文件和环境变量加载配置"""
import os
from pathlib import Path
from dotenv import load_dotenv

# 加载 .env 文件
env_path = Path(__file__).parent / ".env"
load_dotenv(env_path)


class Config:
    """应用配置"""
    # LLM 配置
    LLM_API_URL: str = os.getenv("LLM_API_URL", "https://api.openai.com/v1/chat/completions")
    LLM_API_KEY: str = os.getenv("LLM_API_KEY", "")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "gpt-4o-mini")

    # 数据采集配置
    MAX_REVIEW_PAGES: int = int(os.getenv("MAX_REVIEW_PAGES", "10"))
    REQUEST_INTERVAL_SEC: float = float(os.getenv("REQUEST_INTERVAL_SEC", "1.0"))

    # Playwright 爬虫配置
    PLAYWRIGHT_HEADLESS: bool = os.getenv("PLAYWRIGHT_HEADLESS", "true").lower() == "true"
    PLAYWRIGHT_MAX_SCROLLS: int = int(os.getenv("PLAYWRIGHT_MAX_SCROLLS", "25"))
    PLAYWRIGHT_SCROLL_DELAY: float = float(os.getenv("PLAYWRIGHT_SCROLL_DELAY", "0.8"))

    # 路径配置
    BASE_DIR: Path = Path(__file__).parent
    DATA_DIR: Path = BASE_DIR / "data"
    RAW_DIR: Path = DATA_DIR / "raw"
    CLEANED_DIR: Path = DATA_DIR / "cleaned"
    OUTPUT_DIR: Path = DATA_DIR / "output"
    CACHE_DIR: Path = BASE_DIR.parent / "cache"

    # App Store 配置
    APP_ID: str = "839285684"
    RSS_BASE_URL: str = "https://itunes.apple.com/{country}/rss/customerreviews/page={page}/id={app_id}/sortBy=mostRecent/json"
    LOOKUP_URL: str = "https://itunes.apple.com/lookup?id={app_id}&country={country}"

    @classmethod
    def is_llm_configured(cls) -> bool:
        """检查 LLM 是否已配置"""
        return bool(cls.LLM_API_KEY and cls.LLM_API_KEY != "your-api-key-here")


config = Config()