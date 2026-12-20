"""Ticket-only GB10 experiment. Pipe the output of 01-lower.mjs --probe to python3."""
import ctypes as c
import json
import time

# INSERT_CASES

cu = c.CDLL("libcuda.so.1")
rtc = c.CDLL("libnvrtc.so.13")
ptr, uint, size, ref = c.c_void_p, c.c_uint32, c.c_size_t, c.byref

def check(fn, *args):
    rc = fn(*args)
    if rc:
        raise RuntimeError(f"{fn.__name__} returned {rc}")

class Args(c.Structure):
    _fields_ = [("scores", ptr), ("rows", uint), ("vocab", uint)]

def source(ops):
    # The experiment has two fixed, locally built CTK modules. No external source.
    def literal(u):
        if type(u) is not int or not 0 <= u <= 0xffffffff:
            raise ValueError("expected a bit pattern")
        return f"__uint_as_float(0x{u:08x}u)"
    body = []
    for op in ops:
        if list(op) == ["mul_bits"]:
            body.append(f"x = __fmul_rn(x, {literal(op['mul_bits'])});")
        elif list(op) == ["clamp_bits"]:
            lo, hi = map(literal, op["clamp_bits"])
            body.append(f"x = x < {lo} ? {lo} : (x > {hi} ? {hi} : x);")
        else:
            raise ValueError("unexpected operation")
    return ("""
    struct Args { float* scores; unsigned rows, vocab; };
    static_assert(sizeof(Args) == 16, "layout");
    extern "C" __global__ void map_logit(Args a) {
        unsigned long long i = (unsigned long long)blockIdx.x * blockDim.x + threadIdx.x;
        if (i >= (unsigned long long)a.rows * a.vocab) return;
        float x = a.scores[i];
    """ + "\n".join(body) + """
        a.scores[i] = x;
    }
    """).encode()

def compile_and_load(code):
    prog, length = ptr(), size()
    options = (c.c_char_p * 3)(b"-arch=sm_121", b"--std=c++17", b"--ftz=false")
    begin = time.perf_counter_ns()
    check(rtc.nvrtcCreateProgram, ref(prog), code, b"probe.cu", 0, None, None)
    try:
        rc = rtc.nvrtcCompileProgram(prog, len(options), options)
        if rc:
            check(rtc.nvrtcGetProgramLogSize, prog, ref(length))
            log = c.create_string_buffer(length.value)
            check(rtc.nvrtcGetProgramLog, prog, log)
            raise RuntimeError(log.value.decode())
        check(rtc.nvrtcGetCUBINSize, prog, ref(length))
        image = c.create_string_buffer(length.value)
        check(rtc.nvrtcGetCUBIN, prog, image)
    finally:
        check(rtc.nvrtcDestroyProgram, ref(prog))
    compiled = time.perf_counter_ns()
    module, fn = ptr(), ptr()
    check(cu.cuModuleLoadData, ref(module), image)
    check(cu.cuModuleGetFunction, ref(fn), module, b"map_logit")
    loaded = time.perf_counter_ns()
    return (module, fn), dict(cubin_bytes=length.value,
                              compile_us=(compiled-begin)//1000,
                              load_and_lookup_us=(loaded-compiled)//1000)

def run():
    major, minor = c.c_int(), c.c_int()
    check(rtc.nvrtcVersion, ref(major), ref(minor))
    assert c.sizeof(Args) == 16
    print(json.dumps(dict(nvrtc=[major.value, minor.value], arch="sm_121", cases=cases)))
    check(cu.cuInit, 0)
    dev, ctx, buf, stream = c.c_int(), ptr(), ptr(), ptr()
    check(cu.cuDeviceGet, ref(dev), 0)
    check(cu.cuDevicePrimaryCtxRetain, ref(ctx), dev)
    check(cu.cuCtxSetCurrent, ctx)
    check(cu.cuStreamCreate, ref(stream), 1)
    cache = {}
    # Start another block and end in a partial block. Leave a guard word after row two.
    threads = 256
    rows, vocab = 2, threads + 1
    n = rows * vocab
    values = [-10., -8., -4., -3., -1., -0., 0., 1., 3., 4., 8., 10.]
    data = [values[i % len(values)] for i in range(n)]
    guard = 123.
    array = c.c_float * (n + 1)
    before = array(*data, guard)
    after = array()
    count = size(c.sizeof(before))
    check(cu.cuMemAlloc_v2, ref(buf), count)
    try:
        for name, scale, ops in zip("ABA", [0.5, 0.25, 0.5], cases, strict=True):
            code = source(ops)
            record = dict(program=name, hit=code in cache)
            if code not in cache:
                cache[code], timing = compile_and_load(code)
                record.update(timing)
            _, fn = cache[code]
            check(cu.cuMemcpyHtoD_v2, buf, before, count)
            args = Args(buf, rows, vocab)
            params = (ptr * 1)(c.addressof(args))
            check(cu.cuLaunchKernel, fn, (n+threads-1)//threads, 1, 1,
                  threads, 1, 1, 0, stream, params, None)
            check(cu.cuStreamSynchronize, stream)
            check(cu.cuMemcpyDtoH_v2, after, buf, count)
            expected = array(*(max(-2., min(2., x*scale)) for x in data), guard)
            if bytes(after) != bytes(expected):
                raise RuntimeError("mismatch in scores or guard")
            record.update(checked=n, guard="unchanged", scores=list(after[:len(values)]))
            print(json.dumps(record))
        assert len(cache) == 2
    finally:
        check(cu.cuStreamSynchronize, stream)
        for module, _ in cache.values():
            check(cu.cuModuleUnload, module)
        check(cu.cuMemFree_v2, buf)
        check(cu.cuStreamDestroy_v2, stream)
        check(cu.cuDevicePrimaryCtxRelease_v2, dev)

run()
