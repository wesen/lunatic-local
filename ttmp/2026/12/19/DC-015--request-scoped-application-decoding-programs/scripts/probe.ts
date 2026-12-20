on("delivery_id", r => {
  emit(r.index, r.token_id)
})
on("round_end", r => {
  emit(r.position, r.width, r.matched, r.produced, r.callback_count, r.graph)
})
on("request_end", r => {
  emit(r.sent, r.outcome)
})
