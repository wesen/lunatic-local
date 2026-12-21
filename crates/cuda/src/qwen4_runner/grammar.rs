//! Render the vocabulary-wide mask outside capture. The cursor and its
//! dynamic row inputs belong to the caller, and only delivery commits them.
use super::*;
use inference_programs::application::Cursor;

#[repr(C)]
#[derive(Clone, Copy, Default)]
struct MaskArgs {
    table: u64,
    masks: u64,
    rows: [[u32; 2]; MAX_VERIFY_W],
    words: u32,
    reserved: u32,
}
const _: () = assert!(size_of::<MaskArgs>() == 280);
// SAFETY: Q4MaskArgs is a pair of pointers, 32 uint2 rows and two unsigneds.
unsafe impl KernelArgs for MaskArgs {}

pub(super) fn upload(ctx: &Context, cursor: &Cursor, vocab: usize) -> Result<DeviceBuffer> {
    let table = cursor.mask_table(vocab)?;
    let bytes = bytemuck::cast_slice(&table);
    let buffer = DeviceBuffer::alloc(ctx, bytes.len())?;
    buffer.write(0, bytes)?;
    Ok(buffer)
}

pub(super) fn project(
    kernels: &Kernels,
    stream: &Stream,
    cursor: &Cursor,
    table: &DeviceBuffer,
    previous: &[u32],
    masks: u64,
    words: usize,
) -> Result<usize> {
    let mut args = MaskArgs {
        table: table.ptr(),
        masks,
        words: words.try_into()?,
        ..Default::default()
    };
    let live = cursor.mask_rows(previous, &mut args.rows)?;
    ensure!(live > 0, "sampling after profile completion");
    // Match the sampler CTA. All words are covered by the strided clear.
    let launch = LaunchConfig::new([previous.len().try_into()?, 1, 1], [256, 1, 1], stream);
    unsafe { kernels.launch("q4_grammar_mask", &launch, &mut args)? };
    Ok(live)
}
