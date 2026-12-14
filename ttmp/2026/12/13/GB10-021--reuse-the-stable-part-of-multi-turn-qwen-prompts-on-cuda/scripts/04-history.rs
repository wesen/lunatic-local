
// In the disposable perf_qwen35 executable, after setup. No change to the CUDA runner.
if has("--probe-cache") {
    let text = std::fs::read_to_string(flag_s("--passage").unwrap())?;
    let question = vec![("user".to_string(), text)];
    let mut follow = question.clone();
    follow.push(("assistant".to_string(), "485217".to_string()));
    follow.push(("user".to_string(), "Repeat that code in reverse order. Give only the digits.".to_string()));
    let render = |m: &[(String,String)]| tok.encode(&serve::Engine::render_chat_effort(None,m,Some("none")));
    let first = render(&question)?;
    let second = render(&follow)?;
    let lcp = first.iter().zip(&second).take_while(|(a,b)| a==b).count();
    println!("PROMPTS first={} second={} common={lcp} chunk={} tail1={:?} tail2={:?}",
        first.len(),second.len(),eng.chunk(),&first[lcp..],&second[lcp..]);
    let (a,st)=eng.chat_stream(&first,8,None,&mut |t|t!=tok.eos())?;
    println!("FIRST hits={} pf={} ids={a:?} text={:?}",st.cached_tokens,st.prefill_secs,tok.decode(&a)?);
    let (hit,st)=eng.chat_stream(&second,8,None,&mut |t|t!=tok.eos())?;
    println!("FOLLOW hits={} pf={} ids={hit:?} text={:?}",st.cached_tokens,st.prefill_secs,tok.decode(&hit)?);
    eng.reset()?;
    let (cold,st)=eng.generate_stream(&second,8,None,&mut |t|t!=tok.eos())?;
    println!("FRESH pf={} ids={cold:?} text={:?}",st.prefill_secs,tok.decode(&cold)?);
    assert_eq!(hit,cold);
    let mut edited=second.clone();
    edited[7]+=1;
    let (_,st)=eng.chat_stream(&edited,1,None,&mut |_|true)?;
    println!("EDITED hits={} pf={}",st.cached_tokens,st.prefill_secs);
    assert_eq!(st.cached_tokens,0);
}

if has("--probe-cache") {
    let text = std::fs::read_to_string(flag_s("--passage").unwrap())?;
    let mut history = vec![("user".to_string(), text)];
    let render = |m: &[(String,String)]| tok.encode(&serve::Engine::render_chat_effort(None,m,Some("none")));
    let first = render(&history)?;
    history.push(("assistant".into(),"485217".into()));
    history.push(("user".into(),"Describe the technical background in detail.".into()));
    let next = render(&history)?;
    let cfg = cuda::CudaSampleCfg { temp: 0.7, top_k:20, top_p:0.95, min_p:0.0 };
    eng.reset()?;
    eng.chat_stream(&first,8,None,&mut |t| t!=tok.eos())?;
    let (cached,st) = eng.chat_stream(&next,16,Some((&cfg,37)), &mut |_|true)?;
    println!("SAMPLE n={} hit={} pf={} ids={cached:?}",next.len(),st.cached_tokens,st.prefill_secs);
    assert_eq!(st.cached_tokens,first.len()/eng.chunk()*eng.chunk());
    eng.reset()?;
    let (cold,st) = eng.generate_stream(&next,16,Some((&cfg,37)), &mut |_|true)?;
    println!("CONTROL pf={} ids={cold:?}",st.prefill_secs);
    assert_eq!(cached,cold);
}
