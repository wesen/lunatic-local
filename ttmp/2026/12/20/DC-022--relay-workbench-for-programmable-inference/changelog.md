# Changelog

## 2026-12-20

- Initial workspace created

- Design at `64fd0d0` — I followed Relay's chat reducer and Lunatic's Qwen4 stream to identify what the workbench can reuse. I opened DC-022, wrote the implementation guide and delivered it before starting the feature.

- `8428eb6` — The first Spark run returned a prose refusal. I made the coding role and available tools explicit in the system prompt. The model proposed a structured read and explained the subtraction bug after receiving its result.

- `ba9e5cc` — I implemented a Node service and brought over the relevant Relay reducer, line comparison and widget modules. A local API request against the Spark read the fixture, ran two deliberately failing tests inside the sandbox and explained the bug.

- `f596a06` — I built the React application around the Relay reducer and its original six widgets. The same stats renderer can now receive arguments supplied by the model or fields computed from program records.

- `f596a06` — The final Chromium run held ~Trace@48~ for four model calls while the watched file advanced to ~Trace@51~. The next chat used the new version. Regenerating it with ~TraceFour@52~ changed the observed widths.

## 2026-12-20

Ticket closed

- Published the technical project report in go-go-parc commit `a908b11`.
