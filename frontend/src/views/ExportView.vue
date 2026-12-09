<template>
  <div class="app-shell">
    <header class="topbar">
      <div class="brand">
        <div class="seal">万</div>
        <div>
          <div class="brand-name">万象叙事</div>
          <div class="brand-sub">导出与统计</div>
        </div>
      </div>
      <div class="context">
        <el-button text @click="backStory">← 推演</el-button>
        <span>项目 <strong>{{ project?.name || '—' }}</strong></span>
        <span class="divider"></span>
        <span>会话 <strong>{{ session?.name || '—' }}</strong></span>
      </div>
    </header>

    <main class="export-main">
      <div class="world-head">
        <div>
          <h1>导出与统计</h1>
          <p>按分支与轮次导出剧情，查看统计，并生成只读分享链接。</p>
        </div>
      </div>

      <div class="export-grid">
        <section class="panel">
          <div class="panel-head">
            <div class="panel-title">导出设置</div>
            <div class="panel-meta">4 种格式</div>
          </div>
          <div class="panel-body">
            <label class="field-label">分支</label>
            <el-select v-model="form.branch_id" style="width: 100%">
              <el-option
                v-for="branch in branches"
                :key="branch.id"
                :label="`${branch.name}${branch.is_main ? '（主线）' : ''}`"
                :value="branch.id"
              />
            </el-select>

            <label class="field-label">格式</label>
            <div class="format-grid">
              <button
                v-for="item in formats"
                :key="item.value"
                type="button"
                class="format-card"
                :class="{ active: form.format === item.value }"
                @click="form.format = item.value"
              >
                <b>{{ item.label }}</b>
                <span>{{ item.hint }}</span>
              </button>
            </div>

            <label class="field-label">轮次范围（可选）</label>
            <div class="range-row">
              <el-input-number v-model="form.start_round" :min="1" placeholder="起始" />
              <span>—</span>
              <el-input-number v-model="form.end_round" :min="1" placeholder="结束" />
            </div>

            <button class="btn-solid panel-save" :disabled="creating" @click="createExport">
              {{ creating ? '提交中…' : '开始导出' }}
            </button>
            <div class="footnote">导出为异步任务，完成后在右侧记录中下载。</div>
          </div>
        </section>

        <section class="panel">
          <div class="panel-head">
            <div class="panel-title">导出记录</div>
            <div class="panel-meta">{{ exports.length }} 条</div>
          </div>
          <div class="panel-body">
            <div v-if="exports.length === 0" class="empty">还没有导出记录。</div>
            <article v-for="task in exports" :key="task.id" class="export-item">
              <div class="export-row">
                <div>
                  <div class="export-title">{{ formatLabel(task.format) }} · #{{ task.id }}</div>
                  <div class="export-meta">
                    {{ formatTime(task.created_at) }} · 分支 #{{ task.branch_id }}
                  </div>
                </div>
                <span class="pill" :class="task.status">{{ statusText(task.status) }}</span>
              </div>
              <button
                v-if="task.status === 'done'"
                class="ghost-btn small"
                type="button"
                @click="download(task)"
              >
                下载文件
              </button>
            </article>
          </div>
        </section>

        <section class="panel">
          <div class="panel-head">
            <div class="panel-title">统计</div>
            <div class="panel-meta">当前分支</div>
          </div>
          <div class="panel-body">
            <div class="stats">
              <div class="stat"><div class="k">轮次</div><div class="v">{{ stats?.rounds ?? 0 }}</div></div>
              <div class="stat"><div class="k">节点</div><div class="v">{{ stats?.nodes ?? 0 }}</div></div>
              <div class="stat"><div class="k">分支</div><div class="v">{{ stats?.branches ?? branches.length }}</div></div>
              <div class="stat">
                <div class="k">Token</div>
                <div class="v">
                  {{ (stats?.prompt_tokens ?? 0) + (stats?.completion_tokens ?? 0) }}
                </div>
              </div>
            </div>

            <div class="section-label"><span>角色出场</span><span>节点数</span></div>
            <div v-for="item in speakerStats" :key="item.id" class="speaker-row">
              <span>{{ item.name }}</span>
              <b>{{ item.count }}</b>
            </div>
            <div v-if="speakerStats.length === 0" class="footnote">暂无角色出场数据。</div>

            <div class="section-label"><span>关键事件</span><span>{{ stats?.events?.length ?? 0 }}</span></div>
            <div v-for="(event, index) in stats?.events ?? []" :key="index" class="event-line">
              {{ event }}
            </div>
            <div v-if="(stats?.events?.length ?? 0) === 0" class="footnote">本分支暂无事件节点。</div>
          </div>
        </section>
      </div>

      <section class="panel export-share">
        <div class="panel-head">
          <div class="panel-title">只读分享</div>
          <div class="panel-meta">当前会话</div>
        </div>
        <div class="panel-body">
          <div class="share-create">
            <span class="footnote" style="margin: 0">生成链接后，任何人可在只读页面查看主线剧情。</span>
            <button class="btn-solid" :disabled="sharing" @click="createShare">
              {{ sharing ? '生成中…' : '生成分享链接' }}
            </button>
          </div>
          <div v-if="shareLinks.length === 0" class="footnote">暂无分享链接。</div>
          <div v-for="link in shareLinks" :key="link.id" class="share-item">
            <div class="share-url">{{ shareUrl(link) }}</div>
            <div class="share-meta">
              到期：{{ link.expire_at ? formatTime(link.expire_at) : '永久' }}
            </div>
            <div class="share-actions">
              <button type="button" @click="copyLink(link)">复制链接</button>
              <button type="button" class="danger" @click="revokeShare(link)">撤销</button>
            </div>
          </div>
        </div>
      </section>
    </main>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { characterApi, exportApi, projectApi, sessionApi, shareApi } from '@/api'
import type {
  Branch,
  Character,
  ExportTask,
  Project,
  Session,
  ShareLink,
  Stats,
} from '@/types'

const route = useRoute()
const router = useRouter()
const projectId = Number(route.params.projectId)
const sessionId = Number(route.params.sessionId)

const project = ref<Project | null>(null)
const session = ref<Session | null>(null)
const branches = ref<Branch[]>([])
const characters = ref<Character[]>([])
const exports = ref<ExportTask[]>([])
const stats = ref<Stats | null>(null)
const shareLinks = ref<ShareLink[]>([])
const creating = ref(false)
const sharing = ref(false)
const form = ref({
  branch_id: 0,
  format: 'md',
  start_round: undefined as number | undefined,
  end_round: undefined as number | undefined,
})

const formats = [
  { value: 'txt', label: '纯文本小说', hint: '章节 + 台词' },
  { value: 'md', label: 'Markdown', hint: '标题层级清晰' },
  { value: 'script', label: '分角色剧本', hint: '场景 + 对白' },
  { value: 'json', label: 'JSON', hint: '结构化数据' },
]

let pollTimer: number | undefined

const speakerStats = computed(() => {
  const bySpeaker = stats.value?.by_speaker ?? {}
  return Object.entries(bySpeaker)
    .map(([id, count]) => ({
      id: Number(id),
      name: characters.value.find((item) => item.id === Number(id))?.name || `角色 ${id}`,
      count,
    }))
    .sort((a, b) => b.count - a.count)
})

function statusText(status: string): string {
  return (
    {
      pending: '排队中',
      running: '生成中',
      done: '已完成',
      failed: '失败',
    }[status] ?? status
  )
}

function formatLabel(format: string): string {
  return formats.find((item) => item.value === format)?.label ?? format
}

function formatTime(value: string | null): string {
  if (!value) return '—'
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
}

function shareUrl(link: ShareLink): string {
  return `${location.origin}/share/${link.token}`
}

async function loadBase() {
  const [projects, sessionList] = await Promise.all([
    projectApi.list(),
    sessionApi.list(projectId),
  ])
  project.value = projects.find((item) => item.id === projectId) ?? null
  session.value = sessionList.find((item) => item.id === sessionId) ?? null
  if (!session.value) {
    throw new Error('会话不存在')
  }
  const [branchList, characterList] = await Promise.all([
    sessionApi.branches(sessionId),
    characterApi.list(projectId),
  ])
  branches.value = branchList
  characters.value = characterList
  form.value.branch_id =
    branchList.find((branch) => branch.is_main)?.id ?? branchList[0]?.id ?? 0
}

async function loadExports() {
  exports.value = await exportApi.list(sessionId)
}

async function loadStats() {
  stats.value = await sessionApi.stats(sessionId, form.value.branch_id || undefined)
}

async function loadShareLinks() {
  shareLinks.value = await shareApi.list(projectId)
}

async function createExport() {
  if (!form.value.branch_id) {
    ElMessage.warning('请选择分支')
    return
  }
  creating.value = true
  try {
    await exportApi.create(sessionId, {
      branch_id: form.value.branch_id,
      format: form.value.format,
      start_round: form.value.start_round,
      end_round: form.value.end_round,
    })
    await loadExports()
    startPolling()
    ElMessage.success('已提交导出任务')
  } catch (error) {
    ElMessage.error((error as Error).message)
  } finally {
    creating.value = false
  }
}

function startPolling() {
  if (pollTimer) return
  pollTimer = window.setInterval(async () => {
    await loadExports()
    if (!exports.value.some((task) => ['pending', 'running'].includes(task.status))) {
      window.clearInterval(pollTimer)
      pollTimer = undefined
    }
  }, 1500)
}

async function download(task: ExportTask) {
  try {
    const ext = task.format === 'script' ? 'script.txt' : task.format
    await exportApi.download(task.id, `${session.value?.name || 'export'}-${task.id}.${ext}`)
  } catch (error) {
    ElMessage.error((error as Error).message)
  }
}

async function createShare() {
  sharing.value = true
  try {
    await shareApi.create(projectId, {
      scope: 'session',
      target_id: sessionId,
      expire_days: 7,
    })
    await loadShareLinks()
    ElMessage.success('分享链接已生成')
  } catch (error) {
    ElMessage.error((error as Error).message)
  } finally {
    sharing.value = false
  }
}

async function copyLink(link: ShareLink) {
  try {
    await navigator.clipboard.writeText(shareUrl(link))
    ElMessage.success('链接已复制')
  } catch {
    ElMessage.warning(`复制失败，请手动复制：${shareUrl(link)}`)
  }
}

async function revokeShare(link: ShareLink) {
  try {
    await ElMessageBox.confirm('撤销后该链接立即失效，确认继续？', '撤销分享', {
      type: 'warning',
    })
    await shareApi.revoke(link.id)
    await loadShareLinks()
    ElMessage.success('已撤销')
  } catch (error) {
    if (error !== 'cancel') ElMessage.error((error as Error).message)
  }
}

function backStory() {
  void router.push({ name: 'story', params: { projectId } })
}

watch(
  () => form.value.branch_id,
  (value) => {
    if (value) void loadStats()
  },
)

onMounted(async () => {
  try {
    await loadBase()
    await Promise.all([loadExports(), loadStats(), loadShareLinks()])
    if (exports.value.some((task) => ['pending', 'running'].includes(task.status))) {
      startPolling()
    }
  } catch (error) {
    ElMessage.error((error as Error).message)
    void router.push({ name: 'projects' })
  }
})

onBeforeUnmount(() => {
  if (pollTimer) window.clearInterval(pollTimer)
})
</script>
