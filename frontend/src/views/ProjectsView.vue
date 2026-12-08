<template>
  <div class="page">
    <div class="topbar">
      <div class="title">万象叙事 · 项目</div>
      <div>
        <span style="margin-right: 12px; color: #8a8175; font-size: 13px">
          {{ auth.username }}
        </span>
        <el-button text @click="logout">退出</el-button>
      </div>
    </div>

    <div style="padding: 24px 24px 0">
      <el-button type="primary" @click="dialogVisible = true">新建项目</el-button>
    </div>

    <div class="project-grid">
      <el-card
        v-for="project in projects"
        :key="project.id"
        class="project-card"
        shadow="hover"
        @click="openProject(project)"
      >
        <div style="font-weight: 600; margin-bottom: 8px">{{ project.name }}</div>
        <div style="font-size: 12px; color: #8a8175; min-height: 32px">
          {{ project.description || '暂无简介' }}
        </div>
      </el-card>
      <el-empty v-if="!loading && projects.length === 0" description="还没有项目，先新建一个" />
    </div>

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
