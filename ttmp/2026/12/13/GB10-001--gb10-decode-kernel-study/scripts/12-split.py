"""Generate the experiment in a throwaway, already ported source tree."""
from pathlib import Path
src=Path("repo/crates/cuda/src/runner.rs")
text=src.read_text()
start=text.index("let m13_b2 =")
end=text.index('self.launch_pdl("ink2_nvfp4_w13_m8"', start)
result=text[start:end]
assert result.count('.div_ceil(128)')==2
result="""// Reuse the existing split_m64 mode for the 2304 x 1152 native path.
                    let split = h == 2304 && t_cfg.intermediate_size == 1152
                        && *repacked && env_flag("GB10_SPLIT");
                    let tile = if split { 64 } else { 128 };
                    if split { nv._pad |= 8; }
                    """+result.replace('.div_ceil(128)', '.div_ceil(tile)').replace('let inline_qmid = *repacked','let inline_qmid = !split && *repacked')
src.write_text(text[:start]+result+text[end:])
