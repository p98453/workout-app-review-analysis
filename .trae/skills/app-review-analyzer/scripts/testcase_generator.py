"""
链路4: 测试用例生成 — LLM增强 + 规则模板降级

基于 PRD 需求生成可追溯的测试用例。
每条用例关联 req_id + source_reviews。

用法:
    from scripts.testcase_generator import generate_testcases
    tcs = await generate_testcases(prd, llm_config=None)
"""
import json
import os
from typing import Optional, Callable


# ═══════════════════════════════════════════════════════════════
# 规则模板模式
# ═══════════════════════════════════════════════════════════════

_TC_TEMPLATES = {
    "fix": [
        {
            "title": "验证{req_title}的修复效果",
            "precondition": "App 已更新至修复版本",
            "test_steps": [
                "Given 用户已登录并打开 App",
                "When 执行{req_title}相关操作",
                "Then 操作正常完成，无错误提示",
                "And 相关指标恢复正常",
            ],
            "expected_result": "问题已被修复，用户可正常使用",
        },
        {
            "title": "{req_title}的边界条件验证",
            "precondition": "准备多组测试数据覆盖边界场景",
            "test_steps": [
                "Given 用户处于各种边界场景",
                "When 触发{req_title}相关功能",
                "Then 系统给出友好提示而非崩溃",
                "And 异常场景被正确处理",
            ],
            "expected_result": "所有边界场景均有合理处理，无崩溃",
        },
    ],
    "feature": [
        {
            "title": "验证{req_title}的基本流程",
            "precondition": "用户已登录，功能入口已上线",
            "test_steps": [
                "Given 用户在 App 主界面",
                "When 找到并点击{req_title}入口",
                "Then 功能界面正常展示",
                "And 核心操作流程可完整走通",
            ],
            "expected_result": "新功能可正常使用，操作流程无阻断",
        },
        {
            "title": "{req_title}的用户引导验证",
            "precondition": "使用首次接触该功能的新账号",
            "test_steps": [
                "Given 用户首次进入{req_title}功能",
                "When 页面加载完成",
                "Then 显示引导提示或教程",
                "And 用户可以跳过引导",
            ],
            "expected_result": "新用户可快速理解并使用该功能",
        },
    ],
    "optimization": [
        {
            "title": "验证{req_title}的体验优化效果",
            "precondition": "使用优化前后的版本做 A/B 对比",
            "test_steps": [
                "Given 用户在优化后的页面",
                "When 完成{req_title}相关操作",
                "Then 操作耗时缩短，流程更短",
                "And 用户满意度指标提升",
            ],
            "expected_result": "体验指标有可量化的提升",
        },
        {
            "title": "{req_title}在多种设备上的表现",
            "precondition": "准备 ≥ 3 种不同屏幕尺寸的设备",
            "test_steps": [
                "Given 用户在不同分辨率设备上",
                "When 使用{req_title}相关功能",
                "Then 界面布局正常，无错位或遮挡",
                "And 交互体验在各设备保持一致",
            ],
            "expected_result": "多设备兼容性良好",
        },
    ],
}

_FALLBACK_TC = [
    {
        "title": "验证{req_title}功能正确性",
        "precondition": "App 已安装并登录",
        "test_steps": [
            "Given 用户处于正常使用场景",
            "When 触发{req_title}相关操作",
            "Then 操作结果符合预期",
            "And 无异常错误",
        ],
        "expected_result": "功能正常运行",
    },
    {
        "title": "{req_title}的异常场景处理",
        "precondition": "模拟异常条件",
        "test_steps": [
            "Given 处于异常环境 (弱网/低存储)",
            "When 执行{req_title}相关操作",
            "Then 系统给出合理提示",
            "And 不会导致崩溃或数据丢失",
        ],
        "expected_result": "异常场景有合理降级处理",
    },
]


def _build_testcases_with_template(requirements: list[dict]) -> list[dict]:
    tc_id = 0
    testcases = []

    for req in requirements:
        category = req.get("category", "fix")
        templates = _TC_TEMPLATES.get(category, _FALLBACK_TC)

        for tpl in templates:
            tc_id += 1
            title = tpl["title"].format(req_title=req.get("title", ""))
            precondition = tpl["precondition"].format(req_title=req.get("title", ""))
            steps = [s.format(req_title=req.get("title", "")) for s in tpl["test_steps"]]
            expected = tpl["expected_result"].format(req_title=req.get("title", ""))

            testcases.append({
                "id": f"TC-{tc_id:03d}",
                "req_id": req["id"],
                "title": title,
                "priority": req["priority"],
                "precondition": precondition,
                "test_steps": steps,
                "expected_result": expected,
                "source_reviews": req.get("source_reviews", [])[:2],
            })

    return testcases


# ═══════════════════════════════════════════════════════════════
# LLM 模式
# ═══════════════════════════════════════════════════════════════

async def _build_with_llm(prd: dict, llm_config: dict) -> list[dict]:
    import httpx

    system_prompt = """You are a senior QA engineer. Write test cases based on the PRD below.

CONSTRAINTS:
1. ONLY use the provided PRD requirements and source reviews.
2. Each test case MUST reference its req_id.
3. Minimum 2 test cases per requirement.
4. Use Given/When/Then format for steps.
5. Return ONLY valid JSON.

OUTPUT FORMAT:
{"testcases": [{"id": "TC-001", "req_id": "REQ-001", "title": "...", "priority": "P0|P1|P2",
"precondition": "...", "test_steps": ["Given...", "When...", "Then..."],
"expected_result": "...", "source_reviews": [{"review_id": "..."}]}]}"""

    user_prompt = json.dumps(prd, ensure_ascii=False, indent=2)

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
        content = data["choices"][0]["message"]["content"].strip()
        if content.startswith("```"):
            content = content.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        result = json.loads(content)
        return result.get("testcases", [])


# ═══════════════════════════════════════════════════════════════
# 主入口
# ═══════════════════════════════════════════════════════════════

async def generate_testcases(
    prd: dict,
    progress: Optional[Callable] = None,
) -> list[dict]:
    requirements = prd.get("requirements", [])
    if not requirements:
        return []

    llm_api_key = os.getenv("LLM_API_KEY", "")
    llm_configured = bool(llm_api_key and llm_api_key != "your-api-key-here")

    if llm_configured:
        if progress: await progress(70, "LLM 模式: 生成测试用例...")
        llm_config = {
            "api_url": os.getenv("LLM_API_URL", "https://api.openai.com/v1/chat/completions"),
            "api_key": llm_api_key,
            "model": os.getenv("LLM_MODEL", "gpt-4o-mini"),
        }
        try:
            return await _build_with_llm(prd, llm_config)
        except Exception as e:
            print(f"[TestCases] LLM failed: {e}, fallback to template")

    if progress: await progress(70, "模板模式: 生成测试用例...")
    return _build_testcases_with_template(requirements)


# ═══════════════════════════════════════════════════════════════
# CLI 自测
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import asyncio

    sample_prd = {
        "requirements": [
            {"id": "REQ-001", "title": "修复付费弹窗", "category": "fix", "priority": "P0",
             "source_reviews": [{"review_id": "r1"}, {"review_id": "r2"}]},
            {"id": "REQ-002", "title": "增加视频教程", "category": "feature", "priority": "P1",
             "source_reviews": [{"review_id": "r3"}]},
            {"id": "REQ-003", "title": "优化加载速度", "category": "optimization", "priority": "P2",
             "source_reviews": []},
        ],
    }

    async def main():
        tcs = await generate_testcases(sample_prd)
        print(f"=== TestCase Generator 自测 ===\n")
        print(f"总数: {len(tcs)}\n")
        for tc in tcs:
            print(f"  {tc['id']} → {tc['req_id']} [{tc['priority']}] {tc['title']}")
            print(f"    前置: {tc['precondition']}")
            print(f"    步骤: {len(tc['test_steps'])} 步")
            print(f"    来源: {len(tc.get('source_reviews', []))} 条评论")
            print()

    asyncio.run(main())