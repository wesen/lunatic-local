on("round_end", r => {
  remember(r.position, r.width, r.matched, r.produced, r.callback_count, r.elapsed_us)
  if (r.produced > r.callback_count) trigger("delivery_gap")
})
