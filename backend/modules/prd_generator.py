"""PRD 生成模块

基于分析结果生成产品需求文档。
每个需求必须可追溯到具体用户评论。

防幻觉策略：
1. 所有需求基于分析报告中的真实数据
2. 每个需求附带来源评论引用
3. LLM 不可用时使用规则模板降级
"""
import json
from pathlib import Path

from backend.config import config
from backend.utils.llm_client import LLMClient


async def generate_prd(analysis_report: dict, progress_callback=None) -> dict:
    """生成产品需求文档"""
    if progress_callback:
        await progress_callback("prd", 10, "正在生成产品需求文档...")

    llm = LLMClient()

    # 提取问题列表
    problems = analysis_report.get("problems", [])
    summary = analysis_report.get("summary", {})

    if progress_callback:
        await progress_callback("prd", 30, f"分析 {len(problems)} 个问题，生成需求...")

    # 构建 PRD
    if llm.configured:
        prd = await _generate_with_llm(llm, problems, summary, progress_callback)
    else:
        prd = await _generate_with_template(problems, summary, progress_callback)

    # 保存 PRD
    output_path = config.OUTPUT_DIR / "prd.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(prd, f, ensure_ascii=False, indent=2)

    # 同时生成 Markdown 版本
    md_path = config.OUTPUT_DIR / "prd.md"
    _generate_prd_markdown(prd, md_path)

    if progress_callback:
        await progress_callback("prd", 100, "PRD 生成阶段完成")

    return prd


async def _generate_with_llm(
    llm: LLMClient, problems: list[dict], summary: dict, progress_callback
) -> dict:
    """使用 LLM 生成 PRD"""
    if progress_callback:
        await progress_callback("prd", 50, "正在调用 LLM 生成 PRD...")

    system_prompt = """你是一位资深产品经理。请基于用户评论分析数据，生成一份产品需求文档 (PRD)。

严格要求：
1. 每个需求必须附带至少 2 条来源评论的引用（review_id 和内容摘要）
2. 仅基于提供的评论数据生成需求，不得编造
3. 需求优先级基于评论中反映的严重程度和频次
4. 如果需求过多，拆分为多版本发布计划
5. 输出 JSON 格式

JSON 输出结构：
{
  "prd_title": "产品需求文档标题",
  "version": "版本号",
  "overview": "版本概述",
  "requirements": [
    {
      "id": "REQ-001",
      "title": "需求标题",
      "description": "需求详细描述",
      "priority": "P0/P1/P2/P3",
      "category": "功能/优化/修复",
      "source_reviews": [
        {"review_id": "xxx", "author": "xxx", "content_summary": "xxx"}
      ],
      "acceptance_criteria": ["验收标准1", "验收标准2"],
      "expected_impact": "预期效果"
    }
  ],
  "version_plan": [
    {"version": "V1.0", "requirements": ["REQ-001"], "timeline": "说明"}
  ],
  "risks": ["风险1", "风险2"]
}"""

    # 构建用户 prompt - 包含分析数据
    problems_data = []
    for p in problems[:8]:  # 限制数量避免 token 超限
        problems_data.append({
            "issue_type": p["issue_type"],
            "title": p["title"],
            "description": p["description"],
            "count": p["count"],
            "severity": p["severity"],
            "source_reviews": [
                {"review_id": r["review_id"], "author": r["author"],
                 "rating": r["rating"], "content": r["content"][:200]}
                for r in p.get("source_reviews", [])[:3]
            ],
        })

    user_prompt = json.dumps({
        "app_name": summary.get("app_name", ""),
        "current_version": summary.get("current_version", ""),
        "total_reviews_analyzed": summary.get("total_reviews", 0),
        "average_rating": summary.get("average_rating", 0),
        "problems": problems_data,
    }, ensure_ascii=False, indent=2)

    try:
        response = await llm.chat(system_prompt, user_prompt)
        # 尝试解析 JSON
        json_start = response.find("{")
        json_end = response.rfind("}") + 1
        if json_start >= 0 and json_end > json_start:
            return json.loads(response[json_start:json_end])
    except (json.JSONDecodeError, Exception) as e:
        print(f"[PRD] LLM 解析失败: {e}，使用模板降级")

    return await _generate_with_template(problems, summary, progress_callback)


async def _generate_with_template(problems: list[dict], summary: dict, progress_callback) -> dict:
    """使用规则模板生成 PRD（LLM 不可用时的降级方案）"""
    if progress_callback:
        await progress_callback("prd", 50, "使用规则模板生成 PRD...")

    requirements = []
    for i, p in enumerate(problems[:8]):
        priority = "P0" if p["severity"] > 0.5 else ("P1" if p["severity"] > 0.3 else "P2")
        category = "修复" if p["issue_type"] in ("content_issue", "subscription_issue") else \
                   "功能" if p["issue_type"] in ("feature_request", "video_guide_request") else "优化"

        source_reviews = [
            {
                "review_id": r["review_id"],
                "author": r["author"],
                "content_summary": r["content"][:150],
            }
            for r in p.get("source_reviews", [])[:3]
        ]

        requirements.append({
            "id": f"REQ-{i+1:03d}",
            "title": p["title"],
            "description": p["description"],
            "priority": priority,
            "category": category,
            "source_reviews": source_reviews,
            "acceptance_criteria": [
                f"验证 {p['title']} 相关问题是否已解决",
                f"相关评论中反馈的问题不再出现",
            ],
            "expected_impact": f"预计影响 {p['count']} 位用户（占比 {p['percentage']}%）",
        })

    # 版本规划
    v1_reqs = [r["id"] for r in requirements if r["priority"] in ("P0", "P1")]
    v2_reqs = [r["id"] for r in requirements if r["priority"] == "P2"]

    return {
        "prd_title": f"{summary.get('app_name', 'App')} 产品需求文档",
        "version": "V1.0",
        "overview": f"基于 {summary.get('total_reviews', 0)} 条用户评论分析生成。"
                    f"当前评分 {summary.get('average_rating', 0)}。"
                    f"共识别 {len(problems)} 个问题领域，生成 {len(requirements)} 条需求。",
        "requirements": requirements,
        "version_plan": [
            {"version": "V1.0", "requirements": v1_reqs, "timeline": "下一版本优先发布"},
            {"version": "V1.1", "requirements": v2_reqs, "timeline": "后续版本迭代"},
        ],
        "risks": [
            "数据来源有限：仅基于 RSS Feed 获取的评论，可能未覆盖全部用户反馈",
            "美国商店 RSS 数据为空，部分分析基于中国商店评论",
            "LLM 未配置，当前 PRD 基于规则模板生成，建议配置 LLM API 获取更深入分析",
        ],
        "data_notes": {
            "llm_used": False,
            "generation_method": "rule_template",
            "note": "当前使用规则模板生成。配置 LLM_API_KEY 后可获得更精准的 AI 分析。",
        },
    }


def _generate_prd_markdown(prd: dict, output_path: Path):
    """生成 PRD Markdown 文件"""
    lines = [
        f"# {prd.get('prd_title', '产品需求文档')}",
        "",
        f"## 版本概述",
        f"版本: {prd.get('version', 'V1.0')}",
        "",
        prd.get("overview", ""),
        "",
        "## 需求列表",
        "",
    ]

    for req in prd.get("requirements", []):
        lines.extend([
            f"### {req['id']} - {req['title']}",
            f"**优先级**: {req['priority']} | **类别**: {req.get('category', '')}",
            "",
            f"**描述**: {req['description']}",
            "",
            "**来源评论**:",
        ])
        for sr in req.get("source_reviews", []):
            lines.append(f"- [{sr['review_id']}] {sr.get('author', '')}: {sr.get('content_summary', '')}")
        lines.extend([
            "",
            "**验收标准**:",
        ])
        for ac in req.get("acceptance_criteria", []):
            lines.append(f"- {ac}")
        lines.extend([
            "",
            f"**预期效果**: {req.get('expected_impact', '')}",
            "",
            "---",
            "",
        ])

    lines.extend([
        "## 版本发布计划",
        "",
    ])
    for vp in prd.get("version_plan", []):
        lines.append(f"### {vp['version']}")
        lines.append(f"- 需求: {', '.join(vp.get('requirements', []))}")
        lines.append(f"- 时间线: {vp.get('timeline', '')}")
        lines.append("")

    lines.extend([
        "## 风险与注意事项",
        "",
    ])
    for risk in prd.get("risks", []):
        lines.append(f"- {risk}")

    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))