"""FastAPI 主入口

提供 REST API 和 SSE 进度推送。
"""
import json
from pathlib import Path

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend.config import config
from backend.pipeline import run_pipeline

app = FastAPI(title="App Store Review Analyzer", version="1.0.0")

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
    url: str = Query(..., description="App Store 应用链接"),
    use_cache: bool = Query(False, description="是否跳过在线采集，直接使用缓存数据"),
):
    """启动分析流水线，通过 SSE 推送进度"""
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
    """健康检查"""
    return {
        "status": "ok",
        "llm_configured": config.is_llm_configured(),
        "app_id": config.APP_ID,
    }


@app.get("/api/results/{stage}")
async def get_results(stage: str):
    """获取已保存的阶段结果"""
    stage_files = {
        "raw": config.RAW_DIR / "raw_reviews.json",
        "metadata": config.RAW_DIR / "app_metadata.json",
        "cleaned": config.CLEANED_DIR / "cleaned_reviews.json",
        "classified": config.OUTPUT_DIR / "classified_reviews.json",
        "analysis": config.OUTPUT_DIR / "analysis_report.json",
        "prd": config.OUTPUT_DIR / "prd.json",
        "testcases": config.OUTPUT_DIR / "test_cases.json",
    }

    file_path = stage_files.get(stage)
    if not file_path or not file_path.exists():
        return {"error": f"Stage '{stage}' results not found"}

    with open(file_path, "r", encoding="utf-8") as f:
        return json.load(f)


@app.get("/api/cache")
async def get_cache():
    """获取缓存的预采集数据（离线可用）"""
    cache_file = config.CACHE_DIR / "sample_reviews.json"
    if cache_file.exists():
        with open(cache_file, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"error": "Cache not found"}


# 静态文件服务（前端构建产物）
frontend_dist = Path(__file__).parent.parent / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)