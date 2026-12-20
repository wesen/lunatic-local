on("request_end", r => emit(r.sent, r.elapsed_us, r.outcome))
