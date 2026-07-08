<template>
  <div class="app">
    <header class="header">
      <div class="header-inner">
        <div class="logo">
          <span class="logo-icon">&#9670;</span>
          <h1>Review Analyzer</h1>
        </div>
        <div class="header-status">
          <span v-if="healthChecked && llmConfigured" class="status-badge status-on">
            &#9673; LLM 已配置
          </span>
          <span v-else-if="healthChecked" class="status-badge status-off">
            &#9888; LLM 未配置
          </span>
          <button v-if="healthChecked" class="btn-config-toggle" @click="showConfigGuide = !showConfigGuide">
            &#9881; {{ showConfigGuide ? '收起' : '配置' }}
          </button>
        </div>
        <p class="subtitle">App Store 用户评论智能分析平台</p>
      </div>
    </header>

    <!-- Config Banner — 未配置时警告 -->
    <section class="config-banner" v-if="healthChecked && !llmConfigured">
      <div class="config-card config-warning">
        <div class="config-left">
          <span class="config-icon">&#9888;</span>
          <div>
            <strong>LLM 未配置 — 当前使用规则模板模式</strong>
            <p>PRD 和测试用例将以规则模板生成。配置 LLM 可获更精准的 AI 驱动分析。</p>
          </div>
        </div>
        <div class="config-right">
          <button class="btn-offline-mode" @click="runOfflineAnalysis" :disabled="store.isRunning">
            &#9889; 离线演示
          </button>
        </div>
      </div>
    </section>

    <!-- Config Guide — 可展开 -->
    <section class="config-banner" v-if="healthChecked && showConfigGuide">
      <div class="config-guide">
        <div class="guide-header">
          &#128218; LLM 配置指南
          <span class="guide-status" v-if="llmConfigured">（当前：已配置 &#10003;）</span>
          <span class="guide-status guide-status-warn" v-else>（当前：未配置）</span>
        </div>
        <div class="guide-steps">
          <div class="guide-step">
            <span class="step-num">1</span>
            <div>
              <strong>复制配置模板</strong>
              <code>cp backend/.env.example backend/.env</code>
            </div>
          </div>
          <div class="guide-step">
            <span class="step-num">2</span>
            <div>
              <strong>编辑 backend/.env 填入 API Key</strong>
              <code>LLM_API_URL=https://api.openai.com/v1/chat/completions</code>
              <code>LLM_API_KEY=sk-your-api-key-here</code>
              <code>LLM_MODEL=gpt-4o-mini</code>
            </div>
          </div>
          <div class="guide-step">
            <span class="step-num">3</span>
            <div>
              <strong>重启后端服务</strong>
              <code>python run.py --all</code>
            </div>
          </div>
        </div>
        <div class="guide-providers">
          <strong>支持的 LLM 提供商：</strong>
          <div class="provider-tags">
            <span class="provider-tag">OpenAI</span>
            <span class="provider-tag">SiliconFlow</span>
            <span class="provider-tag">DeepSeek</span>
            <span class="provider-tag">火山引擎</span>
            <span class="provider-tag">其他兼容 /v1/chat/completions 接口</span>
          </div>
        </div>
        <p class="guide-note">不配置 LLM 也可正常使用 — 系统会自动降级为规则模板模式，并优先使用 <code>cache/sample_reviews.json</code> 缓存数据。</p>
      </div>
    </section>

    <main class="main">
      <!-- Input Section -->
      <section class="input-section">
        <div class="input-card">
          <div class="input-row">
            <div class="url-input-wrapper">
              <span class="input-icon">&#128269;</span>
              <input
                v-model="appUrl"
                type="text"
                placeholder="输入 App Store 链接..."
                class="url-input"
                :disabled="store.isRunning"
                @keyup.enter="startAnalysis"
              />
            </div>
            <button
              class="btn-start"
              :class="{ running: store.isRunning }"
              :disabled="store.isRunning || !appUrl.trim()"
              @click="startAnalysis"
            >
              <span v-if="!store.isRunning">&#9654; 开始分析</span>
              <span v-else class="spinner"></span>
            </button>
          </div>
          <p class="input-hint">
            支持链接格式：apps.apple.com/{country}/app/{name}/id{app_id}
          </p>
        </div>
      </section>

      <!-- Pipeline Section -->
      <section class="pipeline-section">
        <div class="pipeline">
          <div
            v-for="(stage, idx) in store.stages"
            :key="stage.key"
            class="pipeline-node"
            :class="[stage.status, { first: idx === 0, last: idx === store.stages.length - 1 }]"
          >
            <div class="node-connector" v-if="idx > 0"></div>
            <div class="node-circle">
              <span class="node-icon" v-html="getIcon(stage)"></span>
              <span class="node-check" v-if="stage.status === 'completed'">&#10003;</span>
              <span class="node-spin" v-if="stage.status === 'running'"></span>
            </div>
            <div class="node-info">
              <span class="node-name">{{ stage.name }}</span>
              <span class="node-status-text">{{ getStatusText(stage) }}</span>
            </div>
            <div class="node-progress" v-if="stage.status === 'running'">
              <div class="progress-bar">
                <div class="progress-fill" :style="{ width: stage.percent + '%' }"></div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- Error Display -->
      <section class="error-section" v-if="store.error">
        <div class="error-card">
          <span class="error-icon">&#9888;</span>
          <div>
            <strong>执行出错</strong>
            <p>{{ store.error }}</p>
          </div>
        </div>
      </section>

      <!-- Results Section -->
      <section class="results-section" v-if="hasResults">
        <div class="tabs">
          <button
            v-for="tab in tabs"
            :key="tab.key"
            class="tab-btn"
            :class="{ active: store.activeTab === tab.key }"
            @click="store.activeTab = tab.key"
          >
            {{ tab.label }}
            <span class="tab-badge" v-if="tab.badge">{{ tab.badge }}</span>
          </button>
        </div>

        <div class="tab-content">
          <!-- Progress Tab -->
          <div v-if="store.activeTab === 'progress'" class="progress-detail">
            <div v-for="stage in store.stages" :key="stage.key" class="stage-detail-card">
              <div class="stage-detail-header">
                <span class="stage-dot" :class="stage.status"></span>
                <strong>{{ stage.name }}</strong>
                <span class="stage-status-badge" :class="stage.status">{{ getStatusText(stage) }}</span>
              </div>
              <p class="stage-message" v-if="stage.message">{{ stage.message }}</p>
            </div>
          </div>

          <!-- Raw Data Tab -->
          <div v-if="store.activeTab === 'raw'" class="data-view">
            <div class="data-header">
              <h3>原始评论数据</h3>
              <span class="data-count" v-if="store.stageResults.collect">
                {{ store.stageResults.collect.total_reviews }} 条
              </span>
            </div>
            <div class="data-meta" v-if="store.stageResults.collect?.metadata">
              <div class="meta-item">
                <span class="meta-label">App</span>
                <span class="meta-value">{{ store.stageResults.collect.metadata.app_name }}</span>
              </div>
              <div class="meta-item">
                <span class="meta-label">评分</span>
                <span class="meta-value">{{ store.stageResults.collect.metadata.average_rating }} / 5</span>
              </div>
              <div class="meta-item">
                <span class="meta-label">版本</span>
                <span class="meta-value">{{ store.stageResults.collect.metadata.current_version }}</span>
              </div>
            </div>
            <div class="table-wrapper" v-if="store.stageResults.collect?.sample_reviews">
              <table>
                <thead>
                  <tr>
                    <th>评分</th>
                    <th>标题</th>
                    <th>作者</th>
                    <th>日期</th>
                    <th>内容</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="r in store.stageResults.collect.sample_reviews" :key="r.review_id">
                    <td><span class="rating-badge" :class="'r' + r.rating">{{ r.rating }}★</span></td>
                    <td class="td-title">{{ r.title }}</td>
                    <td>{{ r.author }}</td>
                    <td class="td-date">{{ formatDate(r.date) }}</td>
                    <td class="td-content">{{ truncate(r.content, 100) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <!-- Cleaned Tab -->
          <div v-if="store.activeTab === 'cleaned'" class="data-view">
            <div class="data-header">
              <h3>清洗后数据</h3>
              <span class="data-count" v-if="store.stageResults.clean">
                {{ store.stageResults.clean.total_cleaned }} 条
              </span>
            </div>
            <div class="table-wrapper" v-if="store.stageResults.clean?.sample_cleaned">
              <table>
                <thead>
                  <tr>
                    <th>评分</th>
                    <th>标题</th>
                    <th>作者</th>
                    <th>语言</th>
                    <th>内容</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="r in store.stageResults.clean.sample_cleaned" :key="r.review_id">
                    <td><span class="rating-badge" :class="'r' + r.rating">{{ r.rating }}★</span></td>
                    <td class="td-title">{{ r.title }}</td>
                    <td>{{ r.author }}</td>
                    <td><span class="lang-badge">{{ r.language }}</span></td>
                    <td class="td-content">{{ truncate(r.content, 100) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <!-- Classified Tab -->
          <div v-if="store.activeTab === 'classified'" class="data-view">
            <div class="data-header">
              <h3>分类结果</h3>
              <span class="data-count" v-if="store.stageResults.classify">
                {{ store.stageResults.classify.total_classified }} 条
              </span>
            </div>
            <div class="table-wrapper" v-if="store.stageResults.classify?.sample_classified">
              <table>
                <thead>
                  <tr>
                    <th>评分</th>
                    <th>情感</th>
                    <th>问题类型</th>
                    <th>紧急度</th>
                    <th>内容</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="r in store.stageResults.classify.sample_classified" :key="r.review_id">
                    <td><span class="rating-badge" :class="'r' + r.rating">{{ r.rating }}★</span></td>
                    <td><span class="sentiment-badge" :class="r.sentiment">{{ sentimentLabel(r.sentiment) }}</span></td>
                    <td>
                      <span v-for="t in r.issue_types" :key="t" class="issue-tag">{{ issueLabel(t) }}</span>
                    </td>
                    <td><span class="urgency-badge" :class="r.urgency">{{ urgencyLabel(r.urgency) }}</span></td>
                    <td class="td-content">{{ truncate(r.content, 80) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <!-- Analysis Tab -->
          <div v-if="store.activeTab === 'analysis'" class="data-view">
            <div class="data-header">
              <h3>分析报告</h3>
            </div>
            <div class="summary-grid" v-if="store.stageResults.analyze?.summary">
              <div class="summary-card">
                <span class="summary-value">{{ store.stageResults.analyze.summary.total_reviews }}</span>
                <span class="summary-label">分析评论数</span>
              </div>
              <div class="summary-card">
                <span class="summary-value">{{ store.stageResults.analyze.summary.average_rating }}</span>
                <span class="summary-label">平均评分</span>
              </div>
              <div class="summary-card">
                <span class="summary-value">{{ store.stageResults.analyze.problems?.length || 0 }}</span>
                <span class="summary-label">识别问题领域</span>
              </div>
            </div>
            <div class="problems-list" v-if="store.stageResults.analyze?.problems">
              <div
                v-for="p in store.stageResults.analyze.problems"
                :key="p.issue_type"
                class="problem-card"
              >
                <div class="problem-header">
                  <h4>{{ p.title }}</h4>
                  <span class="severity-badge" :class="severityClass(p.severity)">
                    严重度 {{ (p.severity * 100).toFixed(0) }}%
                  </span>
                </div>
                <p class="problem-desc">{{ p.description }}</p>
                <div class="problem-stats">
                  <span>{{ p.count }} 条评论</span>
                  <span>{{ p.percentage }}%</span>
                  <span>均分 {{ p.avg_rating }}</span>
                </div>
                <div class="source-reviews" v-if="p.source_reviews?.length">
                  <span class="source-label">来源评论:</span>
                  <div v-for="sr in p.source_reviews.slice(0, 2)" :key="sr.review_id" class="source-item">
                    <span class="source-rating">[{{ sr.rating }}★]</span>
                    {{ truncate(sr.content, 120) }}
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- PRD Tab -->
          <div v-if="store.activeTab === 'prd'" class="data-view">
            <div class="data-header">
              <h3>{{ store.stageResults.prd?.prd_title || '产品需求文档' }}</h3>
            </div>
            <p class="prd-overview" v-if="store.stageResults.prd?.overview">
              {{ store.stageResults.prd.overview }}
            </p>
            <div class="version-plan" v-if="store.stageResults.prd?.version_plan">
              <h4>版本发布计划</h4>
              <div v-for="vp in store.stageResults.prd.version_plan" :key="vp.version" class="version-card">
                <span class="version-tag">{{ vp.version }}</span>
                <span>{{ vp.timeline }}</span>
                <div class="version-reqs">
                  <span v-for="rid in vp.requirements" :key="rid" class="req-tag">{{ rid }}</span>
                </div>
              </div>
            </div>
            <div class="req-list" v-if="store.stageResults.prd?.requirements">
              <h4>需求列表</h4>
              <div v-for="req in store.stageResults.prd.requirements" :key="req.id" class="req-card">
                <div class="req-header">
                  <span class="req-id">{{ req.id }}</span>
                  <span class="priority-badge" :class="req.priority">{{ req.priority }}</span>
                  <span class="category-badge">{{ req.category }}</span>
                </div>
                <h5>{{ req.title }}</h5>
                <p>{{ req.description }}</p>
                <div class="req-source" v-if="req.source_reviews?.length">
                  <span class="source-label">来源评论:</span>
                  <div v-for="sr in req.source_reviews.slice(0, 2)" :key="sr.review_id" class="source-item">
                    [{{ sr.review_id }}] {{ sr.author }}: {{ truncate(sr.content_summary, 100) }}
                  </div>
                </div>
                <div class="req-acceptance" v-if="req.acceptance_criteria?.length">
                  <span class="source-label">验收标准:</span>
                  <ul>
                    <li v-for="ac in req.acceptance_criteria" :key="ac">{{ ac }}</li>
                  </ul>
                </div>
              </div>
            </div>
          </div>

          <!-- Test Cases Tab -->
          <div v-if="store.activeTab === 'testcase'" class="data-view">
            <div class="data-header">
              <h3>测试用例</h3>
              <span class="data-count" v-if="store.stageResults.testcase">
                {{ store.stageResults.testcase.total_testcases || store.stageResults.testcase.testcases?.length }} 条
              </span>
            </div>
            <div class="tc-list" v-if="store.stageResults.testcase?.testcases">
              <div v-for="tc in store.stageResults.testcase.testcases" :key="tc.id" class="tc-card">
                <div class="tc-header">
                  <span class="tc-id">{{ tc.id }}</span>
                  <span class="priority-badge" :class="tc.priority">{{ tc.priority }}</span>
                  <span class="req-tag">{{ tc.req_id }}</span>
                </div>
                <h5>{{ tc.title }}</h5>
                <div class="tc-detail">
                  <div class="tc-section">
                    <strong>前置条件:</strong> {{ tc.precondition }}
                  </div>
                  <div class="tc-section">
                    <strong>测试步骤:</strong>
                    <ol>
                      <li v-for="step in tc.steps" :key="step">{{ step }}</li>
                    </ol>
                  </div>
                  <div class="tc-section">
                    <strong>预期结果:</strong> {{ tc.expected_result }}
                  </div>
                </div>
                <div class="tc-source" v-if="tc.source_reviews?.length">
                  <span class="source-label">来源评论:</span>
                  <div v-for="sr in tc.source_reviews" :key="sr.review_id" class="source-item">
                    [{{ sr.review_id }}] {{ truncate(sr.content, 100) }}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- Final Summary -->
      <section class="summary-section" v-if="store.finalSummary">
        <div class="final-card">
          <h3>&#10003; 分析完成</h3>
          <div class="final-stats">
            <div class="final-stat">
              <span class="final-value">{{ store.finalSummary.total_reviews }}</span>
              <span class="final-label">评论采集</span>
            </div>
            <div class="final-stat">
              <span class="final-value">{{ store.finalSummary.total_problems }}</span>
              <span class="final-label">问题识别</span>
            </div>
            <div class="final-stat">
              <span class="final-value">{{ store.finalSummary.total_requirements }}</span>
              <span class="final-label">产品需求</span>
            </div>
            <div class="final-stat">
              <span class="final-value">{{ store.finalSummary.total_testcases }}</span>
              <span class="final-label">测试用例</span>
            </div>
          </div>
        </div>
      </section>
    </main>

    <footer class="footer">
      <p>数据来源: Apple iTunes RSS Feed API | 仅包含有文字内容的评论</p>
    </footer>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { usePipelineStore } from './stores/pipeline.js'

const store = usePipelineStore()
const appUrl = ref('https://apps.apple.com/us/app/workout-for-women-home-gym/id839285684')

// ── LLM 配置状态 ──
const llmConfigured = ref(false)
const healthChecked = ref(false)
const showConfigGuide = ref(false)

onMounted(async () => {
  try {
    const resp = await fetch('/api/health')
    const data = await resp.json()
    llmConfigured.value = data.llm_configured
  } catch {
    // 后端未启动，不做处理
  }
  healthChecked.value = true
})

const hasResults = computed(() => {
  return Object.keys(store.stageResults).length > 0 || store.finalSummary
})

const tabs = computed(() => {
  const result = [{ key: 'progress', label: '进度' }]
  if (store.stageResults.collect) result.push({ key: 'raw', label: '原始数据' })
  if (store.stageResults.clean) result.push({ key: 'cleaned', label: '清洗后' })
  if (store.stageResults.classify) result.push({ key: 'classified', label: '分类结果' })
  if (store.stageResults.analyze) result.push({ key: 'analysis', label: '分析报告' })
  if (store.stageResults.prd) result.push({ key: 'prd', label: 'PRD' })
  if (store.stageResults.testcase) result.push({ key: 'testcase', label: '测试用例' })
  return result
})

function getIcon(stage) {
  const icons = {
    download: '&#8595;', filter: '&#9776;', tag: '#',
    chart: '&#9783;', doc: '&#9633;', check: '&#10003;',
  }
  return icons[stage.icon] || '&#9679;'
}

function getStatusText(stage) {
  const map = {
    pending: '等待中', running: '进行中', completed: '已完成', error: '出错',
  }
  return map[stage.status] || ''
}

function formatDate(dateStr) {
  if (!dateStr) return ''
  try {
    return new Date(dateStr).toLocaleDateString('zh-CN')
  } catch { return dateStr.slice(0, 10) }
}

function truncate(text, len) {
  if (!text) return ''
  return text.length > len ? text.slice(0, len) + '...' : text
}

function sentimentLabel(s) {
  return { positive: '正面', neutral: '中性', negative: '负面' }[s] || s
}

function issueLabel(t) {
  const map = {
    pricing_complaint: '付费问题', content_issue: '内容问题',
    feature_request: '功能建议', language_issue: '语言问题',
    ux_issue: '体验问题', video_guide_request: '缺少视频',
    subscription_issue: '订阅问题', praise: '好评', other: '其他',
  }
  return map[t] || t
}

function urgencyLabel(u) {
  return { critical: '紧急', high: '高', medium: '中', low: '低' }[u] || u
}

function severityClass(sev) {
  if (sev > 0.5) return 'high'
  if (sev > 0.3) return 'medium'
  return 'low'
}

async function runOfflineAnalysis() {
  // 离线模式：使用缓存数据运行完整分析流水线
  if (store.isRunning) return
  store.reset()
  store.isRunning = true

  try {
    const response = await fetch(
      `/api/analyze?url=${encodeURIComponent(appUrl.value.trim())}&use_cache=true`
    )
    await consumeSSEStream(response)
  } catch (e) {
    store.error = (e.message || '').includes('fetch')
      ? '后端服务未启动，请先运行 python run.py'
      : e.message
  } finally {
    store.isRunning = false
  }
}

async function startAnalysis() {
  if (!appUrl.value.trim() || store.isRunning) return
  store.reset()
  store.isRunning = true

  try {
    const response = await fetch(
      `/api/analyze?url=${encodeURIComponent(appUrl.value.trim())}`
    )
    await consumeSSEStream(response)
  } catch (e) {
    store.error = (e.message || '').includes('fetch')
      ? '后端服务未启动，请先运行 python run.py'
      : e.message
  } finally {
    store.isRunning = false
  }
}

async function consumeSSEStream(response) {
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split('\n')
    buffer = lines.pop() || ''

    let eventType = ''
    for (const line of lines) {
      if (line.startsWith('event: ')) {
        eventType = line.slice(7).trim()
      } else if (line.startsWith('data: ')) {
        try {
          const data = JSON.parse(line.slice(6))
          handleSSEEvent(eventType, data)
        } catch (e) {
          console.error('SSE parse error:', e)
        }
      }
    }
  }
}

function handleSSEEvent(eventType, data) {
  switch (eventType) {
    case 'progress':
      store.updateStage(data.stage, {
        status: data.status === 'completed' ? 'completed' : 'running',
        percent: data.percent,
        message: data.message,
      })
      break
    case 'stage_result':
      store.setStageResult(data.stage, data.data)
      store.updateStage(data.stage, { status: 'completed', percent: 100 })
      break
    case 'complete':
      store.finalSummary = data.summary
      break
    case 'error':
      store.error = data.message
      break
  }
}
</script>

<style>
/* ===== CSS Variables / Design Tokens ===== */
:root {
  --bg-deep: #0B1120;
  --bg-slate: #1A2332;
  --bg-slate-light: #243447;
  --border-subtle: #1E2D3D;
  --accent-blue: #38BDF8;
  --accent-blue-dim: #0C4A6E;
  --accent-emerald: #10B981;
  --accent-emerald-dim: #064E3B;
  --accent-amber: #F59E0B;
  --accent-amber-dim: #78350F;
  --accent-rose: #F43F5E;
  --accent-rose-dim: #881337;
  --text-primary: #E2E8F0;
  --text-secondary: #94A3B8;
  --text-muted: #64748B;
  --font-display: 'JetBrains Mono', monospace;
  --font-body: 'Inter', -apple-system, sans-serif;
  --radius-sm: 6px;
  --radius-md: 10px;
  --radius-lg: 16px;
  --shadow-card: 0 1px 3px rgba(0,0,0,0.4);
}

/* ===== Reset & Base ===== */
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

body {
  font-family: var(--font-body);
  background: var(--bg-deep);
  color: var(--text-primary);
  line-height: 1.6;
  -webkit-font-smoothing: antialiased;
}

/* ===== App Layout ===== */
.app {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

/* ===== Header ===== */
.header {
  background: var(--bg-slate);
  border-bottom: 1px solid var(--border-subtle);
  padding: 24px 0;
}
.header-inner {
  max-width: 1100px;
  margin: 0 auto;
  padding: 0 24px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
}
.logo {
  display: flex;
  align-items: center;
  gap: 12px;
}
.logo-icon {
  font-size: 28px;
  color: var(--accent-blue);
}
.logo h1 {
  font-family: var(--font-display);
  font-size: 22px;
  font-weight: 600;
  color: var(--text-primary);
  letter-spacing: -0.5px;
}
.subtitle {
  color: var(--text-secondary);
  font-size: 14px;
  margin-top: 4px;
  width: 100%;
}

/* ===== Header Status ===== */
.header-status {
  display: flex;
  align-items: center;
  gap: 10px;
}
.status-badge {
  font-family: var(--font-display);
  font-size: 12px;
  padding: 4px 12px;
  border-radius: 12px;
  font-weight: 500;
}
.status-on {
  background: var(--accent-emerald-dim);
  color: var(--accent-emerald);
}
.status-off {
  background: var(--accent-amber-dim);
  color: var(--accent-amber);
}
.btn-config-toggle {
  background: var(--bg-slate-light);
  color: var(--text-secondary);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 4px 12px;
  font-family: var(--font-body);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.2s;
}
.btn-config-toggle:hover {
  background: var(--border-subtle);
  color: var(--text-primary);
}

/* ===== Config Banner ===== */
.config-banner {
  max-width: 1100px;
  margin: 0 auto;
  padding: 0 24px;
}
.config-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  border-radius: var(--radius-md);
  padding: 16px 24px;
  margin-top: 20px;
  flex-wrap: wrap;
}
.config-warning {
  background: linear-gradient(135deg, var(--accent-amber-dim), rgba(245, 158, 11, 0.08));
  border: 1px solid rgba(245, 158, 11, 0.25);
}
.config-left {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  flex: 1;
  min-width: 260px;
}
.config-icon {
  font-size: 22px;
  color: var(--accent-amber);
  margin-top: 2px;
}
.config-left strong {
  display: block;
  font-size: 14px;
  color: var(--accent-amber);
  margin-bottom: 2px;
}
.config-left p {
  font-size: 12px;
  color: var(--text-secondary);
  line-height: 1.5;
}
.config-right {
  display: flex;
  gap: 8px;
  flex-shrink: 0;
}
.btn-offline-mode {
  background: var(--accent-emerald);
  color: #fff;
  border: none;
  border-radius: var(--radius-sm);
  padding: 8px 20px;
  font-family: var(--font-body);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
  white-space: nowrap;
}
.btn-offline-mode:hover:not(:disabled) {
  background: #34D399;
  transform: translateY(-1px);
}
.btn-offline-mode:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* Guide Panel */
.config-guide {
  background: var(--bg-slate);
  border: 1px solid var(--border-subtle);
  border-radius: 0 0 var(--radius-md) var(--radius-md);
  padding: 20px 24px;
  margin-top: -1px;
}
.guide-header {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
  margin-bottom: 16px;
}
.guide-steps {
  display: flex;
  flex-direction: column;
  gap: 14px;
  margin-bottom: 14px;
}
.guide-step {
  display: flex;
  align-items: flex-start;
  gap: 12px;
}
.step-num {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: var(--accent-blue-dim);
  color: var(--accent-blue);
  display: flex;
  align-items: center;
  justify-content: center;
  font-family: var(--font-display);
  font-size: 12px;
  font-weight: 600;
  flex-shrink: 0;
  margin-top: 1px;
}
.guide-step strong {
  display: block;
  font-size: 13px;
  color: var(--text-primary);
  margin-bottom: 3px;
}
.guide-step code {
  font-family: var(--font-display);
  font-size: 12px;
  background: var(--bg-deep);
  padding: 2px 8px;
  border-radius: 3px;
  color: var(--accent-blue);
}
.guide-note {
  font-size: 12px;
  color: var(--text-muted);
  line-height: 1.6;
}
.guide-note code {
  font-family: var(--font-display);
  font-size: 11px;
  background: var(--bg-deep);
  padding: 1px 6px;
  border-radius: 3px;
  color: var(--text-secondary);
}
.guide-status {
  font-size: 12px;
  color: var(--accent-emerald);
  margin-left: 6px;
}
.guide-status-warn {
  color: var(--accent-amber);
}
.guide-providers {
  margin-bottom: 12px;
}
.guide-providers strong {
  font-size: 13px;
  color: var(--text-primary);
}
.provider-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}
.provider-tag {
  font-size: 11px;
  padding: 3px 10px;
  border-radius: 12px;
  background: var(--accent-blue-dim);
  color: var(--accent-blue);
  font-family: var(--font-display);
}

/* ===== Main ===== */
.main {
  flex: 1;
  max-width: 1100px;
  margin: 0 auto;
  padding: 32px 24px;
  width: 100%;
}

/* ===== Input Section ===== */
.input-card {
  background: var(--bg-slate);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg);
  padding: 24px;
}
.input-row {
  display: flex;
  gap: 12px;
}
.url-input-wrapper {
  flex: 1;
  display: flex;
  align-items: center;
  background: var(--bg-deep);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 0 16px;
  transition: border-color 0.2s;
}
.url-input-wrapper:focus-within {
  border-color: var(--accent-blue);
}
.input-icon {
  font-size: 18px;
  margin-right: 10px;
  opacity: 0.5;
}
.url-input {
  flex: 1;
  background: none;
  border: none;
  color: var(--text-primary);
  font-family: var(--font-display);
  font-size: 14px;
  padding: 14px 0;
  outline: none;
}
.url-input::placeholder {
  color: var(--text-muted);
}
.btn-start {
  display: flex;
  align-items: center;
  gap: 8px;
  background: var(--accent-blue);
  color: var(--bg-deep);
  border: none;
  border-radius: var(--radius-md);
  padding: 0 28px;
  font-family: var(--font-body);
  font-size: 15px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
  white-space: nowrap;
}
.btn-start:hover:not(:disabled) {
  background: #7DD3FC;
  transform: translateY(-1px);
}
.btn-start:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.btn-start.running {
  background: var(--accent-blue-dim);
}
.input-hint {
  color: var(--text-muted);
  font-size: 12px;
  margin-top: 12px;
}

/* ===== Pipeline ===== */
.pipeline-section {
  margin-top: 32px;
}
.pipeline {
  display: flex;
  align-items: flex-start;
  justify-content: center;
  gap: 0;
  padding: 32px 0;
  overflow-x: auto;
}
.pipeline-node {
  display: flex;
  flex-direction: column;
  align-items: center;
  position: relative;
  min-width: 120px;
}
.node-connector {
  position: absolute;
  top: 24px;
  right: 50%;
  width: calc(100% + 8px);
  height: 2px;
  background: var(--border-subtle);
  z-index: 0;
}
.pipeline-node.completed .node-connector {
  background: var(--accent-emerald);
}
.pipeline-node.running .node-connector {
  background: linear-gradient(90deg, var(--accent-emerald), var(--accent-blue));
}
.node-circle {
  width: 48px;
  height: 48px;
  border-radius: 50%;
  background: var(--bg-slate);
  border: 2px solid var(--border-subtle);
  display: flex;
  align-items: center;
  justify-content: center;
  position: relative;
  z-index: 1;
  transition: all 0.3s;
}
.pipeline-node.running .node-circle {
  border-color: var(--accent-blue);
  box-shadow: 0 0 16px rgba(56, 189, 248, 0.3);
}
.pipeline-node.completed .node-circle {
  border-color: var(--accent-emerald);
  background: var(--accent-emerald-dim);
}
.node-icon {
  font-size: 18px;
  color: var(--text-muted);
}
.pipeline-node.completed .node-icon {
  display: none;
}
.pipeline-node.completed .node-check {
  display: block;
  color: var(--accent-emerald);
  font-size: 20px;
  font-weight: 700;
}
.node-check { display: none; }
.node-spin {
  width: 44px;
  height: 44px;
  border-radius: 50%;
  border: 2px solid transparent;
  border-top-color: var(--accent-blue);
  animation: spin 0.8s linear infinite;
  position: absolute;
}
@keyframes spin { to { transform: rotate(360deg); } }
.node-info {
  margin-top: 12px;
  text-align: center;
}
.node-name {
  display: block;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-secondary);
}
.pipeline-node.running .node-name { color: var(--accent-blue); }
.pipeline-node.completed .node-name { color: var(--accent-emerald); }
.node-status-text {
  display: block;
  font-size: 11px;
  color: var(--text-muted);
  margin-top: 2px;
}
.node-progress {
  margin-top: 8px;
  width: 100%;
}
.progress-bar {
  height: 3px;
  background: var(--bg-slate-light);
  border-radius: 2px;
  overflow: hidden;
}
.progress-fill {
  height: 100%;
  background: var(--accent-blue);
  border-radius: 2px;
  transition: width 0.5s ease;
}

/* ===== Error ===== */
.error-card {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  background: var(--accent-rose-dim);
  border: 1px solid var(--accent-rose);
  border-radius: var(--radius-md);
  padding: 16px 20px;
  margin-top: 24px;
}
.error-icon { font-size: 20px; }
.error-card strong { color: var(--accent-rose); }
.error-card p { color: var(--text-secondary); font-size: 13px; margin-top: 4px; }

/* ===== Results ===== */
.results-section {
  margin-top: 32px;
}
.tabs {
  display: flex;
  gap: 4px;
  border-bottom: 1px solid var(--border-subtle);
  padding-bottom: 0;
  overflow-x: auto;
}
.tab-btn {
  background: none;
  border: none;
  color: var(--text-muted);
  font-family: var(--font-body);
  font-size: 13px;
  font-weight: 500;
  padding: 10px 16px;
  cursor: pointer;
  border-bottom: 2px solid transparent;
  transition: all 0.2s;
  white-space: nowrap;
  display: flex;
  align-items: center;
  gap: 6px;
}
.tab-btn:hover { color: var(--text-secondary); }
.tab-btn.active {
  color: var(--accent-blue);
  border-bottom-color: var(--accent-blue);
}
.tab-badge {
  background: var(--accent-blue-dim);
  color: var(--accent-blue);
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 10px;
  font-family: var(--font-display);
}
.tab-content {
  background: var(--bg-slate);
  border: 1px solid var(--border-subtle);
  border-top: none;
  border-radius: 0 0 var(--radius-md) var(--radius-md);
  padding: 24px;
  min-height: 300px;
}

/* ===== Data View ===== */
.data-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 20px;
}
.data-header h3 {
  font-family: var(--font-display);
  font-size: 16px;
  font-weight: 600;
}
.data-count {
  font-family: var(--font-display);
  font-size: 13px;
  color: var(--accent-blue);
  background: var(--accent-blue-dim);
  padding: 2px 10px;
  border-radius: 12px;
}
.data-meta {
  display: flex;
  gap: 24px;
  margin-bottom: 20px;
}
.meta-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.meta-label {
  font-size: 11px;
  color: var(--text-muted);
  text-transform: uppercase;
  letter-spacing: 0.5px;
}
.meta-value {
  font-family: var(--font-display);
  font-size: 14px;
  color: var(--text-primary);
}

/* ===== Table ===== */
.table-wrapper {
  overflow-x: auto;
}
table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}
th {
  text-align: left;
  padding: 10px 12px;
  color: var(--text-muted);
  font-weight: 500;
  font-size: 11px;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  border-bottom: 1px solid var(--border-subtle);
}
td {
  padding: 10px 12px;
  border-bottom: 1px solid var(--border-subtle);
  color: var(--text-secondary);
}
tr:hover td { background: rgba(56, 189, 248, 0.03); }
.td-title { font-weight: 500; color: var(--text-primary); max-width: 150px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.td-date { font-family: var(--font-display); font-size: 12px; white-space: nowrap; }
.td-content { max-width: 250px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

/* ===== Badges ===== */
.rating-badge {
  font-family: var(--font-display);
  font-size: 12px;
  padding: 2px 8px;
  border-radius: 4px;
  font-weight: 600;
}
.rating-badge.r5, .rating-badge.r4 { background: var(--accent-emerald-dim); color: var(--accent-emerald); }
.rating-badge.r3 { background: var(--accent-amber-dim); color: var(--accent-amber); }
.rating-badge.r2, .rating-badge.r1 { background: var(--accent-rose-dim); color: var(--accent-rose); }
.lang-badge {
  font-family: var(--font-display);
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 3px;
  background: var(--bg-slate-light);
  color: var(--text-muted);
}
.sentiment-badge {
  font-size: 12px;
  padding: 2px 8px;
  border-radius: 4px;
  font-weight: 500;
}
.sentiment-badge.positive { background: var(--accent-emerald-dim); color: var(--accent-emerald); }
.sentiment-badge.neutral { background: var(--accent-amber-dim); color: var(--accent-amber); }
.sentiment-badge.negative { background: var(--accent-rose-dim); color: var(--accent-rose); }
.issue-tag {
  display: inline-block;
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 3px;
  background: var(--accent-blue-dim);
  color: var(--accent-blue);
  margin-right: 4px;
  margin-bottom: 2px;
}
.urgency-badge {
  font-size: 11px;
  padding: 2px 6px;
  border-radius: 3px;
  font-weight: 600;
}
.urgency-badge.critical { background: var(--accent-rose-dim); color: var(--accent-rose); }
.urgency-badge.high { background: rgba(244, 63, 94, 0.2); color: #FB7185; }
.urgency-badge.medium { background: var(--accent-amber-dim); color: var(--accent-amber); }
.urgency-badge.low { background: var(--bg-slate-light); color: var(--text-muted); }

/* ===== Summary Grid ===== */
.summary-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: 16px;
  margin-bottom: 24px;
}
.summary-card {
  background: var(--bg-deep);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 20px;
  text-align: center;
}
.summary-value {
  display: block;
  font-family: var(--font-display);
  font-size: 28px;
  font-weight: 600;
  color: var(--accent-blue);
}
.summary-label {
  display: block;
  font-size: 12px;
  color: var(--text-muted);
  margin-top: 4px;
}

/* ===== Problems ===== */
.problems-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.problem-card {
  background: var(--bg-deep);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 20px;
}
.problem-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}
.problem-header h4 {
  font-size: 15px;
  font-weight: 600;
}
.problem-desc {
  color: var(--text-secondary);
  font-size: 13px;
  margin-bottom: 12px;
}
.problem-stats {
  display: flex;
  gap: 16px;
  font-family: var(--font-display);
  font-size: 12px;
  color: var(--text-muted);
  margin-bottom: 12px;
}
.severity-badge {
  font-family: var(--font-display);
  font-size: 12px;
  padding: 3px 10px;
  border-radius: 4px;
  font-weight: 600;
}
.severity-badge.high { background: var(--accent-rose-dim); color: var(--accent-rose); }
.severity-badge.medium { background: var(--accent-amber-dim); color: var(--accent-amber); }
.severity-badge.low { background: var(--accent-blue-dim); color: var(--accent-blue); }

/* ===== Source Reviews ===== */
.source-label {
  font-size: 11px;
  color: var(--text-muted);
  text-transform: uppercase;
  letter-spacing: 0.5px;
  display: block;
  margin-bottom: 6px;
}
.source-item {
  font-size: 12px;
  color: var(--text-secondary);
  padding: 6px 10px;
  background: var(--bg-slate);
  border-radius: 4px;
  margin-bottom: 4px;
  border-left: 2px solid var(--accent-blue-dim);
}
.source-rating {
  color: var(--accent-amber);
  font-weight: 600;
}

/* ===== PRD ===== */
.prd-overview {
  color: var(--text-secondary);
  font-size: 14px;
  margin-bottom: 24px;
  line-height: 1.7;
}
.version-plan {
  margin-bottom: 24px;
}
.version-plan h4, .req-list h4 {
  font-family: var(--font-display);
  font-size: 14px;
  margin-bottom: 12px;
  color: var(--text-primary);
}
.version-card {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  background: var(--bg-deep);
  border-radius: var(--radius-sm);
  margin-bottom: 8px;
}
.version-tag {
  font-family: var(--font-display);
  font-size: 13px;
  font-weight: 600;
  color: var(--accent-blue);
  background: var(--accent-blue-dim);
  padding: 2px 10px;
  border-radius: 4px;
}
.version-reqs {
  display: flex;
  gap: 4px;
  margin-left: auto;
}
.req-tag {
  font-family: var(--font-display);
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 3px;
  background: var(--bg-slate-light);
  color: var(--text-muted);
}
.req-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.req-card {
  background: var(--bg-deep);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 20px;
}
.req-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}
.req-id {
  font-family: var(--font-display);
  font-size: 13px;
  font-weight: 600;
  color: var(--accent-blue);
}
.priority-badge {
  font-family: var(--font-display);
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 3px;
  font-weight: 600;
}
.priority-badge.P0 { background: var(--accent-rose-dim); color: var(--accent-rose); }
.priority-badge.P1 { background: var(--accent-amber-dim); color: var(--accent-amber); }
.priority-badge.P2 { background: var(--accent-blue-dim); color: var(--accent-blue); }
.priority-badge.P3 { background: var(--bg-slate-light); color: var(--text-muted); }
.category-badge {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 3px;
  background: var(--bg-slate-light);
  color: var(--text-muted);
}
.req-card h5 {
  font-size: 15px;
  font-weight: 600;
  margin-bottom: 6px;
}
.req-card p {
  color: var(--text-secondary);
  font-size: 13px;
  margin-bottom: 12px;
}
.req-source, .req-acceptance {
  margin-top: 12px;
}
.req-acceptance ul {
  list-style: disc;
  padding-left: 20px;
  color: var(--text-secondary);
  font-size: 13px;
}
.req-acceptance li {
  margin-bottom: 2px;
}

/* ===== Test Cases ===== */
.tc-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.tc-card {
  background: var(--bg-deep);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 20px;
}
.tc-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}
.tc-id {
  font-family: var(--font-display);
  font-size: 13px;
  font-weight: 600;
  color: var(--accent-emerald);
}
.tc-card h5 {
  font-size: 15px;
  font-weight: 600;
  margin-bottom: 12px;
}
.tc-detail {
  color: var(--text-secondary);
  font-size: 13px;
}
.tc-section {
  margin-bottom: 10px;
}
.tc-section strong {
  color: var(--text-primary);
  display: block;
  margin-bottom: 4px;
}
.tc-section ol {
  padding-left: 20px;
}
.tc-section li {
  margin-bottom: 2px;
}
.tc-source {
  margin-top: 12px;
}

/* ===== Stage Detail ===== */
.stage-detail-card {
  display: flex;
  flex-direction: column;
  padding: 12px 0;
  border-bottom: 1px solid var(--border-subtle);
}
.stage-detail-card:last-child { border-bottom: none; }
.stage-detail-header {
  display: flex;
  align-items: center;
  gap: 10px;
}
.stage-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--border-subtle);
}
.stage-dot.running { background: var(--accent-blue); box-shadow: 0 0 6px var(--accent-blue); }
.stage-dot.completed { background: var(--accent-emerald); }
.stage-status-badge {
  font-size: 11px;
  padding: 1px 8px;
  border-radius: 10px;
  margin-left: auto;
}
.stage-status-badge.pending { background: var(--bg-slate-light); color: var(--text-muted); }
.stage-status-badge.running { background: var(--accent-blue-dim); color: var(--accent-blue); }
.stage-status-badge.completed { background: var(--accent-emerald-dim); color: var(--accent-emerald); }
.stage-message {
  font-size: 12px;
  color: var(--text-muted);
  margin-top: 6px;
  margin-left: 18px;
}

/* ===== Final Summary ===== */
.summary-section {
  margin-top: 32px;
}
.final-card {
  background: linear-gradient(135deg, var(--accent-emerald-dim), var(--accent-blue-dim));
  border: 1px solid var(--accent-emerald);
  border-radius: var(--radius-lg);
  padding: 32px;
  text-align: center;
}
.final-card h3 {
  font-family: var(--font-display);
  font-size: 20px;
  color: var(--accent-emerald);
  margin-bottom: 24px;
}
.final-stats {
  display: flex;
  justify-content: center;
  gap: 40px;
}
.final-stat {
  display: flex;
  flex-direction: column;
  align-items: center;
}
.final-value {
  font-family: var(--font-display);
  font-size: 32px;
  font-weight: 700;
  color: var(--text-primary);
}
.final-label {
  font-size: 12px;
  color: var(--text-secondary);
  margin-top: 4px;
}

/* ===== Footer ===== */
.footer {
  text-align: center;
  padding: 24px;
  color: var(--text-muted);
  font-size: 12px;
  border-top: 1px solid var(--border-subtle);
}

/* ===== Spinner ===== */
.spinner {
  width: 18px;
  height: 18px;
  border: 2px solid transparent;
  border-top-color: var(--bg-deep);
  border-radius: 50%;
  animation: spin 0.6s linear infinite;
  display: inline-block;
}

/* ===== Responsive ===== */
@media (max-width: 768px) {
  .pipeline { flex-wrap: wrap; gap: 16px; }
  .node-connector { display: none; }
  .input-row { flex-direction: column; }
  .final-stats { flex-wrap: wrap; gap: 20px; }
  .data-meta { flex-direction: column; gap: 12px; }
}
</style>