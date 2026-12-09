<template>
  <div class="login-page">
    <div class="login-panel">
      <div class="login-brand">
        <div class="seal">万</div>
        <div class="login-title">万象叙事</div>
      </div>
      <div class="login-sub">多角色自主叙事生成系统</div>

      <el-tabs v-model="tab" stretch>
        <el-tab-pane label="登录" name="login">
          <el-form label-position="top" @submit.prevent="submit">
            <el-form-item label="用户名">
              <el-input v-model="form.username" placeholder="请输入用户名" />
            </el-form-item>
            <el-form-item label="密码">
              <el-input
                v-model="form.password"
                type="password"
                show-password
                placeholder="请输入密码"
              />
            </el-form-item>
            <button class="login-submit" type="button" :disabled="loading" @click="submit">
              {{ loading ? '登录中…' : '登 录' }}
            </button>
          </el-form>
        </el-tab-pane>

        <el-tab-pane label="注册" name="register">
          <el-form label-position="top" @submit.prevent="submit">
            <el-form-item label="用户名">
              <el-input v-model="form.username" placeholder="3-32 个字符" />
            </el-form-item>
            <el-form-item label="密码">
              <el-input
                v-model="form.password"
                type="password"
                show-password
                placeholder="至少 6 位"
              />
            </el-form-item>
            <el-form-item label="邮箱（可选）">
              <el-input v-model="form.email" placeholder="用于找回账号" />
            </el-form-item>
            <button class="login-submit" type="button" :disabled="loading" @click="submit">
              {{ loading ? '注册中…' : '注册并登录' }}
            </button>
          </el-form>
        </el-tab-pane>
      </el-tabs>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const auth = useAuthStore()
const tab = ref<'login' | 'register'>('login')
const loading = ref(false)
const form = ref({ username: '', password: '', email: '' })

async function submit() {
  if (!form.value.username || !form.value.password) {
    ElMessage.warning('请填写用户名和密码')
    return
  }
  loading.value = true
  try {
    if (tab.value === 'login') {
      await auth.login(form.value.username, form.value.password)
    } else {
      await auth.register(form.value.username, form.value.password, form.value.email || undefined)
    }
    await router.push({ name: 'projects' })
  } catch (error) {
    ElMessage.error((error as Error).message)
  } finally {
    loading.value = false
  }
}
</script>
