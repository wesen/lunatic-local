on("before_sample", s => {
  s.temperature(0)
  s.bias(32, 100)
  s.bias(33, 90)
  if (s.index > 0) s.mask(s.previous_id)
})
