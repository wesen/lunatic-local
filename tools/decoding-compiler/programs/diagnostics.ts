const evaluated = counter("evaluated")
const rejected = counter("rejected")
const delivered = counter("callbacks")
const missed = counter("uncalled")
const anomalies = counter("anomalies")
const elapsed = counter("elapsed_us")
const control = counter("control_ns")
const anomaly = state("anomaly")

on("round_end", r => {
  anomaly = 0
  if (r.produced < 1) anomaly = 1
  if (r.produced > r.width) anomaly = 2
  if (r.matched + 1 != r.produced) anomaly = 3
  if (r.callback_count < 0) anomaly = 4
  if (r.callback_count > r.produced) anomaly = 5
  if (r.next_position != r.position + r.retained_inputs) anomaly = 6
  if (r.retained_inputs != r.produced) anomaly = 7
  evaluated.add(r.width)
  elapsed.add(r.elapsed_us)
  control.add(r.control_ns)
  if (anomaly > 0) {
    anomalies.add(1)
  } else {
    rejected.add(r.width - r.produced)
    delivered.add(r.callback_count)
    missed.add(r.produced - r.callback_count)
  }
  remember(r.position, r.width, r.matched, r.produced, r.callback_count,
           r.retained_inputs, r.next_position, r.elapsed_us, r.control_ns, anomaly)
  if (anomaly > 0) trigger("invariant")
})
