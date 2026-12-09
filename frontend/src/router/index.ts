import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', name: 'login', component: () => import('@/views/LoginView.vue') },
    {
      path: '/',
      name: 'projects',
      component: () => import('@/views/ProjectsView.vue'),
    },
    {
      path: '/projects/:projectId/story',
      name: 'story',
      component: () => import('@/views/StoryView.vue'),
    },
    {
      path: '/projects/:projectId/world',
      name: 'world',
      component: () => import('@/views/WorldView.vue'),
    },
    {
      path: '/projects/:projectId/sessions/:sessionId/export',
      name: 'export',
      component: () => import('@/views/ExportView.vue'),
    },
    {
      path: '/share/:token',
      name: 'share',
      component: () => import('@/views/ShareView.vue'),
    },
  ],
})

router.beforeEach((to) => {
  const auth = useAuthStore()
  if (to.name === 'share') return true
  if (to.name !== 'login' && !auth.token) {
    return { name: 'login' }
  }
  if (to.name === 'login' && auth.token) {
    return { name: 'projects' }
  }
})

export default router
