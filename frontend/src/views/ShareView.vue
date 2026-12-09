<template>
  <div class="share-page">
    <header class="share-topbar">
      <div class="brand">
        <div class="seal">万</div>
        <div>
          <div class="brand-name">万象叙事</div>
          <div class="brand-sub">只读分享</div>
        </div>
      </div>
      <span class="status share-status">只读 · 不可编辑</span>
    </header>

    <main v-if="data" class="share-main">
      <template v-if="data.scope === 'session'">
        <section class="share-content">
          <div class="share-hero">
            <div class="scene-eyebrow">只读分享 · {{ data.project.name }}</div>
            <h1 class="scene-title">{{ data.session?.name || '未命名会话' }}</h1>
            <div class="scene-sub">
              分支：{{ data.branch?.name || '主线' }} · 共 {{ data.stats?.rounds ?? 0 }} 轮 ·
              节点 {{ data.stats?.nodes ?? 0 }}
              <template v-if="data.expire_at"> · 到期 {{ formatTime(data.expire_at) }}</template>
            </div>
          </div>

          <div class="share-flow">
            <div v-if="!data.nodes?.length" class="empty">这条剧情线还没有内容。</div>
            <template v-for="[round, items] in groupedNodes" :key="round">
              <div class="round">第 {{ round }} 轮</div>
              <div v-for="node in items" :key="node.id" class="msg" :class="nodeClass(node)">
                <div class="msg-head">
                  <span class="who">{{ speakerLabel(node) }}</span>
                  <span v-if="nodeTag(node)" class="tag" :class="tagClass(node)">
                    {{ nodeTag(node) }}
                  </span>
                </div>
                <div class="bubble">{{ node.content }}</div>
              </div>
            </template>
          </div>
        </section>

        <aside class="panel share-side">
          <div class="panel-head">
            <div class="panel-title">统计</div>
            <div class="panel-meta">只读</div>
          </div>
          <div class="panel-body">
            <div class="stats">
              <div class="stat"><div class="k">轮次</div><div class="v">{{ data.stats?.rounds ?? 0 }}</div></div>
              <div class="stat"><div class="k">节点</div><div class="v">{{ data.stats?.nodes ?? 0 }}</div></div>
              <div class="stat"><div class="k">分支</div><div class="v">{{ data.stats?.branches ?? 0 }}</div></div>
              <div class="stat">
                <div class="k">Token</div>
                <div class="v">
                  {{ (data.stats?.prompt_tokens ?? 0) + (data.stats?.completion_tokens ?? 0) }}
                </div>
              </div>
            </div>
            <div class="section-label"><span>关键事件</span><span>{{ data.stats?.events?.length ?? 0 }}</span></div>
            <div v-for="(event, index) in data.stats?.events ?? []" :key="index" class="event-line">
              {{ event }}
            </div>
            <div v-if="(data.stats?.events?.length ?? 0) === 0" class="footnote">
              本分支暂无关键事件。
            </div>
            <div class="footnote">此页面由「万象叙事」生成，内容只读。</div>
          </div>
        </aside>
      </template>

      <section v-else class="share-project">
        <div class="share-hero">
          <div class="scene-eyebrow">只读分享</div>
          <h1 class="scene-title">{{ data.project.name }}</h1>
          <div class="scene-sub">该项目共 {{ data.sessions?.length ?? 0 }} 个会话</div>
        </div>
        <div class="project-grid">
          <article v-for="item in data.sessions ?? []" :key="item.id" class="project-card">
            <div class="project-kicker">SESSION · {{ String(item.id).padStart(3, '0') }}</div>
            <h2>{{ item.name }}</h2>
            <p>状态：{{ item.status }} · 最大轮次：{{ item.max_rounds }}</p>
          </article>
        </div>
      </section>
    </main>

    <div v-else class="share-loading">
      <div class="empty">{{ error || '正在加载分享内容…' }}</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { shareApi } from '@/api'
import type { ShareData, StoryNode } from '@/types'

const route = useRoute()
const data = ref<ShareData | null>(null)
const error = ref('')

const groupedNodes = computed<[number, StoryNode[]][]>(() => {
  const map = new Map<number, StoryNode[]>()
  for (const node of data.value?.nodes ?? []) {
    const list = map.get(node.round) ?? []
    list.push(node)
    map.set(node.round, list)
  }
  return [...map.entries()].sort((a, b) => a[0] - b[0])
})

function formatTime(value: string): string {
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
}

function speakerLabel(node: StoryNode): string {
  if (node.speaker_type === 'narrator') return '旁白'
  if (node.speaker_type === 'system') return '系统'
  if (node.speaker_type === 'user') return '用户'
  return node.speaker_name || '角色'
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
  return ''
}

function tagClass(node: StoryNode): string {
  return node.visibility === 'inner' || node.visibility === 'private' ? node.visibility : ''
}

onMounted(async () => {
  try {
    data.value = await shareApi.resolve(String(route.params.token))
  } catch (err) {
    error.value = (err as Error).message
  }
})
</script>
