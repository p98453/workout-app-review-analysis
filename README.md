# App Store Review Analyzer v2.0

App Store 用户评论智能分析平台 — 输入应用链接，自动完成从数据采集到反思校验的 5 链路分析流水线。

## 功能概览

```
App Store URL → [链路1:数据采集与验证] → [链路2:认知提取与聚类] → [链路3:战略博弈与规划] → [链路4:PRD与用例生成] → [链路5:反思与溯源校验]
```

| 链路 | 功能 | 产出 |
|------|------|------|
| **链路1: 数据采集与验证** | Playwright 浏览器爬虫 + iTunes RSS Feed API 多源并行采集 + 数据健康度评估 | 原始评论数据 + App 元数据 + 健康度报告 |
| **链路2: 认知提取与聚类** | 去重清洗 + 情感分析 + 关键词分类 + 紧急度评估 | 清洗后结构化评论 + 分类标签数据 |
| **链路3: 战略博弈与规划** | 问题聚合统计 + 严重度评分 + P0自动拆分 + 版本趋势分析 | 问题分析报告 |
| **链路4: PRD与用例生成** | 基于分析结果生成 PRD 和可追溯测试用例（LLM增强 / 规则模板降级） | PRD + 测试用例集 |
| **链路5: 反思与溯源校验** | PRD-评论绑定率检查 + 测试用例覆盖率检查 + P0拆分验证 | 校验报告（不通过自动回退链路4） |

## 技术栈

| 层级 | 技术 |
|------|------|
| 后端框架 | Python 3.10+ / FastAPI |
| 异步 HTTP | httpx |
| 浏览器爬虫 | Playwright (Chromium) + agent-browser CLI |
| 数据分析 | pandas + jieba |
| LLM 集成 | OpenAI 兼容接口 (可选，无 LLM 时自动降级为规则模板) |
| 前端 | Vue 3 + Vite + Pinia |
| 构建工具 | npm / pip |

## 项目结构

```
project/
├── backend/
│   ├── main.py                   # FastAPI 入口 (SSE 流式推送)
│   ├── config.py                 # 配置管理 (从 .env 加载)
│   ├── pipeline.py               # 5 链路工作流编排（含自动回退重试）
│   ├── .env                      # LLM 配置 (不提交到 Git)
│   ├── .env.example              # 配置模板 (提交到 Git)
│   ├── modules/
│   │   ├── collector.py          # 链路1: 数据采集 + 健康度评估
│   │   ├── cleaner.py            # 链路2: 数据清洗
│   │   ├── classifier.py         # 链路2: 评论分类
│   │   ├── analyzer.py           # 链路3: 问题分析与战略规划
│   │   ├── prd_generator.py      # 链路4: PRD 生成
│   │   ├── testcase_generator.py # 链路4: 测试用例生成
│   │   └── validator.py          # 链路5: 反思与溯源校验
│   └── utils/
│       ├── rss_client.py         # iTunes RSS 客户端
│       ├── playwright_scraper.py # Playwright 爬虫
│       ├── text_utils.py         # 文本处理
│       └── llm_client.py         # LLM 客户端
├── frontend/
│   └── src/
│       ├── App.vue               # 主界面 (5链路可视化)
│       └── stores/pipeline.js    # Pinia 状态管理
├── cache/
│   └── sample_reviews.json       # 预采集缓存数据 (离线可用)
├── requirements.txt
├── run.py                        # 一键启动脚本（自动查找npm路径）
└── README.md
```

## 部署流程

### 环境要求

- Python 3.10+
- Node.js 18+ / npm 9+
- Playwright Chromium 浏览器 (采集器依赖)

### 第一步：克隆项目

```bash
git clone https://github.com/p98453/workout-app-review-analysis.git
cd workout-app-review-analysis
```

### 第二步：安装后端依赖

```bash
# 创建虚拟环境 (可选但推荐)
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

# 安装 Python 依赖
pip install -r requirements.txt
```

### 第三步：安装 Playwright 浏览器

```bash
playwright install chromium
```

> **注意**: 如果 `playwright install` 下载失败 (国内网络限制)，可设置镜像：
> ```powershell
> $env:PLAYWRIGHT_DOWNLOAD_HOST = "https://npmmirror.com/mirrors/playwright/"
> playwright install chromium
> ```

### 第四步：配置 LLM (可选)

项目支持两种运行模式：

**模式 A — 完整模式 (推荐)**

编辑 `backend/.env` 文件，填入 LLM API 密钥：

```bash
# 复制配置模板
cp backend/.env.example backend/.env
```

编辑 `backend/.env`:

```env
# LLM API 配置 (OpenAI 兼容接口)
LLM_API_URL=https://api.openai.com/v1/chat/completions
LLM_API_KEY=sk-your-api-key-here
LLM_MODEL=gpt-4o-mini

# 数据采集配置
MAX_REVIEW_PAGES=10
REQUEST_INTERVAL_SEC=1.0

# Playwright 爬虫配置
PLAYWRIGHT_HEADLESS=true
PLAYWRIGHT_MAX_SCROLLS=25
PLAYWRIGHT_SCROLL_DELAY=0.8

# agent-browser CLI 配置
AGENT_BROWSER_ENABLED=true

# 数据健康度阈值 (v2.0)
MIN_REVIEWS_FOR_ANALYSIS=30
MAX_REVIEW_AGE_DAYS=180

# 链路5 校验阈值 (v2.0)
PRD_REVIEW_BINDING_RATE=1.0
TESTCASE_COVERAGE_RATE=0.9
MAX_RETRY_COUNT=2
```

支持的 LLM 提供商 (OpenAI 兼容接口均可)：
- OpenAI (gpt-4o-mini, gpt-3.5-turbo)
- SiliconFlow (Qwen/Qwen3.6-35B-A3B 等)
- DeepSeek
- 其他兼容 `/v1/chat/completions` 的 API

**模式 B — 离线模式 (无需配置)**

不配置 `.env` 或留空 `LLM_API_KEY` 时：
- 数据采集：自动使用 `cache/sample_reviews.json` 预采集数据
- PRD 生成：基于规则模板自动生成
- 测试用例：基于规则模板自动生成
- 所有核心功能均可正常运行

### 第五步：安装前端依赖

```bash
cd frontend
npm install
cd ..
```

### 第六步：启动

```bash
# 一键启动前后端
python run.py --all

# 或分别启动
python run.py              # 仅后端 (端口 8000)
python run.py --frontend   # 仅前端 (端口 5173)
```

### 第七步：访问

- **前端界面**: http://localhost:5173
- **API 文档**: http://localhost:8000/docs (Swagger UI)
- **健康检查**: http://localhost:8000/api/health

## 数据来源与采集策略

### 多源并行架构 (v2.0: 聚焦 CN 区)

| 数据源 | 方式 | 说明 |
|--------|------|------|
| Playwright 浏览器爬虫 (CN) | 并行 | 爬取 CN App Store 评论页面 DOM |
| CN iTunes RSS Feed API | 并行 | 获取中国区评论 (JSON 格式) |
| agent-browser CLI | 备选 | 备选浏览器采集方案 |
| 本地缓存数据 | 兜底 | `cache/sample_reviews.json` |

### 数据健康度评估 (v2.0 新增)

链路1 采集完成后自动评估数据质量：
- **数据量检查**：评论数是否 >= `MIN_REVIEWS_FOR_ANALYSIS`（默认30条）
- **新鲜度检查**：近 `MAX_REVIEW_AGE_DAYS` 天内评论占比
- **评分分布检查**：负面评论占比是否合理

### 采集限制

- iTunes RSS Feed 最多获取 500 条评论 (10 页 × 50 条)
- 仅包含有**文字内容**的评论 (纯打分不包含)
- 新发表的评论有约 24 小时延迟
- 国内 IP 浏览器只能访问中国 App Store (网页限制)

## API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/analyze?url=...&use_cache=true` | 启动分析流水线 (SSE 流式推送进度) |
| GET | `/api/health` | 健康检查 + LLM 配置状态 |
| GET | `/api/cache` | 获取预采集缓存数据 |
| GET | `/api/results/{chain}` | 获取指定链路保存的结果 |
| GET | `/api/config-guide` | 获取 LLM 配置引导信息 |
| GET | `/docs` | Swagger API 文档 |

### SSE 事件格式

分析流水线通过 Server-Sent Events 实时推送进度：

```
event: progress
data: {"chain":"collect","chain_name":"链路1: 数据采集与验证","percent":45,"message":"正在采集...","status":"running"}

event: chain_result
data: {"chain":"collect","data":{...}}

event: complete
data: {"summary":{"total_reviews":40,"total_problems":6,...}}

event: error
data: {"message":"...","traceback":"..."}
```

## v2.0 核心特性

### 5 链路架构

传统 6 阶段流水线合并为更符合业务逻辑的 5 链路：
- 链路2 合并了清洗和分类（都属于"认知提取"层）
- 链路4 合并了 PRD 和测试用例生成（都属于"交付物"层）
- 链路5 新增反思与溯源校验，不通过时自动回退链路4重新生成

### 自动回退重试

链路5 校验不通过时，自动回退到链路4重新生成 PRD 和测试用例，最多重试 `MAX_RETRY_COUNT` 次（默认2次），确保输出质量。

### 完整的可追溯链

```
原始评论 → 清洗分类 → 问题分析（source_reviews）→ PRD需求（source_reviews）→ 测试用例（req_id + source_reviews）
```

## 防幻觉策略

LLM 生成内容时的可靠性保障：

1. Prompt 要求 LLM **仅基于提供的评论数据**生成，不得编造
2. 每个 PRD 需求必须附带 **至少 2 条**来源评论引用
3. 每个测试用例必须关联 **PRD 需求**和**来源评论**
4. LLM 不可用时**自动降级**为规则模板 (不依赖 LLM)
5. 原始评论数据始终保留在 `backend/data/` 下，可随时溯源验证
6. **链路5 校验层**：自动检查绑定率和覆盖率，不通过则回退重试

## License

MIT
