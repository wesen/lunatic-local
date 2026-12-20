const hits = counter("hits")
const groups = counter("groups")
const errors = counter("errors")
on("expert_dispatch", r => {
  hits.add(r.hits)
  groups.add(r.groups)
  errors.add(r.errors)
})
