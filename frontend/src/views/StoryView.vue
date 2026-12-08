<template>
  <div class="page">
    <div class="topbar">
      <div class="title">
        <el-button text @click="back">← 项目</el-button>
        {{ project?.name || '推演' }}
      </div>
      <div style="display: flex; align-items: center; gap: 12px">
        <el-select
          v-model="selectedSessionId"
          placeholder="选择会话"
          style="width: 180px"
          @change="onSessionChange"
        >
          <el-option
            v-for="item in sessions"
            :key="item.id"
            :label="`${item.name} · ${statusText(item.status)}`"
            :value="item.id"
          />
        </el-select>
        <el-button @click="dialogVisible = true">新建推演</el-button>
      </div>
    </div>

    <div class="story-layout">
      <aside class="panel">
        <div class="panel-title">角色</div>
        <el-button size="small" style="margin-bottom: 10px" @click="charDialogVisible = true">
          新增角色
        </el-button>
        <div v-for="char in characters" :key="char.id" class="char-item">
          <div class="name">{{ char.name }}</div>
          <div class="goal">{{ char.goal || char.personality || '未填写目标' }}</div>
        </div>
        <el-empty v-if="characters.length === 0" description="暂无角色" :image-size="60" />
      </aside>

      <section class="panel">
        <div v-if="!store.session" class="empty">
          暂无推演会话，点击右上角「新建推演」开始。
        </div>
        <div v-else class="flow">
          <div v-if="store.nodes.length === 0" class="empty">
            点击右侧「开始推演」，让角色自主开场。
          </div>
          <template v-for="[round, items] in groupedNodes" :key="round">
            <div class="round-divider">第 {{ round }} 轮</div>
            <div
              v-for="node in items"
              :key="node.id"
              class="line"
              :class="nodeClass(node)"
            >
              <div class="speaker">{{ speakerLabel(node) }}</div>
              <div>{{ node.content }}</div>
            </div>
          </template>
        </div>
      </section>

      <aside class="panel">
        <div class="panel-title">推演控制</div>
        <div class="ws-state">
          WebSocket：{{ store.connected ? '已连接' : '未连接' }} · 当前分支
          {{ store.currentBranch?.name || '-' }}
        </div>
        <div class="control-row">
          <el-button
            type="primary"
            :disabled="!canStart"
            :loading="store.busy"
            @click="run(store.start)"
          >
            开始推演
          </el-button>
          <el-button :disabled="!canNext" :loading="store.busy" @click="run(store.nextRound)">
            继续一轮
          </el-button>
        </div>
        <div class="control-row">
          <el-button :disabled="!canPause" @click="run(store.pause)">暂停</el-button>
          <el-button :disabled="!canStop" @click="run(store.stop)">结束</el-button>
          <el-button text @click="store.refresh()">刷新</el-button>
        </div>

        <div class="panel-title" style="margin-top: 18px">分支</div>
        <el-select v-model="branchModel" style="width: 100%">
          <el-option
            v-for="branch in store.branches"
            :key="branch.id"
            :label="`${branch.name}${branch.is_main ? '（主干）' : ''}`"
            :value="branch.id"
          />
        </el-select>

        <div class="panel-title" style="margin-top: 18px">统计</div>
        <div class="stats">
          <div>状态：{{ statusText(store.session?.status || 'init') }}</div>
          <div>轮次：{{ store.lastRound }} / {{ store.session?.max_rounds }}</div>
          <div>节点数：{{ store.stats?.nodes ?? store.nodes.length }}</div>
          <div>Token：{{ store.stats?.prompt_tokens ?? 0 }} / {{ store.stats?.completion_tokens ?? 0 }}</div>
        </div>

        <el-alert
          v-if="store.lastError"
          :title="store.lastError"
          type="error"
          show-icon
          :closable="false"
          style="margin-top: 12px"
        />
      </aside>
    </div>

    <el-dialog v-model="charDialogVisible" title="新增角色" width="460px">
      <el-form label-position="top">
        <el-form-item label="姓名">
          <el-input v-model="charForm.name" maxlength="64" />
        </el-form-item>
        <el-form-item label="性格">
          <el-input v-model="charForm.personality" placeholder="例如：冷静克制、外冷内热" />
        </el-form-item>
        <el-form-item label="目标动机">
          <el-input v-model="charForm.goal" placeholder="角色当前最想完成的事" />
        </el-form-item>
        <el-form-item label="阵营">
          <el-input v-model="charForm.faction" placeholder="可选" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="charDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="creatingChar" @click="createCharacter">创建</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="dialogVisible" title="新建推演会话" width="480px">
      <el-form label-position="top">
        <el-form-item label="会话名称">
          <el-input v-model="form.name" maxlength="64" />
        </el-form-item>
        <el-form-item label="初始场景">
          <el-input v-model="form.initial_scene" placeholder="例如：破庙、雪夜长街" />
        </el-form-item>
        <el-form-item label="最大轮次">
          <el-input-number v-model="form.max_rounds" :min="1" :max="100" />
        </el-form-item>
        <el-form-item label="上场角色">
          <el-checkbox-group v-model="form.character_ids">
            <el-checkbox v-for="char in characters" :key="char.id" :value="char.id">
              {{ char.name }}
            </el-checkbox>
          </el-checkbox-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="createSession">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { characterApi, projectApi, sessionApi } from '@/api'
import type { Character, Project, Session, StoryNode } from '@/types'
import { useStoryStore } from '@/stores/story'

const route = useRoute()
const router = useRouter()
const projectId = Number(route.params.projectId)
const store = useStoryStore()

const project = ref<Project | null>(null)
const characters = ref<Character[]>([])
const sessions = ref<Session[]>([])
const selectedSessionId = ref<number | null>(null)
const dialogVisible = ref(false)
const creating = ref(false)
const charDialogVisible = ref(false)
const creatingChar = ref(false)
const charForm = ref({ name: '', personality: '', goal: '', faction: '' })
const form = ref({
  name: '新推演',
  initial_scene: '无名客栈',
  max_rounds: 10,
  character_ids: [] as number[],
})

const groupedNodes = computed<[number, StoryNode[]][]>(() => {
  const map = new Map<number, StoryNode[]>()
  for (const node of store.nodes) {
    const list = map.get(node.round) ?? []
    list.push(node)
    map.set(node.round, list)
  }
  return [...map.entries()].sort((a, b) => a[0] - b[0])
})

const canStart = computed(() => store.session?.status === 'init')
const canNext = computed(
  () =>
    Boolean(store.session) &&
    ['running', 'paused'].includes(store.session?.status ?? '') &&
    store.lastRound < (store.session?.max_rounds ?? 0),
)
const canPause = computed(() => store.session?.status === 'running')
const canStop = computed(() => ['running', 'paused'].includes(store.session?.status ?? ''))

const branchModel = computed({
  get: () => store.branchId,
  set: (value: number) => {
    if (value && value !== store.branchId) void store.switchBranch(value)
  },
})

function statusText(status: string): string {
  return { init: '未开始', running: '推演中', paused: '已暂停', finished: '已结束' }[status] ?? status
}

function speakerLabel(node: StoryNode): string {
  if (node.speaker_type === 'narrator') return '旁白'
  if (node.speaker_type === 'system') return '系统'
  if (node.speaker_type === 'user') return '你'
  return node.speaker_name || `角色 ${node.speaker_id ?? ''}`
}

function nodeClass(node: StoryNode): string[] {
  const classes: string[] = []
  if (node.node_type === 'narration') classes.push('narration')
  if (node.node_type === 'system') classes.push('system')
  if (node.visibility === 'inner') classes.push('inner')
  if (node.visibility === 'private') classes.push('private')
  return classes
}

async function loadBase() {
  const [projects, chars, sessionList] = await Promise.all([
    projectApi.list(),
    characterApi.list(projectId),
    sessionApi.list(projectId),
  ])
  project.value = projects.find((item) => item.id === projectId) ?? null
  characters.value = chars
  sessions.value = sessionList
  form.value.character_ids = chars.slice(0, 2).map((char) => char.id)
  if (sessionList.length > 0) {
    selectedSessionId.value = sessionList[0].id
    await store.selectSession(sessionList[0])
  }
}

async function onSessionChange(id: number) {
  const target = sessions.value.find((item) => item.id === id)
  if (target) await store.selectSession(target)
}

async function createSession() {
  if (form.value.character_ids.length === 0) {
    ElMessage.warning('至少选择一个角色')
    return
  }
  creating.value = true
  try {
    const created = await sessionApi.create({
      project_id: projectId,
      name: form.value.name,
      mode: 'manual',
      max_rounds: form.value.max_rounds,
      initial_scene: form.value.initial_scene,
      character_ids: form.value.character_ids,
    })
    sessions.value.unshift(created)
    selectedSessionId.value = created.id
    dialogVisible.value = false
    await store.selectSession(created)
  } catch (error) {
    ElMessage.error((error as Error).message)
  } finally {
    creating.value = false
  }
}

async function createCharacter() {
  if (!charForm.value.name.trim()) {
    ElMessage.warning('请输入角色姓名')
    return
  }
  creatingChar.value = true
  try {
    const created = await characterApi.create({
      project_id: projectId,
      name: charForm.value.name.trim(),
      personality: charForm.value.personality,
      goal: charForm.value.goal,
      faction: charForm.value.faction,
    })
    characters.value.push(created)
    if (!form.value.character_ids.includes(created.id) && form.value.character_ids.length < 3) {
      form.value.character_ids.push(created.id)
    }
    charDialogVisible.value = false
    charForm.value = { name: '', personality: '', goal: '', faction: '' }
  } catch (error) {
    ElMessage.error((error as Error).message)
  } finally {
    creatingChar.value = false
  }
}

async function run(action: () => Promise<void>) {
  try {
    await action()
    if (store.session) {
      const latest = await sessionApi.list(projectId)
      const current = latest.find((item) => item.id === store.session?.id)
      if (current) store.session.status = current.status
    }
  } catch (error) {
    ElMessage.error((error as Error).message)
  }
}

function back() {
  void router.push({ name: 'projects' })
}

onMounted(async () => {
  try {
    await loadBase()
  } catch (error) {
    ElMessage.error((error as Error).message)
  }
})

onBeforeUnmount(() => store.dispose())
</script>
