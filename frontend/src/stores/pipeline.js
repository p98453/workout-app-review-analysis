import { defineStore } from 'pinia'
import { ref, reactive } from 'vue'

export const usePipelineStore = defineStore('pipeline', () => {
  // v2.0: 5 链路架构
  const chains = reactive([
    { key: 'collect',   name: '链路1: 数据采集与验证', icon: 'download', status: 'pending', percent: 0, message: '' },
    { key: 'cognition', name: '链路2: 认知提取与聚类', icon: 'filter',   status: 'pending', percent: 0, message: '' },
    { key: 'strategy',  name: '链路3: 战略博弈与规划', icon: 'chart',    status: 'pending', percent: 0, message: '' },
    { key: 'delivery',  name: '链路4: PRD与用例生成', icon: 'doc',      status: 'pending', percent: 0, message: '' },
    { key: 'validate',  name: '链路5: 反思与溯源校验', icon: 'check',    status: 'pending', percent: 0, message: '' },
  ])

  const isRunning = ref(false)
  const activeTab = ref('progress')
  const chainResults = reactive({})
  const finalSummary = ref(null)
  const error = ref(null)

  function reset() {
    chains.forEach(s => {
      s.status = 'pending'
      s.percent = 0
      s.message = ''
    })
    isRunning.value = false
    activeTab.value = 'progress'
    Object.keys(chainResults).forEach(k => delete chainResults[k])
    finalSummary.value = null
    error.value = null
  }

  function updateChain(chainKey, updates) {
    const chain = chains.find(s => s.key === chainKey)
    if (chain) {
      Object.assign(chain, updates)
    }
  }

  function setChainResult(chainKey, data) {
    chainResults[chainKey] = data
  }

  return {
    chains,
    isRunning,
    activeTab,
    chainResults,
    finalSummary,
    error,
    reset,
    updateChain,
    setChainResult,
  }
})