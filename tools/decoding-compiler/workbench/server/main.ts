import { createHash } from "node:crypto"
import { createServer, type ServerResponse } from "node:http"
import { readFileSync, realpathSync, statSync } from "node:fs"
import { join, basename, sep } from "node:path"
import { parseArgs } from "node:util"
import { Catalog } from "./catalog.ts"
import { Engine } from "./engine.ts"
import { projectFiles, read } from "./tools.ts"
import { runTurn, decisions, results } from "./turn.ts"

const { values } = parseArgs({
  options: {
    engine: { type: "string", default: "http://127.0.0.1:18765" },
    port: { type: "string", default: "4174" },
    "token-file": { type: "string" },
    project: { type: "string" },
    programs: { type: "string", default: "../programs" },
  },
})
if (!values.project || !values["token-file"])
  throw Error("Set --project DIR --token-file FILE [--programs DIR] [--engine URL] [--port PORT]")
const project = realpathSync(values.project),
  programs = realpathSync(values.programs)
const token = realpathSync(values["token-file"])
const base = realpathSync(join(import.meta.dirname, ".."))
if (
  project === sep ||
  programs === sep ||
  token.startsWith(programs + sep) ||
  token.startsWith(join(base, "dist") + sep)
)
  throw Error("Use specific directories and a separate token file")
for (const dir of [programs, base, token]) {
  if ((dir + sep).startsWith(project + sep) || (project + sep).startsWith(dir + sep))
    throw Error("Choose a separate coding project")
}
if (!statSync(project).isDirectory() || !statSync(programs).isDirectory())
  throw Error("Expected project and program directories")
const engine = new Engine(values.engine, readFileSync(token, "utf8").trim())
const catalog = new Catalog(programs, engine)
const listeners = new Set<ServerResponse>()
catalog.changed = () => listeners.forEach((res) => res.write("data: changed\n\n"))
const watcher = catalog.watch()
await catalog.refresh()
const port = Number(values.port)
const origin = "http://127.0.0.1:" + port
const projectId = createHash("sha256").update(project).digest("hex")
const snapshot = () => ({
  projectId,
  project: basename(project),
  files: [...catalog.files.values()],
  warning: catalog.warning,
})
const media: Record<string, string> = {
  js: "text/javascript",
  css: "text/css",
  svg: "image/svg+xml",
  html: "text/html",
  woff2: "font/woff2",
}
const active = new Set<AbortController>()
const server = createServer(async (req, res) => {
  res.setHeader("Referrer-Policy", "no-referrer")
  res.setHeader("X-Content-Type-Options", "nosniff")
  res.setHeader("Cache-Control", "no-store")
  res.setHeader(
    "Content-Security-Policy",
    "default-src 'self'; frame-ancestors 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; base-uri 'none'; form-action 'none'",
  )
  const send = (v: unknown) => {
    res.setHeader("Content-Type", "application/json")
    res.end(JSON.stringify(v))
  }
  try {
    if (
      req.headers.host !== new URL(origin).host ||
      (req.headers.origin && req.headers.origin !== origin) ||
      (req.headers["sec-fetch-site"] &&
        !["same-origin", "none"].includes(req.headers["sec-fetch-site"] as string))
    ) {
      res.writeHead(403)
      res.end()
      return
    }
    const url = new URL(req.url!, origin),
      route = req.method + " " + url.pathname
    if (route === "GET /api/changes") {
      res.writeHead(200, { "Content-Type": "text/event-stream" })
      res.write("data: connected\n\n")
      listeners.add(res)
      res.on("close", () => listeners.delete(res))
      return
    }
    if (route === "GET /api/state") return send(snapshot())
    if (route === "GET /api/files") return send(projectFiles(project))
    if (route === "GET /api/file") return send({ text: read(project, url.searchParams.get("path")!) })
    if (req.method === "GET") {
      const file = url.pathname === "/" ? "index.html" : url.pathname.slice(1)
      if (file === "evaluation.html" || file === "preview.html") {
        const evaluation = file === "evaluation.html"
        res.setHeader(
          "Content-Security-Policy",
          "sandbox allow-scripts; default-src 'none'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'; " +
            (evaluation
              ? "script-src 'unsafe-inline' 'unsafe-eval'; worker-src blob:"
              : "script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:"),
        )
      }
      if (
        !/^(index\.html|preview\.html|evaluation\.html|style\.css|js\/[a-z]+\.js|vendor\/jspdf.umd.min.js|assets\/[A-Za-z0-9_.-]+)$/.test(
          file,
        )
      ) {
        res.writeHead(404)
        res.end()
        return
      }
      const content = readFileSync(join(base, "dist", file))
      res.setHeader("Content-Type", media[file.split(".").pop()!] || "application/octet-stream")
      res.end(content)
      return
    }
    if (req.headers.origin !== origin || req.headers["content-type"] !== "application/json")
      throw Error("Expected same-origin JSON")
    const chunks: Buffer[] = []
    let bytes = 0
    for await (const part of req) {
      bytes += part.length
      if (bytes > 1024 * 1024) throw Error("Input exceeds 1 MiB")
      chunks.push(part)
    }
    const body = JSON.parse(Buffer.concat(chunks).toString())
    if (route === "PUT /api/source") {
      await catalog.save(body.name, body.hash, body.source)
      return send(snapshot())
    }
    if (route === "POST /api/refresh") {
      await catalog.refresh(true)
      return send(snapshot())
    }
    if (route === "POST /api/page-result") {
      const respond = results.get(body.id)
      if (!respond || typeof body.output !== "string") throw Error("Invalid or expired page tool result")
      respond({ ok: body.ok === true, output: body.output })
      return send({ ok: true })
    }
    if (route === "POST /api/decision") {
      const respond = decisions.get(body.id)
      if (!respond) throw Error("Call no longer pending")
      respond(body.approved === true)
      return send({ ok: true })
    }
    if (route === "POST /api/turn") {
      const release = catalog.hold(body.mode)
      const ctl = new AbortController()
      active.add(ctl)
      res.on("close", () => ctl.abort())
      res.writeHead(200, { "Content-Type": "application/x-ndjson" })
      res.flushHeaders()
      try {
        await runTurn(
          engine,
          project,
          body,
          (e) => {
            if (!res.write(JSON.stringify(e) + "\n") && res.writableLength > 1024 * 1024) ctl.abort()
          },
          ctl.signal,
        )
      } finally {
        active.delete(ctl)
        release()
      }
      res.end()
      return
    }
    res.writeHead(404)
    res.end()
  } catch (e: any) {
    if (res.destroyed) return
    if (res.headersSent) res.end(JSON.stringify({ type: "turn.error", message: e.message }) + "\n")
    else {
      res.statusCode = 400
      send({ error: e.message })
    }
  }
})
server.listen(port, "127.0.0.1", () => console.log("Relay workbench", origin, "·", basename(project)))
async function close() {
  watcher.close()
  for (const ctl of active) ctl.abort()
  listeners.forEach((res) => res.end())
  server.close()
  await catalog.pending
  catalog.files.clear()
  await catalog.collect()
}
process.once("SIGTERM", close)
process.once("SIGINT", close)
