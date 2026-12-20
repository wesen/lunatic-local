const hits = histogramMap("matches", "width", "matched")
const missing = counter("uncalled")
on("round_end", r => {
  hits[r.width].observe(r.matched)
  if (r.produced > r.callback_count) {
    missing.add(r.produced - r.callback_count)
    emit(r.width, r.produced, r.callback_count)
  }
})
