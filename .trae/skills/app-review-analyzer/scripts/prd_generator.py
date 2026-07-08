"""
链路4: PRD 生成 — LLM增强 + 规则模板降级

支持双模式:
  - LLM 模式: 调用 OpenAI 兼容 API 生成结构化 PRD
  - 模板模式: 基于确定性规则自动生成 (无需 API Key)

用法:
    from scripts.prd_generator import generate_prd
    prd = await generate_prd(analysis_report, llm_config=None)
"""
import json
import os
from typing import Optional, Callable


# ═══════════════════════════════════════════════════════════════
# 规则模板模式 (确定性降级)
# ═══════════════════════════════════════════════════════════════

def _build_requirements_with_template(problems: list[dict]) -> list[dict]:
    """基于规则模板从问题列表生成 PRD 需求"""
    requirements = []
    req_id = 0
    version_plan = []

    for problem in problems[:8]:  # 最多8个
        req_id += 1
        severity = problem["severity"]
        issue_type = problem.get("issue_type", "")

        # 优先级分配
        if severity > 0.5:
            priority = "P0"
        elif severity > 0.3:
            priority = "P1"
        elif severity > 0.1:
            priority = "P2"
        else:
            priority = "P3"

        # 类别分配
        if issue_type in ("content_issue", "subscription_issue", "pricing_complaint"):
            category = "fix"
        elif issue_type in ("feature_request", "video_guide_request"):
            category = "feature"
        else:
            category = "optimization"

        # 来源评论绑定
        source_reviews = [{
            "review_id": sr["review_id"],
            "author": sr["author"],
            "rating": sr["rating"],
            "content_summary": (sr.get("content", "") or "")[:150],
        } for sr in problem.get("source_reviews", [])[:3]]

        # 验收标准
        acceptance_criteria = _generate_acceptance_criteria(issue_type, problem)

        requirements.append({
            "id": f"REQ-{req_id:03d}",
            "title": problem["title"],
            "category": category,
            "priority": priority,
            "description": f"{problem['description']} "
                           f"(影响 {problem['percentage']}% 用户，"
                           f"共 {problem['count']} 条反馈，均分 {problem['avg_rating']})",
            "source_reviews": source_reviews,
            "acceptance_criteria": acceptance_criteria,
            "expected_impact": f"解决后可提升用户满意度，预计影响 {problem['count']} 位活跃用户",
        })

    return requirements


def _generate_acceptance_criteria(issue_type: str, problem: dict) -> list[str]:
    """根据问题类型生成验收标准"""
    templates = {
        "pricing_complaint": [
            "用户在App内可清晰查看所有付费项目的价格和内容",
            "免费功能占比 ≥ 70%，核心锻炼计划免费可用",
            "付费提示在首次触发时明确展示，不反复弹窗",
        ],
        "content_issue": [
            "App 在主流设备上启动后 3 秒内进入可用状态",
            "核心锻炼内容在弱网环境 (3G) 下 10 秒内加载完成",
            "连续使用 30 分钟无崩溃、无闪退",
        ],
        "feature_request": [
            "新增功能入口在主界面清晰可见，层级 ≤ 2 层",
            "功能操作流程完整闭环，无死胡同或错误状态",
            "新功能对老用户有首次引导提示",
        ],
        "language_issue": [
            "App 内所有文本支持中英文切换，且翻译准确率 ≥ 95%",
            "语言切换后即时生效，无需重启 App",
        ],
        "ux_issue": [
            "核心操作路径缩短 ≥ 30%",
            "页面加载耗时降低 ≥ 20%",
            "关键功能入口在首屏可见",
        ],
        "video_guide_request": [
            "每个核心锻炼动作配有视频示范",
            "视频支持 0.5x/1x/2x 播放速度和循环播放",
        ],
        "subscription_issue": [
            "用户可在 App 内一键查看和管理订阅状态",
            "取消订阅路径 ≤ 3 步操作",
            "续费前 24 小时发送明确提醒通知",
        ],
    }
    default = [
        "用户体验指标 (NPS) 提升 ≥ 10%",
        "相关负面评论数量下降 ≥ 50%",
        "相关功能使用率提升 ≥ 20%",
    ]
    return templates.get(issue_type, default)


def _build_version_plan(requirements: list[dict]) -> list[dict]:
    """自动版本拆分: P0 > 3 时拆多版本"""
    p0 = [r for r in requirements if r["priority"] == "P0"]
    p1 = [r for r in requirements if r["priority"] == "P1"]
    p2 = [r for r in requirements if r["priority"] == "P2"]

    plans = []
    all_p0_ids = [r["id"] for r in p0]

    if len(p0) <= 3:
        # 单版本: P0+P1 → v1.0
        plans.append({
            "version": "v1.0",
            "timeline": "下一版本 (2-4 周)",
            "description": "紧急修复 + 核心功能",
            "requirements": all_p0_ids + [r["id"] for r in p1],
            "focus": "解决用户最紧急的反馈，提升基础体验",
        })
    else:
        # 多版本拆分
        for i in range(0, len(p0), 3):
            chunk = p0[i:i + 3]
            ver_num = len(plans) + 1
            plans.append({
                "version": f"v{ver_num}.0",
                "timeline": f"第 {ver_num} 阶段 ({ver_num * 2}-{ver_num * 2 + 2} 周)",
                "description": chunk[0]["title"] if chunk else "P0 紧急修复",
                "requirements": [r["id"] for r in chunk],
                "focus": "解决高危用户反馈",
            })

    # 非 P0 放最后
    non_p0_ids = [r["id"] for r in p1 + p2 if r["id"] not in all_p0_ids]
    if non_p0_ids:
        last_ver = len(plans)
        plans.append({
            "version": f"v{last_ver + 1}.0",
            "timeline": "后续迭代 (按需规划)",
            "description": "体验优化与功能增强",
            "requirements": non_p0_ids,
            "focus": "持续改善用户体验",
        })

    return plans


# ═══════════════════════════════════════════════════════════════
# LLM 模式
# ═══════════════════════════════════════════════════════════════

async def _build_with_llm(problems: list[dict], summary: dict,
                          llm_config: dict) -> list[dict]:
    """调用 LLM API 生成 PRD"""
    import httpx

    system_prompt = """You are a senior product manager. Based on the App Store review analysis below, generate a PRD.

CONSTRAINTS:
1. ONLY use the provided review data — do NOT fabricate anything.
2. Each requirement MUST include 'source_reviews' with exact review_id and content_summary from the data.
3. Minimum 2 source reviews per requirement.
4. Priority logic: severity>0.5 → P0, 0.3-0.5 → P1, 0.1-0.3 → P2, <0.1 → P3.
5. Return ONLY valid JSON (no markdown code blocks).

OUTPUT FORMAT:
{"requirements": [{"id": "REQ-001", "title": "...", "category": "fix|feature|optimization",
"priority": "P0|P1|P2|P3", "description": "...",
"source_reviews": [{"review_id":"...","content_summary":"..."}],
"acceptance_criteria": ["..."], "expected_impact": "..."}]}"""

    user_prompt = json.dumps({
        "app_summary": summary,
        "problems": problems,
    }, ensure_ascii=False, indent=2)

    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            llm_config["api_url"],
            headers={
                "Authorization": f"Bearer {llm_config['api_key']}",
                "Content-Type": "application/json",
            },
            json={
                "model": llm_config.get("model", "gpt-4o-mini"),
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.3,
                "max_tokens": 4096,
            },
        )
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        # 清洗 JSON (去掉可能的 markdown 包裹)
        content = content.strip()
        if content.startswith("```"):
            content = content.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        result = json.loads(content)
        return result.get("requirements", [])


# ═══════════════════════════════════════════════════════════════
# 主入口
# ═══════════════════════════════════════════════════════════════

async def generate_prd(
    analysis: dict,
    progress: Optional[Callable] = None,
) -> dict:
    """生成 PRD (自动选择 LLM 或模板模式)

    Args:
        analysis: 链路3 的分析报告 {"summary":{...}, "problems":[...]}
        progress: 进度回调

    Returns:
        {"prd_title": "...", "overview": "...", "requirements": [...], "version_plan": [...]}
    """
    problems = analysis.get("problems", [])
    summary = analysis.get("summary", {})

    # 判断 LLM 是否可用
    llm_api_key = os.getenv("LLM_API_KEY", "")
    llm_configured = bool(llm_api_key and llm_api_key != "your-api-key-here")

    if llm_configured:
        if progress: await progress(30, "LLM 模式: 生成 PRD...")
        llm_config = {
            "api_url": os.getenv("LLM_API_URL", "https://api.openai.com/v1/chat/completions"),
            "api_key": llm_api_key,
            "model": os.getenv("LLM_MODEL", "gpt-4o-mini"),
        }
        try:
            requirements = await _build_with_llm(problems, summary, llm_config)
        except Exception as e:
            print(f"[PRD] LLM failed: {e}, fallback to template")
            requirements = _build_requirements_with_template(problems)
    else:
        if progress: await progress(30, "模板模式: 生成 PRD...")
        requirements = _build_requirements_with_template(problems)

    version_plan = _build_version_plan(requirements)

    app_name = summary.get("metadata", {}).get("app_name", "目标应用") if summary.get("metadata") else "目标应用"
    severe_count = summary.get("severe_problems", 0)

    return {
        "prd_title": f"[{app_name}] 产品优化需求文档",
        "overview": (
            f"基于 {summary.get('total_reviews', 0)} 条真实用户评论的分析结果，"
            f"识别出 {len(problems)} 个关键问题领域，"
            f"其中 {severe_count} 个问题被评为高严重度。"
            f"本文档为版本迭代提供数据驱动的优先级规划。"
        ),
        "requirements": requirements,
        "version_plan": version_plan,
        "risks": [
            "部分评论时间较早，可能不反映最新版本的问题",
            "评论数据仅代表有反馈意愿的用户群体",
            "功能建议需结合产品战略和开发成本综合评估",
        ],
    }


# ═══════════════════════════════════════════════════════════════
# CLI 自测
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import asyncio

    sample_analysis = {
        "summary": {"total_reviews": 40, "average_rating": 3.8, "severe_problems": 2,
                     "metadata": {"app_name": "Workout For Women"}},
        "problems": [
            {"issue_type": "pricing_complaint", "title": "付费问题", "description": "价格过高",
             "count": 12, "percentage": 30.0, "avg_rating": 1.5, "severity": 0.72,
             "source_reviews": [{"review_id": "r1", "author": "A", "rating": 1,
                                  "content": "太贵了不值得"}]},
            {"issue_type": "feature_request", "title": "功能建议", "description": "缺少视频",
             "count": 8, "percentage": 20.0, "avg_rating": 2.8, "severity": 0.35,
             "source_reviews": [{"review_id": "r2", "author": "B", "rating": 3,
                                  "content": "希望增加视频教程"}]},
        ],
    }

    async def main():
        prd = await generate_prd(sample_analysis)
        print("=== PRD Generator 自测 ===\n")
        print(f"标题: {prd['prd_title']}")
        print(f"概述: {prd['overview'][:100]}...")
        print(f"需求数: {len(prd['requirements'])}")
        for req in prd["requirements"]:
            print(f"  [{req['priority']}] {req['title']} ({req['category']}) "
                  f"— {len(req['source_reviews'])} 条来源")
        print(f"\n版本计划:")
        for vp in prd["version_plan"]:
            print(f"  {vp['version']}: {vp['description']} ({len(vp['requirements'])} 需求)")

    asyncio.run(main())