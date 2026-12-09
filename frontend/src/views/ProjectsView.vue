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
        <span>创作者 <strong>{{ auth.username || '—' }}</strong></span>
        <span class="divider"></span>
        <el-button text @click="logout">退出</el-button>
      </div>
    </header>

    <main class="projects-main">
      <div class="projects-head">
        <div>
          <h1>项目</h1>
          <p>选择一个项目进入推演，或创建新的世界观。</p>
        </div>
        <button class="btn-solid" type="button" @click="dialogVisible = true">新建项目</button>
      </div>

      <div class="project-grid">
        <article
          v-for="project in projects"
          :key="project.id"
          class="project-card"
          @click="openProject(project)"
        >
          <div class="project-kicker">PROJECT · {{ String(project.id).padStart(3, '0') }}</div>
          <h2>{{ project.name }}</h2>
          <p>{{ project.description || '暂无简介，进入后可补充世界观与角色。' }}</p>
          <div class="project-foot">
            <span>{{ project.visibility === 'public' ? '公开' : '私有' }}</span>
            <span class="go">进入推演 →</span>
          </div>
        </article>
      </div>

      <el-empty
        v-if="!loading && projects.length === 0"
        description="还没有项目，先新建一个"
        :image-size="90"
      />
    </main>

    <el-dialog v-model="dialogVisible" title="新建项目" width="420px">
      <el-form label-position="top">
        <el-form-item label="项目名称">
          <el-input v-model="form.name" maxlength="64" />
        </el-form-item>
        <el-form-item label="简介">
          <el-input v-model="form.description" type="textarea" :rows="3" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="create">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { projectApi } from '@/api'
import type { Project } from '@/types'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const auth = useAuthStore()
const projects = ref<Project[]>([])
const loading = ref(false)
const dialogVisible = ref(false)
const creating = ref(false)
const form = ref({ name: '', description: '' })

async function load() {
  loading.value = true
  try {
    projects.value = await projectApi.list()
  } catch (error) {
    ElMessage.error((error as Error).message)
  } finally {
    loading.value = false
  }
}

async function create() {
  if (!form.value.name.trim()) {
    ElMessage.warning('请输入项目名称')
    return
  }
  creating.value = true
  try {
    const project = await projectApi.create({
      name: form.value.name.trim(),
      description: form.value.description,
    })
    projects.value.unshift(project)
    dialogVisible.value = false
    form.value = { name: '', description: '' }
  } catch (error) {
    ElMessage.error((error as Error).message)
  } finally {
    creating.value = false
  }
}

function openProject(project: Project) {
  void router.push({ name: 'story', params: { projectId: project.id } })
}

function logout() {
  auth.logout()
  void router.push({ name: 'login' })
}

onMounted(load)
</script>
