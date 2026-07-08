"""ReviewWise Agent v2.0 — FastAPI 主入口

5 链路架构 REST API + SSE 进度推送。
"""
import json
from pathlib import Path

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend.config import config
from backend.pipeline import run_pipeline, CHAINS

app = FastAPI(title="ReviewWise Agent", version="2.0.0")

# CORS 配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/analyze")
async def analyze(
    url: str = Query(
        default="https://apps.apple.com/cn/app/workout-for-women-home-gym/id839285684",
        description="App Store 应用链接 (CN区)",
    ),
    use_cache: bool = Query(False, description="是否跳过在线采集，直接使用缓存数据"),
):
    """启动 v2.0 五链路分析流水线，通过 SSE 推送进度"""
    return StreamingResponse(
        run_pipeline(url, use_cache=use_cache),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/health")
async def health():
    """健康检查 + 配置状态"""
    return {
        "status": "ok",
        "version": "2.0.0",
        "llm_configured": config.is_llm_configured(),
        "target_url": config.TARGET_URL,
        "app_id": config.APP_ID,
        "chains": [{"key": c["key"], "name": c["name"]} for c in CHAINS],
    }


@app.get("/api/results/{chain}")
async def get_results(chain: str):
    """获取已保存的链路结果"""
    chain_files = {
        "collect": {
            "raw": config.RAW_DIR / "raw_reviews.json",
            "metadata": config.RAW_DIR / "app_metadata.json",
            "health": config.RAW_DIR / "health_report.json",
        },
        "cognition": {
            "cleaned": config.CLEANED_DIR / "cleaned_reviews.json",
            "classified": config.OUTPUT_DIR / "classified_reviews.json",
        },
        "strategy": {
            "analysis": config.OUTPUT_DIR / "analysis_report.json",
        },
        "delivery": {
            "prd": config.OUTPUT_DIR / "prd.json",
            "testcases": config.OUTPUT_DIR / "test_cases.json",
        },
        "validate": {
            "validation": config.OUTPUT_DIR / "validation_report.json",
        },
    }

    files = chain_files.get(chain)
    if not files:
        return {"error": f"Unknown chain '{chain}'"}

    result = {}
    for key, file_path in files.items():
        if file_path.exists():
            with open(file_path, "r", encoding="utf-8") as f:
                result[key] = json.load(f)

    return result if result else {"error": f"Chain '{chain}' results not found"}


@app.get("/api/cache")
async def get_cache():
    """获取缓存的预采集数据（离线可用）"""
    cache_file = config.CACHE_DIR / "sample_reviews.json"
    if cache_file.exists():
        with open(cache_file, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"error": "Cache not found"}


@app.get("/api/config-guide")
async def config_guide():
    """获取配置引导信息"""
    return {
        "llm_configured": config.is_llm_configured(),
        "env_file_path": str(Path(__file__).parent / ".env"),
        "env_example_path": str(Path(__file__).parent / ".env.example"),
        "steps": [
            {
                "step": 1,
                "title": "复制配置模板",
                "command": "cp backend/.env.example backend/.env",
            },
            {
                "step": 2,
                "title": "编辑 backend/.env 填入 API Key",
                "fields": ["LLM_API_URL", "LLM_API_KEY", "LLM_MODEL"],
            },
            {
                "step": 3,
                "title": "重启后端服务",
                "command": "python run.py --all",
            },
        ],
        "supported_providers": [
            "OpenAI", "SiliconFlow", "DeepSeek", "火山引擎",
            "其他兼容 /v1/chat/completions 接口",
        ],
        "offline_note": "不配置 LLM 也可正常使用 — 系统自动降级为规则模板模式，使用缓存数据演示",
    }


# 静态文件服务（前端构建产物）
frontend_dist = Path(__file__).parent.parent / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)