<template>
  <div class="app-shell">
    <header class="topbar">
      <div class="brand">
        <div class="seal">万</div>
        <div>
          <div class="brand-name">万象叙事</div>
          <div class="brand-sub">多角色自主叙事</div>
        </div>
      </div>
      <div class="context">
        <el-button text class="back-link" @click="back">← 项目</el-button>
        <span>项目 <strong>{{ project?.name || '—' }}</strong></span>
        <span class="divider"></span>
        <span>会话 <strong>{{ store.session?.name || '未选择' }}</strong></span>
        <span class="divider"></span>
        <span class="status" :class="statusClass">
          {{ statusText(store.session?.status || 'init') }}
          <template v-if="store.session">· 第 {{ store.lastRound }} 轮</template>
        </span>
        <el-select
          v-model="selectedSessionId"
          class="session-select"
          placeholder="选择会话"
          style="width: 150px"
          @change="onSessionChange"
        >
          <el-option
            v-for="item in sessions"
            :key="item.id"
            :label="`${item.name} · ${statusText(item.status)}`"
            :value="item.id"
          />
        </el-select>
        <el-button class="btn-solid topbar-btn" @click="goWorld">世界观</el-button>
        <el-button class="btn-solid topbar-btn" @click="dialogVisible = true">新建推演</el-button>
      </div>
    </header>

    <main class="layout">
      <aside class="panel left">
        <div class="panel-head">
          <div class="panel-title">在场人物</div>
          <div class="panel-meta">{{ characters.length }} 人</div>
        </div>
        <div class="panel-body">
          <div class="scene-card">
            <div class="label">当前场景</div>
            <div class="name">{{ sceneName }}</div>
            <div class="hint">{{ sceneHint }}</div>
          </div>

          <button class="add-char" type="button" @click="charDialogVisible = true">+ 新增角色</button>

          <div
            v-for="(char, index) in characters"
            :key="char.id"
            class="char"
            :class="`c${(index % 3) + 1}`"
          >
            <div class="avatar">{{ char.name.slice(0, 1) }}</div>
            <div>
              <div class="char-name">{{ char.name }}</div>
              <div class="char-meta">
                {{ char.faction || '未属阵营' }} · 人设 v{{ char.version }}
              </div>
              <div class="char-goal">{{ char.goal || char.personality || '未填写目标' }}</div>
            </div>
          </div>

          <el-empty v-if="characters.length === 0" description="暂无角色" :image-size="58" />
        </div>
      </aside>

      <section class="panel center">
        <div class="panel-head">
          <div class="panel-title">剧情流</div>
          <div class="panel-meta">
            {{ store.connected ? '已连接 · 实时同步' : '未连接' }}
          </div>
        </div>

        <div v-if="!store.session" class="flow">
          <div class="empty">
            暂无推演会话。<br />
            点击右上角「新建推演」，选择角色与初始场景开始。
          </div>
        </div>

        <div v-else class="flow">
          <div class="scene-head">
            <div class="scene-eyebrow">
              {{ store.lastRound > 0 ? `第 ${store.lastRound} 回` : '序章' }}
            </div>
            <h1 class="scene-title">{{ sceneName }}</h1>
            <div class="scene-sub">
              第 {{ store.lastRound }} 轮 / 共 {{ store.session.max_rounds }} 轮 ·
              {{ statusText(store.session.status) }}
            </div>
          </div>

          <div v-if="store.nodes.length === 0" class="empty">
            点击右侧「开始推演」，让角色自主开场。
          </div>

          <template v-for="[round, items] in groupedNodes" :key="round">
            <div class="round">第 {{ round }} 轮</div>
            <div
              v-for="node in items"
              :key="node.id"
              class="msg"
              :class="nodeClass(node)"
            >
              <div class="msg-head">
                <span class="who">{{ speakerLabel(node) }}</span>
                <span v-if="nodeTag(node)" class="tag" :class="tagClass(node)">
                  {{ nodeTag(node) }}
                </span>
              </div>
              <div class="bubble">{{ node.content }}</div>
              <div v-if="node.speaker_type === 'character' || node.node_type === 'intervention'" class="actions">
                <span>{{ node.node_type }}</span>
                <span v-if="targetName(node)">目标：{{ targetName(node) }}</span>
                <button
                  v-if="node.round > 0 && node.node_type !== 'system'"
                  class="rollback"
                  type="button"
                  @click="forkHere(node)"
                >
                  回溯到此处
                </button>
              </div>
            </div>
          </template>

          <div v-if="store.nodes.length > 0" class="round-actions">
            <button class="ghost-btn" :disabled="!canNext" @click="onPrimary">
              继续下一轮
            </button>
          </div>
        </div>
      </section>

      <aside class="panel right">
        <div class="panel-head">
          <div class="panel-title">推演控制</div>
          <div class="panel-meta">{{ store.session?.mode === 'auto' ? '自动模式' : '手动模式' }}</div>
        </div>
        <div class="panel-body">
          <div class="ws">
            <span class="dot" :class="{ off: !store.connected }"></span>
            WebSocket {{ store.connected ? '已连接' : '未连接' }} · 当前分支
            {{ store.currentBranch?.name || '-' }}
          </div>

          <div class="controls">
            <button
              class="btn primary"
              :disabled="primaryDisabled || store.busy"
              @click="onPrimary"
            >
              {{ store.busy ? '处理中…' : primaryLabel }}
            </button>
            <button class="btn" :disabled="!canPause" @click="run(store.pause)">暂停</button>
            <button class="btn" :disabled="!canStop" @click="run(store.stop)">结束</button>
          </div>

          <div class="section-label">
            <span>分支</span><span>{{ store.branches.length }} 条</span>
          </div>
          <div
            v-for="branch in store.branches"
            :key="branch.id"
            class="branch"
            :class="{ active: branch.id === store.branchId }"
            @click="selectBranch(branch.id)"
          >
            <span class="name">{{ branch.name }}{{ branch.is_main ? ' · 主线' : '' }}</span>
            <span class="meta">{{ branch.is_main ? 'MAIN' : 'BRANCH' }}</span>
          </div>
          <div v-if="store.branches.length === 0" class="footnote">启动推演后自动创建主线分支。</div>

          <div class="section-label">
            <span>本轮统计</span><span>第 {{ store.lastRound }} 轮</span>
          </div>
          <div class="stats">
            <div class="stat">
              <div class="k">轮次</div>
              <div class="v">
                {{ store.lastRound }} <small>/ {{ store.session?.max_rounds ?? 0 }}</small>
              </div>
            </div>
            <div class="stat">
              <div class="k">节点</div>
              <div class="v">{{ store.stats?.nodes ?? store.nodes.length }}</div>
            </div>
            <div class="stat">
              <div class="k">Prompt</div>
              <div class="v">{{ store.stats?.prompt_tokens ?? 0 }}</div>
            </div>
            <div class="stat">
              <div class="k">Completion</div>
              <div class="v">{{ store.stats?.completion_tokens ?? 0 }}</div>
            </div>
          </div>

          <div class="intervene">
            <div class="section-label">
              <span>导演干预</span>
              <span>{{ interveneMode === 'god' ? '上帝模式' : '指令模式' }}</span>
            </div>
            <div class="intervene-row">
              <el-select v-model="interveneMode" size="small">
                <el-option label="上帝模式" value="god" />
                <el-option label="指令模式" value="command" />
              </el-select>
              <el-select
                v-if="interveneMode === 'command'"
                v-model="interveneTarget"
                size="small"
                placeholder="目标角色"
              >
                <el-option
                  v-for="char in characters"
                  :key="char.id"
                  :label="char.name"
                  :value="char.id"
                />
              </el-select>
            </div>
            <textarea
              v-model="interveneText"
              placeholder="上帝模式：场景改为「山神庙」，逼两人避雨……&#10;指令模式：试探白露，不要暴露身份……"
            ></textarea>
            <button
              class="send"
              :disabled="intervening || !interveneText.trim()"
              @click="submitIntervention"
            >
              {{ intervening ? '处理中…' : '发出干预并派生分支' }}
            </button>
          </div>

          <div class="footnote">
            干预会落为一条 intervention 节点，并从当前轮次派生新分支；原剧情线保留。
          </div>

          <div v-if="store.lastError" class="error-tip">{{ store.lastError }}</div>
        </div>
      </aside>
    </main>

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
import { ElMessage, ElMessageBox } from 'element-plus'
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
const interveneMode = ref<'god' | 'command'>('god')
const interveneTarget = ref<number | null>(null)
const interveneText = ref('')
const intervening = ref(false)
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

const sceneName = computed(() => {
  const branchScene = store.currentBranch?.scene
  if (branchScene) return branchScene
  const scene = store.session?.settings?.scene
  return typeof scene === 'string' && scene ? scene : '未命名场景'
})

const sceneHint = computed(() =>
  store.session
    ? '角色在此自主行动；场景切换由导演 Agent 决定。'
    : '创建会话时设定初始场景，角色将在此开场。',
)

const statusClass = computed(() => store.session?.status || 'init')

const canStart = computed(() => store.session?.status === 'init')
const canNext = computed(
  () =>
    Boolean(store.session) &&
    ['running', 'paused'].includes(store.session?.status ?? '') &&
    store.lastRound < (store.session?.max_rounds ?? 0),
)
const canPause = computed(() => store.session?.status === 'running')
const canStop = computed(() => ['running', 'paused'].includes(store.session?.status ?? ''))

const isStart = computed(() => store.session?.status === 'init')
const primaryLabel = computed(() => (isStart.value ? '开始推演' : '继续一轮'))
const primaryDisabled = computed(() => (isStart.value ? !canStart.value : !canNext.value))

function statusText(status: string): string {
  return (
    { init: '未开始', running: '推演中', paused: '已暂停', finished: '已结束' }[status] ?? status
  )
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
  if (node.node_type === 'intervention') classes.push('intervention')
  if (node.visibility === 'inner') classes.push('inner')
  if (node.visibility === 'private') classes.push('private')
  return classes
}

function nodeTag(node: StoryNode): string {
  if (node.node_type === 'narration' || node.node_type === 'system') return ''
  if (node.node_type === 'intervention') return '干预'
  if (node.visibility === 'inner') return '内心'
  if (node.visibility === 'private') return '私有'
  if (node.node_type === 'dialogue') return '公开'
  if (node.node_type === 'action') return '动作'
  if (node.node_type === 'event') return '事件'
  return ''
}

function tagClass(node: StoryNode): string {
  return node.visibility === 'inner' || node.visibility === 'private' ? node.visibility : ''
}

function targetName(node: StoryNode): string {
  const targetId = node.payload?.target_char_id
  if (!targetId) return ''
  return characters.value.find((item) => item.id === targetId)?.name || `#${targetId}`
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
  if (chars.length > 0) {
    interveneTarget.value = chars[0].id
  }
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

function onPrimary() {
  void run(isStart.value ? store.start : store.nextRound)
}

async function selectBranch(branchId: number) {
  if (branchId === store.branchId) return
  try {
    await store.switchBranch(branchId)
  } catch (error) {
    ElMessage.error((error as Error).message)
  }
}

async function submitIntervention() {
  const text = interveneText.value.trim()
  if (!text) {
    ElMessage.warning('请输入干预内容')
    return
  }
  if (interveneMode.value === 'command' && !interveneTarget.value) {
    ElMessage.warning('指令模式需要选择目标角色')
    return
  }
  intervening.value = true
  try {
    await store.intervene(
      interveneMode.value,
      interveneMode.value === 'command' ? interveneTarget.value : null,
      text,
    )
    interveneText.value = ''
    ElMessage.success('已派生新分支，干预将在下一轮生效')
  } catch (error) {
    ElMessage.error((error as Error).message)
  } finally {
    intervening.value = false
  }
}

async function forkHere(node: StoryNode) {
  try {
    await ElMessageBox.confirm(
      `从第 ${node.round} 轮的该节点派生新分支？原分支会保留。`,
      '回溯到此处',
      { type: 'warning' },
    )
    await store.forkAt(node.id)
    ElMessage.success('已回溯并派生新分支')
  } catch (error) {
    if (error !== 'cancel') ElMessage.error((error as Error).message)
  }
}

function back() {
  void router.push({ name: 'projects' })
}

function goWorld() {
  void router.push({ name: 'world', params: { projectId } })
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
