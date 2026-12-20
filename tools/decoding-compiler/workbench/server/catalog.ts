import { watch, readFileSync, readdirSync, lstatSync, writeFileSync, renameSync } from "node:fs"
import { join } from "node:path"
import { createHash, randomUUID } from "node:crypto"
import { compile } from "../../inference.mjs"
import type { Deployment, SourceFile } from "../src/shared.ts"
import type { Engine } from "./engine.ts"

const digest = (s: string) => createHash("sha256").update(s).digest("hex")
const fileName = /^[A-Za-z0-9_][A-Za-z0-9_.-]*\.inference$/
function sourceAt(path: string) {
  const stat = lstatSync(path)
  if (!stat.isFile() || stat.nlink !== 1 || stat.size > 65536)
    throw Error("Expected one regular source file within the engine's 64 KiB artifact budget")
  return readFileSync(path, "utf8")
}

export class Catalog {
  dir: string
  engine: Pick<Engine, "install" | "remove">
  files = new Map<string, SourceFile>()
  // Only revisions published by this instance are eligible for deletion.
  programs = new Map<string, string>()
  modes = new Map<string, { name: string; ref: string; programs: string[] }>()
  leases = new Map<string, number>()
  pending = Promise.resolve()
  warning = ""
  constructor(dir: string, engine: Pick<Engine, "install" | "remove">) {
    this.dir = dir
    this.engine = engine
  }

  serial(fn: () => Promise<void>) {
    const job = this.pending.then(fn)
    this.pending = job.catch((e) => {
      this.warning = String(e)
      this.changed()
    })
    return job
  }
  changed = () => {}
  watch() {
    const watcher = watch(this.dir, () => {
      void this.refresh()
    })
    watcher.on("error", (error) => {
      this.warning = error.message
      this.changed()
    })
    return watcher
  }
  async publish(name: string, source: string): Promise<Deployment> {
    const doc = compile(source, name)
    if (!doc.modes.length) throw Error("Declare a mode to use this file in chat")
    const refs = new Map<string, string>()
    for (const def of doc.programs) {
      const key = digest(JSON.stringify(def))
      let ref = this.programs.get(key)
      if (!ref) {
        const p = await this.engine.install("programs", def)
        ref = String(p.ref)
        this.programs.set(key, ref)
      }
      refs.set(def.name, ref)
    }
    const modes = []
    for (const def of doc.modes) {
      const binding = { name: def.name, programs: def.programs.map((p: string) => refs.get(p)!) }
      const key = JSON.stringify(binding)
      let info = this.modes.get(key)
      if (!info) {
        const row = await this.engine.install("modes", binding)
        info = { ...binding, ref: String(row.ref) }
        this.modes.set(key, info)
      }
      modes.push(info)
    }
    return { source, modes }
  }
  async collect() {
    const keep = new Set(this.leases.keys())
    for (const file of this.files.values()) {
      for (const d of [file.live, file.previous]) d?.modes.forEach((m) => keep.add(m.ref))
    }
    for (const [key, m] of this.modes)
      if (!keep.has(m.ref)) {
        await this.engine.remove("modes/" + m.ref)
        this.modes.delete(key)
      }
    const dependencies = new Set([...this.modes.values()].flatMap((m) => m.programs))
    for (const [key, ref] of this.programs)
      if (!dependencies.has(ref)) {
        await this.engine.remove("programs/" + ref)
        this.programs.delete(key)
      }
  }
  hold(ref: string) {
    const exists = [...this.files.values()].some((f) =>
      [f.live, f.previous].some((d) => d?.modes.some((m) => m.ref === ref)),
    )
    if (!exists) throw Error("Revision unavailable. Select a published mode.")
    this.leases.set(ref, (this.leases.get(ref) || 0) + 1)
    return () => {
      const n = this.leases.get(ref)! - 1
      if (n) this.leases.set(ref, n)
      else this.leases.delete(ref)
      void this.serial(() => this.collect())
    }
  }
  refresh(retry = false) {
    return this.serial(() => this.scan(retry))
  }
  async scan(retry = false) {
    const names = readdirSync(this.dir)
      .filter((name) => fileName.test(name))
      .sort()
    let dirty = !!this.warning
    this.warning = ""
    for (const name of this.files.keys())
      if (!names.includes(name)) {
        this.files.delete(name)
        dirty = true
      }
    for (const name of names) {
      const old = this.files.get(name)
      let source = ""
      try {
        source = sourceAt(join(this.dir, name))
        if (source === old?.source && !(retry && old.error)) continue
        const live = await this.publish(name, source)
        this.files.set(name, {
          name,
          source,
          hash: digest(source),
          live,
          previous: old?.live?.source === source ? old.previous : old?.live,
        })
      } catch (e) {
        this.files.set(name, { ...old, name, source, hash: digest(source), error: (e as Error).message })
      }
      dirty = true
    }
    if (dirty) this.changed()
    await this.collect()
  }
  save(name: string, hash: string, source: string) {
    return this.serial(async () => {
      if (
        typeof name !== "string" ||
        !fileName.test(name) ||
        typeof source !== "string" ||
        Buffer.byteLength(source) > 65536
      )
        throw Error("Expected a .inference filename and source up to 64 KiB")
      const path = join(this.dir, name)
      if (!hash) writeFileSync(path, source, { flag: "wx", mode: 0o600 })
      else {
        const before = lstatSync(path)
        if (digest(sourceAt(path)) !== hash)
          throw Error("File changed on disk. Reload or compare before saving.")
        const temp = join(this.dir, ".relay-" + randomUUID())
        writeFileSync(temp, source, { flag: "wx", mode: before.mode })
        renameSync(temp, path)
      }
      await this.scan(true)
    })
  }
}
