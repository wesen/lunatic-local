on("request_start", r => emit(r.prompt, r.limit, r.temperature))
