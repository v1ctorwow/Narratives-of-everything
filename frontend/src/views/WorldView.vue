<template>
  <div class="app-shell">
    <header class="topbar">
      <div class="brand">
        <div class="seal">万</div>
        <div>
          <div class="brand-name">万象叙事</div>
          <div class="brand-sub">世界观知识库</div>
        </div>
      </div>
      <div class="context">
        <el-button text @click="backProjects">← 项目</el-button>
        <span>项目 <strong>{{ project?.name || '—' }}</strong></span>
        <span class="divider"></span>
        <span>索引版本 <strong>v{{ activeVersion }}</strong></span>
        <el-button class="btn-solid topbar-btn" @click="goStory">进入推演</el-button>
      </div>
    </header>

    <main class="world-main">
      <div class="world-head">
        <div>
          <h1>世界观素材</h1>
          <p>上传设定后自动解析切片并建立索引；推演时按角色分层检索，注入 Prompt。</p>
        </div>
        <button class="btn-solid" type="button" @click="reindex">重建索引</button>
      </div>

      <div class="world-grid">
        <aside class="panel">
          <div class="panel-head">
            <div class="panel-title">上传素材</div>
            <div class="panel-meta">TXT / MD / PDF / DOCX</div>
          </div>
          <div class="panel-body">
            <label class="field-label">标题</label>
            <el-input v-model="uploadForm.title" placeholder="例如：北境设定" maxlength="128" />

            <label class="field-label">分类</label>
            <el-select v-model="uploadForm.category" style="width: 100%">
              <el-option v-for="item in categories" :key="item" :label="item" :value="item" />
            </el-select>

            <label class="field-label">文件</label>
            <label class="file-drop">
              <input type="file" accept=".txt,.md,.pdf,.docx" @change="onFileChange" />
              <span v-if="selectedFile">{{ selectedFile.name }}</span>
              <span v-else>点击选择文件，最大 {{ maxMb }}MB</span>
            </label>

            <button
              class="btn-solid upload-btn"
              type="button"
              :disabled="uploading"
              @click="upload"
            >
              {{ uploading ? '上传中…' : '上传并解析' }}
            </button>

            <div class="section-label"><span>索引任务</span><span>{{ jobs.length }} 条</span></div>
            <div v-for="job in jobs.slice(0, 5)" :key="job.id" class="job-row">
              <span class="job-version">v{{ job.index_version }}</span>
              <span class="pill" :class="job.status">{{ job.status }}</span>
              <span class="job-meta">{{ job.total_chunks }} 片</span>
            </div>
            <div v-if="jobs.length === 0" class="footnote">上传素材后自动创建索引任务。</div>
          </div>
        </aside>

        <section class="panel">
          <div class="panel-head">
            <div class="panel-title">素材列表</div>
            <div class="panel-meta">{{ materials.length }} 份</div>
          </div>
          <div class="panel-body">
            <div v-if="materials.length === 0" class="empty">
              还没有世界观素材。<br />上传一份设定，让角色在推演中引用它。
            </div>
            <article
              v-for="item in materials"
              :key="item.id"
              class="material-item"
              :class="{ active: selectedMaterial?.id === item.id }"
              @click="selectMaterial(item)"
            >
              <div class="material-top">
                <div>
                  <div class="material-title">{{ item.title }}</div>
                  <div class="material-meta">
                    {{ item.category }} · {{ item.source_type.toUpperCase() }} · {{ item.chunk_count }} 片
                  </div>
                </div>
                <span class="pill" :class="item.parse_status">{{ statusText(item.parse_status) }}</span>
              </div>
              <div v-if="item.error_msg" class="material-error">{{ item.error_msg }}</div>
              <div class="material-actions" @click.stop>
                <button type="button" @click="selectMaterial(item)">查看切片</button>
                <button type="button" @click="reparse(item)">重新解析</button>
                <button type="button" class="danger" @click="remove(item)">删除</button>
              </div>
            </article>
          </div>
        </section>

        <aside class="panel">
          <div class="panel-head">
            <div class="panel-title">切片预览</div>
            <div class="panel-meta">{{ selectedMaterial?.title || '未选择' }}</div>
          </div>
          <div class="panel-body">
            <div v-if="!selectedMaterial" class="empty">选择左侧素材查看切片。</div>
            <template v-else>
              <div v-if="chunks.length === 0" class="empty">
                暂无切片。若解析失败，请查看素材错误信息或重新解析。
              </div>
              <article v-for="chunk in chunks" :key="chunk.id" class="chunk-item">
                <div class="chunk-top">
                  <span class="chunk-seq">#{{ chunk.seq }}</span>
                  <span class="chunk-meta">
                    {{ chunk.token_count }} tok · 重要度 {{ chunk.importance }}
                  </span>
                  <el-switch
                    v-model="chunk.enabled"
                    size="small"
                    @change="toggleChunk(chunk)"
                  />
                </div>
                <div class="chunk-content" :class="{ disabled: !chunk.enabled }">
                  {{ chunk.content }}
                </div>
                <button class="chunk-edit" type="button" @click="openEdit(chunk)">编辑切片</button>
              </article>

              <div class="section-label"><span>检索自测</span><span>TOP 5</span></div>
              <div class="retrieval-box">
                <el-input
                  v-model="query"
                  size="small"
                  placeholder="例如：雪夜 红色灯笼"
                  @keyup.enter="testRetrieval"
                />
                <button class="ghost-btn small" type="button" @click="testRetrieval">检索</button>
              </div>
              <div v-if="hits.length" class="hit-list">
                <div v-for="hit in hits" :key="hit.chunk_id" class="hit-item">
                  <div class="hit-top">
                    <span>#{{ hit.chunk_id }}</span>
                    <span>{{ hit.score.toFixed(3) }}</span>
                  </div>
                  <div class="hit-content">{{ hit.content }}</div>
                </div>
              </div>
              <div v-else-if="searched" class="footnote">没有命中切片，试试更接近设定的关键词。</div>
            </template>
          </div>
        </aside>
      </div>
    </main>

    <el-dialog v-model="editVisible" title="编辑切片" width="560px">
      <el-form label-position="top">
        <el-form-item label="内容">
          <el-input v-model="editForm.content" type="textarea" :rows="7" />
        </el-form-item>
        <el-form-item label="重要度">
          <el-input-number v-model="editForm.importance" :min="1" :max="5" />
        </el-form-item>
        <el-form-item label="参与检索">
          <el-switch v-model="editForm.enabled" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveChunk">保存并重建索引</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { projectApi, worldApi } from '@/api'
import type { Chunk, IndexJob, Material, Project, RetrievalHit } from '@/types'

const route = useRoute()
const router = useRouter()
const projectId = Number(route.params.projectId)

const project = ref<Project | null>(null)
const materials = ref<Material[]>([])
const chunks = ref<Chunk[]>([])
const jobs = ref<IndexJob[]>([])
const selectedMaterial = ref<Material | null>(null)
const selectedFile = ref<File | null>(null)
const uploading = ref(false)
const saving = ref(false)
const query = ref('')
const hits = ref<RetrievalHit[]>([])
const searched = ref(false)
const editVisible = ref(false)
const editForm = ref({ id: 0, content: '', importance: 3, enabled: true })
const categories = ['地理', '势力', '人物背景', '战力体系', '历史事件', '道具规则', '其他']
const maxMb = 20
const uploadForm = ref({ title: '', category: '地理' })

let pollTimer: number | undefined

const activeVersion = computed(() => {
  const versions = jobs.value
    .filter((job) => job.status === 'done')
    .map((job) => job.index_version)
  return versions.length ? Math.max(...versions) : 0
})

function statusText(status: string): string {
  return (
    {
      pending: '待解析',
      parsing: '解析中',
      done: '已完成',
      failed: '失败',
      running: '构建中',
    }[status] ?? status
  )
}

async function loadProject() {
  const projects = await projectApi.list()
  project.value = projects.find((item) => item.id === projectId) ?? null
}

async function loadMaterials() {
  materials.value = await worldApi.listMaterials(projectId)
  if (selectedMaterial.value) {
    const latest = materials.value.find((item) => item.id === selectedMaterial.value?.id)
    if (latest) selectedMaterial.value = latest
  }
}

async function loadJobs() {
  jobs.value = await worldApi.indexJobs(projectId)
}

function busy(): boolean {
  const materialPending = materials.value.some((item) =>
    ['pending', 'parsing'].includes(item.parse_status),
  )
  const jobRunning = jobs.value.some((job) => job.status === 'running')
  return materialPending || jobRunning
}

function startPolling() {
  if (pollTimer) return
  pollTimer = window.setInterval(async () => {
    try {
      await Promise.all([loadMaterials(), loadJobs()])
      if (!busy()) {
        window.clearInterval(pollTimer)
        pollTimer = undefined
      }
    } catch {
      /* 轮询失败静默，等下次刷新 */
    }
  }, 2000)
}

async function reloadAll() {
  await Promise.all([loadMaterials(), loadJobs()])
  if (busy()) startPolling()
}

function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  selectedFile.value = input.files?.[0] ?? null
}

async function upload() {
  if (!selectedFile.value) {
    ElMessage.warning('请选择要上传的文件')
    return
  }
  uploading.value = true
  try {
    await worldApi.upload(
      projectId,
      uploadForm.value.title || selectedFile.value.name,
      uploadForm.value.category,
      selectedFile.value,
    )
    ElMessage.success('已上传，正在解析并建立索引')
    uploadForm.value.title = ''
    selectedFile.value = null
    await reloadAll()
    startPolling()
  } catch (error) {
    ElMessage.error((error as Error).message)
  } finally {
    uploading.value = false
  }
}

async function selectMaterial(item: Material) {
  selectedMaterial.value = item
  hits.value = []
  searched.value = false
  chunks.value = await worldApi.chunks(item.id)
}

async function reparse(item: Material) {
  try {
    await worldApi.reparse(item.id)
    ElMessage.success('已重新提交解析')
    await reloadAll()
  } catch (error) {
    ElMessage.error((error as Error).message)
  }
}

async function remove(item: Material) {
  try {
    await ElMessageBox.confirm(`删除「${item.title}」及其全部切片？`, '确认删除', {
      type: 'warning',
    })
    await worldApi.deleteMaterial(item.id)
    if (selectedMaterial.value?.id === item.id) {
      selectedMaterial.value = null
      chunks.value = []
    }
    await reloadAll()
  } catch (error) {
    if (error !== 'cancel') ElMessage.error((error as Error).message)
  }
}

async function toggleChunk(chunk: Chunk) {
  try {
    await worldApi.updateChunk(chunk.id, { enabled: chunk.enabled })
    ElMessage.success(chunk.enabled ? '已启用，正在重建索引' : '已禁用，正在重建索引')
    await reloadAll()
  } catch (error) {
    ElMessage.error((error as Error).message)
  }
}

function openEdit(chunk: Chunk) {
  editForm.value = {
    id: chunk.id,
    content: chunk.content,
    importance: chunk.importance,
    enabled: chunk.enabled,
  }
  editVisible.value = true
}

async function saveChunk() {
  saving.value = true
  try {
    await worldApi.updateChunk(editForm.value.id, {
      content: editForm.value.content,
      importance: editForm.value.importance,
      enabled: editForm.value.enabled,
    })
    editVisible.value = false
    if (selectedMaterial.value) {
      chunks.value = await worldApi.chunks(selectedMaterial.value.id)
    }
    ElMessage.success('已保存，正在重建索引')
    await reloadAll()
  } catch (error) {
    ElMessage.error((error as Error).message)
  } finally {
    saving.value = false
  }
}

async function testRetrieval() {
  if (!query.value.trim()) return
  try {
    const data = await worldApi.retrieval(projectId, query.value.trim())
    hits.value = data.hits
    searched.value = true
  } catch (error) {
    ElMessage.error((error as Error).message)
  }
}

async function reindex() {
  try {
    await worldApi.requestIndex(projectId)
    ElMessage.success('已提交索引任务')
    await reloadAll()
    startPolling()
  } catch (error) {
    ElMessage.error((error as Error).message)
  }
}

function backProjects() {
  void router.push({ name: 'projects' })
}

function goStory() {
  void router.push({ name: 'story', params: { projectId } })
}

onMounted(async () => {
  try {
    await loadProject()
    await reloadAll()
  } catch (error) {
    ElMessage.error((error as Error).message)
  }
})

onBeforeUnmount(() => {
  if (pollTimer) window.clearInterval(pollTimer)
})
</script>
