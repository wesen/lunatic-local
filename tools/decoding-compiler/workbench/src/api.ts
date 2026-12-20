import { configureStore } from "@reduxjs/toolkit"
import { createApi, fetchBaseQuery } from "@reduxjs/toolkit/query/react"
import type { Snapshot, TurnRequest, Wire } from "./shared"
export const api = createApi({
  baseQuery: fetchBaseQuery({ baseUrl: "/api/" }),
  tagTypes: ["Source", "Project"],
  endpoints: (b) => ({
    state: b.query<Snapshot, void>({
      query: () => "state",
      providesTags: ["Source"],
      async onCacheEntryAdded(_, { dispatch, cacheEntryRemoved }) {
        const stream = new EventSource("/api/changes")
        stream.onmessage = () => dispatch(api.util.invalidateTags(["Source"]))
        await cacheEntryRemoved
        stream.close()
      },
    }),
    files: b.query<string[], void>({ query: () => "files", providesTags: ["Project"] }),
    file: b.query<{ text: string }, string>({
      query: (path) => "file?path=" + encodeURIComponent(path),
      providesTags: ["Project"],
    }),
    save: b.mutation<Snapshot, { name: string; hash: string; source: string }>({
      query: (body) => ({ url: "source", method: "PUT", body }),
      invalidatesTags: ["Source"],
    }),
    refresh: b.mutation<Snapshot, void>({
      query: () => ({ url: "refresh", method: "POST", body: {} }),
      invalidatesTags: ["Source"],
    }),
    decide: b.mutation<unknown, { id: string; approved: boolean }>({
      query: (body) => ({ url: "decision", method: "POST", body }),
    }),
  }),
})
export const store = configureStore({
  reducer: { [api.reducerPath]: api.reducer },
  middleware: (get) => get().concat(api.middleware),
})
export async function stream(
  request: TurnRequest,
  signal: AbortSignal,
  apply: (event: Wire) => void | Promise<void>,
) {
  const result = await fetch("/api/turn", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
    signal,
  })
  if (!result.ok) throw Error((await result.json()).error)
  const reader = result.body!.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ""
  while (true) {
    const { done, value } = await reader.read()
    if (done) throw Error("Turn interrupted")
    buffer += value
    const rows = buffer.split("\n")
    buffer = rows.pop()!
    for (const line of rows) {
      const event = JSON.parse(line)
      if (event.type === "turn.error") throw Error(event.message)
      await apply(event)
      if (event.type === "turn.done") return
    }
  }
}
