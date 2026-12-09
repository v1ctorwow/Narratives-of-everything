import { downloadFile, request } from './http'
import type {
  Branch,
  Character,
  Chunk,
  ExportTask,
  ForkResult,
  GraphNode,
  IndexJob,
  InterveneResult,
  Material,
  MemoryItem,
  Project,
  Relation,
  RetrievalHit,
  Session,
  ShareData,
  ShareLink,
  Stats,
  StoryGraph,
  TreeData,
} from '@/types'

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
  update: (
    characterId: number,
    payload: {
      name?: string
      personality?: string
      background?: string
      goal?: string
      speech_style?: string
      faction?: string
    },
  ) =>
    request<Character>(`/characters/${characterId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  memories: (characterId: number, branchId: number) =>
    request<MemoryItem[]>(`/characters/${characterId}/memories?branch_id=${branchId}`),
  updateMemory: (
    characterId: number,
    memoryId: number,
    payload: { content?: string; importance?: number },
  ) =>
    request<MemoryItem>(`/characters/${characterId}/memories/${memoryId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
}

export const sessionApi = {  list: (projectId: number) => request<Session[]>(`/sessions?project_id=${projectId}`),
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
  intervene: (
    sessionId: number,
    payload: {
      branch_id: number
      mode: 'god' | 'command'
      target_char_id: number | null
      text: string
    },
  ) =>
    request<InterveneResult>(`/sessions/${sessionId}/intervene`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  forkBranch: (sessionId: number, branchId: number, nodeId: number) =>
    request<ForkResult>(`/sessions/${sessionId}/branches/${branchId}/fork`, {
      method: 'POST',
      body: JSON.stringify({ node_id: nodeId }),
    }),
  updateBranch: (
    sessionId: number,
    branchId: number,
    payload: { name?: string; is_main?: boolean },
  ) =>
    request<Branch>(`/sessions/${sessionId}/branches/${branchId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  stats: (sessionId: number, branchId?: number) =>
    request<Stats>(`/sessions/${sessionId}/stats${branchId ? `?branch_id=${branchId}` : ''}`),
  relations: (sessionId: number, branchId: number) =>
    request<Relation[]>(`/sessions/${sessionId}/relations?branch_id=${branchId}`),
  graph: (sessionId: number) => request<StoryGraph>(`/sessions/${sessionId}/graph`),
}

export const worldApi = {
  listMaterials: (projectId: number) =>
    request<Material[]>(`/materials?project_id=${projectId}`),
  upload: (projectId: number, title: string, category: string, file: File) => {
    const form = new FormData()
    form.append('project_id', String(projectId))
    form.append('title', title)
    form.append('category', category)
    form.append('file', file)
    return request<Material>('/materials', { method: 'POST', body: form })
  },
  deleteMaterial: (materialId: number) =>
    request(`/materials/${materialId}`, { method: 'DELETE' }),
  reparse: (materialId: number) =>
    request<Material>(`/materials/${materialId}/reparse`, { method: 'POST' }),
  chunks: (materialId: number) => request<Chunk[]>(`/chunks?material_id=${materialId}`),
  updateChunk: (
    chunkId: number,
    payload: { content?: string; importance?: number; enabled?: boolean },
  ) => request<Chunk>(`/chunks/${chunkId}`, { method: 'PUT', body: JSON.stringify(payload) }),
  indexJobs: (projectId: number) =>
    request<IndexJob[]>(`/projects/${projectId}/index_jobs`),
  requestIndex: (projectId: number) =>
    request<{ accepted: boolean; task_id: string }>(`/projects/${projectId}/index_jobs`, {
      method: 'POST',
    }),
  retrieval: (projectId: number, query: string, topK = 5) =>
    request<{ query: string; hits: RetrievalHit[] }>(
      `/projects/${projectId}/retrieval?q=${encodeURIComponent(query)}&top_k=${topK}`,
    ),
}

export const exportApi = {
  create: (
    sessionId: number,
    payload: { branch_id: number; format: string; start_round?: number; end_round?: number },
  ) =>
    request<ExportTask>(`/sessions/${sessionId}/exports`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  list: (sessionId: number) => request<ExportTask[]>(`/sessions/${sessionId}/exports`),
  download: (taskId: number, filename: string) =>
    downloadFile(`/exports/${taskId}/download`, filename),
}

export const shareApi = {
  create: (
    projectId: number,
    payload: { scope: string; target_id: number; expire_days?: number },
  ) =>
    request<ShareLink>(`/projects/${projectId}/share_links`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  list: (projectId: number) =>
    request<ShareLink[]>(`/projects/${projectId}/share_links`),
  revoke: (linkId: number) =>
    request(`/share_links/${linkId}`, { method: 'DELETE' }),
  resolve: (token: string) => request<ShareData>(`/share/${token}`),
}
