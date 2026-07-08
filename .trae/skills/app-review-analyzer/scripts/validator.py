"""
链路5: 反思与溯源校验 — 质量把关 + 自动回退

校验 PRD/测试用例的可追溯性:
  - PRD-评论绑定率 ≥ 100%
  - 测试用例覆盖率 ≥ 90%
  - 每条需求至少 2 个测试用例
  - P0 > 3 自动拆多版本

不通过时返回 need_retry=True，主流程回退链路4重新生成。

用法:
    from scripts.validator import validate
    report = validate(prd, testcases)
"""
from typing import Optional, Callable


# ═══════════════════════════════════════════════════════════════
# 校验器
# ═══════════════════════════════════════════════════════════════

async def validate(
    prd: dict,
    testcases: list[dict],
    progress: Optional[Callable] = None,
    retry_count: int = 0,
    max_retries: int = 2,
) -> dict:
    """链路5: 执行全部校验

    Args:
        prd: PRD 文档 {"requirements": [...]}
        testcases: 测试用例列表
        progress: 进度回调
        retry_count: 当前重试次数
        max_retries: 最大重试次数

    Returns:
        {"passed": bool, "checks": [...], "need_retry": bool, "retry_count": int}
    """
    checks = []
    requirements = prd.get("requirements", [])

    if progress: await progress(20, f"链路5: 校验第 {retry_count + 1} 次...")

    # ── 检查1: PRD-评论绑定率 ──
    if progress: await progress(30, "检查 PRD-评论绑定率...")
    total_reqs = len(requirements)
    bound_reqs = [r for r in requirements if r.get("source_reviews") and len(r["source_reviews"]) >= 2]
    binding_rate = len(bound_reqs) / max(total_reqs, 1)
    checks.append({
        "name": "PRD-评论绑定率",
        "target": "100% (≥2条来源/需求)",
        "actual": f"{binding_rate:.0%} ({len(bound_reqs)}/{total_reqs})",
        "passed": binding_rate >= 1.0,
        "details": {
            "total_requirements": total_reqs,
            "bound_requirements": len(bound_reqs),
            "unbound": [r["id"] for r in requirements if r not in bound_reqs],
        },
    })

    # ── 检查2: 测试用例覆盖率 ──
    if progress: await progress(50, "检查测试用例覆盖率...")
    req_ids = {r["id"] for r in requirements}
    tc_req_ids = {tc["req_id"] for tc in testcases}
    missed_reqs = req_ids - tc_req_ids
    coverage_rate = len(req_ids & tc_req_ids) / max(len(req_ids), 1)
    checks.append({
        "name": "测试用例覆盖率",
        "target": "≥ 90%",
        "actual": f"{coverage_rate:.0%} ({len(req_ids & tc_req_ids)}/{len(req_ids)})",
        "passed": coverage_rate >= 0.9,
        "details": {
            "covered": list(req_ids & tc_req_ids),
            "missed": list(missed_reqs),
        },
    })

    # ── 检查3: 每条需求 ≥ 2 测试用例 ──
    if progress: await progress(70, "检查测试用例数量...")
    tc_count_by_req = {}
    for tc in testcases:
        tc_count_by_req.setdefault(tc["req_id"], []).append(tc["id"])
    low_tc_reqs = [rid for rid in req_ids if len(tc_count_by_req.get(rid, [])) < 2]
    checks.append({
        "name": "每需求最少2个测试用例",
        "target": "≥ 2",
        "actual": f"{len(req_ids) - len(low_tc_reqs)}/{len(req_ids)} 满足",
        "passed": len(low_tc_reqs) == 0,
        "details": {"insufficient": [
            {"req_id": rid, "count": len(tc_count_by_req.get(rid, []))}
            for rid in low_tc_reqs
        ]},
    })

    # ── 检查4: P0 拆分 ──
    if progress: await progress(85, "检查版本规划...")
    p0_count = sum(1 for r in requirements if r.get("priority") == "P0")
    version_count = len(prd.get("version_plan", []))
    p0_titles = [r["title"] for r in requirements if r.get("priority") == "P0"]
    p0_pass = True
    p0_message = "合理"
    if p0_count > 3 and version_count < 2:
        p0_pass = False
        p0_message = f"P0 问题 {p0_count} 个 > 3，但仅规划 {version_count} 个版本，应拆分"
    checks.append({
        "name": "版本规划合理性 (P0 ≤ 3/版本)",
        "target": "P0 > 3 时 ≥ 2 个版本",
        "actual": f"P0: {p0_count} 个, 版本: {version_count} 个",
        "passed": p0_pass,
        "details": {"p0_problems": p0_titles, "version_count": version_count},
    })

    # ── 综合判定 ──
    all_passed = all(c["passed"] for c in checks)
    critical_fail = any(not c["passed"] for c in checks if c["name"] in (
        "PRD-评论绑定率", "测试用例覆盖率"
    ))
    need_retry = not all_passed and critical_fail and retry_count < max_retries

    if progress:
        if all_passed:
            await progress(100, "链路5: 校验通过 ✅")
        elif need_retry:
            await progress(100, f"链路5: 未通过，回退重试 ({retry_count + 1}/{max_retries})")
        else:
            await progress(100, f"链路5: 未通过，已超最大重试次数")

    return {
        "passed": all_passed,
        "checks": checks,
        "summary": {
            "total_checks": len(checks),
            "passed_checks": sum(1 for c in checks if c["passed"]),
            "failed_checks": sum(1 for c in checks if not c["passed"]),
        },
        "need_retry": need_retry,
        "retry_count": retry_count,
        "max_retries": max_retries,
    }


# ═══════════════════════════════════════════════════════════════
# CLI 自测
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import asyncio

    # 构造通过的数据
    good_prd = {
        "requirements": [
            {"id": "REQ-001", "title": "付费问题", "priority": "P0",
             "source_reviews": [{"review_id": "r1"}, {"review_id": "r2"}]},
            {"id": "REQ-002", "title": "闪退修复", "priority": "P0",
             "source_reviews": [{"review_id": "r3"}, {"review_id": "r4"}]},
        ],
        "version_plan": [{"version": "v1.0"}],
    }
    good_tcs = [
        {"id": "TC-001", "req_id": "REQ-001", "title": "测试1"},
        {"id": "TC-002", "req_id": "REQ-001", "title": "测试2"},
        {"id": "TC-003", "req_id": "REQ-002", "title": "测试3"},
        {"id": "TC-004", "req_id": "REQ-002", "title": "测试4"},
    ]

    async def main():
        print("=== Validator 自测 ===\n")

        print("--- 场景1: 全部通过 ---")
        r = await validate(good_prd, good_tcs)
        print(f"  通过: {r['passed']}, 检查项: {len(r['checks'])}")
        for c in r["checks"]:
            print(f"    {'✓' if c['passed'] else '✗'} {c['name']}: {c['actual']}")

        print("\n--- 场景2: 绑定率不足 ---")
        bad_prd = {
            "requirements": [
                {"id": "REQ-001", "title": "问题", "priority": "P0",
                 "source_reviews": [{"review_id": "r1"}]},  # 只有1条
            ],
            "version_plan": [{"version": "v1.0"}],
        }
        bad_tcs = [
            {"id": "TC-001", "req_id": "REQ-001", "title": "测试1"},
            {"id": "TC-002", "req_id": "REQ-001", "title": "测试2"},
        ]
        r2 = await validate(bad_prd, bad_tcs)
        print(f"  通过: {r2['passed']}, 需重试: {r2['need_retry']}")

    asyncio.run(main())