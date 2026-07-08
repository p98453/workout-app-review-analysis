"""工作流编排器 (v2.0)

5 链路架构:
  链路1: 数据采集与验证 (collector)
  链路2: 认知提取与聚类 (cleaner + classifier)
  链路3: 战略博弈与规划 (analyzer)
  链路4: PRD与用例生成 (prd_generator + testcase_generator)
  链路5: 反思与溯源校验 (validator) — 不通过自动回退链路4

通过 SSE 推送进度和结果。
"""
import asyncio
import json
import traceback
from typing import AsyncGenerator

from backend.config import config
from backend.modules.collector import collect_reviews
from backend.modules.cleaner import clean_reviews
from backend.modules.classifier import classify_reviews
from backend.modules.analyzer import analyze_reviews
from backend.modules.prd_generator import generate_prd
from backend.modules.testcase_generator import generate_testcases
from backend.modules.validator import validate_pipeline_output


# v2.0: 5 链路定义
CHAINS = [
    {"key": "collect",   "name": "链路1: 数据采集与验证",   "icon": "download"},
    {"key": "cognition", "name": "链路2: 认知提取与聚类",   "icon": "filter"},
    {"key": "strategy",  "name": "链路3: 战略博弈与规划",   "icon": "chart"},
    {"key": "delivery",  "name": "链路4: PRD与用例生成",   "icon": "doc"},
    {"key": "validate",  "name": "链路5: 反思与溯源校验",   "icon": "check"},
]


async def run_pipeline(app_url: str, use_cache: bool = False) -> AsyncGenerator[str, None]:
    """运行 v2.0 五链路分析流水线

    Args:
        app_url: App Store 应用链接
        use_cache: 是否跳过在线采集，直接使用缓存数据

    Yields:
        SSE 格式的事件字符串
    """
    config.ensure_dirs()
    pipeline_data = {}

    try:
        # ═══════════════════════════════════════════
        # 链路1: 数据采集与验证
        # ═══════════════════════════════════════════
        yield _sse_event("progress", {
            "chain": "collect",
            "chain_name": "链路1: 数据采集与验证",
            "percent": 0,
            "message": "开始数据采集...",
            "status": "running",
        })

        collect_result = await collect_reviews(
            app_url, _make_callback("collect"), use_cache=use_cache
        )
        pipeline_data["reviews"] = collect_result["reviews"]
        pipeline_data["metadata"] = collect_result["metadata"]
        pipeline_data["source_info"] = collect_result["source_info"]
        pipeline_data["health_report"] = collect_result["health_report"]

        yield _sse_event("progress", {
            "chain": "collect",
            "chain_name": "链路1: 数据采集与验证",
            "percent": 100,
            "message": f"采集完成，共 {len(collect_result['reviews'])} 条评论",
            "status": "completed",
        })
        yield _sse_event("chain_result", {
            "chain": "collect",
            "data": {
                "total_reviews": len(collect_result["reviews"]),
                "metadata": collect_result["metadata"],
                "source_info": collect_result["source_info"],
                "health_report": collect_result["health_report"],
                "sample_reviews": collect_result["reviews"][:5],
            },
        })

        # ═══════════════════════════════════════════
        # 链路2: 认知提取与聚类 (清洗 + 分类)
        # ═══════════════════════════════════════════
        yield _sse_event("progress", {
            "chain": "cognition",
            "chain_name": "链路2: 认知提取与聚类",
            "percent": 0,
            "message": "开始数据清洗与分类...",
            "status": "running",
        })

        # Step 2a: 清洗
        cleaned = await clean_reviews(
            pipeline_data["reviews"], _make_callback("cognition")
        )
        pipeline_data["cleaned"] = cleaned

        yield _sse_event("progress", {
            "chain": "cognition",
            "chain_name": "链路2: 认知提取与聚类",
            "percent": 45,
            "message": f"清洗完成，有效评论 {len(cleaned)} 条，开始分类...",
            "status": "running",
        })

        # Step 2b: 分类
        classified = await classify_reviews(cleaned, _make_callback("cognition"))
        pipeline_data["classified"] = classified

        yield _sse_event("progress", {
            "chain": "cognition",
            "chain_name": "链路2: 认知提取与聚类",
            "percent": 100,
            "message": f"认知提取完成，共 {len(classified)} 条评论已分类",
            "status": "completed",
        })
        yield _sse_event("chain_result", {
            "chain": "cognition",
            "data": {
                "total_cleaned": len(cleaned),
                "total_classified": len(classified),
                "sample_cleaned": cleaned[:3],
                "sample_classified": classified[:3],
            },
        })

        # ═══════════════════════════════════════════
        # 链路3: 战略博弈与规划
        # ═══════════════════════════════════════════
        yield _sse_event("progress", {
            "chain": "strategy",
            "chain_name": "链路3: 战略博弈与规划",
            "percent": 0,
            "message": "开始问题分析与优先级排序...",
            "status": "running",
        })

        analysis = await analyze_reviews(
            classified, pipeline_data["metadata"], _make_callback("strategy")
        )
        pipeline_data["analysis"] = analysis

        yield _sse_event("progress", {
            "chain": "strategy",
            "chain_name": "链路3: 战略博弈与规划",
            "percent": 100,
            "message": f"战略分析完成，识别 {len(analysis['problems'])} 个问题领域",
            "status": "completed",
        })
        yield _sse_event("chain_result", {
            "chain": "strategy",
            "data": {
                "summary": analysis["summary"],
                "problems": analysis["problems"],
                "version_trends": analysis.get("version_trends", []),
            },
        })

        # ═══════════════════════════════════════════
        # 链路4: PRD与用例生成
        # ═══════════════════════════════════════════
        yield _sse_event("progress", {
            "chain": "delivery",
            "chain_name": "链路4: PRD与用例生成",
            "percent": 0,
            "message": "开始生成 PRD 和测试用例...",
            "status": "running",
        })

        # Step 4a: PRD 生成
        prd = await generate_prd(analysis, _make_callback("delivery"))
        pipeline_data["prd"] = prd

        yield _sse_event("progress", {
            "chain": "delivery",
            "chain_name": "链路4: PRD与用例生成",
            "percent": 50,
            "message": f"PRD 生成完成，共 {len(prd.get('requirements', []))} 条需求，开始生成测试用例...",
            "status": "running",
        })

        # Step 4b: 测试用例生成
        testcases = await generate_testcases(prd, _make_callback("delivery"))
        pipeline_data["testcases"] = testcases

        yield _sse_event("progress", {
            "chain": "delivery",
            "chain_name": "链路4: PRD与用例生成",
            "percent": 100,
            "message": f"交付物生成完成: {len(prd.get('requirements', []))} 条需求 + {len(testcases)} 条测试用例",
            "status": "completed",
        })
        yield _sse_event("chain_result", {
            "chain": "delivery",
            "data": {
                "prd": prd,
                "testcases": {
                    "total_testcases": len(testcases),
                    "testcases": testcases,
                },
            },
        })

        # ═══════════════════════════════════════════
        # 链路5: 反思与溯源校验 (含自动回退)
        # ═══════════════════════════════════════════
        retry_count = 0
        max_retries = config.MAX_RETRY_COUNT

        while True:
            yield _sse_event("progress", {
                "chain": "validate",
                "chain_name": "链路5: 反思与溯源校验",
                "percent": 0,
                "message": f"开始反思与溯源校验... (第{retry_count + 1}次)",
                "status": "running",
            })

            validation = await validate_pipeline_output(
                prd, testcases, analysis,
                _make_callback("validate"),
                retry_count=retry_count,
            )
            pipeline_data["validation"] = validation

            if validation["passed"]:
                yield _sse_event("progress", {
                    "chain": "validate",
                    "chain_name": "链路5: 反思与溯源校验",
                    "percent": 100,
                    "message": "校验通过 ✅ — 所有产出物可追溯、可验证",
                    "status": "completed",
                })
                yield _sse_event("chain_result", {
                    "chain": "validate",
                    "data": validation,
                })
                break

            if not validation["need_retry"]:
                yield _sse_event("progress", {
                    "chain": "validate",
                    "chain_name": "链路5: 反思与溯源校验",
                    "percent": 100,
                    "message": f"校验未通过，已达最大重试次数({max_retries})，需人工审核",
                    "status": "completed",
                })
                yield _sse_event("chain_result", {
                    "chain": "validate",
                    "data": validation,
                })
                break

            # 回退到链路4重新生成
            retry_count += 1
            yield _sse_event("progress", {
                "chain": "validate",
                "chain_name": "链路5: 反思与溯源校验",
                "percent": 80,
                "message": f"校验未通过，回退到链路4重新生成 (第{retry_count}/{max_retries}次)...",
                "status": "running",
            })

            prd = await generate_prd(analysis, _make_callback("delivery"))
            testcases = await generate_testcases(prd, _make_callback("delivery"))
            pipeline_data["prd"] = prd
            pipeline_data["testcases"] = testcases

        # ═══════════════════════════════════════════
        # 完成
        # ═══════════════════════════════════════════
        yield _sse_event("complete", {
            "message": "全部分析流程完成 (v2.0 五链路架构)",
            "summary": {
                "total_reviews": len(pipeline_data.get("reviews", [])),
                "total_cleaned": len(pipeline_data.get("cleaned", [])),
                "total_problems": len(analysis.get("problems", [])),
                "total_requirements": len(prd.get("requirements", [])),
                "total_testcases": len(testcases),
                "validation_passed": validation.get("passed", False),
                "retry_count": retry_count,
            },
        })

    except Exception as e:
        yield _sse_event("error", {
            "message": f"流水线执行出错: {str(e)}",
            "traceback": traceback.format_exc(),
        })


def _make_callback(chain: str):
    """创建进度回调函数"""
    async def callback(s: str, pct: int, msg: str):
        pass
    return callback


def _sse_event(event: str, data: dict) -> str:
    """构建 SSE 事件字符串"""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"