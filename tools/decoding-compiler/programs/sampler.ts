on("before_sample", s => {
  if (s.index > 0) s.bias(s.previous_id, -2)
  s.top_k(16)
  s.min_p(0.1)
  s.top_p(0.95)
})
