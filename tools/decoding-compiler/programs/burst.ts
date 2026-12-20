on("select_proposer", r => {
  if (r.can_burst > 0) return r.pick("burst")
  return r.native()
})
