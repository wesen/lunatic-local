on("round_end", r => emit(r.position, r.width, r.matched, r.produced, r.callback_count, r.elapsed_us))
