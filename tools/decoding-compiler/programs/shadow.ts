shadow("select_verify_width", r => {
  emit(r.position, r.available, r.ema, r.ema)
  if (r.has(16)) return r.pick(16)
  if (r.has(12)) return r.pick(12)
  if (r.ema < 2.15) return r.pick(4)
  return r.pick(8)
})
