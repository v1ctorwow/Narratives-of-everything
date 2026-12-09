import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { sessionApi } from '@/api'
import { getToken } from '@/api/http'
import type { Branch, Session, Stats, StoryNode, TreeData, WsEnvelope } from '@/types'

export const useStoryStore = defineStore('story', () => {
  const session = ref<Session | null>(null)
  const branches = ref<Branch[]>([])
  const branchId = ref<number | null>(null)
  const nodes = ref<StoryNode[]>([])
  const stats = ref<Stats | null>(null)
  const connected = ref(false)
  const lastRound = ref(0)
  const lastError = ref('')
  const busy = ref(false)

  let socket: WebSocket | null = null
  let retryDelay = 1000
  let reconnectTimer: number | undefined
  let manualClose = false
  let lastSeq = 0
  const seenSeq = new Set<number>()

  const currentBranch = computed(
    () => branches.value.find((branch) => branch.id === branchId.value) ?? null,
  )
  const rounds = computed(() => [...new Set(nodes.value.map((node) => node.round))].sort((a, b) => a - b))

  function reset() {
    manualClose = true
    socket?.close()
    socket = null
    session.value = null
    branches.value = []
    branchId.value = null
    nodes.value = []
    stats.value = null
    connected.value = false
    lastRound.value = 0
    lastSeq = 0
    seenSeq.clear()
  }

  async function refresh() {
    if (!session.value) return
    const tree: TreeData = await sessionApi.tree(session.value.id, branchId.value ?? undefined)
    branches.value = tree.branches
    if (!branchId.value) {
      branchId.value = tree.branches.find((b) => b.is_main)?.id ?? tree.branches[0]?.id ?? null
    }
    nodes.value = tree.nodes
    lastRound.value = tree.nodes.reduce((max, node) => Math.max(max, node.round), 0)
    stats.value = await sessionApi.stats(session.value.id, branchId.value ?? undefined)
  }

  async function selectSession(target: Session) {
    reset()
    manualClose = false
    session.value = target
    branchId.value = null
    await refresh()
    if (branchId.value) connect()
  }

  function connect() {
    if (!session.value || !branchId.value) return
    manualClose = false
    socket?.close()
    const protocol = location.protocol === 'https:' ? 'wss' : 'ws'
    const url = `${protocol}://${location.host}/ws/story/${session.value.id}?branch_id=${
      branchId.value
    }&token=${encodeURIComponent(getToken())}&last_seq=${lastSeq}`
    socket = new WebSocket(url)
    socket.onopen = () => {
      connected.value = true
      retryDelay = 1000
    }
    socket.onmessage = (event) => {
      try {
        handleEnvelope(JSON.parse(event.data) as WsEnvelope)
      } catch {
        /* 忽略非 JSON 消息 */
      }
    }
    socket.onclose = () => {
      connected.value = false
      if (manualClose) return
      reconnectTimer = window.setTimeout(() => {
        retryDelay = Math.min(retryDelay * 2, 30000)
        connect()
      }, retryDelay)
    }
  }

  function handleEnvelope(envelope: WsEnvelope) {
    if (envelope.seq > 0) {
      if (seenSeq.has(envelope.seq)) return
      seenSeq.add(envelope.seq)
      lastSeq = Math.max(lastSeq, envelope.seq)
    }
    const data = envelope.data || {}
    if (envelope.type === 'line') {
      const node: StoryNode = {
        id: data.node_id,
        branch_id: envelope.branch_id,
        round: data.round,
        seq: data.seq,
        node_type: data.node_type,
        speaker_type: data.speaker_type,
        speaker_id: data.speaker_id,
        speaker_name: data.speaker_name,
        content: data.content,
        visibility: data.visibility,
      }
      if (!nodes.value.some((item) => item.id === node.id)) nodes.value.push(node)
    } else if (envelope.type === 'round_start') {
      lastRound.value = data.round
    } else if (envelope.type === 'round_end') {
      lastRound.value = data.round
      void refresh()
    } else if (envelope.type === 'state' && session.value) {
      session.value.status = data.status
    } else if (envelope.type === 'error') {
      lastError.value = `${data.code}: ${data.message}`
    }
  }

  async function start() {
    if (!session.value) return
    busy.value = true
    try {
      const data = await sessionApi.start(session.value.id)
      session.value.status = 'running'
      branchId.value = data.branch_id
      await refresh()
      connect()
    } finally {
      busy.value = false
    }
  }

  async function nextRound() {
    if (!session.value || !branchId.value) return
    busy.value = true
    try {
      await sessionApi.nextRound(session.value.id, branchId.value)
    } finally {
      busy.value = false
    }
  }

  async function pause() {
    if (!session.value || !branchId.value) return
    await sessionApi.pause(session.value.id, branchId.value)
    session.value.status = 'paused'
  }

  async function stop() {
    if (!session.value || !branchId.value) return
    await sessionApi.stop(session.value.id, branchId.value)
    session.value.status = 'finished'
  }

  function dispose() {
    manualClose = true
    if (reconnectTimer) window.clearTimeout(reconnectTimer)
    socket?.close()
    socket = null
  }

  async function switchBranch(target: number) {
    branchId.value = target
    lastSeq = 0
    seenSeq.clear()
    socket?.close()
    await refresh()
    connect()
  }

  async function intervene(
    mode: 'god' | 'command',
    targetCharId: number | null,
    text: string,
  ) {
    if (!session.value || !branchId.value) return null
    const result = await sessionApi.intervene(session.value.id, {
      branch_id: branchId.value,
      mode,
      target_char_id: targetCharId,
      text,
    })
    await switchBranch(result.new_branch_id)
    return result
  }

  async function forkAt(nodeId: number) {
    if (!session.value || !branchId.value) return null
    const result = await sessionApi.forkBranch(session.value.id, branchId.value, nodeId)
    await switchBranch(result.new_branch_id)
    return result
  }

  return {
    session,
    branches,
    branchId,
    nodes,
    stats,
    connected,
    lastRound,
    lastError,
    busy,
    currentBranch,
    rounds,
    selectSession,
    refresh,
    start,
    nextRound,
    pause,
    stop,
    dispose,
    connect,
    reset,
    switchBranch,
    intervene,
    forkAt,
  }
})
