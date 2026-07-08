---
name: "app-review-analyzer"
description: "End-to-end App Store review analysis pipeline: collect reviews, classify sentiment/issues, generate PRDs and test cases with auto-validation. Invoke when user wants to analyze app reviews, build a review-to-requirements pipeline, or create a product feedback analysis system."
---

# App Review Analyzer — Standardized 5-Chain Pipeline

A self-contained, reusable skill for building a complete **App Store Review → PRD + Test Cases** analysis system. All scripts are standalone and require only `httpx` as external dependency.

---

## Quick Start

```bash
# 1. Install the single dependency
pip install httpx

# 2. Run offline (uses bundled sample data)
python scripts/pipeline.py --cache

# 3. Run online (collects live reviews from App Store)
python scripts/pipeline.py --url "https://apps.apple.com/cn/app/id839285684"

# 4. Full output
python scripts/pipeline.py --url "https://..." --output ./results
```

---

## Directory Structure

```
app-review-analyzer/
├── SKILL.md                           # This file — entry point
├── scripts/                           # Executable modules
│   ├── collector.py                   # Chain 1: multi-source data collection + health
│   ├── classifier.py                  # Chain 2: clean + classify (keyword rules)
│   ├── analyzer.py                    # Chain 3: problem aggregation + severity scoring
│   ├── prd_generator.py              # Chain 4: PRD generation (LLM + template)
│   ├── testcase_generator.py         # Chain 4: test case generation (LLM + template)
│   ├── validator.py                   # Chain 5: quality validation + auto-retry
│   └── pipeline.py                    # Orchestrator: runs all 5 chains
├── references/
│   ├── app_store_dom_reference.md     # App Store DOM structure & selectors
│   └── llm_prompt_templates.md       # LLM prompt templates & config
└── assets/
    └── sample_reviews.json            # Bundled sample data (offline fallback)
```

---

## 5-Chain Pipeline Architecture

```
User Input: App Store URL
         │
         ▼
┌──────────────────────────────────────────────────────────┐
│ Chain 1: Data Collection & Validation                    │
│ collector.py                                             │
│   • Parse URL → app_id + country                         │
│   • iTunes RSS Feed API (structured JSON)                │
│   • Playwright browser scraper (DOM extraction)          │
│   • agent-browser CLI (backup)                           │
│   • Local cache fallback                                 │
│   • Assess data health (quantity, freshness, rating)     │
│   → reviews[] + metadata + health_report                 │
└──────────────┬───────────────────────────────────────────┘
               ▼
┌──────────────────────────────────────────────────────────┐
│ Chain 2: Cognition Extraction & Clustering               │
│ classifier.py                                            │
│   • Dedup + empty filter                                 │
│   • Sentiment: negative(1-2★) / neutral(3★) / positive(4-5★) │
│   • Issue types: 7 keyword rule sets (zh+en)             │
│   • Urgency score: rating + issue_type + votes           │
│   → classified[] with sentiment/issue_types/urgency      │
└──────────────┬───────────────────────────────────────────┘
               ▼
┌──────────────────────────────────────────────────────────┐
│ Chain 3: Strategic Planning & Prioritization             │
│ analyzer.py                                              │
│   • Group reviews by issue_type                          │
│   • Severity = neg_ratio×0.5 + ratio×0.3 + 1/avg×0.2    │
│   • Sort by severity (descending)                        │
│   • Version trend analysis                               │
│   • Each problem binds source_reviews (top 5)            │
│   → problems[] + summary + version_trends                │
└──────────────┬───────────────────────────────────────────┘
               ▼
┌──────────────────────────────────────────────────────────┐
│ Chain 4: PRD & Test Case Generation                      │
│ prd_generator.py + testcase_generator.py                 │
│   Mode A (LLM configured):                               │
│     • Call OpenAI-compatible /v1/chat/completions        │
│     • temperature=0.3, max_tokens=4096                   │
│     • Enforce: ≥2 source_reviews per requirement         │
│   Mode B (template fallback):                            │
│     • severity→priority, issue_type→category             │
│     • Auto P0 split: >3 P0 → multi-version               │
│   → PRD {requirements[], version_plan[], risks[]}        │
│   → testcases[] (each with req_id, source_reviews)       │
└──────────────┬───────────────────────────────────────────┘
               ▼
┌──────────────────────────────────────────────────────────┐
│ Chain 5: Reflection & Validation (Auto-Retry)            │
│ validator.py                                             │
│   Check 1: PRD-Review binding rate ≥ 100%                │
│   Check 2: Test case coverage ≥ 90%                      │
│   Check 3: ≥ 2 test cases per requirement                │
│   Check 4: P0 > 3 → multi-version split                  │
│   Failed critical? → regress to Chain 4 (max 2 retries)  │
│   → validation_report                                    │
└──────────────────────────────────────────────────────────┘
```

---

## Usage As Imported Modules

Each script can be used independently:

```python
import asyncio
import sys
sys.path.insert(0, 'path/to/app-review-analyzer')

from scripts.collector import collect_reviews
from scripts.classifier import clean_and_classify
from scripts.analyzer import analyze
from scripts.prd_generator import generate_prd
from scripts.testcase_generator import generate_testcases
from scripts.validator import validate

async def main():
    # Chain 1
    result = await collect_reviews(
        "https://apps.apple.com/cn/app/id839285684",
        use_cache=True,  # or False for live
    )
    reviews = result["reviews"]
    print(f"Collected: {len(reviews)} reviews, health: {result['health_report']['status']}")

    # Chain 2
    classified = clean_and_classify(reviews)
    print(f"Classified: {len(classified)} reviews")

    # Chain 3
    analysis = analyze(classified, result["metadata"])
    print(f"Problems: {len(analysis['problems'])}")

    # Chain 4
    prd = await generate_prd(analysis)
    testcases = await generate_testcases(prd)
    print(f"PRD: {len(prd['requirements'])} reqs, "
          f"TCs: {len(testcases)} cases")

    # Chain 5
    validation = await validate(prd, testcases)
    print(f"Validation: {'PASS' if validation['passed'] else 'FAIL'}, "
          f"retries: {validation['retry_count']}")

asyncio.run(main())
```

---

## LLM Configuration (Optional)

Set environment variables to enable AI-enhanced generation:

```bash
export LLM_API_KEY="sk-your-key"
export LLM_API_URL="https://api.openai.com/v1/chat/completions"   # default
export LLM_MODEL="gpt-4o-mini"                                      # default
```

Without LLM config, the pipeline degrades gracefully to deterministic template mode — fully functional, just less nuanced.

**Supported providers**: OpenAI, SiliconFlow, DeepSeek, 火山引擎, or any `/v1/chat/completions` compatible API.

---

## Anti-Hallucination Strategy

| Layer | Mechanism |
|:---|:---|
| **Prompt Constraint** | System prompt explicitly forbids fabrication |
| **Forced Citation** | Each requirement must have ≥2 source review references |
| **Traceability** | TestCase → req_id → source_reviews → raw reviews |
| **Graceful Degradation** | LLM failure → deterministic template fallback |
| **Validation Gate** | Chain 5 checks binding rate + coverage, auto-retry on failure |

---

## Key Design Decisions

| Decision | Rationale |
|:---|:---|
| Keyword rules over LLM for classification | Deterministic, zero-cost, fast for 500+ reviews |
| SSE over WebSocket for progress | One-way push, native FastAPI support, simpler |
| `asyncio.to_thread()` for Playwright | Prevents sync browser API from blocking event loop |
| JSON files over database | Zero-config, git-versionable, sufficient for <10K reviews |
| Template fallback over LLM-only | System works without API key; degrades gracefully |
| 5 chains over 6 stages | Merged cleaner+classifier (cognition), prd+testcase (delivery) |

---

## Customization Guide

### Adding new issue categories

Edit `classifier.py` → `KEYWORD_RULES` dict — add a new category with zh/en keywords. No code changes needed.

### Supporting new App Store regions

Change the `country` parameter in `collector.py` URL parsing. The RSS API supports all country codes (us, cn, jp, kr, gb, etc.).

### Integrating with other review sources

Add a new async function in `collector.py` following the same `async def fetch_X(app_id) -> list[dict]` pattern, then add it to the `asyncio.gather()` call in `collect_reviews()`.

### Customizing severity formula

Edit `analyzer.py` → `analyze()` function. The formula is: `severity = negative_ratio*0.5 + percentage*0.3 + (1/avg_rating)*0.2`.
