"""配置管理 - 从 .env 文件和环境变量加载配置

v2.0: 聚焦 CN App Store，支持 agent_browser + Playwright 双采集模式
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# 加载 .env 文件
env_path = Path(__file__).parent / ".env"
load_dotenv(env_path)


class Config:
    """应用配置"""

    # ===== LLM 配置 =====
    LLM_API_URL: str = os.getenv("LLM_API_URL", "https://api.openai.com/v1/chat/completions")
    LLM_API_KEY: str = os.getenv("LLM_API_KEY", "")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "gpt-4o-mini")

    # ===== 数据采集配置 =====
    MAX_REVIEW_PAGES: int = int(os.getenv("MAX_REVIEW_PAGES", "10"))
    REQUEST_INTERVAL_SEC: float = float(os.getenv("REQUEST_INTERVAL_SEC", "1.0"))

    # Playwright 爬虫配置
    PLAYWRIGHT_HEADLESS: bool = os.getenv("PLAYWRIGHT_HEADLESS", "true").lower() == "true"
    PLAYWRIGHT_MAX_SCROLLS: int = int(os.getenv("PLAYWRIGHT_MAX_SCROLLS", "25"))
    PLAYWRIGHT_SCROLL_DELAY: float = float(os.getenv("PLAYWRIGHT_SCROLL_DELAY", "0.8"))

    # agent-browser CLI 配置
    AGENT_BROWSER_ENABLED: bool = os.getenv("AGENT_BROWSER_ENABLED", "true").lower() == "true"
    AGENT_BROWSER_EXECUTABLE: str = os.getenv(
        "AGENT_BROWSER_EXECUTABLE",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    )

    # ===== 数据健康度阈值 (v2.0 链路1) =====
    MIN_REVIEWS_FOR_ANALYSIS: int = int(os.getenv("MIN_REVIEWS_FOR_ANALYSIS", "30"))
    MAX_REVIEW_AGE_DAYS: int = int(os.getenv("MAX_REVIEW_AGE_DAYS", "180"))

    # ===== 链路5 校验阈值 (v2.0) =====
    PRD_REVIEW_BINDING_RATE: float = float(os.getenv("PRD_REVIEW_BINDING_RATE", "1.0"))
    TESTCASE_COVERAGE_RATE: float = float(os.getenv("TESTCASE_COVERAGE_RATE", "0.9"))
    MAX_RETRY_COUNT: int = int(os.getenv("MAX_RETRY_COUNT", "2"))

    # ===== 路径配置 =====
    BASE_DIR: Path = Path(__file__).parent
    DATA_DIR: Path = BASE_DIR / "data"
    RAW_DIR: Path = DATA_DIR / "raw"
    CLEANED_DIR: Path = DATA_DIR / "cleaned"
    OUTPUT_DIR: Path = DATA_DIR / "output"
    CACHE_DIR: Path = BASE_DIR.parent / "cache"
    STATE_DIR: Path = DATA_DIR / "state"

    # ===== App Store 配置 (v2.0: 聚焦 CN 区) =====
    APP_ID: str = "839285684"
    TARGET_URL: str = "https://apps.apple.com/cn/app/workout-for-women-home-gym/id839285684"
    RSS_BASE_URL: str = "https://itunes.apple.com/{country}/rss/customerreviews/page={page}/id={app_id}/sortBy=mostRecent/json"
    LOOKUP_URL: str = "https://itunes.apple.com/lookup?id={app_id}&country={country}"

    @classmethod
    def is_llm_configured(cls) -> bool:
        """检查 LLM 是否已配置"""
        return bool(cls.LLM_API_KEY and cls.LLM_API_KEY != "your-api-key-here")

    @classmethod
    def ensure_dirs(cls):
        """确保所有数据目录存在"""
        for d in [cls.DATA_DIR, cls.RAW_DIR, cls.CLEANED_DIR, cls.OUTPUT_DIR, cls.STATE_DIR]:
            d.mkdir(parents=True, exist_ok=True)


config = Config()