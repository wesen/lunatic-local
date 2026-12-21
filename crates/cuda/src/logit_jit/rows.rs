//! Trusted NVRTC source and bounded storage for a read-only score observer.
//! The only generated expressions come from checked scalar instructions and
//! bit patterns. Source names are deliberately absent from the CUDA program.
use super::{
    Context, Function, Kernels, LaunchConfig, LogitMapArgs, Stream, compile_module, emit_ops,
};
use crate::{
    host::MAX_VERIFY_W,
    params::RowArgs,
    runtime::{DeviceBuffer, HostMappedBuffer, copy_dtoh_raw_async, memset_zero_async},
};
use anyhow::{Result, ensure};
use inference_programs::{MAX_BUCKETS, RowPlan};
use std::{ffi::CString, fmt::Write};

// One block per projected row. Match the existing sampled head block size.
// Shared-memory merges halve the number of live partitions at every barrier.
const THREADS: u32 = 256;

const REDUCE: &str = r#"
using Word = unsigned long long;
struct Summary { double gap; unsigned first, second; };
struct Args {
    const float *scores;
    Summary *summaries;
    Word *state;
    Word *page;
    unsigned rows, vocab;
};
static_assert(sizeof(float*) == 8 && sizeof(unsigned) == 4 && sizeof(Word) == 8 &&
              sizeof(Summary) == 16 && alignof(Args) == 8 && sizeof(Args) == 40, "row ABI");

struct Candidate { float score; unsigned id; };
struct Pair { Candidate first, second; unsigned count; };

__device__ inline bool precedes(Candidate x, Candidate y) {
    return x.score > y.score || (x.score == y.score && x.id < y.id);
}
// Every inserted ID belongs to a disjoint partition. An invalid lane
// contributes no IDs, including when only two columns exist.
__device__ inline void insert(Pair &p, Candidate x) {
    if (!p.count || precedes(x, p.first)) {
        p.second = p.first;
        p.first = x;
    } else if (p.count == 1 || precedes(x, p.second)) {
        p.second = x;
    }
    if (p.count < 2) ++p.count;
}

extern "C" __global__ void reduce_rows(Args a) {
    const unsigned lane = threadIdx.x, row = blockIdx.x;
    const float *values = a.scores + (Word)row * a.vocab;
    Pair local = {};
    for (Word col = lane; col < a.vocab; col += blockDim.x) {
        float x = values[col];
#line 1 "read_only_map"
"#;

const MERGE: &str = r#"
        insert(local, {x, (unsigned)col});
    }
    __shared__ Pair partial[ROW_THREADS];
    partial[lane] = local;
    __syncthreads();
    for (unsigned step = blockDim.x / 2; step; step /= 2) {
        if (lane < step) {
            Pair right = partial[lane + step];
            if (right.count) insert(local, right.first);
            if (right.count == 2) insert(local, right.second);
            partial[lane] = local;
        }
        __syncthreads();
    }
    if (!lane) {
        const double gap = (double)local.first.score - (double)local.second.score;
        a.summaries[row] = {gap, local.first.id, local.second.id};
    }
}

__device__ inline void count(Word *state, unsigned cell) {
    if (state[cell] == ~0ULL) state[1] = 1;
    else ++state[cell];
}
"#;

fn emit(plan: &RowPlan) -> Result<CString> {
    let mut src = format!("#define ROW_THREADS {THREADS}\n{REDUCE}");
    emit_ops(&mut src, &plan.map)?;
    src.push_str(MERGE);
    if let Some(histogram) = &plan.histogram {
        src.push_str("__device__ __constant__ Word edges[] = {");
        for edge in &histogram.edges {
            write!(src, "0x{edge:016x}ULL,")?;
        }
        src.push_str("};\n");
    }
    src.push_str(
        r#"
extern "C" __global__ void fold_rows(Args a) {
    unsigned selected = 0;
    for (unsigned row = 0; row < a.rows; ++row) {
        const double gap = a.summaries[row].gap;
        count(a.state, 0);
"#,
    );
    if plan.histogram.is_some() {
        src.push_str(
            r#"
        unsigned low = 0, high = sizeof(edges) / sizeof(Word);
        while (low < high) {
            const unsigned mid = (high + low) / 2;
            if (gap < __longlong_as_double(edges[mid])) high = mid;
            else low = mid + 1;
        }
        count(a.state, 2 + low);
"#,
        );
    }
    if let Some(event) = &plan.event {
        writeln!(
            src,
            "        if (gap < __longlong_as_double(0x{:016x}ULL)) {{",
            event.threshold
        )?;
        src.push_str(
            r#"
            a.page[1 + selected * 2] = row;
            a.page[2 + selected * 2] = __double_as_longlong(gap);
            ++selected;
        }
"#,
        );
    }
    src.push_str("    }\n    a.page[0] = selected;\n}\n");
    Ok(CString::new(src)?)
}

pub(crate) struct RowKernel {
    reduce: Function,
    fold: Function,
    details: bool,
    pub bytes: usize,
    pub compile_us: u64,
    pub load_us: u64,
}

impl RowKernel {
    pub fn compile(ctx: &Context, plan: &RowPlan) -> Result<Self> {
        let (module, bytes, compile_us, load_us) = compile_module(ctx, &emit(plan)?)?;
        Ok(Self {
            reduce: module.function("reduce_rows")?,
            fold: module.function("fold_rows")?,
            details: plan.event.is_some(),
            bytes,
            compile_us,
            load_us,
        })
    }

    /// Caller supplies checked contiguous FP32 scores. All pointers must
    /// outlive the stream work and any graph created during capture.
    pub unsafe fn launch(
        &self,
        kernels: &Kernels,
        stream: &Stream,
        scores: LogitMapArgs,
        storage: &RowStorage,
    ) -> Result<()> {
        let LogitMapArgs {
            scores,
            rows,
            vocab,
        } = scores;
        ensure!(
            (1..=MAX_VERIFY_W).contains(&(rows as usize)) && vocab >= 2,
            "expected bounded rows with at least two scores"
        );
        let mut args = RowArgs {
            scores,
            rows,
            vocab,
            summaries: storage.summaries.ptr(),
            state: storage.state.ptr(),
            page: storage.page.ptr(),
        };
        // Only the fold writes request state. One thread orders all rows
        // after the stream dependency on the preceding reduction.
        let blocks = LaunchConfig::new([rows, 1, 1], [THREADS, 1, 1], stream);
        let serial = LaunchConfig::new([1, 1, 1], [1, 1, 1], stream);
        unsafe {
            kernels.launch_function(&self.reduce, "reduce_rows", &blocks, &mut args)?;
            kernels.launch_function(&self.fold, "fold_rows", &serial, &mut args)?;
            if self.details {
                copy_dtoh_raw_async(
                    storage.host.host_ptr(),
                    storage.page.ptr(),
                    page_bytes(rows as usize),
                    stream,
                )?;
            }
        }
        Ok(())
    }
}

// Header and at most one (row, gap) per input row. MAX_VERIFY_W bounds rows.
const fn page_bytes(rows: usize) -> usize {
    (1 + 2 * rows) * size_of::<u64>()
}

pub(crate) struct RowStorage {
    summaries: DeviceBuffer,
    state: DeviceBuffer,
    page: DeviceBuffer,
    host: HostMappedBuffer,
}

impl RowStorage {
    pub fn new(ctx: &Context) -> Result<Self> {
        Ok(Self {
            summaries: DeviceBuffer::alloc(ctx, MAX_VERIFY_W * size_of::<[u64; 2]>())?,
            // The row count is one of MAX_BUCKETS. Saturation uses one more word.
            state: DeviceBuffer::alloc(ctx, (MAX_BUCKETS + 1) * size_of::<u64>())?,
            page: DeviceBuffer::alloc(ctx, page_bytes(MAX_VERIFY_W))?,
            host: HostMappedBuffer::alloc_zeroed(ctx, page_bytes(MAX_VERIFY_W))?,
        })
    }

    pub fn clear(&self, stream: &Stream) -> Result<()> {
        memset_zero_async(self.state.ptr(), self.state.len(), stream)
    }

    // Called after the head fence, before any new producer may reuse the page.
    pub fn details(&self, rows: usize) -> Result<Vec<(u32, f64)>> {
        let page: &[u64] = bytemuck::cast_slice(self.host.host_slice());
        ensure!(
            rows <= MAX_VERIFY_W && page[0] <= rows as u64,
            "invalid logits page length"
        );
        Ok(page[1..]
            .chunks_exact(2)
            .take(page[0] as usize)
            .map(|r| (r[0] as u32, f64::from_bits(r[1])))
            .collect())
    }

    pub fn totals(&self, bins: usize) -> Result<Vec<u64>> {
        ensure!(bins < MAX_BUCKETS, "logits counter capacity exceeded");
        let mut state = vec![0u64; 2 + bins];
        self.state.read(0, bytemuck::cast_slice_mut(&mut state))?;
        Ok(state)
    }
}

#[cfg(test)]
mod tests;
