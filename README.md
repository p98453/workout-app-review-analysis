# App Store Review Analyzer

App Store 用户评论智能分析平台 — 输入应用链接，自动完成从数据采集到测试用例生成的 6 阶段分析流水线。

## 功能概览

```
App Store URL → [1.数据采集] → [2.数据清洗] → [3.评论分类] → [4.问题分析] → [5.PRD生成] → [6.测试用例]
```

| 阶段 | 功能 | 产出 |
|------|------|------|
| **数据采集** | Playwright 浏览器爬虫 + iTunes RSS Feed API 多源并行采集 | 原始评论数据 + App 元数据 |
| **数据清洗** | 去重、空内容过滤、评分标准化、语言检测 | 清洗后结构化评论 |
| **评论分类** | 情感分析（正面/中性/负面）、问题类型识别、紧急度评估 | 分类标签数据 |
| **问题分析** | 问题聚合统计、严重度评分、趋势分析 | 问题分析报告 |
| **PRD 生成** | 基于评论数据生成产品需求文档（支持 LLM 增强 + 规则模板降级） | 产品需求文档 |
| **测试用例** | 基于 PRD 需求生成可追溯测试用例（支持 LLM 增强 + 规则模板降级） | 测试用例集 |

## 技术栈

| 层级 | 技术 |
|------|------|
| 后端框架 | Python 3.10+ / FastAPI |
| 异步 HTTP | httpx |
| 浏览器爬虫 | Playwright (Chromium) |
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
│   ├── pipeline.py               # 6 阶段工作流编排
│   ├── .env                      # LLM 配置 (不提交到 Git)
│   ├── .env.example              # 配置模板 (提交到 Git)
│   ├── modules/
│   │   ├── collector.py          # 数据采集 (Playwright + RSS)
│   │   ├── cleaner.py            # 数据清洗
│   │   ├── classifier.py         # 评论分类
│   │   ├── analyzer.py           # 问题分析
│   │   ├── prd_generator.py      # PRD 生成
│   │   └── testcase_generator.py # 测试用例生成
│   └── utils/
│       ├── rss_client.py         # iTunes RSS 客户端
│       ├── playwright_scraper.py # Playwright 爬虫
│       ├── text_utils.py         # 文本处理
│       └── llm_client.py         # LLM 客户端
├── frontend/
│   └── src/
│       ├── App.vue               # 主界面 (单文件组件)
│       └── stores/pipeline.js    # Pinia 状态管理
├── cache/
│   └── sample_reviews.json       # 预采集缓存数据 (离线可用)
├── requirements.txt
├── run.py                        # 一键启动脚本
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

# 数据采集配置 (可选，有默认值)
MAX_REVIEW_PAGES=10
REQUEST_INTERVAL_SEC=1.0

# Playwright 爬虫配置 (可选，有默认值)
PLAYWRIGHT_HEADLESS=true
PLAYWRIGHT_MAX_SCROLLS=25
PLAYWRIGHT_SCROLL_DELAY=0.8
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

### 四级多源并行架构

系统采用四级数据采集策略，确保在国内网络环境下仍能获取评论数据：

| 优先级 | 数据源 | 方式 | 说明 |
|--------|--------|------|------|
| 1 | Playwright 浏览器爬虫 | 并行 | 爬取 CN App Store 评论页面 DOM |
| 2 | US iTunes RSS Feed API | 并行 | 获取美国商店评论 (JSON 格式) |
| 3 | CN iTunes RSS Feed API | 降级 | 国内商店后备接口 |
| 4 | 本地缓存数据 | 兜底 | `cache/sample_reviews.json` |

### 采集限制

- iTunes RSS Feed 每国最多获取 500 条评论 (10 页 × 50 条)
- 仅包含有**文字内容**的评论 (纯打分不包含)
- 新发表的评论有约 24 小时延迟
- 国内 IP 浏览器只能访问中国 App Store (网页限制)
- US RSS Feed 从国内访问时不稳定 (可用缓存兜底)

## API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/analyze?url=...` | 启动分析流水线 (SSE 流式推送进度) |
| GET | `/api/health` | 健康检查 + LLM 配置状态 |
| GET | `/api/cache` | 获取预采集缓存数据 |
| GET | `/api/results/{stage}` | 获取指定阶段的保存结果 |
| GET | `/docs` | Swagger API 文档 |

### SSE 事件格式

分析流水线通过 Server-Sent Events 实时推送进度：

```
event: progress
data: {"stage":"collect","percent":45,"message":"正在采集第2页...","status":"running"}

event: stage_result
data: {"stage":"collect","data":{...}}

event: complete
data: {"summary":{"total_reviews":40,"total_problems":6,...}}

event: error
data: {"message":"...","traceback":"..."}
```

## 防幻觉策略

LLM 生成内容时的可靠性保障：

1. Prompt 要求 LLM **仅基于提供的评论数据**生成，不得编造
2. 每个 PRD 需求必须附带 **至少 2 条**来源评论引用
3. 每个测试用例必须关联 **PRD 需求**和**来源评论**
4. LLM 不可用时**自动降级**为规则模板 (不依赖 LLM)
5. 原始评论数据始终保留在 `backend/data/` 下，可随时溯源验证

## License

MIT