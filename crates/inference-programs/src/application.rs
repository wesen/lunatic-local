//! Finite, prefix-free byte languages. Only token edges are needed during generation.
use super::{Op, Program, Registry, Request, Session};
use anyhow::{Result, ensure};
use std::{
    collections::{BTreeMap, HashMap},
    sync::{
        Arc,
        atomic::{AtomicBool, Ordering},
    },
};

#[derive(Default)]
struct Node {
    bytes: BTreeMap<u8, usize>,
    edges: BTreeMap<u32, usize>,
    terminal: bool,
    distance: usize,
}

/// Index ordinary token bytes once. The caller excludes all stop and control IDs.
pub struct Vocabulary<'a> {
    ids: HashMap<&'a [u8], Vec<u32>>,
    longest: usize,
}

impl<'a> Vocabulary<'a> {
    pub fn new(tokens: impl Iterator<Item = (u32, &'a [u8])>) -> Self {
        let mut ids = HashMap::<_, Vec<_>>::new();
        let mut longest = 0;
        for (id, bytes) in tokens {
            if !bytes.is_empty() {
                longest = longest.max(bytes.len());
                ids.entry(bytes).or_default().push(id);
            }
        }
        Self { ids, longest }
    }
}

pub struct Profile {
    pub revision: u64,
    nodes: Vec<Node>,
    sampler: Option<Arc<Program>>,
}

impl Profile {
    /// Work is charged per byte hashed and edge inserted across the operator's catalog.
    pub fn compile(
        vocab: &Vocabulary<'_>,
        words: &[String],
        delimiters: Option<(u32, u32)>,
        revision: u64,
        sampler: Option<&[u8]>,
        work: &mut usize,
    ) -> Result<Arc<Self>> {
        let mut nodes = vec![Node::default()];
        if let Some((open, _)) = delimiters {
            nodes[0].edges.insert(open, 1);
            nodes.push(Node::default());
        }
        for word in words {
            ensure!(!word.is_empty(), "empty profile output");
            let mut path = vec![usize::from(delimiters.is_some())];
            for &b in word.as_bytes() {
                let current = *path.last().unwrap();
                ensure!(
                    !nodes[current].terminal,
                    "profile outputs must be prefix free"
                );
                let next = nodes.len();
                let child = *nodes[current].bytes.entry(b).or_insert(next);
                if child == next {
                    nodes.push(Node::default());
                }
                path.push(child);
            }
            let end = *path.last().unwrap();
            ensure!(
                nodes[end].bytes.is_empty(),
                "profile outputs must be prefix free"
            );
            if let Some((_, close)) = delimiters {
                let terminal = nodes.len();
                nodes[end].edges.insert(close, terminal);
                nodes.push(Node {
                    terminal: true,
                    ..Default::default()
                });
            } else {
                nodes[end].terminal = true;
            }
            let bytes = word.as_bytes();
            for i in 0..bytes.len() {
                for j in i + 1..=bytes.len().min(i + vocab.longest) {
                    let ids = vocab.ids.get(&bytes[i..j]);
                    let cost = (j - i) + ids.map_or(0, Vec::len);
                    ensure!(*work >= cost, "profile compilation budget exceeded");
                    *work -= cost;
                    if let Some(ids) = ids {
                        for &id in ids {
                            nodes[path[i]].edges.insert(id, path[j]);
                        }
                    }
                }
            }
        }
        // Every edge points to a later node, even when it skips several bytes.
        for i in (0..nodes.len()).rev() {
            nodes[i].bytes.clear();
            if !nodes[i].terminal {
                nodes[i].distance = nodes[i]
                    .edges
                    .values()
                    .map(|&j| nodes[j].distance.saturating_add(1))
                    .min()
                    .unwrap_or(usize::MAX);
            }
        }
        ensure!(
            nodes[0].distance < usize::MAX,
            "no tokenizable profile output"
        );
        let sampler = if let Some(bytes) = sampler {
            let registry = Registry::default();
            registry.attach("profile", bytes, None)?;
            let (program, _) = registry.snapshot().0.pop().unwrap();
            ensure!(
                program.handlers.len() == 1
                    && program.handlers[0].hook == "before_sample"
                    && !program.handlers[0]
                        .code
                        .iter()
                        .any(|i| matches!(&i.op,Op::Edit(op,..) if op=="mask")),
                "profile requires one before_sample program without masks"
            );
            Some(program)
        } else {
            None
        };
        Ok(Arc::new(Self {
            revision,
            nodes,
            sampler,
        }))
    }

    pub fn queue(self: &Arc<Self>, prompt: usize, limit: usize, temp: f32) -> Result<Request> {
        let mut session = Session::begin();
        ensure!(
            !session.wants("before_sample"),
            "sampling selector already bound"
        );
        ensure!(
            self.nodes[0].distance <= limit,
            "profile cannot finish within output budget"
        );
        if let Some(program) = &self.sampler {
            ensure!(session.0.len() < super::MAX_PROGRAMS, "attachment budget exceeded");
            session.0.push((program.clone(), Arc::default()));
        }
        session.2 = Some(Cursor {
            profile: self.clone(),
            node: 0,
            left: limit,
            completion: Completion::default(),
        });
        Ok(Request::bound(session, prompt, limit, temp))
    }
}

#[derive(Default, Clone)]
pub struct Completion {
    accepted: Arc<AtomicBool>,
    complete: Arc<AtomicBool>,
}
impl Completion {
    pub fn complete(&self) -> bool {
        self.complete.load(Ordering::Acquire)
    }
}

impl Request {
    pub fn completion(&self) -> Option<Completion> {
        self.session.2.as_ref().map(|c| c.completion.clone())
    }
}

#[derive(Clone)]
pub struct Cursor {
    profile: Arc<Profile>,
    node: usize,
    left: usize,
    completion: Completion,
}

impl Cursor {
    pub(super) fn finish(&self, success: bool) {
        self.completion.complete.store(
            success && self.completion.accepted.load(Ordering::Acquire),
            Ordering::Release,
        );
    }

    fn next(&self, node: usize, id: u32, left: usize) -> Option<usize> {
        self.profile.nodes[node]
            .edges
            .get(&id)
            .copied()
            .filter(|&next| self.profile.nodes[next].distance < left)
    }

    /// Immutable device input. One [start,end) pair per node, then sorted
    /// [token, minimum remaining draws after that token] pairs. The host keeps
    /// ownership of transitions so dynamic edits never see an impossible row.
    pub fn mask_table(&self, vocab: usize) -> Result<Vec<[u32; 2]>> {
        let nodes = &self.profile.nodes;
        let mut table = vec![[0, 0]; nodes.len()];
        for (i, node) in nodes.iter().enumerate() {
            let start = table.len().try_into()?;
            for (&id, &next) in &node.edges {
                ensure!((id as usize) < vocab, "profile token outside model vocabulary");
                let distance = nodes[next].distance;
                if distance != usize::MAX {
                    table.push([id, distance.try_into()?]);
                }
            }
            table[i] = [start, table.len().try_into()?];
        }
        Ok(table)
    }

    /// Row zero predicts after the last committed token. Later rows assume the
    /// preceding proposals were accepted. A dead suffix cannot be delivered.
    fn walk(&self, previous: &[u32], mut visit: impl FnMut(usize, usize, usize) -> Result<()>) -> Result<usize> {
        let mut node = self.node;
        for i in 0..previous.len() {
            if i >= self.left {
                return Ok(i);
            }
            if i > 0 {
                let Some(next) = self.next(node, previous[i], self.left - i + 1) else {
                    return Ok(i);
                };
                node = next;
            }
            let state = &self.profile.nodes[node];
            if state.terminal {
                return Ok(i);
            }
            visit(i, node, self.left - i)?;
        }
        Ok(previous.len())
    }

    /// Follow only the tentative prefix, sharing early termination with project().
    pub fn mask_rows(&self, previous: &[u32], rows: &mut [[u32; 2]]) -> Result<usize> {
        ensure!(rows.len() >= previous.len(), "short grammar row buffer");
        rows.fill([0; 2]);
        self.walk(previous, |i, node, budget| {
            rows[i] = [node.try_into()?, budget.try_into()?];
            Ok(())
        })
    }

    pub fn project(&self, previous: &[u32], vocab: usize, masks: &mut [u32]) -> Result<usize> {
        let stride = vocab.div_ceil(32);
        ensure!(
            stride > 0 && masks.len() == stride * previous.len(),
            "wrong grammar mask shape"
        );
        masks.fill(0);
        self.walk(previous, |i, node, left| {
            let row = &mut masks[i * stride..][..stride];
            let state = &self.profile.nodes[node];
            for (&id, &next) in &state.edges {
                if self.profile.nodes[next].distance < left {
                    ensure!(
                        (id as usize) < vocab,
                        "profile token outside model vocabulary"
                    );
                    row[id as usize / 32] |= 1 << (id % 32);
                }
            }
            ensure!(row.iter().any(|&word| word != 0), "empty allowed set");
            Ok(())
        })
    }
}

impl Session {
    pub fn cursor(&self) -> Option<&Cursor> {
        self.2.as_ref()
    }

    pub fn deliver(&mut self, id: u32, sink: &mut dyn FnMut(u32) -> bool) -> Result<bool> {
        let Some(c) = &mut self.2 else {
            return Ok(sink(id));
        };
        let next = c
            .next(c.node, id, c.left)
            .ok_or_else(|| anyhow::anyhow!("sample outside profile"))?;
        if !sink(id) {
            return Ok(false);
        }
        c.node = next;
        c.left -= 1;
        let accepted = c.profile.nodes[next].terminal;
        if accepted {
            c.completion.accepted.store(true, Ordering::Release);
        }
        Ok(!accepted)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    const TOKENS: [&str; 6] = [r#"{"ok":"#, "tr", "ue}", "false}", "X", "true}"];
    fn vocabulary() -> Vocabulary<'static> {
        Vocabulary::new(
            TOKENS
                .iter()
                .enumerate()
                .map(|(i, s)| (i as u32, s.as_bytes())),
        )
    }

    fn fixture() -> Arc<Profile> {
        let mut work = usize::MAX;
        Profile::compile(
            &vocabulary(),
            &[r#"{"ok":true}"#.into(), r#"{"ok":false}"#.into()],
            None,
            9,
            None,
            &mut work,
        )
        .unwrap()
    }

    #[test]
    fn rejects_unsafe_or_ambiguous_registration() {
        let vocab = vocabulary();
        let compile = |words: &[String], program: Option<&[u8]>, mut work| {
            Profile::compile(&vocab, words, None, 1, program, &mut work)
        };
        let words = ["true}".into()];
        assert!(compile(&words, None, 0).is_err());
        for pair in [["tr", "true}"], ["true}", "tr"]] {
            assert!(compile(&pair.map(String::from), None, usize::MAX).is_err());
        }
        let program = |edit| {
            serde_json::to_vec(&serde_json::json!({
                "version":1, "hook":"before_sample", "code":[
                    {"line":1, "op":{"const":[0,0]}},
                    {"line":1, "op":{"edit":[edit,0,0]}}
                ]
            }))
            .unwrap()
        };
        assert!(compile(&words, Some(&program("mask")), usize::MAX).is_err());
        let greedy = program("temperature");
        let profile = compile(&words, Some(&greedy), usize::MAX).unwrap();
        let mut queued = profile.queue(1, 1, 1.).unwrap();
        let plan = queued
            .programs()
            .sample_plan(0, 0, [1., 1., 0., 0.], 6)
            .unwrap();
        assert_eq!(plan.params[0], 0.);
        let global = Registry::default();
        global.attach("global", &greedy, None).unwrap();
        let other = Request::bound(global.snapshot(), 1, 1, 0.);
        let _binding = other.enter();
        assert!(profile.queue(1, 1, 1.).is_err());
    }

    #[test]
    fn trial_masks_match_serial_delivery_for_every_draft_pair() {
        let profile = fixture();
        for budget in 2..=3 {
            for a in 0..TOKENS.len() as u32 {
                for b in 0..TOKENS.len() as u32 {
                    let previous = [99, a, b];
                    let mut request = profile.queue(2, budget, 0.).unwrap();
                    let session = request.programs();
                    let mut masks = [0; 3];
                    let live = session
                        .cursor()
                        .unwrap()
                        .project(&previous, 6, &mut masks)
                        .unwrap();
                    let cursor = session.cursor().unwrap();
                    let table = cursor.mask_table(6).unwrap();
                    let mut args = [[u32::MAX; 2]; 3];
                    assert_eq!(cursor.mask_rows(&previous, &mut args).unwrap(), live);
                    for (i, [node, remaining]) in args.into_iter().enumerate() {
                        let [a, b] = table[node as usize];
                        let mut bits = 0;
                        for &[id, cost] in &table[a as usize..b as usize] {
                            if cost < remaining {
                                bits |= 1 << id;
                            }
                        }
                        assert_eq!(bits, masks[i]);
                    }
                    let mut rows = 0;
                    for (i, &id) in previous.iter().enumerate() {
                        if i > 0 && !session.deliver(id, &mut |_| true).unwrap_or(false) {
                            break;
                        }
                        let mut serial = [0];
                        session
                            .cursor()
                            .unwrap()
                            .project(&[id], 6, &mut serial)
                            .unwrap();
                        assert_eq!(masks[i], serial[0]);
                        rows += 1;
                    }
                    assert_eq!(rows, live);
                    assert!(masks[live..].iter().all(|&word| word == 0));
                }
            }
        }
    }
    #[test]
    fn budget_trials_and_commits() {
        let profile = fixture();
        assert!(profile.queue(2, 1, 0.).is_err());
        let mut request = profile.queue(2, 3, 0.).unwrap();
        let _binding = request.enter();
        let mut session = Session::begin();
        let mut masks = [0; 4];
        assert_eq!(
            session
                .cursor()
                .unwrap()
                .project(&[99, 0, 1, 4], 6, &mut masks)
                .unwrap(),
            3
        );
        assert_eq!(masks, [1, 42, 4, 0]);
        assert!(session.deliver(0, &mut |_| true).unwrap());
        assert_eq!(
            session
                .cursor()
                .unwrap()
                .project(&[0, 4, 3, 2], 6, &mut masks)
                .unwrap(),
            1
        );
        assert!(session.deliver(4, &mut |_| true).is_err());
        assert!(!session.deliver(5, &mut |_| true).unwrap());
        request.finish(2, false, false);
        assert!(request.completion().unwrap().complete());
    }

    #[test]
    fn cancelled_delivery_and_short_budget() {
        let mut req = fixture().queue(2, 2, 0.).unwrap();
        let session = req.programs();
        assert!(session.deliver(0, &mut |_| true).unwrap());
        let mut masks = [0];
        session
            .cursor()
            .unwrap()
            .project(&[0], 6, &mut masks)
            .unwrap();
        assert_eq!(masks, [40]);
        assert!(!session.deliver(3, &mut |_| false).unwrap());
        assert_eq!(session.cursor().unwrap().left, 1);
        req.finish(1, true, false);
        assert!(!req.completion().unwrap().complete());
    }
}
