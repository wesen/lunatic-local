import type { Wire } from "../src/shared.ts"

export class Engine {
  url: string
  headers: Record<string, string>
  constructor(base: string, token: string) {
    const url = new URL(base)
    if (url.protocol !== "http:" || !["localhost", "127.0.0.1", "[::1]"].includes(url.hostname))
      throw Error("Connect to a loopback inference server or local tunnel")
    this.url = url.origin + "/v1/"
    this.headers = { "Content-Type": "application/json", Authorization: "Bearer " + token }
  }
  async request(path: string, body?: object, signal?: AbortSignal) {
    const r = await fetch(this.url + path, {
      headers: this.headers,
      method: body ? "POST" : "DELETE",
      body: body ? JSON.stringify(body) : undefined,
      signal,
      redirect: "error",
    })
    if (!r.ok) throw Error((await r.json()).error?.message || "Inference request failed")
    return r
  }
  async install(table: string, definition: object) {
    return (await this.request(table, definition)).json()
  }
  async remove(path: string) {
    await (await this.request(path)).json()
  }
  async *infer(body: object, signal: AbortSignal): AsyncGenerator<Wire> {
    const response = await this.request("infer", body, signal)
    let id: string | undefined,
      seq = 0,
      buf = ""
    for await (const chunk of response.body!.pipeThrough(new TextDecoderStream())) {
      buf += chunk
      const lines = buf.split("\n")
      buf = lines.pop()!
      for (const line of lines) {
        if (!line.startsWith("data:")) continue
        const e = JSON.parse(line.slice(5))
        if (!seq) {
          if (e.type !== "inference.start" || typeof e.id !== "string")
            throw Error("Expected inference.start")
          id = e.id
        }
        if (e.id !== id || e.seq !== seq++) throw Error("Out-of-order inference stream")
        if (e.type === "inference.error") throw Error(e.message)
        yield e
        if (e.type === "inference.complete") return
      }
    }
    throw Error("Incomplete inference stream")
  }
}
