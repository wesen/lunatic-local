on("before_sample", s => {
  s.temperature(0.8)
  s.top_k(16)
  s.square()
})
