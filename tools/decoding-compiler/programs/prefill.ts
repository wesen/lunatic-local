on("prefill_end", r => emit(r.prompt, r.cached, r.elapsed_us))
