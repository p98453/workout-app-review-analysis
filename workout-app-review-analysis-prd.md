# Workout for Women App — 用户评论分析系统 PRD V1.0

## 一、项目概述

### 1.1 项目背景
基于 Apple App Store 中真实上架的 iOS 应用 **Workout for Women: Home & Gym**（App ID: 839285684），构建一套完整的用户评论分析工具。该应用拥有 **529,913 条评分**、**4.8 星**平均评分，最新版本 8.4.26（2026-07-06 发布），开发者 Fast Builder Limited。

### 1.2 项目目标
构建一个可运行的 Web 应用程序，用户输入 App Store 链接后，系统自动完成：**数据收集 → 评论清洗 → 分类分析 → 问题提炼 → PRD 生成 → 测试用例生成** 的完整工作流，并在 UI 中实时展示进度和中间结果。

### 1.3 技术栈选型
| 层级 | 技术 | 理由 |
|------|------|------|
| 后端框架 | **Python FastAPI** | 异步支持好，适合 I/O 密集型数据采集；生态丰富（pandas, jieba, transformers） |
| 前端框架 | **Vue 3 + Vite** | 轻量、响应式、适合单页工作流展示 |
| 数据分析 | **pandas + jieba + transformers** | 数据处理 + 中文分词 + 情感分析 |
| LLM 集成 | **OpenAI API / 本地模型** | PRD 生成、评论分类、测试用例生成 |
| 数据采集 | **httpx + iTunes RSS Feed API** | 异步 HTTP 客户端 + Apple 公开接口 |
| 数据存储 | **SQLite + JSON 文件** | 轻量、零配置、可离线查看 |

---

## 二、探索阶段关键发现

### 2.1 数据采集方式

**主通道：iTunes RSS Feed API**
```
https://itunes.apple.com/{country}/rss/customerreviews/page={n}/id={app_id}/sortBy=mostRecent/json
```
- 无需 API Key，无需登录
- 每页最多 50 条，最多翻 10 页（共 500 条/国家）
- 仅返回**有文字内容**的评论（纯打分不包含）
- 新评论有约 24 小时延迟

**已验证结果：**
| 商店 | RSS 状态 | 说明 |
|------|----------|------|
| 中国 (cn) | ✅ 正常返回 | 获取到 30+ 条评论，含中英文混合 |
| 美国 (us) | ❌ 返回空 | feed 结构正常但无 entry 数据 |

**美国商店数据获取方案：**
- RSS Feed 对美国商店返回空（可能因该 App 在美国区以评分为主、文字评论少，或 Apple 限制了该接口的美国区数据）
- **WebFetch 可成功获取美国商店网页版评论**（`?see-all=reviews` 页面）
- **agent-browser 从国内 IP 访问会被重定向到中国商店**
- 最终方案：**后端服务器端使用 httpx 请求美国 RSS + 网页抓取作为补充**

### 2.2 数据格式（RSS JSON）

```json
{
  "author": {"name": {"label": "用户名"}, "uri": {"label": "作者链接"}},
  "updated": {"label": "2025-02-07T22:33:13-07:00"},
  "im:rating": {"label": "5"},
  "im:version": {"label": "7.9.0"},
  "id": {"label": "12284709263"},
  "title": {"label": "评论标题"},
  "content": {"label": "评论正文", "attributes": {"type": "text"}},
  "im:voteSum": {"label": "0"},
  "im:voteCount": {"label": "0"}
}
```

### 2.3 真实评论样本分析

从中国商店 RSS 获取的评论中，已识别出以下问题类型：

| 类型 | 示例评论 | 评分 |
|------|----------|------|
| 付费抱怨 | "所有项目都是要开通会员，都要钱的" | 1★ |
| 语言问题 | "刚下载全都是英文" | 1★ |
| 内容下载失败 | "我下载软件并购买后课程总是下载失败" | 5★（但内容负面） |
| 缺少视频指导 | "动作有动画或者视频就好了。有一些动作不知道怎么做" | 5★（含改进建议） |
| 横屏需求 | "超好用啊，就什么时候能有个横屏呢" | 5★（含功能需求） |
| 骗钱指控 | "垃圾东西 骗钱的 大家不要下载" | 1★ |
| 正面评价 | "新手进去很简单，动作容易模仿...容易上手" | 5★ |

---

## 三、功能模块设计

### 模块 1：数据采集引擎 (Data Collector)

**功能描述：** 从 App Store 获取用户评论原始数据

**输入：** App Store URL（如 `https://apps.apple.com/us/app/workout-for-women-home-gym/id839285684`）

**处理流程：**
1. 解析 URL，提取 App ID 和国家代码
2. 调用 iTunes RSS Feed API，分页获取评论（最多 10 页 × 50 条 = 500 条）
3. 对 RSS 返回空的地区（如 US），使用网页抓取补充
4. 调用 iTunes Lookup API 获取 App 元数据（名称、版本、评分、分类等）
5. 原始数据保存为 JSON 文件

**输出：** `raw_reviews.json` + `app_metadata.json`

**关键实现细节：**
- 使用 `httpx.AsyncClient` 异步并发请求多页
- 遵守速率限制（每页间隔 1 秒）
- 明确记录数据来源和局限性

### 模块 2：数据清洗引擎 (Data Cleaner)

**功能描述：** 清洗和标准化原始评论数据

**处理流程：**
1. **去重**：按 `review_id` 去重
2. **字段标准化**：统一字段命名（author, rating, title, content, version, date, country）
3. **空值处理**：过滤空内容和空标题
4. **语言检测**：使用 `langdetect` 标记评论语言（en/zh/other）
5. **文本清洗**：移除特殊字符、多余空格、HTML 标签
6. **评分标准化**：rating 转为 int 类型

**输出：** `cleaned_reviews.json`

### 模块 3：评论分类引擎 (Review Classifier)

**功能描述：** 对评论进行多维度分类

**分类维度：**

| 维度 | 分类值 | 方法 |
|------|--------|------|
| 情感倾向 | positive / neutral / negative | 基于评分（1-2=negative, 3=neutral, 4-5=positive）+ 文本情感分析 |
| 问题类型 | bug_report / feature_request / pricing_complaint / content_issue / ux_issue / praise / other | LLM 分类 + 关键词匹配 |
| 紧急程度 | critical / high / medium / low | 基于评分+问题类型+投票数综合计算 |
| 主题标签 | 订阅付费、视频指导、语言本地化、横屏支持、内容下载、UI交互、训练效果 | jieba 分词 + TF-IDF 关键词提取 |

**关键词匹配规则（先行，LLM 兜底）：**
```python
KEYWORD_RULES = {
    "pricing_complaint": ["会员", "付费", "要钱", "骗钱", "订阅", "subscription", "premium", "charge", "refund"],
    "content_issue": ["下载失败", "无法下载", "download", "loading", "卡", "crash", "闪退"],
    "feature_request": ["希望", "建议", "要是", "如果能", "wish", "need", "want", "please add"],
    "language_issue": ["英文", "中文", "语言", "翻译", "language", "translation"],
    "ux_issue": ["横屏", "界面", "难用", "复杂", "confusing", "hard to use"],
    "bug_report": ["bug", "错误", "error", "问题", "不行", "doesn't work", "broken"],
}
```

**输出：** `classified_reviews.json`

### 模块 4：问题分析引擎 (Problem Analyzer)

**功能描述：** 从分类评论中提炼具体问题和改进方向

**处理流程：**
1. **问题聚合**：按问题类型分组，统计频次和平均评分
2. **严重度评分**：综合公式 = (负面占比 × 0.5) + (提及频次 × 0.3) + (平均评分倒数 × 0.2)
3. **趋势分析**：按版本/时间线分析问题演变
4. **用户画像**：分析不同用户群体的核心诉求
5. **竞品对比线索**：提取用户提到的竞品名称

**输出：** `analysis_report.json`

### 模块 5：PRD 生成引擎 (PRD Generator)

**功能描述：** 基于分析结果生成产品需求文档

**生成内容结构：**
1. 版本概述
2. 需求列表（每个需求包含）：
   - 需求编号
   - 需求标题
   - 需求描述
   - 优先级（P0/P1/P2/P3）
   - 来源评论（可追溯）
   - 预期效果
   - 验收标准
3. 多版本发布计划（如需求过多则拆分）
4. 风险评估

**LLM Prompt 策略：**
- 输入：分析报告 + 代表性评论原文
- 要求：每个需求必须附带至少 2 条来源评论引用
- 防幻觉：要求 LLM 仅基于提供的评论数据生成，不得编造

**输出：** `prd.md` + `prd.json`

### 模块 6：测试用例生成引擎 (Test Case Generator)

**功能描述：** 基于 PRD 生成可执行的测试用例

**生成内容结构（每个测试用例包含）：**
- 用例编号（TC-XXX）
- 关联需求编号
- 测试标题
- 前置条件
- 测试步骤
- 预期结果
- 关联评论（可追溯）
- 优先级

**输出：** `test_cases.json` + `test_cases.md`

### 模块 7：Web 用户界面 (Web UI)

**功能描述：** 可视化展示整个工作流

**页面结构：**
```
┌──────────────────────────────────────────────┐
│  Header: App Store Review Analyzer           │
├──────────────────────────────────────────────┤
│  Input: [URL Input Field] [Start Button]     │
├──────────────────────────────────────────────┤
│  Progress Bar (6 stages)                     │
│  [Collect] → [Clean] → [Classify] →          │
│  [Analyze] → [PRD] → [TestCases]             │
├──────────────────────────────────────────────┤
│  Tab Container:                              │
│  ┌──────────────────────────────────────────┐│
│  │ [原始数据] [清洗后] [分类结果]            ││
│  │ [分析报告] [PRD] [测试用例]              ││
│  ├──────────────────────────────────────────┤│
│  │ Content Area (表格/图表/文档)            ││
│  └──────────────────────────────────────────┘│
└──────────────────────────────────────────────┘
```

**UI 特性：**
- 实时进度展示（SSE 或 WebSocket 推送阶段状态）
- 每个阶段完成后展示中间结果
- 评论可点击追溯（点击 PRD 需求 → 高亮来源评论）
- 数据表格支持排序、筛选、导出
- 响应式设计

---

## 四、技术架构

### 4.1 系统架构图

```
┌─────────────────────────────────────────────────────┐
│                    Frontend (Vue 3)                   │
│  ┌─────────┐ ┌──────────┐ ┌────────┐ ┌───────────┐  │
│  │ Input   │ │ Progress │ │ Tabs   │ │ Data Views│  │
│  │ Panel   │ │ Tracker  │ │ Panel  │ │ (Table/   │  │
│  │         │ │ (SSE)    │ │        │ │  Chart)   │  │
│  └─────────┘ └──────────┘ └────────┘ └───────────┘  │
├─────────────────────────────────────────────────────┤
│                  Backend (FastAPI)                    │
│  ┌─────────┐ ┌──────────┐ ┌────────┐ ┌───────────┐  │
│  │Collector│ │ Cleaner  │ │Classifier│ │ Analyzer │  │
│  │ Module  │ │ Module   │ │ Module  │ │ Module    │  │
│  └────┬────┘ └────┬─────┘ └───┬────┘ └─────┬─────┘  │
│       │           │           │             │         │
│  ┌────┴───────────┴───────────┴─────────────┴─────┐  │
│  │              Pipeline Orchestrator             │  │
│  └────────────────────┬───────────────────────────┘  │
│                       │                              │
│  ┌────────┐  ┌────────┴──────┐  ┌────────────────┐  │
│  │  PRD   │  │  Test Case    │  │  SSE Emitter   │  │
│  │Generator│  │  Generator    │  │  (Progress)    │  │
│  └────────┘  └───────────────┘  └────────────────┘  │
├─────────────────────────────────────────────────────┤
│                 Data Layer                           │
│  ┌──────────┐  ┌──────────┐  ┌──────────────────┐   │
│  │ iTunes   │  │ Web      │  │  SQLite / JSON   │   │
│  │ RSS API  │  │ Scraper  │  │  File Storage    │   │
│  └──────────┘  └──────────┘  └──────────────────┘   │
└─────────────────────────────────────────────────────┘
```

### 4.2 数据流

```
URL Input → Parse App ID & Country
  → Collector: RSS Feed API + Web Scraper → raw_reviews.json
  → Cleaner: Dedup + Normalize + Lang Detect → cleaned_reviews.json
  → Classifier: Sentiment + Issue Type + Keywords → classified_reviews.json
  → Analyzer: Aggregation + Scoring + Trends → analysis_report.json
  → PRD Generator: LLM → prd.md + prd.json
  → TestCase Generator: LLM → test_cases.json + test_cases.md
```

### 4.3 项目目录结构

```
project/
├── backend/
│   ├── main.py                 # FastAPI 入口
│   ├── config.py               # 配置
│   ├── pipeline.py             # 工作流编排
│   ├── modules/
│   │   ├── collector.py        # 数据采集
│   │   ├── cleaner.py          # 数据清洗
│   │   ├── classifier.py       # 评论分类
│   │   ├── analyzer.py         # 问题分析
│   │   ├── prd_generator.py    # PRD 生成
│   │   └── testcase_generator.py # 测试用例生成
│   ├── utils/
│   │   ├── rss_client.py       # iTunes RSS 客户端
│   │   ├── text_utils.py       # 文本处理工具
│   │   └── llm_client.py       # LLM API 客户端
│   └── data/                   # 数据存储目录
│       ├── raw/
│       ├── cleaned/
│       └── output/
├── frontend/
│   ├── src/
│   │   ├── App.vue
│   │   ├── components/
│   │   │   ├── UrlInput.vue
│   │   │   ├── ProgressBar.vue
│   │   │   ├── DataTable.vue
│   │   │   ├── ReviewCard.vue
│   │   │   ├── PrdView.vue
│   │   │   └── TestCaseView.vue
│   │   ├── stores/             # Pinia 状态管理
│   │   └── utils/
│   ├── index.html
│   ├── package.json
│   └── vite.config.js
├── cache/                      # 预采集的缓存数据（离线可用）
│   ├── sample_reviews.json
│   └── sample_analysis.json
├── requirements.txt
├── run.py                      # 一键启动脚本
└── README.md
```

---

## 五、版本规划

### V1.0 — MVP（本次交付）

| 模块 | 功能范围 | 优先级 |
|------|----------|--------|
| 数据采集 | RSS Feed 采集（CN + US），网页抓取补充 US | P0 |
| 数据清洗 | 去重、标准化、语言检测、文本清洗 | P0 |
| 评论分类 | 关键词规则分类 + 情感分析 | P0 |
| 问题分析 | 问题聚合、严重度评分、基础统计 | P0 |
| PRD 生成 | 基于模板 + LLM 的结构化 PRD | P0 |
| 测试用例 | 基于 PRD 的测试用例生成 | P0 |
| Web UI | 完整工作流展示、进度条、数据表格 | P0 |
| 离线缓存 | 预采集数据确保离线可演示 | P0 |

### V2.0 — 增强版（后续规划）

| 功能 | 描述 |
|------|------|
| 多国家对比 | 同时采集多个国家评论并对比分析 |
| 时间趋势图 | 可视化评分和情感随时间变化 |
| 竞品分析 | 输入竞品 App ID 进行对比 |
| LLM 深度分类 | 完全使用 LLM 替代关键词规则 |
| 导出报告 | PDF/Excel 导出 |
| 定时任务 | 自动定期采集和更新分析 |

---

## 五-A、App Store 评论页面 DOM 结构（agent-browser 实战探索结果）

### 探索环境
- 浏览器：agent-browser 内置 Chrome (chrome-150.0.7871.49)
- 页面 URL：`https://apps.apple.com/cn/app/workout-for-women-lose-weight/id839285684?see-all=reviews`
- 页面框架：**Svelte**（所有 class 带 `svelte-xxxxx` 哈希后缀）

### 评论卡片 DOM 结构

```
ul.grid.svelte-7iyek8                          ← 评论列表容器
└── li                                         ← 每条评论
    └── div.container.svelte-j9szs8            ← 评论卡片
        [aria-labelledby="review-{id}-title"]
        ├── div.header.svelte-j9szs8
        │   ├── div.title-and-rating-container.svelte-j9szs8
        │   │   ├── h3.title.svelte-j9szs8     ← 评论标题
        │   │   │   [id="review-{id}-title"]
        │   │   └── ol.stars.svelte-1fdd9o7    ← 星级评分
        │   │       [aria-label="N 星"]
        │   │       └── li.star.svelte-1fdd9o7 (×5)
        │   └── div.review-header.svelte-j9szs8
        │       ├── time.date.svelte-j9szs8    ← 日期
        │       │   [datetime="ISO 8601"]
        │       └── span.author.svelte-j9szs8  ← 作者名
        └── div.content.svelte-j9szs8
            └── p.content.svelte-1b6lxg0       ← 评论正文
                [data-testid="truncate-text"]
```

### 关键 CSS 选择器（用于网页抓取）

| 目标字段 | CSS 选择器 | 提取方式 |
|----------|-----------|----------|
| 评论列表 | `ul.grid.svelte-7iyek8` | 定位容器 |
| 每条评论 | `li` (在 ul.grid 下) | 遍历子元素 |
| 评论卡片 | `.container.svelte-j9szs8` | 单条评论根元素 |
| 标题 | `h3.title.svelte-j9szs8` | `.textContent` |
| 评分 | `ol.stars.svelte-1fdd9o7` | `aria-label` 属性解析（"N 星" → N） |
| 日期 | `time.date.svelte-j9szs8` | `datetime` 属性 |
| 作者 | `span.author.svelte-j9szs8` | `.textContent` |
| 正文 | `p.content.svelte-1b6lxg0` | `.textContent` |

### 分页机制
- 当前页面显示 **20 条**评论
- 存在 `button.see-all-button.svelte-sl4soq`（"查看全部"按钮），用于展开截断文本
- 无传统分页导航，更多评论需通过 RSS Feed API 获取

### 网页抓取 JS 代码模板

```javascript
// 在 App Store 评论页面控制台执行，提取所有可见评论
function extractReviews() {
  const cards = document.querySelectorAll('.container.svelte-j9szs8');
  return Array.from(cards).map(card => ({
    title: card.querySelector('h3.title.svelte-j9szs8')?.textContent?.trim() || '',
    rating: parseInt((card.querySelector('ol.stars.svelte-1fdd9o7')
      ?.getAttribute('aria-label') || '0').replace(/[^0-9]/g, '')) || 0,
    date: card.querySelector('time.date.svelte-j9szs8')?.getAttribute('datetime') || '',
    author: card.querySelector('span.author.svelte-j9szs8')?.textContent?.trim() || '',
    content: card.querySelector('p.content.svelte-1b6lxg0')?.textContent?.trim() || '',
    reviewId: card.getAttribute('aria-labelledby')?.replace('review-', '').replace('-title', '') || ''
  }));
}
```

### 数据采集策略总结

| 通道 | 方法 | 适用场景 | 限制 |
|------|------|----------|------|
| **RSS Feed API** | `httpx` 直接请求 JSON 接口 | 首选方案，结构化数据 | 每国最多 500 条，US 返回空 |
| **网页 DOM 抓取** | agent-browser / Playwright + 上述选择器 | US 商店补充、需要最新评论 | 需浏览器环境，每页约 20 条 |
| **预缓存数据** | 打包在 `cache/` 目录 | 离线演示 | 数据非实时 |

---

## 六、关键假设与决策

1. **美国商店数据**：RSS Feed 对美国商店返回空，采用网页抓取作为补充方案，并在结果中明确标注数据来源和局限性
2. **LLM 依赖**：PRD 和测试用例生成依赖 LLM API，同时提供基于模板的降级方案（无 API 时使用规则生成基础版本）
3. **离线可用**：预采集评论数据打包在 `cache/` 目录，确保无网络环境也能演示完整流程
4. **数据真实性**：绝不捏造数据，所有分析结果可追溯到原始评论
5. **语言混合**：评论包含中英文，分类和分析需同时支持两种语言

---

## 七、验证方案

### 7.1 功能验证

| 验证项 | 方法 | 预期结果 |
|--------|------|----------|
| 数据采集 | 输入 URL 后检查 raw_reviews.json 是否有数据 | 至少获取到 50+ 条评论 |
| 数据清洗 | 检查 cleaned 数据无重复、字段完整 | 去重率 > 0，空值率 = 0 |
| 评论分类 | 抽查 20 条分类结果 | 准确率 > 80% |
| PRD 可追溯 | 随机选 3 个需求，检查来源评论 | 每个需求至少 2 条来源评论 |
| 测试用例覆盖 | 检查每个 PRD 需求是否有对应测试用例 | 覆盖率 100% |
| UI 进度 | 点击开始后观察进度条 | 6 个阶段依次完成 |
| 离线可用 | 断网后运行 | 使用缓存数据正常展示 |

### 7.2 数据验证

- 评论数量与 App Store 页面显示一致（或说明差异原因）
- 评分分布与 App Store 页面统计接近
- 明确标注数据采集时间和局限性

---

## 八、风险与应对

| 风险 | 影响 | 应对措施 |
|------|------|----------|
| US RSS 返回空 | 美国评论数据缺失 | 网页抓取补充 + 明确标注局限性 |
| LLM API 不可用 | PRD/测试用例质量下降 | 提供规则模板降级方案 |
| Apple 接口变更 | 数据采集失败 | 缓存预采集数据确保演示可用 |
| 评论量过大 | 处理时间过长 | 限制最大采集页数，异步处理 |
| IP 被限流 | 采集中断 | 请求间隔控制 + 重试机制 |