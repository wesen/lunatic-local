//! Trusted sampler wrappers. Only integer literals originate in a checked plan.
use super::{compile_module, emit_ops};
use crate::{
    params::Ink2VocabRedArgs,
    runtime::{Context, Function, Kernels, LaunchConfig, Stream},
};
use anyhow::Result;
use inference_programs::{LogitMap, SamplePolicy};
use std::{ffi::CString, fmt::Write};

const PRELUDE: &str = concat!(
    include_str!("../../cu/sample_nvrtc.cuh"),
    include_str!("../../cu/sample_primitives.cuh"),
    include_str!("../../cu/sample_args.cuh"),
    include_str!("../../cu/sample_rows.cuh"),
    "static_assert(sizeof(Ink2VocabRedArgs)==80);\nstruct Policy : PackedSample {\n"
);

fn emit(map: Option<&LogitMap>, policy: &SamplePolicy) -> Result<CString> {
    let mut src = PRELUDE.to_owned();
    if let Some(map) = map {
        src.push_str("static constexpr bool mapped = true;\nLF_DEV float map(float x) {\n");
        emit_ops(&mut src, map)?;
        src.push_str("return x; }\n");
    }
    if let SamplePolicy::Fixed {
        params,
        edits,
        square,
    } = policy
    {
        src.push_str("LF_DEV void edit(float* scores, const float*, int V) {\n");
        for (id, bits) in edits {
            writeln!(
                src,
                "if ({id}u < (unsigned)V) scores[{id}u] += __uint_as_float(0x{bits:08x}u);"
            )?;
        }
        src.push_str("}\nLF_DEV float param(const float* plan, int i) { switch(i) {\n");
        for (i, value) in params.iter().enumerate() {
            if let Some(bits) = value {
                writeln!(src, "case {i}: return __uint_as_float(0x{bits:08x}u);")?;
            }
        }
        writeln!(
            src,
            "case 4: return {}.f; default: return plan[i]; }} }}",
            u8::from(*square)
        )?;
    }
    src.push_str(
        "};\nLF_KERNEL(policy_sample, Ink2VocabRedArgs) { sample_rows_f32<true, Policy>(a); }\n",
    );
    Ok(CString::new(src)?)
}

pub(crate) struct Sampler {
    function: Function,
    pub bytes: usize,
    pub compile_us: u64,
    pub load_us: u64,
}

impl Sampler {
    pub fn compile(ctx: &Context, map: Option<&LogitMap>, policy: &SamplePolicy) -> Result<Self> {
        let (module, bytes, compile_us, load_us) = compile_module(ctx, &emit(map, policy)?)?;
        Ok(Self {
            function: module.function("policy_sample")?,
            bytes,
            compile_us,
            load_us,
        })
    }

    /// Same checked row capacities, ownership and grid as q4_program_sample.
    pub unsafe fn launch(
        &self,
        kernels: &Kernels,
        stream: &Stream,
        args: &mut Ink2VocabRedArgs,
    ) -> Result<()> {
        let config = LaunchConfig::new([args.rows as u32, 1, 1], [256, 1, 1], stream);
        unsafe { kernels.launch_function(&self.function, "policy_sample", &config, args) }
    }
}
