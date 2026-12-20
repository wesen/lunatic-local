const seen = state("seen")
const last = state("last")
const latency = histogramMap("latency", "width")
on("round_end", r => {
  last = r.matched
  seen = 1
  latency[r.width].observe(r.elapsed_us)
})
on("select_verify_width", r => {
  if (seen == 0) return r.native()
  if (last == 0) return r.pick(4)
  return r.native()
})
on("request_end", r => emit(seen,last,r.outcome,r.sent))
