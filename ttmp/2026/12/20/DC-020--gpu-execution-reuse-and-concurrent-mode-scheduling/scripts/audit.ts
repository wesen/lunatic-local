on("delivery_id", r => emit(r.index, r.token_id))
on("round_end", r => emit(r.width, r.graph))
