"""LLM API 客户端

支持 OpenAI 兼容接口。如果未配置 API Key，使用规则模板降级方案。
"""
import json
import httpx
from typing import Optional

from backend.config import config


class LLMClient:
    """LLM API 客户端

    防幻觉策略：
    1. 所有 prompt 要求 LLM 仅基于提供的评论数据生成
    2. 每个需求/测试用例必须附带来源评论引用
    3. 输出结构化 JSON，便于验证
    4. 如果 LLM 不可用，使用规则模板降级
    """

    def __init__(self):
        self.configured = config.is_llm_configured()

    async def chat(self, system_prompt: str, user_prompt: str) -> str:
        """调用 LLM API"""
        if not self.configured:
            return self._fallback_response(system_prompt, user_prompt)

        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(
                config.LLM_API_URL,
                headers={
                    "Authorization": f"Bearer {config.LLM_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": config.LLM_MODEL,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.3,
                    "max_tokens": 4096,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]

    def _fallback_response(self, system_prompt: str, user_prompt: str) -> str:
        """LLM 不可用时的降级方案 - 返回基于规则的结构化结果"""
        return json.dumps({
            "note": "LLM_API_NOT_CONFIGURED",
            "message": "请在 .env 文件中配置 LLM_API_KEY 以启用 AI 分析。当前使用规则模板生成基础结果。",
            "data": self._generate_rule_based_output(user_prompt),
        }, ensure_ascii=False, indent=2)

    def _generate_rule_based_output(self, user_prompt: str) -> dict:
        """基于规则生成基础输出（降级方案）"""
        # 尝试从 user_prompt 中提取分析数据
        try:
            # user_prompt 中包含 JSON 格式的分析数据
            data_start = user_prompt.find("{")
            if data_start >= 0:
                analysis_data = json.loads(user_prompt[data_start:])
                return self._build_template_output(analysis_data)
        except (json.JSONDecodeError, KeyError):
            pass
        return {"fallback": True, "message": "无法解析输入数据，请配置 LLM API"}

    def _build_template_output(self, data: dict) -> dict:
        """基于分析数据构建模板输出"""
        issues = data.get("issues", [])
        requirements = []
        for i, issue in enumerate(issues[:5]):
            requirements.append({
                "id": f"REQ-{i+1:03d}",
                "title": issue.get("title", f"问题 {i+1}"),
                "description": issue.get("description", ""),
                "priority": "P1" if issue.get("severity", 0) > 0.5 else "P2",
                "source_reviews": issue.get("source_reviews", [])[:2],
                "acceptance_criteria": [f"验证 {issue.get('title', '')} 是否已解决"],
            })
        return {"requirements": requirements}