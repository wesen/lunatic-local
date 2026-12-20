on("select_verify_width", r => {
  emit(r.position, r.available, r.ema, r.confidence)
  if (r.has(16)) return r.pick(16)
  if (r.has(12)) return r.pick(12)
  if (r.confidence < 1.6287028789520264) return r.pick(4)
  return r.pick(8)
})
