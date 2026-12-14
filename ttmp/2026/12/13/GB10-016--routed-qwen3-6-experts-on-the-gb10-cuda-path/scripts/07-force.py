#!/usr/bin/env python3
"""Extend the initial synthetic input through the first divergence on the same history."""
from pathlib import Path
p=Path(__file__).with_name("05-fixture.rs")
s=p.read_text()
marker='    assert_eq!(out_plain, out_mtp2, "TP1 plain vs TP2 MTP mismatch");'
assert s.count(marker)==1
print(s.replace(marker,'''    if let Some(i)=out_plain.iter().zip(&out_mtp2).position(|(x,y)|x!=y) {
        let mut forced=prompt.clone();
        forced.extend_from_slice(&out_plain[..i]);
        let mut top=Vec::new();
        let cpu=cpu_oracle_logits(&g,&forced)?;
        let (a,_)=eng_tp1_plain.eval_logits(&forced)?;
        let (b,_)=eng_tp2.eval_logits(&forced)?;
        for (name,l) in [("cpu",&cpu),("tp1",&a),("tp2",&b)] {
            let mut indexes:Vec<_>=(0..l.len()).collect();
            indexes.sort_by(|&i,&j|l[j].total_cmp(&l[i]));
            println!("FORCE {name} mismatch={i} a={} b={} top3={:?} margin={}",out_plain[i],out_mtp2[i],
                indexes[..3].iter().map(|&k|(k,l[k])).collect::<Vec<_>>(),l[indexes[0]]-l[indexes[1]]);
            top.push(indexes[0]);
        }
        println!("FORCE cos/max CPU1={:?} CPU2={:?} TP12={:?}",cosine(&cpu,&a),cosine(&cpu,&b),cosine(&a,&b));
        return Ok(());
    }'''))
