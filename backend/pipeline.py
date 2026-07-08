"""工作流编排器

协调 6 个阶段的顺序执行，并通过 SSE 推送进度。
"""
import asyncio
import json
import traceback
from typing import AsyncGenerator

from backend.modules.collector import collect_reviews
from backend.modules.cleaner import clean_reviews
from backend.modules.classifier import classify_reviews
from backend.modules.analyzer import analyze_reviews
from backend.modules.prd_generator import generate_prd
from backend.modules.testcase_generator import generate_testcases


async def run_pipeline(app_url: str, use_cache: bool = False) -> AsyncGenerator[str, None]:
    """运行完整分析流水线，通过 SSE 推送进度和结果

    Args:
        app_url: App Store 应用链接
        use_cache: 是否跳过在线采集，直接使用缓存数据

    Yields:
        SSE 格式的事件字符串
    """
    stages = [
        "collect",
        "clean",
        "classify",
        "analyze",
        "prd",
        "testcase",
    ]

    # 存储中间结果
    pipeline_data = {}

    async def progress_callback(stage: str, percent: int, message: str):
        """进度回调 - 通过 SSE 发送"""
        pass  # 由外部 SSE 循环处理

    try:
        # ===== Stage 1: 数据采集 =====
        yield _sse_event("progress", {
            "stage": "collect",
            "stage_name": "数据采集",
            "percent": 0,
            "message": "开始数据采集...",
            "status": "running",
        })

        collect_result = await collect_reviews(app_url, _make_callback("collect"), use_cache=use_cache)
        pipeline_data["reviews"] = collect_result["reviews"]
        pipeline_data["metadata"] = collect_result["metadata"]
        pipeline_data["source_info"] = collect_result["source_info"]

        yield _sse_event("progress", {
            "stage": "collect",
            "stage_name": "数据采集",
            "percent": 100,
            "message": f"采集完成，共 {len(collect_result['reviews'])} 条评论",
            "status": "completed",
        })
        yield _sse_event("stage_result", {
            "stage": "collect",
            "data": {
                "total_reviews": len(collect_result["reviews"]),
                "metadata": collect_result["metadata"],
                "source_info": collect_result["source_info"],
                "sample_reviews": collect_result["reviews"][:5],
            },
        })

        # ===== Stage 2: 数据清洗 =====
        yield _sse_event("progress", {
            "stage": "clean",
            "stage_name": "数据清洗",
            "percent": 0,
            "message": "开始数据清洗...",
            "status": "running",
        })

        cleaned = await clean_reviews(
            pipeline_data["reviews"], _make_callback("clean")
        )
        pipeline_data["cleaned"] = cleaned

        yield _sse_event("progress", {
            "stage": "clean",
            "stage_name": "数据清洗",
            "percent": 100,
            "message": f"清洗完成，有效评论 {len(cleaned)} 条",
            "status": "completed",
        })
        yield _sse_event("stage_result", {
            "stage": "clean",
            "data": {
                "total_cleaned": len(cleaned),
                "sample_cleaned": cleaned[:5],
            },
        })

        # ===== Stage 3: 评论分类 =====
        yield _sse_event("progress", {
            "stage": "classify",
            "stage_name": "评论分类",
            "percent": 0,
            "message": "开始评论分类...",
            "status": "running",
        })

        classified = await classify_reviews(cleaned, _make_callback("classify"))
        pipeline_data["classified"] = classified

        yield _sse_event("progress", {
            "stage": "classify",
            "stage_name": "评论分类",
            "percent": 100,
            "message": f"分类完成，共 {len(classified)} 条",
            "status": "completed",
        })
        yield _sse_event("stage_result", {
            "stage": "classify",
            "data": {
                "total_classified": len(classified),
                "sample_classified": classified[:5],
            },
        })

        # ===== Stage 4: 问题分析 =====
        yield _sse_event("progress", {
            "stage": "analyze",
            "stage_name": "问题分析",
            "percent": 0,
            "message": "开始问题分析...",
            "status": "running",
        })

        analysis = await analyze_reviews(
            classified, pipeline_data["metadata"], _make_callback("analyze")
        )
        pipeline_data["analysis"] = analysis

        yield _sse_event("progress", {
            "stage": "analyze",
            "stage_name": "问题分析",
            "percent": 100,
            "message": f"分析完成，识别 {len(analysis['problems'])} 个问题领域",
            "status": "completed",
        })
        yield _sse_event("stage_result", {
            "stage": "analyze",
            "data": {
                "summary": analysis["summary"],
                "problems": analysis["problems"],
            },
        })

        # ===== Stage 5: PRD 生成 =====
        yield _sse_event("progress", {
            "stage": "prd",
            "stage_name": "PRD 生成",
            "percent": 0,
            "message": "开始生成 PRD...",
            "status": "running",
        })

        prd = await generate_prd(analysis, _make_callback("prd"))
        pipeline_data["prd"] = prd

        yield _sse_event("progress", {
            "stage": "prd",
            "stage_name": "PRD 生成",
            "percent": 100,
            "message": f"PRD 生成完成，共 {len(prd.get('requirements', []))} 条需求",
            "status": "completed",
        })
        yield _sse_event("stage_result", {
            "stage": "prd",
            "data": prd,
        })

        # ===== Stage 6: 测试用例生成 =====
        yield _sse_event("progress", {
            "stage": "testcase",
            "stage_name": "测试用例生成",
            "percent": 0,
            "message": "开始生成测试用例...",
            "status": "running",
        })

        testcases = await generate_testcases(prd, _make_callback("testcase"))
        pipeline_data["testcases"] = testcases

        yield _sse_event("progress", {
            "stage": "testcase",
            "stage_name": "测试用例生成",
            "percent": 100,
            "message": f"测试用例生成完成，共 {len(testcases)} 条",
            "status": "completed",
        })
        yield _sse_event("stage_result", {
            "stage": "testcase",
            "data": {
                "total_testcases": len(testcases),
                "testcases": testcases,
            },
        })

        # ===== 完成 =====
        yield _sse_event("complete", {
            "message": "全部分析流程完成",
            "summary": {
                "total_reviews": len(pipeline_data.get("reviews", [])),
                "total_cleaned": len(pipeline_data.get("cleaned", [])),
                "total_problems": len(analysis.get("problems", [])),
                "total_requirements": len(prd.get("requirements", [])),
                "total_testcases": len(testcases),
            },
        })

    except Exception as e:
        yield _sse_event("error", {
            "message": f"流水线执行出错: {str(e)}",
            "traceback": traceback.format_exc(),
        })


def _make_callback(stage: str):
    """创建进度回调函数"""
    async def callback(s: str, pct: int, msg: str):
        pass  # 进度由 pipeline 层面的 SSE 事件处理
    return callback


def _sse_event(event: str, data: dict) -> str:
    """构建 SSE 事件字符串"""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"