import { request } from './http'
import type { Branch, Character, Project, Session, Stats, TreeData } from '@/types'

export const authApi = {
  register: (payload: { username: string; password: string; email?: string }) =>
    request<{ access_token: string; refresh_token: string }>('/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  login: (payload: { username: string; password: string }) =>
    request<{ access_token: string; refresh_token: string }>('/auth/login', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
}

export const projectApi = {
  list: () => request<Project[]>('/projects'),
  create: (payload: { name: string; description?: string }) =>
    request<Project>('/projects', { method: 'POST', body: JSON.stringify(payload) }),
}

export const characterApi = {
  list: (projectId: number) =>
    request<Character[]>(`/characters?project_id=${projectId}`),
  create: (payload: {
    project_id: number
    name: string
    personality?: string
    goal?: string
    faction?: string
  }) => request<Character>('/characters', { method: 'POST', body: JSON.stringify(payload) }),
}

export const sessionApi = {
  list: (projectId: number) => request<Session[]>(`/sessions?project_id=${projectId}`),
  create: (payload: {
    project_id: number
    name: string
    mode: string
    max_rounds: number
    initial_scene: string
    character_ids: number[]
  }) => request<Session>('/sessions', { method: 'POST', body: JSON.stringify(payload) }),
  start: (sessionId: number) =>
    request<{ task_id: string; branch_id: number }>(`/sessions/${sessionId}/start`, {
      method: 'POST',
    }),
  nextRound: (sessionId: number, branchId: number) =>
    request<{ task_id: string }>(`/sessions/${sessionId}/next_round`, {
      method: 'POST',
      body: JSON.stringify({ branch_id: branchId }),
    }),
  pause: (sessionId: number, branchId: number) =>
    request(`/sessions/${sessionId}/pause`, {
      method: 'POST',
      body: JSON.stringify({ branch_id: branchId }),
    }),
  stop: (sessionId: number, branchId: number) =>
    request(`/sessions/${sessionId}/stop`, {
      method: 'POST',
      body: JSON.stringify({ branch_id: branchId }),
    }),
  tree: (sessionId: number, branchId?: number) =>
    request<TreeData>(
      `/sessions/${sessionId}/tree${branchId ? `?branch_id=${branchId}` : ''}`,
    ),
  branches: (sessionId: number) => request<Branch[]>(`/sessions/${sessionId}/branches`),
  stats: (sessionId: number, branchId?: number) =>
    request<Stats>(`/sessions/${sessionId}/stats${branchId ? `?branch_id=${branchId}` : ''}`),
}
