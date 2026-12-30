# Assessment 1: where you stand

Fifteen questions on harness engineering as it is at the end of 2026: five on fundamentals, five on the tools, five architect scenarios. Take about 45 minutes. Answer from what you know, without looking things up; a short, reasoned answer is worth more than a long one. Where a question offers options, pick one and say in a sentence why the others are worse.

The key is in `01-baseline-key.md`. Read it after you have answered.

These questions were written for this repository. They are not taken from any exam.

## A. Fundamentals

**1. Stop reasons.** Your agent loop receives a response whose `stop_reason` is `max_tokens`. Its content includes a `tool_use` block that looks complete. What should the harness do with that tool call, and why?

**2. History.** To save tokens, your harness removes the contents of old tool results from earlier turns before each request. After you switch to Claude Sonnet 5.6, requests start to fail with HTTP 400. What is the cause? Name two ways to keep context small that do not have this problem.

**3. Where a rule belongs.** An agent must never change files under `migrations/`. Which is the most reliable way to guarantee it?

- A. A rule in the system prompt, in capital letters.
- B. A check that runs before every tool call and refuses a write to that path.
- C. A skill that explains how the team handles migrations.
- D. An instruction to ask for confirmation before editing those files.

**4. Reading a measurement.** In this repository, the harness tree adds between 1,400 and 1,900 input tokens to every request, and all five stock harnesses passed every benchmark task without it. What does that tell you about the tree and about the benchmark, and what would you do next?

**5. Prompt caching.** The SDK harness puts the project's path into the first user message and not into the system prompt. Why? Name two things that silently destroy cache hits, and say how you would notice.

## B. The tools

**6. Instruction files.** A repository has an `AGENTS.md`. Someone adds a `CLAUDE.md` containing the single line `@AGENTS.md`, "so that both tools are covered". What happens in Claude Code, and what happens in GitHub Copilot CLI?

**7. Headless runs.** A CI job runs `claude "Review this pull request for security problems"` and hangs until the job times out. What is wrong? Which options would you add to bound how long the run takes and what it costs?

**8. Measuring a harness.** Name three ways a benchmark of command-line agents can silently measure something other than what you think it measures. Use examples from this repository or your own experience.

**9. Skills.** Which part of a skill is in the model's context all the time, and which part only sometimes? What decides whether a skill gets used? Where do Claude Code, Copilot, Goose and OpenCode look for skills in a repository?

**10. Harness².** Name the eight components Harness² can edit. How many task runs and how many improver sessions does one task need at scale k=1? Why is "Harness² adopted a new harness at k=1" weak evidence that the new harness is better?

## C. Architect scenarios

**11. Residency.** A German insurer requires that prompts are processed only inside the EU. The team wants Claude Sonnet 5.6 on Amazon Bedrock in eu-central-1. What do you tell them?

- A. Use `eu.anthropic.claude-sonnet-5-6`.
- B. Use `global.anthropic.claude-sonnet-5-6`; it behaves the same from Frankfurt.
- C. Sonnet 5.6 has no EU profile on Bedrock. Choose a model that has one, or get an explicit decision that global routing is acceptable.
- D. Use the plain model ID in eu-central-1; Bedrock keeps it in the Region.

**12. Choosing a surface.** A bank requires that all model inputs stay inside its existing cloud provider's boundary. It also wants new Claude features on the day they ship, and it would like Anthropic to host the agent loop. All three cannot be had together. Which requirement decides the design, what do you recommend, and what does the bank give up?

**13. Is it better?** You change the system prompt. Your benchmark of seven tasks, one run each, goes from 6 of 7 to 7 of 7. Is the change an improvement? What would you need before saying so?

**14. Approval gates.** An agent that updates customer records asks a person for approval before every tool call. Work now waits for hours. Where do approval gates belong, and what protects the steps that no longer have one?

**15. Exam guide and product.** The Foundations exam guide describes forcing a specific tool with `tool_choice: {"type": "tool", "name": "extract_metadata"}`. What happens if you send that to Claude Sonnet 5.6? What do you use instead, and which of the two do you answer with in the exam?
