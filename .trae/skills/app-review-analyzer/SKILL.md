---
name: "app-review-analyzer"
description: "End-to-end App Store review analysis pipeline: collects reviews, classifies sentiment/issues, generates PRDs and test cases with validation. Invoke when user wants to analyze app reviews, build a review-to-requirements pipeline, or create a product feedback analysis system."
---

# App Review Analyzer — Standardized 5-Chain Pipeline

Build a complete **App Store Review → PRD + Test Cases** analysis system. This skill provides the full architecture, module templates, and decision rules for constructing the pipeline from scratch or adapting it to any app.

---

## Architecture Overview: 5-Chain Pipeline

```
Chain 1                 Chain 2                Chain 3                Chain 4              Chain 5
Data Collection    →   Cognition Extraction  →  Strategic Planning  →  Deliverables     →  Reflection & Validation
+ Validation                                    & Prioritization       (PRD + TestCases)    (auto-retry on failure)
```

| Chain | Purpose | Input → Output |
|:---|:---|:---|
| **1** | Multi-source review collection + data health assessment | App URL → `reviews[] + metadata + health_report` |
| **2** | Dedup, clean, classify sentiment/issue-type/urgency | `reviews[]` → `cleaned[] + classified[]` |
| **3** | Problem aggregation, severity scoring, version planning | `classified[]` → `problems[] + version_plan` |
| **4** | PRD + test case generation (LLM with template fallback) | `problems[]` → `requirements[] + testcases[]` |
| **5** | Binding rate + coverage check, auto-retry on failure | `prd + testcases` → `validation_report` |

---

## Chain 1: Data Collection & Validation

### Multi-Source Strategy

Collect reviews from the target App Store in parallel, with automatic fallback:

```
Priority 1: Playwright browser scraper (CN App Store DOM)
Priority 2: iTunes RSS Feed API (structured JSON)
Priority 3: agent-browser CLI (backup browser scraper)
Priority 4: Local cache file (ultimate fallback)
```

### Playwright Scraper Template

```python
from playwright.sync_api import sync_playwright
import asyncio
import re

async def scrape_reviews_playwright(app_id: str, country: str = "cn",
                                     max_scrolls: int = 25) -> list[dict]:
    """Scrape App Store review page DOM via Playwright."""
    url = f"https://apps.apple.com/{country}/app/id{app_id}?see-all=reviews"
    return await asyncio.to_thread(_scrape_sync, url, max_scrolls)

def _scrape_sync(url: str, max_scrolls: int) -> list[dict]:
    r"""Synchronous scraping in separate thread (avoids asyncio blocking)."""
    reviews_map = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=['--disable-blink-features=AutomationControlled']
        )
        context = browser.new_context(
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                       'AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36',
            locale='zh-CN'
        )
        page = context.new_page()
        page.goto(url, wait_until='domcontentloaded', timeout=15000)

        for _ in range(max_scrolls):
            # Wait for review cards to appear
            page.wait_for_selector('.we-customer-review', timeout=5000)

            # Extract review data via JS injection
            reviews = page.evaluate('''() => {
                const cards = document.querySelectorAll('.we-customer-review');
                return Array.from(cards).map(card => {
                    const titleEl = card.querySelector('h3.we-customer-review__title');
                    const ratingEl = card.querySelector('figure.we-star-bar-gallery__custom-ratings');
                    const dateEl = card.querySelector('time');
                    const authorEl = card.querySelector('.we-customer-review__user span');
                    const bodyEl = card.querySelector('.we-customer-review__body');
                    const ariaLabel = ratingEl?.getAttribute('aria-label') || '';
                    const ratingMatch = ariaLabel.match(/(\\d+)\\s+星/);
                    return {
                        review_id: `pw-${Date.now()}-${Math.random().toString(36).slice(2,8)}`,
                        title: titleEl?.textContent?.trim() || '',
                        rating: ratingMatch ? parseInt(ratingMatch[1]) : 0,
                        date: dateEl?.textContent?.trim() || '',
                        author: authorEl?.textContent?.trim() || '',
                        content: bodyEl?.textContent?.trim() || '',
                        source: 'playwright',
                    };
                }).filter(r => r.content && r.rating >= 1);
            }''')
            for r in reviews:
                reviews_map[r['review_id']] = r

            # Scroll to load more
            page.evaluate('window.scrollTo(0, document.body.scrollHeight)')
            page.wait_for_timeout(800)

        browser.close()
    return list(reviews_map.values())
```

### iTunes RSS Feed Client Template

```python
import httpx
import json

class RSSClient:
    """iTunes RSS Feed API client for structured review data."""

    BASE_RSS_URL = "https://itunes.apple.com/{country}/rss/customerreviews"
    LOOKUP_URL = "https://itunes.apple.com/lookup"

    def __init__(self):
        self._client = httpx.AsyncClient(timeout=30)

    async def fetch_reviews(self, app_id: str, country: str = "cn",
                            max_pages: int = 10) -> list[dict]:
        """Fetch reviews from RSS feed (50 per page, max 500 total)."""
        reviews = []
        for page in range(1, max_pages + 1):
            url = (f"{self.BASE_RSS_URL}/page={page}/id={app_id}"
                   f"/sortBy=mostRecent/json")
            resp = await self._client.get(url)
            if resp.status_code != 200:
                break
            feed = resp.json()
            entries = feed.get('feed', {}).get('entry', [])
            if not entries:
                break
            for entry in entries:
                review_id = entry.get('id', {}).get('label', '')
                reviews.append({
                    'review_id': review_id,
                    'author': entry.get('author', {}).get('name', {}).get('label', ''),
                    'rating': int(entry.get('im:rating', {}).get('label', '0')),
                    'title': entry.get('title', {}).get('label', ''),
                    'content': entry.get('content', {}).get('label', ''),
                    'date': entry.get('updated', {}).get('label', ''),
                    'version': entry.get('im:version', {}).get('label', ''),
                    'vote_sum': int(entry.get('im:voteSum', {}).get('label', '0')),
                    'vote_count': int(entry.get('im:voteCount', {}).get('label', '0')),
                    'source': 'rss_feed',
                })
            await asyncio.sleep(1.0)  # Rate limiting
        return reviews

    async def fetch_app_metadata(self, app_id: str, country: str) -> dict:
        """Fetch app metadata via iTunes Lookup API."""
        url = f"{self.LOOKUP_URL}?id={app_id}&country={country}"
        resp = await self._client.get(url)
        data = resp.json()
        result = data.get('results', [{}])[0]
        return {
            'app_name': result.get('trackName', 'Unknown'),
            'developer': result.get('artistName', ''),
            'category': result.get('primaryGenreName', ''),
            'average_rating': result.get('averageUserRating', 0),
            'rating_count': result.get('userRatingCount', 0),
            'current_version': result.get('version', ''),
            'bundle_id': result.get('bundleId', ''),
        }

    async def close(self):
        await self._client.aclose()
```

### Data Health Assessment (v2.0)

After collection, evaluate data quality before proceeding:

```python
def assess_data_health(reviews: list[dict], min_count: int = 30,
                       max_age_days: int = 180) -> dict:
    """Rate data sufficiency, freshness, and rating distribution."""
    total = len(reviews)
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=max_age_days)

    rating_dist = {1:0, 2:0, 3:0, 4:0, 5:0}
    fresh_count = 0
    for r in reviews:
        rating_dist[int(r.get('rating', 0))] += 1
        # Parse date and check freshness...

    fresh_ratio = fresh_count / max(total, 1)
    negative_ratio = (rating_dist[1] + rating_dist[2]) / max(total, 1)

    issues = []
    if total < min_count:
        issues.append({'severity': 'warning',
                       'message': f'Insufficient data: {total} < {min_count}'})
    if fresh_ratio < 0.5:
        issues.append({'severity': 'info',
                       'message': f'Stale data: only {fresh_ratio:.0%} recent'})

    return {
        'status': 'good' if not issues else 'warning',
        'total_reviews': total,
        'fresh_ratio': fresh_ratio,
        'rating_distribution': rating_dist,
        'average_rating': sum(k*v for k,v in rating_dist.items()) / max(total, 1),
        'issues': issues,
    }
```

---

## Chain 2: Cognition Extraction & Clustering

### Keyword-Based Classification Rules

Use deterministic keyword matching (no LLM needed) for 7 issue categories:

```python
KEYWORD_RULES = {
    'pricing_complaint': {
        'zh': ['付费', '收费', '要钱', '太贵', '不值', '会员', '订阅', 'subscri',
               '花钱', 'premium', '价格'],
        'en': ['subscription', 'premium', 'price', 'expensive', 'pay', 'money', 'cost'],
    },
    'content_issue': {
        'zh': ['下载失败', '打不开', '闪退', 'crash', 'bug', '错误', '卡住',
               '不能', '无法', '没有', '无', '缺少'],
        'en': ['crash', 'bug', 'error', 'fail', 'broken', 'not working', 'missing'],
    },
    'feature_request': {
        'zh': ['希望', '建议', '需要', '增加', '添加', '加入', 'wish', 'please add'],
        'en': ['wish', 'please add', 'suggest', 'need', 'want', 'would like'],
    },
    'language_issue': {
        'zh': ['英文', '中文', 'language', '翻译', 'translation'],
        'en': ['language', 'translation', 'english', 'chinese'],
    },
    'ux_issue': {
        'zh': ['横屏', '界面', '难用', '设计', 'confusing', 'ugly', '布局'],
        'en': ['confusing', 'ui', 'ux', 'design', 'ugly', 'layout', 'navigation'],
    },
    'video_guide_request': {
        'zh': ['视频', '动画', 'tutorial', 'demo', '示范'],
        'en': ['video', 'tutorial', 'demo', 'animation'],
    },
    'subscription_issue': {
        'zh': ['取消订阅', '自动续费', 'refund', 'billing', '扣费', '取消不了'],
        'en': ['cancel subscription', 'auto renew', 'refund', 'billing', 'charge'],
    },
}


def classify_review(review: dict) -> dict:
    """Classify a single review: sentiment, issue types, urgency."""
    rating = int(review.get('rating', 3))

    # Sentiment by rating threshold
    sentiment = 'negative' if rating <= 2 else ('neutral' if rating == 3 else 'positive')

    # Issue type by keyword matching
    content = (review.get('title', '') + ' ' + review.get('content', '')).lower()
    issue_types = []
    for issue_type, keywords in KEYWORD_RULES.items():
        all_kw = keywords.get('zh', []) + keywords.get('en', [])
        if any(kw in content for kw in all_kw):
            issue_types.append(issue_type)

    # Fallback: positive reviews without issues → praise, negatives → other
    if not issue_types:
        issue_types = ['praise'] if sentiment == 'positive' else ['other']

    # Urgency scoring model
    score = 0
    if rating <= 1: score += 3
    elif rating == 2: score += 2
    elif rating == 3: score += 1

    critical_types = {'pricing_complaint', 'content_issue', 'subscription_issue'}
    if any(t in critical_types for t in issue_types):
        score += 2

    vote_count = int(review.get('vote_count', 0))
    if vote_count > 5: score += 2
    elif vote_count > 0: score += 1

    urgency = ('critical' if score >= 5 else
               'high' if score >= 3 else
               'medium' if score >= 1 else 'low')

    return {**review, 'sentiment': sentiment, 'issue_types': issue_types,
            'urgency': urgency, 'urgency_score': score}
```

---

## Chain 3: Strategic Planning & Prioritization

### Problem Aggregation & Severity Scoring

```python
def analyze_reviews(classified: list[dict], metadata: dict) -> dict:
    """Aggregate issues, compute severity, generate version trends."""
    # Group reviews by issue_type
    problems = {}
    for r in classified:
        for issue_type in r['issue_types']:
            if issue_type not in problems:
                problems[issue_type] = {'reviews': [], 'ratings': []}
            problems[issue_type]['reviews'].append(r)
            problems[issue_type]['ratings'].append(r['rating'])

    # Compute severity per problem
    total = len(classified)
    result_problems = []
    for issue_type, data in problems.items():
        count = len(data['reviews'])
        negative_count = sum(1 for r in data['reviews'] if r['rating'] <= 2)
        negative_ratio = negative_count / max(count, 1)
        avg_rating = sum(data['ratings']) / max(len(data['ratings']), 1)
        percentage = count / max(total, 1)

        # Severity formula: negative_ratio*0.5 + percentage*0.3 + (1/avg_rating)*0.2
        severity = min(1.0, (negative_ratio * 0.5) + (percentage * 0.3) +
                       (1 / max(avg_rating, 0.1) * 0.2))

        # Include source reviews (top 3 by urgency)
        sorted_reviews = sorted(data['reviews'],
                                key=lambda r: r.get('urgency_score', 0), reverse=True)
        source_reviews = [{
            'review_id': r['review_id'],
            'rating': r['rating'],
            'content': r['content'][:200],
        } for r in sorted_reviews[:3]]

        result_problems.append({
            'issue_type': issue_type,
            'title': _get_problem_title(issue_type),
            'description': _get_problem_description(issue_type, count, avg_rating),
            'count': count,
            'percentage': round(percentage * 100, 1),
            'avg_rating': round(avg_rating, 1),
            'negative_ratio': round(negative_ratio, 2),
            'severity': round(severity, 2),
            'source_reviews': source_reviews,
        })

    # Sort by severity (descending)
    result_problems.sort(key=lambda p: p['severity'], reverse=True)

    summary = {
        'total_reviews': len(classified),
        'average_rating': round(sum(r['rating'] for r in classified) / max(total, 1), 1),
        'rating_distribution': _count_ratings(classified),
        'sentiment_distribution': _count_sentiments(classified),
    }

    return {'summary': summary, 'problems': result_problems}
```

### P0 Auto-Split Rule

When P0 (severity > 0.5) problems exceed 3, auto-split into multiple versions:

```python
def build_version_plan(requirements: list, max_p0_per_version: int = 3) -> list:
    p0_reqs = [r for r in requirements if r['priority'] == 'P0']
    p1_reqs = [r for r in requirements if r['priority'] == 'P1']
    p2_reqs = [r for r in requirements if r['priority'] == 'P2']

    if len(p0_reqs) <= max_p0_per_version:
        return [{'version': 'v1.0', 'timeline': 'Next Release',
                 'requirements': [r['id'] for r in p0_reqs + p1_reqs]}]

    # Split P0 into multiple versions
    versions = []
    for i in range(0, len(p0_reqs), max_p0_per_version):
        chunk = p0_reqs[i:i + max_p0_per_version]
        ver_num = len(versions) + 1
        versions.append({
            'version': f'v{ver_num}.0',
            'timeline': f'Phase {ver_num}',
            'requirements': [r['id'] for r in chunk],
        })
    return versions
```

---

## Chain 4: PRD & Test Case Generation

### Dual-Mode Generation

**Mode A: LLM** (when API key configured)
- `temperature=0.3` for consistency
- System prompt enforces "only use provided review data, do NOT fabricate"
- Each requirement must have ≥2 `source_reviews`

**Mode B: Template Fallback** (when LLM unavailable or fails)
- Deterministic rules: severity → priority, issue_type → category
- Fully predictable output for debugging

### LLM Prompt Template

```python
SYSTEM_PROMPT_PRD = """You are a product manager analyzing App Store user reviews.

## CONSTRAINTS (MUST follow):
1. ONLY use the review data provided below. Do NOT fabricate or assume anything.
2. Each requirement MUST include 'source_reviews' with review_id and content_summary.
3. Minimum 2 source reviews per requirement.
4. Priority: P0(>0.5 severity), P1(0.3-0.5), P2(<0.3)
5. Return ONLY valid JSON, no markdown code blocks or commentary.

## OUTPUT JSON SCHEMA:
{
  "prd_title": "string",
  "overview": "string",
  "requirements": [
    {
      "id": "REQ-001",
      "title": "string",
      "category": "fix|feature|optimization",
      "priority": "P0|P1|P2",
      "description": "string — specific, actionable",
      "source_reviews": [{"review_id": "...", "content_summary": "..."}],
      "acceptance_criteria": ["criterion 1", "criterion 2"],
      "expected_impact": "string"
    }
  ]
}
"""

SYSTEM_PROMPT_TESTCASE = """You are a QA engineer writing test cases for a mobile app.

## CONSTRAINTS:
1. Base test cases ONLY on the provided requirements and source reviews.
2. Each test case MUST reference its req_id.
3. Minimum 2 test cases per requirement.
4. Use Given/When/Then format for steps.

## OUTPUT JSON SCHEMA:
{
  "testcases": [
    {
      "id": "TC-001",
      "req_id": "REQ-001",
      "title": "string",
      "priority": "P0|P1|P2",
      "precondition": "string",
      "test_steps": ["Given...", "When...", "Then..."],
      "expected_result": "string",
      "source_reviews": [{"review_id": "..."}]
    }
  ]
}
"""
```

---

## Chain 5: Reflection & Validation (Auto-Retry)

### Validation Checks

```python
async def validate_output(prd: dict, testcases: list[dict],
                          analysis: dict) -> dict:
    checks = []

    # Check 1: PRD-Review Binding Rate
    requirements = prd.get('requirements', [])
    bound = sum(1 for r in requirements if r.get('source_reviews'))
    binding_rate = bound / max(len(requirements), 1)
    checks.append({
        'name': 'PRD-Review Binding Rate',
        'target': '100%',
        'actual': f'{binding_rate:.0%}',
        'passed': binding_rate >= 1.0,
    })

    # Check 2: Test Case Coverage
    req_ids = {r['id'] for r in requirements}
    tc_coverage = set(tc['req_id'] for tc in testcases)
    coverage_rate = len(req_ids & tc_coverage) / max(len(req_ids), 1)
    checks.append({
        'name': 'Test Case Coverage',
        'target': '90%',
        'actual': f'{coverage_rate:.0%}',
        'passed': coverage_rate >= 0.9,
    })

    # Check 3: Minimum 2 test cases per requirement
    tc_count_by_req = {}
    for tc in testcases:
        tc_count_by_req.setdefault(tc['req_id'], []).append(tc['id'])
    low_tc_reqs = [rid for rid in req_ids if len(tc_count_by_req.get(rid, [])) < 2]
    checks.append({
        'name': 'Min 2 Test Cases per Requirement',
        'target': '2',
        'actual': f'{len(req_ids) - len(low_tc_reqs)}/{len(req_ids)}',
        'passed': len(low_tc_reqs) == 0,
    })

    return {
        'passed': all(c['passed'] for c in checks),
        'checks': checks,
        'need_retry': not all(c['passed'] for c in checks),
    }
```

### Auto-Retry Loop

When validation fails, automatically regress to Chain 4 and regenerate:

```python
max_retries = 2
for retry in range(max_retries + 1):
    prd = await generate_prd(analysis)
    testcases = await generate_testcases(prd)
    validation = await validate_output(prd, testcases, analysis)

    if validation['passed']:
        break  # Success

    if retry >= max_retries:
        # Max retries reached, accept with warnings
        log_warning(f"Validation failed after {max_retries} retries")
        break

    # Retry: regress to Chain 4
    log_info(f"Retry {retry + 1}/{max_retries}: Regenerating deliverables")
```

---

## SSE Streaming Pipeline Orchestrator

```python
async def run_pipeline(app_url: str, use_cache: bool = False):
    """Orchestrates 5-chain pipeline, yields SSE events."""

    # Chain 1
    yield sse_event('progress', {'chain': 'collect', 'percent': 0, ...})
    collect_result = await collect_reviews(app_url, use_cache=use_cache)
    yield sse_event('chain_result', {'chain': 'collect', 'data': collect_result})

    # Chain 2
    cleaned = await clean_reviews(collect_result['reviews'])
    classified = await classify_reviews(cleaned)
    yield sse_event('chain_result', {'chain': 'cognition', 'data': {...}})

    # Chain 3
    analysis = await analyze_reviews(classified, collect_result['metadata'])
    yield sse_event('chain_result', {'chain': 'strategy', 'data': analysis})

    # Chain 4 + 5 with retry loop
    for retry in range(max_retries + 1):
        prd = await generate_prd(analysis)
        testcases = await generate_testcases(prd)
        yield sse_event('chain_result', {'chain': 'delivery', 'data': {...}})

        validation = await validate_output(prd, testcases, analysis)
        if validation['passed'] or retry >= max_retries:
            yield sse_event('chain_result', {'chain': 'validate', 'data': validation})
            break

    yield sse_event('complete', {'summary': {...}})
```

---

## Frontend: SSE Consumption Pattern

```javascript
// Pinia store for 5-chain state management
const chains = reactive([
  { key: 'collect',   name: '链路1: 数据采集与验证', status: 'pending', percent: 0 },
  { key: 'cognition', name: '链路2: 认知提取与聚类', status: 'pending', percent: 0 },
  { key: 'strategy',  name: '链路3: 战略博弈与规划', status: 'pending', percent: 0 },
  { key: 'delivery',  name: '链路4: PRD与用例生成', status: 'pending', percent: 0 },
  { key: 'validate',  name: '链路5: 反思与溯源校验', status: 'pending', percent: 0 },
])

// SSE consumption via ReadableStream (not EventSource — supports custom params)
async function consumeSSE(response) {
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = '', eventType = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split('\n')
    buffer = lines.pop() || ''

    for (const line of lines) {
      if (line.startsWith('event: ')) eventType = line.slice(7)
      else if (line.startsWith('data: ')) {
        const data = JSON.parse(line.slice(6))
        handleSSEEvent(eventType, data)
      }
    }
  }
}

function handleSSEEvent(type, data) {
  switch (type) {
    case 'progress':
      updateChain(data.chain, { status: 'running', percent: data.percent, message: data.message })
      break
    case 'chain_result':
      setChainResult(data.chain, data.data)
      updateChain(data.chain, { status: 'completed', percent: 100 })
      break
    case 'complete':
      finalSummary = data.summary
      break
  }
}
```

---

## Anti-Hallucination Strategy

| Layer | Strategy | Implementation |
|:---|:---|:---|
| **Prompt Constraint** | System prompt explicitly prohibits fabrication | `SYSTEM_PROMPT_PRD` |
| **Forced Citation** | Each requirement must have ≥2 source review references | JSON schema validation |
| **Traceability Chain** | TestCase → ReqID → source_reviews → Raw reviews | All data preserved as files |
| **Graceful Degradation** | LLM unavailable → deterministic template fallback | `try/except` → `_generate_with_template()` |
| **Validation Gate** | Chain 5 checks binding rate + coverage, auto-retry on failure | `validate_output()` |

---

## Project File Structure

```
backend/
├── main.py                     # FastAPI entry (SSE streaming)
├── config.py                   # .env config with sensible defaults
├── pipeline.py                 # 5-chain orchestrator with retry
├── modules/
│   ├── collector.py            # Chain 1: multi-source + health
│   ├── cleaner.py              # Chain 2: dedup, normalize
│   ├── classifier.py           # Chain 2: keyword classification
│   ├── analyzer.py             # Chain 3: aggregation + scoring
│   ├── prd_generator.py        # Chain 4: LLM + template fallback
│   ├── testcase_generator.py   # Chain 4: LLM + template fallback
│   └── validator.py            # Chain 5: binding + coverage check
└── utils/
    ├── rss_client.py           # iTunes RSS Feed + Lookup API
    ├── playwright_scraper.py   # Browser-based review scraping
    ├── text_utils.py           # Cleaning, tokenization, dedup
    └── llm_client.py           # OpenAI-compatible LLM client
frontend/src/
├── App.vue                     # 5-chain visualization UI
└── stores/pipeline.js          # Pinia state management
cache/
└── sample_reviews.json         # Pre-collected fallback data
```

---

## Quick-Start Checklist

When building this pipeline from scratch:

1. **Set up config**: Create `.env` with `LLM_API_KEY` (optional — works without)
2. **Install Playwright**: `playwright install chromium`
3. **Collect cache**: Pre-scrape 30+ reviews to `cache/sample_reviews.json` as fallback
4. **Test Chain 1 alone**: Verify data collection works with `use_cache=true`
5. **Test Chain 2**: Verify classification accuracy on known positive/negative reviews
6. **Test Chain 3**: Check severity scores make sense for the problem distribution
7. **Test Chain 4+5**: Run full pipeline, verify validation passes
8. **Add agent-browser**: `npm i -g agent-browser` for backup browser scraping

---

## Key Design Decisions

| Decision | Rationale |
|:---|:---|
| **SSE over WebSocket** | One-directional progress push — simpler, native FastAPI support |
| **Playwright over Selenium** | Better modern web app support, async API, built-in browser management |
| **Keyword rules over LLM classification** | Deterministic, fast, zero-cost for 500+ reviews |
| **`asyncio.to_thread()` for Playwright** | Avoids sync Playwright blocking the asyncio event loop |
| **JSON files over SQL database** | Zero-config, git-versionable, sufficient for <10K reviews |
| **Template fallback over LLM-only** | System works without API key; degrades gracefully |
