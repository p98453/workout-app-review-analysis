"""测试用例生成模块

基于 PRD 生成可执行的测试用例。
每个测试用例必须可追溯到对应的 PRD 需求和来源评论。
"""
import json
from pathlib import Path

from backend.config import config
from backend.utils.llm_client import LLMClient


async def generate_testcases(prd: dict, progress_callback=None) -> list[dict]:
    """基于 PRD 生成测试用例"""
    if progress_callback:
        await progress_callback("testcase", 10, "正在生成测试用例...")

    llm = LLMClient()
    requirements = prd.get("requirements", [])

    if progress_callback:
        await progress_callback("testcase", 30, f"为 {len(requirements)} 条需求生成测试用例...")

    if llm.configured:
        testcases = await _generate_with_llm(llm, requirements, progress_callback)
    else:
        testcases = _generate_with_template(requirements, progress_callback)

    # 保存测试用例
    output_path = config.OUTPUT_DIR / "test_cases.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(testcases, f, ensure_ascii=False, indent=2)

    # 生成 Markdown
    md_path = config.OUTPUT_DIR / "test_cases.md"
    _generate_testcase_markdown(testcases, md_path)

    if progress_callback:
        await progress_callback("testcase", 100, "测试用例生成阶段完成")

    return testcases


async def _generate_with_llm(
    llm: LLMClient, requirements: list[dict], progress_callback
) -> list[dict]:
    """使用 LLM 生成测试用例"""
    if progress_callback:
        await progress_callback("testcase", 50, "正在调用 LLM 生成测试用例...")

    system_prompt = """你是一位资深 QA 工程师。请基于产品需求文档生成测试用例。

严格要求：
1. 每个测试用例必须关联对应的 PRD 需求编号
2. 每个测试用例必须包含来源评论引用
3. 测试用例应覆盖正向场景和异常场景
4. 输出 JSON 数组格式

JSON 输出结构：
[
  {
    "id": "TC-001",
    "req_id": "REQ-001",
    "title": "测试用例标题",
    "precondition": "前置条件",
    "steps": ["步骤1", "步骤2"],
    "expected_result": "预期结果",
    "priority": "P0/P1/P2",
    "source_reviews": [{"review_id": "xxx", "content": "xxx"}]
  }
]"""

    user_prompt = json.dumps({
        "requirements": [
            {
                "id": r["id"],
                "title": r["title"],
                "description": r["description"],
                "acceptance_criteria": r.get("acceptance_criteria", []),
                "source_reviews": r.get("source_reviews", []),
            }
            for r in requirements[:5]
        ],
    }, ensure_ascii=False, indent=2)

    try:
        response = await llm.chat(system_prompt, user_prompt)
        json_start = response.find("[")
        json_end = response.rfind("]") + 1
        if json_start >= 0 and json_end > json_start:
            return json.loads(response[json_start:json_end])
    except (json.JSONDecodeError, Exception) as e:
        print(f"[TestCase] LLM 解析失败: {e}，使用模板降级")

    return _generate_with_template(requirements, progress_callback)


def _generate_with_template(requirements: list[dict], progress_callback) -> list[dict]:
    """使用规则模板生成测试用例"""
    testcases = []
    tc_id = 1

    for req in requirements[:8]:
        # 为每个需求生成 2-3 个测试用例
        req_id = req["id"]
        title = req["title"]
        source_reviews = req.get("source_reviews", [])

        # 正向测试用例
        testcases.append({
            "id": f"TC-{tc_id:03d}",
            "req_id": req_id,
            "title": f"验证 {title} - 正向场景",
            "precondition": f"App 已安装并登录，相关功能可用",
            "steps": [
                f"1. 进入与「{title}」相关的功能页面",
                f"2. 执行核心操作流程",
                f"3. 观察功能表现和用户体验",
            ],
            "expected_result": f"功能正常运行，用户反馈的问题已解决",
            "priority": req.get("priority", "P1"),
            "source_reviews": [
                {"review_id": r.get("review_id", ""), "content": r.get("content_summary", "")[:150]}
                for r in source_reviews[:2]
            ],
        })
        tc_id += 1

        # 边界/异常测试用例
        testcases.append({
            "id": f"TC-{tc_id:03d}",
            "req_id": req_id,
            "title": f"验证 {title} - 异常场景",
            "precondition": f"模拟异常条件（网络中断/数据异常/权限不足）",
            "steps": [
                f"1. 设置异常条件",
                f"2. 尝试使用相关功能",
                f"3. 检查错误处理和用户提示",
            ],
            "expected_result": f"系统给出清晰的错误提示，不会崩溃或丢失数据",
            "priority": req.get("priority", "P1"),
            "source_reviews": [
                {"review_id": r.get("review_id", ""), "content": r.get("content_summary", "")[:150]}
                for r in source_reviews[:1]
            ],
        })
        tc_id += 1

    return testcases


def _generate_testcase_markdown(testcases: list[dict], output_path: Path):
    """生成测试用例 Markdown 文件"""
    lines = [
        "# 测试用例文档",
        "",
        f"共 {len(testcases)} 条测试用例",
        "",
        "---",
        "",
    ]

    for tc in testcases:
        lines.extend([
            f"## {tc['id']} - {tc['title']}",
            f"**关联需求**: {tc['req_id']} | **优先级**: {tc['priority']}",
            "",
            f"**前置条件**: {tc['precondition']}",
            "",
            "**测试步骤**:",
        ])
        for step in tc.get("steps", []):
            lines.append(f"- {step}")
        lines.extend([
            "",
            f"**预期结果**: {tc['expected_result']}",
            "",
            "**来源评论**:",
        ])
        for sr in tc.get("source_reviews", []):
            lines.append(f"- [{sr['review_id']}] {sr['content']}")
        lines.extend(["", "---", ""])

    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))