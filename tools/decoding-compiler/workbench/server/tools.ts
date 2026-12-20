import {
  lstatSync,
  readdirSync,
  readFileSync,
  writeFileSync,
  mkdirSync,
  mkdtempSync,
  rmSync,
  renameSync,
} from "node:fs"
import { execFile } from "node:child_process"
import { promisify } from "node:util"
import { join, dirname } from "node:path"
import { randomUUID } from "node:crypto"
import "../public/js/core.js"
type PageTool = {
  name: string
  description: string
  writes: boolean
  interactive?: boolean
  inputSchema: object
}
export const { TOOL_SPECS: pageTools, SYSTEM: pageSystem } = (globalThis as any).RelayCore as {
  TOOL_SPECS: PageTool[]
  SYSTEM: string
}
import type { Call } from "../src/shared.ts"

const exec = promisify(execFile)
const readLimit = 65536 // same byte ceiling as a program
const budget = 64 * 1024 * 1024 // two small independent project copies, bounded even on large repositories
const blocked = new Set(["node_modules", "dist", "target", "build", "__pycache__"])
function allowed(name: string) {
  return (
    !!name &&
    !name.startsWith(".") &&
    !blocked.has(name) &&
    !/[\x00-\x1f/\\]/.test(name) &&
    !/\.(inference|key|pem|p12|env)$/i.test(name)
  )
}
function target(root: string, path: string, create = false) {
  let current = root
  const parts = path.split("/")
  for (const [i, name] of parts.entries()) {
    if (!allowed(name)) throw Error("Expected a regular relative project path")
    current = join(current, name)
    const stat = lstatSync(current, { throwIfNoEntry: false })
    if (i === parts.length - 1) {
      if (create) {
        if (stat) throw Error("File already exists")
      } else if (!stat?.isFile() || stat.nlink !== 1 || stat.size > readLimit)
        throw Error("Expected one regular project text file up to 64 KiB")
    } else if (!stat?.isDirectory()) throw Error("Expected a project directory")
  }
  return current
}
export function projectFiles(root: string) {
  const files: string[] = []
  function visit(sub: string) {
    for (const e of readdirSync(join(root, sub), { withFileTypes: true })) {
      if (!allowed(e.name)) continue
      const path = join(sub, e.name)
      if (e.isDirectory()) visit(path)
      if (e.isFile()) {
        const s = lstatSync(join(root, path))
        if (s.nlink === 1 && s.size <= readLimit) files.push(path)
      }
    }
  }
  visit("")
  return files.sort()
}
const decode = new TextDecoder("utf-8", { fatal: true })
export function read(root: string, path: string) {
  return decode.decode(readFileSync(target(root, path)))
}

const sandbox = [
  "--unshare-user",
  "--unshare-all",
  "--die-with-parent",
  "--new-session",
  "--disable-userns",
  "--ro-bind",
  "/usr",
  "/usr",
  "--symlink",
  "usr/bin",
  "/bin",
  "--symlink",
  "usr/lib",
  "/lib",
  "--symlink",
  "usr/lib64",
  "/lib64",
  "--dev",
  "/dev",
  "--proc",
  "/proc",
  "--clearenv",
  "--setenv",
  "PATH",
  "/usr/bin",
  "--size",
  "67108864",
  "--tmpfs",
  "/tmp",
  "--chdir",
  "/tmp",
]
async function command(root: string, cmd: string, signal: AbortSignal) {
  const snapshot = mkdtempSync("/tmp/relay-run-")
  try {
    let left = budget
    for (const path of projectFiles(root)) {
      const data = readFileSync(target(root, path))
      left -= data.length
      if (left < 0) throw Error("Project exceeds command snapshot budget (64 MiB)")
      mkdirSync(dirname(join(snapshot, path)), { recursive: true })
      writeFileSync(join(snapshot, path), data)
    }
    // No host project, operator directory or network in the child. Discard all writes.
    const argv = [
      ...sandbox,
      "--ro-bind",
      snapshot,
      "/input",
      "--",
      "/usr/bin/prlimit",
      "--as=1073741824",
      "--nproc=64",
      "--cpu=15",
      "--fsize=" + budget,
      "--",
      "/bin/sh",
      "-ec",
      'cp -R /input/. . && exec /bin/sh -c "$1"',
      "relay",
      cmd,
    ]
    const { stdout, stderr } = await exec("/usr/bin/bwrap", argv, {
      env: {},
      signal,
      timeout: 30000,
      killSignal: "SIGKILL",
      maxBuffer: readLimit,
    })
    return stdout + stderr || "Exit 0"
  } finally {
    rmSync(snapshot, { recursive: true, force: true })
  }
}
const tool = (name: string, description: string, fields: string[]) => ({
  type: "function",
  function: {
    name,
    description,
    parameters: {
      type: "object",
      properties: Object.fromEntries(fields.map((key) => [key, { type: "string" }])),
      required: fields,
      additionalProperties: false,
    },
  },
})
export const tools = [
  tool("list_files", "List the available project files by relative path.", []),
  tool("read_file", "Read one project file. Use this before editing.", ["path"]),
  tool("edit_file", "Replace one exact, unique fragment in an existing file. Preserve indentation.", [
    "path",
    "old_text",
    "new_text",
  ]),
  tool("create_file", "Create a text file in an existing project directory.", ["path", "content"]),
  tool(
    "run_command",
    "Run a shell command such as python3 -m unittest in an isolated copy. Writes are discarded.",
    ["command"],
  ),
  ...pageTools.map(({ name, description, inputSchema }) => ({
    type: "function",
    function: { name, description, parameters: inputSchema },
  })),
]
export function inspect(root: string, call: Call) {
  const { name, arguments: a } = call
  if (!a || typeof a !== "object" || Array.isArray(a)) throw Error("Expected a tool arguments object")
  if (pageTools.some((p) => p.name === name)) throw Error("Expected a project tool")
  const spec = tools.find((s) => s.function.name === name)?.function as
    | { parameters: { required: string[] } }
    | undefined
  if (!spec || !spec.parameters.required.every((key: string) => typeof a[key] === "string"))
    throw Error("Invalid tool or arguments")
  if (name === "list_files") return { writes: false, run: async () => projectFiles(root).join("\n") }
  if (name === "read_file") return { writes: false, run: async () => read(root, a.path) }
  if (name === "run_command")
    return { writes: true, run: (signal: AbortSignal) => command(root, a.command, signal) }
  const create = name === "create_file"
  const path = target(root, a.path, create)
  const before = create ? "" : read(root, a.path)
  if (!create && (!a.old_text || before.split(a.old_text).length !== 2))
    throw Error("Expected exactly one matching source passage. Read the file again.")
  const after = create ? a.content : before.replace(a.old_text, () => a.new_text)
  if (Buffer.byteLength(after) > readLimit) throw Error("Project text exceeds 64 KiB")
  return {
    writes: true,
    diff: { path: a.path, before, after },
    run: async () => {
      target(root, a.path, create)
      if (create) writeFileSync(path, after, { flag: "wx" })
      else {
        if (read(root, a.path) !== before) throw Error("File changed while awaiting permission")
        const temp = join(dirname(path), ".edit-" + randomUUID())
        writeFileSync(temp, after, { flag: "wx", mode: lstatSync(path).mode })
        renameSync(temp, path)
      }
      return "Saved " + a.path
    },
  }
}
