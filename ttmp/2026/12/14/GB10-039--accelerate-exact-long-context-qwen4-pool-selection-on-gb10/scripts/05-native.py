"""Re-run the original geometry harness with the two shipping CUDA paths and a frozen control."""
from pathlib import Path
import sys
here=Path(__file__).resolve().parent
s=(here/"01-bench.cu").read_text()
old=(Path(sys.argv[1])/"crates/cuda/cu/qwen4_qsa.cu").read_text()
code=old[old.index("// 3. QSA Indexer Pool Scoring"):old.index("// 5. QSA Split-K Attention")]
assert code.count("LF_KERNEL")==2
s=s.replace('#include "01-score.cuh"\n#include "01-radix.cuh"',code.replace("q4_qsa_indexer_","control_"))
s=s.replace('q4_qsa_indexer_score','control_score').replace('q4_qsa_indexer_topk','control_topk')
i=s.index("#define SCORE")
j=s.index("#undef SCORE",i)+len("#undef SCORE")
s=s[:i]+"""        compare_score("score_generic",[&]{q4_qsa_indexer_score<<<dim3(cap/8,m),256>>>(a);},q4_qsa_indexer_score);
        int blocks=(sms*6+m-1)/m;
        compare_score("score_decode",[&]{q4_qsa_indexer_score_decode<<<dim3(blocks,m),256>>>(a);},q4_qsa_indexer_score_decode);"""+s[j:]
i=s.index("#define TOP")
j=s.index("#undef TOP",i)+len("#undef TOP")
s=s[:i]+"""            verify("top_decode",[&]{q4_qsa_indexer_topk_decode<<<m,256>>>(a);},q4_qsa_indexer_topk_decode);"""+s[j:]
print(s,end="")
