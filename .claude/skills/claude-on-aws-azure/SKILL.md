---
name: claude-on-aws-azure
description: Chooses and configures how to run Claude on AWS or Azure (Amazon Bedrock, Claude Platform on AWS, Microsoft Foundry) for an application or a coding harness, covering model IDs, credentials, EU data residency and features that are missing per platform. Use when a task involves Claude through AWS or Azure, a model ID with a prefix such as global.anthropic., or an error that appears on only one of these platforms.
---

# Claude on AWS and Azure

Checked against vendor documentation on 2026-12-30. Model IDs, regions and feature lists change often: before relying on one, confirm it on the vendor page listed in `references/platforms.md`.

## Pick the platform by who operates it

| Platform | Operated by | Choose it when |
|---|---|---|
| Claude Platform on AWS | Anthropic | You want the full Claude API (batches, files, server tools, skills) with AWS IAM and AWS Marketplace billing |
| Amazon Bedrock | AWS | You need AWS as the data processor, Bedrock Guardrails, or other Bedrock services around the model |
| Microsoft Foundry | Anthropic, on Azure or on Anthropic infrastructure (chosen per deployment) | You need Azure billing and Entra ID |

## What goes wrong first

1. **Model ID.** Bedrock takes an inference-profile ID: `global.anthropic.claude-sonnet-5-6` or `us.anthropic.claude-sonnet-5-6`. A bare `anthropic.claude-sonnet-5-6` fails with HTTP 400 in most Regions. Claude Platform on AWS takes `claude-sonnet-5-6`. On Foundry the string is your deployment's name, which defaults to the model ID.
2. **EU data residency.** Sonnet 5.6 has no `eu.` profile on Bedrock, so an EU Region reaches it only through `global.`. Foundry has no EU data zone for Claude; in Europe only `swedencentral` offers Global Standard. If processing must stay in the EU, use a model that has an `eu.` profile (Sonnet 5.5, Opus 5.5, Haiku 5.5) and say so, or get an explicit decision on global routing. Do not pick `global.` silently.
3. **Credentials are not portable.** A Claude Console API key works only on the Claude API. Bedrock uses IAM or Bedrock API keys, Claude Platform on AWS uses IAM (or keys created in the AWS console) plus a workspace ID, Foundry uses a Foundry key or an Entra ID token.
4. **Default models cost more than expected.** Claude Code on Bedrock defaults to an Opus model as primary. Pin the model before measuring or billing anything.

## Request rules for Sonnet 5.6 on every platform

Send no `temperature`, `top_p` or `top_k`. Do not force a tool with `tool_choice`. Thinking cannot be switched off; set `effort` instead. Never edit earlier turns of a conversation once thinking blocks have been sent back. One request shape that follows these rules works on all three platforms and on the Claude API.

## Features a harness may rely on that are missing

- **Bedrock:** Files API, Message Batches (use Bedrock batch inference through S3), server tools (web search, web fetch, code execution), Agent Skills over the API, the MCP connector, server-side refusal fallbacks, automatic prompt caching (place explicit `cache_control` breakpoints instead).
- **Foundry, hosted on Azure:** code execution, Agent Skills, Files API, programmatic tool calling, the newer web tools. The portal's default deployment is hosted on Azure; choosing hosted on Anthropic needs custom settings and can move data outside Azure.
- **Foundry, either hosting:** Message Batches, Models API, Managed Agents, server-side refusal fallbacks.

## Configure a harness

The exact variables for Claude Code, Goose, Copilot CLI, OpenCode and this repository's SDK harness are in `references/platforms.md`. Read it before writing configuration, and never put a credential into a file that is committed.
