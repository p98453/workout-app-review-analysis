import { defineStore } from 'pinia'
import { ref, reactive } from 'vue'

export const usePipelineStore = defineStore('pipeline', () => {
  const stages = reactive([
    { key: 'collect', name: '数据采集', icon: 'download', status: 'pending', percent: 0, message: '' },
    { key: 'clean', name: '数据清洗', icon: 'filter', status: 'pending', percent: 0, message: '' },
    { key: 'classify', name: '评论分类', icon: 'tag', status: 'pending', percent: 0, message: '' },
    { key: 'analyze', name: '问题分析', icon: 'chart', status: 'pending', percent: 0, message: '' },
    { key: 'prd', name: 'PRD 生成', icon: 'doc', status: 'pending', percent: 0, message: '' },
    { key: 'testcase', name: '测试用例', icon: 'check', status: 'pending', percent: 0, message: '' },
  ])

  const isRunning = ref(false)
  const activeTab = ref('progress')
  const stageResults = reactive({})
  const finalSummary = ref(null)
  const error = ref(null)

  function reset() {
    stages.forEach(s => {
      s.status = 'pending'
      s.percent = 0
      s.message = ''
    })
    isRunning.value = false
    activeTab.value = 'progress'
    Object.keys(stageResults).forEach(k => delete stageResults[k])
    finalSummary.value = null
    error.value = null
  }

  function updateStage(stageKey, updates) {
    const stage = stages.find(s => s.key === stageKey)
    if (stage) {
      Object.assign(stage, updates)
    }
  }

  function setStageResult(stageKey, data) {
    stageResults[stageKey] = data
  }

  return {
    stages,
    isRunning,
    activeTab,
    stageResults,
    finalSummary,
    error,
    reset,
    updateStage,
    setStageResult,
  }
})