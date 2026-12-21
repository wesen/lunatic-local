export type Mode = { name: string; ref: string; programs: string[] }
export type Deployment = { source: string; modes: Mode[] }
export type SourceFile = {
  name: string
  source: string
  hash: string
  error?: string
  live?: Deployment
  previous?: Deployment
}
export type Snapshot = { projectId: string; project: string; files: SourceFile[]; warning?: string }
export type Permission = "ask" | "auto" | "read"
export type Call = { call_id: string; name: string; arguments: Record<string, string> }
export type Message = {
  role: "user" | "assistant" | "tool" | "system"
  content: string
  tool_call_id?: string
  tool_calls?: { type: "function"; id: string; function: { name: string; arguments: string } }[]
}
export type TurnRequest = {
  workspace?: string
  child?: boolean
  mode: string
  permission: Permission
  messages: Message[]
  max_tokens: number
  temperature: number
  seed: number
}
export type ProbeDescriptor = {
  program: string
  revision: number
  site: string
  units: string
  map: object[]
  counter: string
  histogram: string | null
  edges: number[]
  channel: string | null
  threshold: number | null
}

export type Wire = { type: string; probes?: ProbeDescriptor[]; [key: string]: any }
