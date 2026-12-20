const hits = histogramMap("expert", "layer", "expert")
on("expert_dispatch", r => {
  hits[r.layer].observe(r.expert)
  emit(r.layer, r.expert, r.hits, r.groups)
})
