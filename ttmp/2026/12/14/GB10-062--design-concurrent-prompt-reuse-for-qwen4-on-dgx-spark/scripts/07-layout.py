"""Evaluate the proposed per-slot byte count from selected q4 and draft metadata.
Reference: crates/cuda/src/qwen4_runner.rs (open, checkpoint_regions, clone_seq_slot).
These are logical lengths, before CUDA allocator rounding and without shared scratch.
"""
from sys import argv
from pathlib import Path
import json

target = dict(hc_count=4,head_dim=256,hidden_size=2048,indexer_compress_ratio=4,indexer_head_dim=128,
              linear_conv_kernel_dim=4,linear_key_head_dim=128,linear_num_key_heads=16,
              linear_num_value_heads=32,linear_value_head_dim=128,ngram_size=3,num_hidden_layers=40,
              num_key_value_heads=2,ple_conv_kernel_size=4,ple_layer_ids=[2],vocab_size=248320)
draft = dict(hidden_size=2048,num_hidden_layers=5,sliding_window=2048,num_key_value_heads=2,head_dim=128)
if len(argv)>1:
    for name, expected in [('q4',target),('draft',draft)]:
        raw = json.loads((Path(argv[1])/name/'config.json').read_text())
        actual = raw.get("text_config",raw)
        assert all(actual[k]==v for k,v in expected.items())
        if name=='q4':
            assert actual['layer_types'].count('full_attention')==10
    print("Selected dimensions match")
for ctx,chunk,slots in [(32768,4096,1),(262144,2048,4)]:
    step_bytes=4 if slots==1 else 2
    hidden=2048*2
    ple=(4-1)*3*4*2048*2
    gdn=30*(32*128*128*step_bytes+(4-1)*(2*16*128+32*128)*2)
    tail=10*(chunk+4-1)*128*4
    rings=2*5*2048*2*128*2
    snap=hidden+ple+gdn+tail+rings
    growing=10*(ctx*(2*2*256+2*2*2)+(ctx//4)*(128+2))
    records=2 if slots==1 else 3
    print(f"{slots=} {ctx=} {chunk=} {hidden=} {ple=} {gdn=} {tail=} {rings=} {snap=}")
    for k,b in [('growing',growing),('fixed listed tensors',ple+gdn+tail+rings),
                ('all snapshot buffers',records*snap),('token ID upper bound on host',records*ctx*4)]:
        print(k, b, "per slot;",round(slots*b/2**20,4),"MiB total")
