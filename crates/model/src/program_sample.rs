//! Host FP32 target for the verified before_sample hook.
use crate::sample::{Rng, SampleCfg, argmax, draw_from_probs, target_distribution};
use inference_programs::SamplePlan;

pub fn distribution(logits: &[f32], plan: &SamplePlan, allowed: Option<&[u32]>) -> anyhow::Result<(Vec<u32>, Vec<f32>)> {
    let mut scores = logits.to_vec();
    for &(id, delta) in &plan.edits {
        *scores
            .get_mut(id as usize)
            .ok_or_else(|| anyhow::anyhow!("invalid token ID"))? += delta;
    }
    if let Some(words) = allowed {
        anyhow::ensure!(words.len() == scores.len().div_ceil(32), "wrong grammar mask shape");
        for (i, score) in scores.iter_mut().enumerate() {
            if !score.is_finite() || words[i / 32] & (1 << (i % 32)) == 0 {
                *score = f32::NEG_INFINITY;
            }
        }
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

pub fn draw(logits: &[f32], plan: &SamplePlan, allowed: Option<&[u32]>, rng: &mut Rng) -> anyhow::Result<u32> {
    let (ids, p) = distribution(logits, plan, allowed)?;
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
    fn legal_support_precedes_greedy_shortlist_and_sampling() {
        let mut logits = [0.; 33];
        logits[32] = 1.;
        let mut plan = SamplePlan { params: [1., 1., 0., 1.], square: true, edits: vec![(0,100.)] };
        for temperature in [0., 1.] {
            plan.params[0] = temperature;
            assert_eq!(draw(&logits, &plan, Some(&[2,1]), &mut Rng::new(42)).unwrap(), 32);
            assert!(distribution(&logits,&plan,Some(&[0,0])).is_err());
        }
        plan.params[3] = 2.;
        logits[1] = 1.;
        assert_eq!(distribution(&logits,&plan,Some(&[2,1])).unwrap(), (vec![1,32], vec![0.5,0.5]));
    }
    #[test]
    fn mass_and_exclusions() {
        let mut rule = SamplePlan {
            params: [1., 1., 0., 2.],
            square: true,
            edits: vec![],
        };
        let (ids, p) = distribution(&[3f32.ln(), 0.], &rule, None).unwrap();
        assert_eq!(ids, [0, 1]);
        assert!((p[0] - 0.9).abs() <= f32::EPSILON);
        rule.edits.push((0, f32::NEG_INFINITY));
        assert_eq!(
            distribution(&[10., 0.], &rule, None).unwrap(),
            (vec![1], vec![1.])
        );
        rule.params[0] = 0.;
        assert_eq!(draw(&[10., 0.], &rule, None, &mut Rng::new(42)).unwrap(), 1);
        rule.edits.push((1, f32::NEG_INFINITY));
        assert!(distribution(&[10., 0.], &rule, None).is_err());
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
