    if verify_parity {
        let cases: &[(&str, &str, usize)] = INPUT_ROWS;
        let eos = tok.eos();
        assert_eq!(eos, 200006);
        let mode = if runner.has_mtp() { "draft" } else { "direct" };
        println!("MODE {mode} {:?}", runner.opts());
        for &(key, prompt, limit) in cases {
            let rendered = serve::Engine::render_chat_inkling_effort(
                None, &[("user".into(), prompt.to_string())], Some("low"),
            );
            // Official low-effort chat prompt ends with the final user marker.
            let text = rendered.strip_suffix("<|message_model|><|content_thinking|>").unwrap();
            let ids = tok.encode(text)?;
            assert_eq!(ids.last(), Some(&200010));
            runner.reset()?;
            let start = std::time::Instant::now();
            let (out, stats) = runner.generate_stream(&ids, limit, None, &mut |id| id != eos)?;
            let dt = start.elapsed().as_nanos();
            let finish = if out.last() == Some(&eos) { "stop" } else { "length" };
            assert!(finish == "stop" || out.len() == limit);
            println!(concat!(
                "RAW {{\"key\":\"{}\",\"mode\":\"{}\",\"prompt\":{:?},\"np\":{},",
                "\"ids\":{:?},\"n\":{},\"finish\":\"{}\",\"elapsed_ns\":{},",
                "\"prefill_s\":{},\"rounds\":{},\"accepted\":{},\"drafted\":{},\"cached\":{}}}"),
                key, mode, ids, ids.len(), out, out.len(), finish, dt, stats.prefill_secs,
                stats.rounds, stats.accepted, stats.drafted, stats.cached_tokens);
        }
        return Ok(());
    }
