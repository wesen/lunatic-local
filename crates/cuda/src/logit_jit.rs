//! Compile verified device operations once per resident execution configuration.
//! All code except fixed-width operand bits comes from this module.
pub(crate) mod rows;
pub(crate) mod sampler;

use crate::{
    params::LogitMapArgs,
    runtime::{Context, Function, Kernels, LaunchConfig, Module, Stream},
};
use anyhow::{Context as _, Result, bail, ensure};
use cudarc::nvrtc::{result, sys};
use inference_programs::{LogitMap, LogitOp};
use std::{
    ffi::{CStr, CString},
    fmt::Write,
    time::Instant,
};

const TEMPLATE: &str = r#"
struct Args { float *scores; unsigned rows, vocab; };
// NVRTC 13.0 has no headerless offsetof. These three fields consume
// 8 + 4 + 4 bytes, so a 16-byte standard-layout struct has no holes.
static_assert(sizeof(float*) == 8 && sizeof(unsigned) == 4 &&
              alignof(Args) == 8 && sizeof(Args) == 16, "logit ABI");
extern "C" __global__ void map_logit(Args a) {
    unsigned long long i = (unsigned long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= (unsigned long long)a.rows * a.vocab) return;
    float x = a.scores[i];
#line 1 "transform_logit_ops"
"#;

fn emit(map: &LogitMap) -> Result<CString> {
    let mut src = String::from(TEMPLATE);
    emit_ops(&mut src, map)?;
    src.push_str("a.scores[i] = x;\n}\n");
    Ok(CString::new(src)?)
}

pub(crate) fn emit_ops(src: &mut String, map: &LogitMap) -> Result<()> {
    // One generated line per operation, numbered from one for NVRTC diagnostics.
    for op in map.operations() {
        match op {
            LogitOp::Multiply(k) => {
                writeln!(src, "x = __fmul_rn(x, __uint_as_float(0x{k:08x}u));")?
            }
            LogitOp::Clamp(lo, hi) => writeln!(
                src,
                "{{ float l=__uint_as_float(0x{lo:08x}u), h=__uint_as_float(0x{hi:08x}u); x=x<l?l:(x>h?h:x); }}"
            )?,
        }
    }
    Ok(())
}

struct Program(sys::nvrtcProgram);
impl Drop for Program {
    fn drop(&mut self) {
        // Only this owner destroys the handle, before the borrowed source is released.
        let _ = unsafe { sys::nvrtcDestroyProgram(&mut self.0) };
    }
}

// cudarc resolves symbols lazily and panics if one is missing. Check only
// on a map miss so serving existing programs does not require libnvrtc.
fn require_nvrtc(present: bool) -> Result<()> {
    ensure!(present, "transform_logit requires NVRTC");
    unsafe {
        let lib = sys::culib();
        for name in [
            "nvrtcCreateProgram",
            "nvrtcCompileProgram",
            "nvrtcGetProgramLogSize",
            "nvrtcGetProgramLog",
            "nvrtcGetCUBINSize",
            "nvrtcGetCUBIN",
            "nvrtcDestroyProgram",
        ] {
            lib.get::<*const ()>(name.as_bytes())
                .with_context(|| format!("missing NVRTC symbol {name}"))?;
        }
    }
    Ok(())
}

fn cubin(source: &CStr, cc: u32) -> Result<Vec<u8>> {
    require_nvrtc(unsafe { sys::is_culib_present() })?;
    let program = Program(result::create_program(source, Some(c"map_logit.cu"))?);
    let target = format!("-arch=sm_{cc}");
    // SAFETY: program is live, source outlives it and the image is sized by NVRTC.
    unsafe {
        if let Err(error) =
            result::compile_program(program.0, &[target.as_str(), "--std=c++17", "--ftz=false"])
        {
            let log = result::get_program_log(program.0)?;
            let bytes: Vec<u8> = log
                .into_iter()
                .take_while(|v| *v != 0)
                .map(|v| v as u8)
                .collect();
            bail!(
                "NVRTC transform_logit failed for {target}: {error}: {}",
                String::from_utf8_lossy(&bytes)
            );
        }
        let mut size = 0;
        sys::nvrtcGetCUBINSize(program.0, &mut size).result()?;
        ensure!(size > 0, "NVRTC produced no cubin for {target}");
        let mut image = Vec::<u8>::new();
        image.try_reserve_exact(size)?;
        image.resize(size, 0);
        sys::nvrtcGetCUBIN(program.0, image.as_mut_ptr().cast()).result()?;
        Ok(image)
    }
}

/// Compile fixed runner templates only. Return image size and separate
/// compile/load intervals in microseconds, excluding function lookup.
pub(crate) fn compile_module(ctx: &Context, source: &CStr) -> Result<(Module, usize, u64, u64)> {
    let cc = ctx.device().sm()?.cc_num();
    let start = Instant::now();
    let image = cubin(source, cc)?;
    let compile_us = start.elapsed().as_micros() as u64;
    let load = Instant::now();
    let module = Module::from_cubin(ctx, &image)?;
    Ok((
        module,
        image.len(),
        compile_us,
        load.elapsed().as_micros() as u64,
    ))
}

pub(crate) struct LogitKernel {
    function: Function,
    pub bytes: usize,
    pub compile_us: u64,
    pub load_us: u64,
}

impl LogitKernel {
    pub fn compile(ctx: &Context, map: &LogitMap) -> Result<Self> {
        let (module, bytes, compile_us, load_us) = compile_module(ctx, &emit(map)?)?;
        Ok(Self {
            function: module.function("map_logit")?,
            bytes,
            compile_us,
            load_us,
        })
    }

    /// Caller supplies contiguous private FP32 scores on this stream, with
    /// capacity verified before projection. The runner owns them through replay.
    pub unsafe fn launch(
        &self,
        kernels: &Kernels,
        stream: &Stream,
        args: &mut LogitMapArgs,
    ) -> Result<()> {
        // Same block size as the sampling head and the GB10 tail fixture.
        const THREADS: u32 = 256;
        let n = u64::from(args.rows) * u64::from(args.vocab);
        let grid = n.div_ceil(u64::from(THREADS));
        ensure!(grid <= i32::MAX as u64, "transform_logit grid too large");
        let config = LaunchConfig::new([grid as u32, 1, 1], [THREADS, 1, 1], stream);
        unsafe { kernels.launch_function(&self.function, "map_logit", &config, args) }
    }
}

impl LogitMapArgs {
    pub fn checked(scores: u64, available: usize, rows: usize, vocab: usize) -> Result<Self> {
        let bytes = rows
            .checked_mul(vocab)
            .and_then(|n| n.checked_mul(size_of::<f32>()));
        ensure!(
            bytes.is_some_and(|n| n != 0 && n <= available),
            "logit projection exceeds scratch"
        );
        Ok(Self {
            scores,
            rows: rows.try_into()?,
            vocab: vocab.try_into()?,
        })
    }
}

#[cfg(test)]
mod tests;
