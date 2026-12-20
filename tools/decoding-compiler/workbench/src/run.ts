import type { Wire } from "./shared"

export type Invocation = { id: string; start: Wire; events: Wire[]; results: Wire[]; complete?: Wire }
export type Answer = {
  id: string
  mode: string
  permission: string
  parts: any[]
  invocations: Invocation[]
  status: string
  settings: { max_tokens: number; temperature: number; seed: number }
  error?: string
}
export function totals(answer: Answer) {
  let tokens = 0,
    run = 0,
    queue = 0,
    cached = 0,
    prompt = 0
  for (const i of answer.invocations) {
    const c = i.complete
    if (!c) continue
    tokens += c.usage.completion_tokens
    prompt += c.usage.prompt_tokens
    cached += c.usage.cached_tokens
    run += c.run_us
    queue += c.queue_us
  }
  return {
    tokens,
    prompt,
    cached,
    seconds: run / 1e6,
    queue: queue / 1000,
    rate: run ? (tokens * 1e6) / run : 0,
  }
}
export function reduceTurn(answer: Answer, run: any) {
  let current: Invocation
  const event = (name: string, payload: any = {}) => run.apply({ name, payload })
  const actions = new Map<string, any>()
  const byId = (id: string) => actions.get(id)
  // A Qwen body can stop mid-parameter at the output limit. Only tool.call
  // promotes a draft to a proposal. Keep unfinished source available to read.
  let draft: string | undefined
  function discontinue() {
    if (!draft) return
    const card = run.tools.get(draft)
    run.advance(card, "stopped")
    run.tools.delete(draft)
    draft = undefined
  }
  event("ChatRunStarted", { model: answer.mode })
  return (e: Wire) => {
    switch (e.type) {
      case "inference.start":
        current = { id: e.id, start: e, events: [], results: [] }
        answer.invocations.push(current)
        break
      case "text.delta":
        event("ChatTextPatch", { messageId: e.id, text: e.text })
        break
      case "program.event":
        current.events.push(e)
        break
      case "program.result":
        current.results.push(e)
        break
      case "inference.complete":
        discontinue()
        current.complete = e
        event("ChatTextSegmentFinished", { messageId: e.id })
        event("ChatProviderCallFinished", {
          usage: {
            inputTokens: e.usage.prompt_tokens,
            outputTokens: e.usage.completion_tokens,
            cachedTokens: e.usage.cached_tokens,
          },
        })
        break
      case "tool.delta":
        if (e.first || draft !== e.call_id) {
          discontinue()
          draft = e.call_id
          event("ChatToolCallStarted", { toolCallId: draft })
        }
        event("ChatToolArgumentsPatch", { toolCallId: draft, arguments: e.text, mode: "qwen" })
        break
      case "tool.call":
        draft = undefined
        event("ChatToolCallRequested", { toolCallId: e.call_id, toolName: e.name, input: e.arguments })
        break
      case "tool.proposed": {
        const card = run.tools.get(e.call_id)
        actions.set(e.id, card)
        card.actionId = e.id
        card.writes ||= ["run_command", "edit_file", "create_file"].includes(card.name)
        break
      }
      case "tool.ask":
        run.advance(byId(e.id), "ask")
        break
      case "tool.running":
        run.advance(byId(e.id), "run")
        break
      case "tool.diff":
        byId(e.id).diff = e.diff
        break
      case "tool.result": {
        const card = byId(e.id)
        card.output = e.output
        card.ms = card.tr ? performance.now() - card.tr : 0
        run.advance(card, e.state)
        break
      }
      case "turn.done":
        event("ChatRunFinished", { truncated: current.complete?.finish_reason === "length" })
        answer.status = "done"
        break
      case "turn.error":
        event("ChatRunFailed", { error: e.message })
        answer.status = "error"
        answer.error = e.message
        break
      case "turn.stopped":
        event("ChatRunStopped")
        answer.status = "stopped"
        break
    }
  }
}
