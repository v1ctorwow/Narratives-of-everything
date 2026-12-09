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
  scene: string
  is_main: boolean
  parent_branch_id: number | null
  fork_node_id: number | null
}

export interface InterveneResult {
  new_branch_id: number
  node_id: number
  directive: Record<string, any> | null
  branch: Branch
}

export interface ForkResult {
  new_branch_id: number
  fork_node_id: number
  branch: Branch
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

export interface Material {
  id: number
  project_id: number
  title: string
  category: string
  source_type: string
  parse_status: string
  chunk_count: number
  error_msg: string | null
  created_at: string | null
}

export interface Chunk {
  id: number
  material_id: number
  project_id: number
  seq: number
  content: string
  token_count: number
  category: string
  importance: number
  enabled: boolean
  related_characters: number[]
  index_version: number
}

export interface IndexJob {
  id: number
  index_version: number
  status: string
  total_chunks: number
  error_msg: string | null
  started_at: string | null
  finished_at: string | null
}

export interface RetrievalHit {
  chunk_id: number
  material_id: number
  category: string
  content: string
  importance: number
  score: number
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
