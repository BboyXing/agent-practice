# Agent Teaching Rules

These rules apply to every agent that teaches or continues this learning repo.

## Teaching loop

- Each knowledge unit follows: concept → concrete example or diagram → user practice → verification.
- After the learner answers a question: first correct the wrong parts, then give the complete correct answer. Do not skip or bury the correction.
- Do not mark a section complete unless `docs/coverage.md` has `[x]` for it.
- After each session or day, update all three trackers together — `PROGRESS.md`, `docs/coverage.md`, `LEARNER_STATE.md` — and commit. Do not leave any of the three stale.

## Presentation selection

- Simple concept: one definition, one mapping, or a 1–2 step flow. Use plain text plus one small Mermaid diagram or a real code snippet.
- Code behavior: quote real code from this repo with a path and line number. Add the test or command that proves it.
- Complex explanation: 3+ interacting components, request/response path, state machine, lifecycle, comparison across 3+ dimensions, or a diagnosis with several causes. Use the `answer-me-with-html` skill to render one visual page under `lessons/`.
- Trivial answer, pure command output, or a user request for plain text: do not add a diagram.
- A diagram must clarify a relationship. Do not add decoration.

## HTML explainer rules

- Read the `answer-me-with-html` `SKILL.md` completely before using it.
- Save pages under `lessons/` with a numbered topic name.
- Commit each page so a later agent can reuse it.
- Link the page in the reply.
- Do not use HTML for every explanation.

## Reference choices

- Tool Call is a candidate action: a short Mermaid diagram plus the real `ToolCall`/`Runtime` code.
- Chat Completions vs Responses plus Adapter: the HTML page `lessons/01_model_adapter.html`.
- Permission denial and retry policy: a small table plus the relevant pytest that asserts zero handler calls.
- Streaming / SSE 事件与断线续传约定：以 `docs/streaming_conventions.md` 为准。
