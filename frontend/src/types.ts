export interface Project {
  id: number
  name: string
  description: string
  visibility: string
}

export interface Character {
  id: number
  project_id: number
  name: string
  is_active: boolean
  personality: string
  goal: string
  faction: string
  version?: number
}

export interface Session {
  id: number
  project_id: number
  name: string
  mode: string
  status: string
  max_rounds: number
  settings: Record<string, unknown>
}

export interface Branch {
  id: number
  session_id: number
  name: string
  is_main: boolean
  parent_branch_id: number | null
}

export interface StoryNode {
  id: number
  branch_id: number
  round: number
  seq: number
  node_type: string
  speaker_type: string
  speaker_id: number | null
  speaker_name?: string | null
  content: string
  visibility: string
  payload?: Record<string, any>
}

export interface TreeData {
  branches: Branch[]
  nodes: StoryNode[]
}

export interface Stats {
  rounds: number
  nodes: number
  by_speaker: Record<string, number>
  prompt_tokens: number
  completion_tokens: number
}

export interface WsEnvelope {
  v: number
  type: string
  seq: number
  session_id: number
  branch_id: number
  ts: number
  data: Record<string, any>
}
