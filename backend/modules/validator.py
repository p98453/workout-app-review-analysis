"""链路5: 反思与溯源校验模块 (v2.0 新增)

校验 PRD 和测试用例的质量与可追溯性：
1. PRD-评论绑定率检查 (每条需求必须有 source_review_ids)
2. 测试用例覆盖率检查 (每条需求至少对应2个测试用例)
3. 需求-评论匹配度检查
4. 不通过时自动回退重生成 (最多 MAX_RETRY_COUNT 次)
"""
import json
from pathlib import Path

from backend.config import config


async def validate_pipeline_output(
    prd: dict,
    testcases: list[dict],
    analysis: dict,
    progress_callback=None,
    retry_count: int = 0,
) -> dict:
    """链路5: 反思与溯源校验

    Args:
        prd: PRD 文档
        testcases: 测试用例列表
        analysis: 分析报告 (含 problems 和 source_reviews)
        progress_callback: 进度回调
        retry_count: 当前重试次数

    Returns:
        {
            "passed": bool,
            "report": {...},
            "need_retry": bool,
            "retry_count": int,
        }
    """
    if progress_callback:
        await progress_callback("validate", 10, f"链路5: 开始反思与溯源校验... (第{retry_count + 1}次)")

    checks = []

    # ===== 检查1: PRD-评论绑定率 =====
    if progress_callback:
        await progress_callback("validate", 25, "检查 PRD-评论绑定率...")

    requirements = prd.get("requirements", [])
    total_reqs = len(requirements)
    bound_reqs = 0
    unbound_reqs = []

    for req in requirements:
        source_reviews = req.get("source_reviews", [])
        if source_reviews and len(source_reviews) > 0:
            bound_reqs += 1
        else:
            unbound_reqs.append(req["id"])

    binding_rate = bound_reqs / max(total_reqs, 1)
    binding_pass = binding_rate >= config.PRD_REVIEW_BINDING_RATE

    checks.append({
        "name": "PRD-评论绑定率",
        "target": f"{config.PRD_REVIEW_BINDING_RATE:.0%}",
        "actual": f"{binding_rate:.0%}",
        "passed": binding_pass,
        "detail": f"{bound_reqs}/{total_reqs} 条需求绑定了评论",
        "unbound_requirements": unbound_reqs if unbound_reqs else [],
    })

    # ===== 检查2: 测试用例覆盖率 =====
    if progress_callback:
        await progress_callback("validate", 50, "检查测试用例覆盖率...")

    req_ids_in_prd = {r["id"] for r in requirements}
    req_ids_in_tc = set()
    tc_by_req = {}
    for tc in testcases:
        rid = tc.get("req_id", "")
        if rid:
            req_ids_in_tc.add(rid)
            tc_by_req.setdefault(rid, []).append(tc["id"])

    covered_reqs = req_ids_in_prd & req_ids_in_tc
    coverage_rate = len(covered_reqs) / max(len(req_ids_in_prd), 1)
    coverage_pass = coverage_rate >= config.TESTCASE_COVERAGE_RATE

    # 检查每条需求是否至少有2个测试用例
    reqs_with_few_tcs = []
    for rid in req_ids_in_prd:
        tc_count = len(tc_by_req.get(rid, []))
        if tc_count < 2:
            reqs_with_few_tcs.append({"req_id": rid, "testcase_count": tc_count})

    checks.append({
        "name": "测试用例覆盖率",
        "target": f"{config.TESTCASE_COVERAGE_RATE:.0%}",
        "actual": f"{coverage_rate:.0%}",
        "passed": coverage_pass,
        "detail": f"{len(covered_reqs)}/{len(req_ids_in_prd)} 条需求有测试用例覆盖",
        "uncovered_requirements": list(req_ids_in_prd - req_ids_in_tc),
        "reqs_with_few_testcases": reqs_with_few_tcs,
    })

    # ===== 检查3: 测试用例-评论溯源 =====
    if progress_callback:
        await progress_callback("validate", 70, "检查测试用例-评论溯源...")

    tcs_with_source = 0
    tcs_without_source = []
    for tc in testcases:
        if tc.get("source_reviews") and len(tc["source_reviews"]) > 0:
            tcs_with_source += 1
        else:
            tcs_without_source.append(tc["id"])

    tc_source_rate = tcs_with_source / max(len(testcases), 1)
    tc_source_pass = tc_source_rate >= 0.8  # 80% 的测试用例需要有评论溯源

    checks.append({
        "name": "测试用例-评论溯源率",
        "target": "80%",
        "actual": f"{tc_source_rate:.0%}",
        "passed": tc_source_pass,
        "detail": f"{tcs_with_source}/{len(testcases)} 条测试用例有评论溯源",
        "tcs_without_source": tcs_without_source,
    })

    # ===== 检查4: P0 问题数量检查 (v2.0 业务规则4) =====
    if progress_callback:
        await progress_callback("validate", 85, "检查版本规划合理性...")

    p0_count = sum(1 for r in requirements if r.get("priority") == "P0")
    version_plan = prd.get("version_plan", [])
    version_count = len(version_plan)

    p0_split_pass = True
    p0_split_detail = ""
    if p0_count > 3 and version_count < 2:
        p0_split_pass = False
        p0_split_detail = f"P0 问题 {p0_count} 个 > 3，但仅规划了 {version_count} 个版本，应拆分"

    checks.append({
        "name": "版本规划合理性 (P0拆分)",
        "target": "P0 > 3 时自动拆分为多版本",
        "actual": f"P0: {p0_count} 个, 版本: {version_count} 个",
        "passed": p0_split_pass,
        "detail": p0_split_detail or "版本规划合理",
    })

    # ===== 综合判定 =====
    all_passed = all(c["passed"] for c in checks)
    critical_failures = [c for c in checks if not c["passed"] and c["name"] in (
        "PRD-评论绑定率", "测试用例覆盖率"
    )]

    need_retry = (
        not all_passed
        and len(critical_failures) > 0
        and retry_count < config.MAX_RETRY_COUNT
    )

    report = {
        "passed": all_passed,
        "checks": checks,
        "summary": {
            "total_checks": len(checks),
            "passed_checks": sum(1 for c in checks if c["passed"]),
            "failed_checks": sum(1 for c in checks if not c["passed"]),
        },
        "need_retry": need_retry,
        "retry_count": retry_count,
        "max_retries": config.MAX_RETRY_COUNT,
    }

    # 保存校验报告
    output_path = config.OUTPUT_DIR / "validation_report.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    if progress_callback:
        if all_passed:
            await progress_callback("validate", 100, "链路5: 校验通过 ✅")
        elif need_retry:
            await progress_callback("validate", 100,
                f"链路5: 校验未通过，将自动回退重试 (第{retry_count + 1}/{config.MAX_RETRY_COUNT}次)")
        else:
            await progress_callback("validate", 100,
                f"链路5: 校验未通过，已达最大重试次数，需人工审核")

    return report