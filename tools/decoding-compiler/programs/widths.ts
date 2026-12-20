const counts = counterMap("widths", "width")
on("round_end", r => {
  counts[r.width].add(1)
})
