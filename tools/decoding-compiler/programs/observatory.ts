on("request_start", r => {
  emit(r.prompt, r.limit, r.temperature)
})
on("prefill_end", r => {
  emit(r.prompt, r.cached, r.elapsed_us)
})
on("width_decision", r => {
  emit(r.position, r.available, r.ema, r.budget, r.confidence, r.distinct, r.groups, r.native, r.proposed, r.applied, r.revision, r.features)
})
on("verify_end", r => {
  emit(r.position, r.width, r.requested, r.produced, r.matched, r.graph)
})
on("draft_end", r => {
  emit(r.position, r.available)
})
on("round_end", r => {
  emit(r.width, r.requested, r.matched, r.produced, r.callback_count, r.position, r.next_position, r.remaining, r.retained_inputs, r.short_ctx, r.graph, r.elapsed_us, r.control_ns)
})
on("sample_end", r => {
  emit(r.index, r.sampled)
})
on("expert_dispatch", r => {
  if (r.layer == 0) emit(r.layer, r.expert, r.hits, r.groups, r.rows, r.split_rows, r.revision, r.errors)
})
on("request_end", r => {
  emit(r.sent, r.elapsed_us, r.outcome)
})

on("delivery", r => emit(r.index, r.elapsed_ns))
