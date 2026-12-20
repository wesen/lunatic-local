//! Host FP32 target for the verified before_sample hook.
use crate::sample::{Rng, SampleCfg, argmax, draw_from_probs, target_distribution};
use inference_programs::SamplePlan;

pub fn distribution(logits: &[f32], plan: &SamplePlan) -> anyhow::Result<(Vec<u32>, Vec<f32>)> {
    let mut scores = logits.to_vec();
    for &(id, delta) in &plan.edits {
        *scores
            .get_mut(id as usize)
            .ok_or_else(|| anyhow::anyhow!("invalid token ID"))? += delta;
    }
    anyhow::ensure!(scores.iter().any(|x| x.is_finite()), "empty allowed set");
    let [temp, top_p, min_p, k] = plan.params;
    if temp == 0. {
        return Ok((vec![argmax(&scores)], vec![1.]));
    }
    let cfg = SampleCfg {
        temp,
        top_p,
        min_p,
        top_k: k as u32,
    };
    let (ids, mut probs) = target_distribution(&scores, &cfg);
    if plan.square {
        let sum: f64 = probs.iter().map(|&p| f64::from(p).powi(2)).sum();
        for p in &mut probs {
            *p = (f64::from(*p).powi(2) / sum) as f32;
        }
    }
    Ok((ids, probs))
}

pub fn draw(logits: &[f32], plan: &SamplePlan, rng: &mut Rng) -> anyhow::Result<u32> {
    let (ids, p) = distribution(logits, plan)?;
    Ok(if plan.params[0] == 0. {
        ids[0]
    } else {
        draw_from_probs(&ids, &p, rng)
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn mass_and_exclusions() {
        let mut rule = SamplePlan {
            params: [1., 1., 0., 2.],
            square: true,
            edits: vec![],
        };
        let (ids, p) = distribution(&[3f32.ln(), 0.], &rule).unwrap();
        assert_eq!(ids, [0, 1]);
        assert!((p[0] - 0.9).abs() <= f32::EPSILON);
        rule.edits.push((0, f32::NEG_INFINITY));
        assert_eq!(
            distribution(&[10., 0.], &rule).unwrap(),
            (vec![1], vec![1.])
        );
        rule.params[0] = 0.;
        assert_eq!(draw(&[10., 0.], &rule, &mut Rng::new(42)).unwrap(), 1);
        rule.edits.push((1, f32::NEG_INFINITY));
        assert!(distribution(&[10., 0.], &rule).is_err());
    }
    #[test]
    fn fixed_candidate_uses_same_draw_and_next_seed() {
        use crate::sample::{accept_or_resample_f32, sample};
        let cfg = SampleCfg {
            temp: 1.,
            top_k: 3,
            top_p: 1.,
            min_p: 0.5,
        };
        let (mut a, mut b) = (Rng::new(42), Rng::new(42));
        for draft in [2, 1, 0, 1, 2] {
            let logits = [0., 0., -1.];
            let id = sample(&logits, &cfg, &mut a);
            assert_ne!(id, 2);
            assert_eq!(
                accept_or_resample_f32(&logits, draft, &cfg, &mut b),
                (id == draft, id)
            );
        }
        assert_eq!(a.next_f64(), b.next_f64());
    }
}
