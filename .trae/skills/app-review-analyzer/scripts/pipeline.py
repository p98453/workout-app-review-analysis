"""
主流水线编排器 — 5链路全流程调度

串联:
  链路1: collector.collect_reviews()
  链路2: classifier.clean_and_classify()
  链路3: analyzer.analyze()
  链路4: prd_generator.generate_prd() + testcase_generator.generate_testcases()
  链路5: validator.validate() (不通过自动回退链路4)

用法:
    python scripts/pipeline.py
    python scripts/pipeline.py --url "https://apps.apple.com/cn/app/id839285684"
    python scripts/pipeline.py --cache  # 离线模式
"""
import asyncio
import sys
import json
import os
from pathlib import Path

# 添加 skill 根目录到 path
_skill_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_skill_root))

from scripts.collector import collect_reviews
from scripts.classifier import clean_and_classify
from scripts.analyzer import analyze
from scripts.prd_generator import generate_prd
from scripts.testcase_generator import generate_testcases
from scripts.validator import validate


# ═══════════════════════════════════════════════════════════════
# 进度回调工厂
# ═══════════════════════════════════════════════════════════════

def _progress_for(chain: str):
    """创建链路进度回调，匹配模块期望的 async fn(pct, msg) 签名"""
    async def cb(pct: int, msg: str):
        bar = "█" * (pct // 5) + "░" * (20 - pct // 5)
        print(f"\r  [{bar}] {pct:3d}% | {chain:12s} | {msg}")
    return cb


def _log(msg: str):
    print(msg)


# ═══════════════════════════════════════════════════════════════
# 主流水线
# ═══════════════════════════════════════════════════════════════

async def run_full_pipeline(
    app_url: str,
    *,
    use_cache: bool = False,
    max_rss_pages: int = 10,
    max_retries: int = 2,
    verbose: bool = True,
) -> dict:
    """运行完整的 5 链路流水线"""
    result = {"chains": {}}

    try:
        # ═══ 链路1: 数据采集与验证 ═══
        _log("╔══════════════════════════════════════════╗")
        _log("║  链路1: 数据采集与验证                    ║")
        _log("╚══════════════════════════════════════════╝")
        collect_result = await collect_reviews(
            app_url, use_cache=use_cache, max_pages=max_rss_pages,
            progress=_progress_for("collect") if verbose else None,
        )
        reviews = collect_result["reviews"]
        result["chains"]["collect"] = {
            "total": len(reviews),
            "metadata": collect_result["metadata"],
            "health": collect_result["health_report"],
            "sources": collect_result["source_info"]["sources"],
        }
        _log(f"  采集完成: {len(reviews)} 条 | "
             f"数据源: {collect_result['source_info']['sources']} | "
             f"健康度: {collect_result['health_report']['status']}")

        # ═══ 链路2: 认知提取与聚类 ═══
        _log("\n╔══════════════════════════════════════════╗")
        _log("║  链路2: 认知提取与聚类                   ║")
        _log("╚══════════════════════════════════════════╝")
        classified = clean_and_classify(reviews)
        result["chains"]["cognition"] = {"total": len(classified)}
        _log(f"  分类完成: {len(classified)} 条有效评论已标注情感/类型/紧急度")

        # ═══ 链路3: 战略博弈与规划 ═══
        _log("\n╔══════════════════════════════════════════╗")
        _log("║  链路3: 战略博弈与规划                   ║")
        _log("╚══════════════════════════════════════════╝")
        analysis = analyze(classified, collect_result["metadata"])
        result["chains"]["strategy"] = {
            "problem_count": len(analysis["problems"]),
            "top_problem": analysis["problems"][0]["title"] if analysis["problems"] else "",
            "severe_count": analysis["summary"]["severe_problems"],
        }
        _log(f"  识别 {len(analysis['problems'])} 个问题领域 | "
             f"高严重度: {analysis['summary']['severe_problems']}")

        # ═══ 链路4+5: 生成 + 校验 (含回退) ═══
        _log("\n╔══════════════════════════════════════════╗")
        _log("║  链路4+5: PRD生成 + 反思校验             ║")
        _log("╚══════════════════════════════════════════╝")

        validation = None
        for retry in range(max_retries + 1):
            prd_progress = _progress_for("delivery") if verbose else None
            prd = await generate_prd(analysis, progress=prd_progress)
            testcases = await generate_testcases(prd, progress=prd_progress)

            val_progress = _progress_for("validate") if verbose else None
            validation = await validate(prd, testcases, progress=val_progress,
                                        retry_count=retry, max_retries=max_retries)

            if validation["passed"]:
                _log(f"  校验通过 \u2705 (第{retry+1}次)")
                break
            elif not validation["need_retry"]:
                _log(f"  校验未通过，已达最大重试 ({max_retries})")
                break
            else:
                _log(f"  校验未通过，回退重试 ({retry+1}/{max_retries})...")

        result["chains"]["delivery"] = {
            "requirements": len(prd.get("requirements", [])),
            "testcases": len(testcases),
            "version_plan": len(prd.get("version_plan", [])),
        }
        result["chains"]["validate"] = {
            "passed": validation["passed"],
            "checks_passed": validation["summary"]["passed_checks"],
            "checks_total": validation["summary"]["total_checks"],
            "retries": validation["retry_count"],
        }

        result["prd"] = prd
        result["testcases"] = testcases
        result["validation"] = validation

        # ═══ 完成总结 ═══
        _log("\n" + "=" * 52)
        _log("  \u2713 分析完成")
        _log("  " + "-" * 46)
        _log(f"  评论采集: {len(reviews)} 条")
        _log(f"  问题识别: {len(analysis['problems'])} 个")
        _log(f"  产品需求: {len(prd['requirements'])} 条")
        _log(f"  测试用例: {len(testcases)} 条")
        _log(f"  校验结果: {'\u2705 通过' if validation['passed'] else '\u2717 未通过'}")
        _log("=" * 52)

        return result

    except Exception as e:
        _log(f"\n  \u274c 流水线错误: {e}")
        raise


# ═══════════════════════════════════════════════════════════════
# 工具函数
# ═══════════════════════════════════════════════════════════════

def save_output(result: dict, output_dir: str = "output"):
    """保存流水线产物到文件"""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    files = {
        "prd.json": result.get("prd"),
        "testcases.json": result.get("testcases"),
        "validation_report.json": result.get("validation"),
        "pipeline_summary.json": result.get("chains"),
    }
    for filename, data in files.items():
        if data is not None:
            with open(out / filename, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
    _log(f"\n产物已保存到: {out.resolve()}")


# ═══════════════════════════════════════════════════════════════
# CLI 入口
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="App Review Analyzer — 5链路分析流水线",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python scripts/pipeline.py --cache                          # 离线模式
  python scripts/pipeline.py --url "https://..."              # 在线采集
  python scripts/pipeline.py --url "https://..." --output out # 指定输出目录
        """,
    )
    parser.add_argument("--url", default="https://apps.apple.com/cn/app/workout-for-women-home-gym/id839285684",
                        help="App Store 链接")
    parser.add_argument("--cache", action="store_true", help="离线模式 (使用缓存数据)")
    parser.add_argument("--pages", type=int, default=10, help="RSS 最大翻页数")
    parser.add_argument("--retries", type=int, default=2, help="链路5最大重试次数")
    parser.add_argument("--output", default="output", help="输出目录")
    parser.add_argument("--quiet", action="store_true", help="安静模式")
    args = parser.parse_args()

    async def main():
        result = await run_full_pipeline(
            args.url,
            use_cache=args.cache,
            max_rss_pages=args.pages,
            max_retries=args.retries,
            verbose=not args.quiet,
        )
        save_output(result, args.output)

    asyncio.run(main())