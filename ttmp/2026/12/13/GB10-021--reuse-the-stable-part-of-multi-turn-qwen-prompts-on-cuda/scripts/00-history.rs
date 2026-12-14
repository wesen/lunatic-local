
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
