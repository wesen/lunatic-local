const hits = counterMap("expert", "expert")
on("expert_dispatch", r => {
  if (r.layer == 0) {
    hits[r.expert].add(r.hits)
    emit(r.expert, r.hits, r.groups, r.rows, r.split_rows, r.revision, r.errors)
  }
})
