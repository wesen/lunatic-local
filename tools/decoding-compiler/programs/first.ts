const counts = counterMap("first", "width")
const seen = state("seen")
on("round_end", r => {
  if (seen == 0) {
    counts[r.width].add(1)
    seen = 1
  }
})
