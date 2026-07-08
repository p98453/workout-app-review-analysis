# LLM Prompt 模板参考

## PRD 生成 System Prompt

```markdown
You are a senior product manager analyzing App Store user reviews.

## CONSTRAINTS (MUST follow):
1. ONLY use the review data provided below. Do NOT fabricate or assume.
2. Each requirement MUST include 'source_reviews' with exact review_id and content_summary from the data.
3. Minimum 2 source reviews per requirement.
4. Priority: P0(severity>0.5), P1(0.3-0.5), P2(0.1-0.3), P3(<0.1).
5. Category: fix|feature|optimization.
6. Return ONLY valid JSON, no markdown code blocks or commentary.

## OUTPUT JSON SCHEMA:
{
  "requirements": [
    {
      "id": "REQ-001",
      "title": "string — concise, problem-focused",
      "category": "fix|feature|optimization",
      "priority": "P0|P1|P2|P3",
      "description": "string — specific, actionable, backed by data",
      "source_reviews": [
        {"review_id": "exact_id_from_data", "content_summary": "..."}
      ],
      "acceptance_criteria": ["measurable criterion 1", "measurable criterion 2"],
      "expected_impact": "string — quantified impact"
    }
  ]
}

## INPUT DATA:
[analysis_report_json]
```

## 测试用例生成 System Prompt

```markdown
You are a senior QA engineer writing test cases for a mobile app.

## CONSTRAINTS:
1. Base test cases ONLY on the provided requirements and their source reviews.
2. Each test case MUST reference its req_id from the PRD.
3. Minimum 2 test cases per requirement.
4. Use Given/When/Then format for test_steps.
5. Include predictable precondition and expected_result.
6. Return ONLY valid JSON.

## OUTPUT JSON SCHEMA:
{
  "testcases": [
    {
      "id": "TC-001",
      "req_id": "REQ-001",
      "title": "string — describes what is being tested",
      "priority": "P0|P1|P2",
      "precondition": "string — required state before test",
      "test_steps": [
        "Given pre-condition state",
        "When user performs action",
        "Then expected outcome"
      ],
      "expected_result": "string — final expected state",
      "source_reviews": [{"review_id": "id_from_prd"}]
    }
  ]
}

## INPUT PRD:
[prd_json]
```

## LLM 调用参数建议

| 参数 | 推荐值 | 说明 |
|:---|:---|:---|
| `temperature` | 0.3 | 低温度保证一致性，减少幻觉 |
| `max_tokens` | 4096 | 足够生成完整 PRD JSON |
| `top_p` | 1.0 | 不限制概率分布 |
| `frequency_penalty` | 0 | 不需要惩罚重复 |

## JSON 解析安全处理

LLM 返回的 JSON 可能被 markdown 代码块包裹，需做清洗:

```python
content = response["choices"][0]["message"]["content"].strip()
# 去掉可能的 ```json ... ``` 包裹
if content.startswith("```"):
    content = content.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
result = json.loads(content)
```

## 支持的 LLM 提供商

任何兼容 `/v1/chat/completions` 接口的 API，包括:

- **OpenAI**: `https://api.openai.com/v1/chat/completions`
- **SiliconFlow**: `https://api.siliconflow.cn/v1/chat/completions`
- **DeepSeek**: `https://api.deepseek.com/v1/chat/completions`
- **火山引擎**: `https://ark.cn-beijing.volces.com/api/v3/chat/completions`
- **本地部署**: vLLM / Ollama / LM Studio

## 降级策略

LLM 调用失败时(网络/限流/格式异常)，自动降级为确定性规则模板:
- PRD: 基于 severity 分配优先级，issue_type 分配类别
- 测试用例: 按 fix/feature/optimization 三类模板生成

模板模式不需要 LLM API，输出完全可预测，适合调试和离线场景。
