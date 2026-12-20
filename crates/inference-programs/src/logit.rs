//! A device map is a closed chain, with an implicit input and output.
//! Equality includes the f32 operand bits, but excludes diagnostic locations.
use super::{Instruction, Op};
use anyhow::{Result, bail, ensure};
use std::sync::Arc;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum LogitOp {
    Multiply(u32),
    Clamp(u32, u32),
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct LogitMap(Arc<[LogitOp]>);

impl LogitMap {
    pub fn operations(&self) -> &[LogitOp] {
        &self.0
    }

    pub(super) fn check(code: &[Instruction]) -> Result<Self> {
        let mut ops = Vec::with_capacity(code.len());
        for instruction in code {
            let line = instruction.line;
            ops.push(match instruction.op {
                Op::MulBits(bits) => {
                    ensure!(
                        f32::from_bits(bits).abs() <= 1.0,
                        "line {line}: multiplier must be finite with magnitude at most one"
                    );
                    LogitOp::Multiply(bits)
                }
                Op::ClampBits(lo, hi) => {
                    let (l, h) = (f32::from_bits(lo), f32::from_bits(hi));
                    ensure!(
                        l.is_finite() && h.is_finite() && l <= h,
                        "line {line}: expected finite ordered clamp bounds"
                    );
                    LogitOp::Clamp(lo, hi)
                }
                _ => bail!("line {line}: expected multiply or clamp in transform_logit"),
            });
        }
        Ok(Self(ops.into()))
    }
}
