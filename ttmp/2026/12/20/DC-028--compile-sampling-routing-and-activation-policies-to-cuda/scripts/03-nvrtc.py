"""Compile the shared sampling body without CUDA SDK headers. No device launch."""
import ctypes as c
from pathlib import Path

nvrtc = c.CDLL("libnvrtc.so.13")
program = c.c_void_p()
source = b"\n".join((Path("crates/cuda/cu") / ("sample_" + name + ".cuh")).read_bytes()
                     for name in ("nvrtc", "primitives", "args", "rows"))
source += b'\nLF_KERNEL(probe,Ink2VocabRedArgs) { sample_rows_f32<true>(a); }\n'
assert nvrtc.nvrtcCreateProgram(c.byref(program), source, b"sample.cu", 0, None, None) == 0
try:
    opts = (c.c_char_p * 3)(b"-arch=sm_121", b"--std=c++17", b"--ftz=false")
    result = nvrtc.nvrtcCompileProgram(program, len(opts), opts)
    n = c.c_size_t()
    assert nvrtc.nvrtcGetProgramLogSize(program, c.byref(n)) == 0
    log = c.create_string_buffer(n.value)
    assert nvrtc.nvrtcGetProgramLog(program, log) == 0
    print(log.value.decode())
    assert result == 0
    assert nvrtc.nvrtcGetCUBINSize(program, c.byref(n)) == 0
    print("sm_121 sample cubin bytes", n.value)
finally:
    nvrtc.nvrtcDestroyProgram(c.byref(program))
