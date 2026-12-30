# Claude on AWS and Azure

This page covers the routes to Claude on AWS (Claude Platform on AWS and Amazon Bedrock) and on Azure (Microsoft Foundry): model IDs and regions, the features each route lacks, data residency and retention, the agent runtimes (Amazon Bedrock AgentCore and Foundry agents), and what each route means for a harness. A harness is the program that runs the agent loop around a model: it sends requests, runs tools and feeds the results back.

Checked on 2026-12-30 against primary sources; a second pass re-opened the sources and its corrections are applied. This area changes weekly, so open the linked source before relying on a detail.

## In short

- **Three routes.** Claude Platform on AWS is Anthropic's own API reached through an AWS account. Amazon Bedrock is run by AWS. Microsoft Foundry lets each deployment be Hosted on Azure or Hosted on Anthropic. ([Anthropic: Claude Platform on AWS](https://platform.claude.com/docs/en/build-with-claude/claude-platform-on-aws), [Anthropic: Bedrock Mantle page](https://platform.claude.com/docs/en/build-with-claude/claude-in-amazon-bedrock), [Anthropic: Claude in Microsoft Foundry](https://platform.claude.com/docs/en/build-with-claude/claude-in-microsoft-foundry))
- **Keys and model names do not carry over.** A Claude Console key does not work on Claude Platform on AWS. Bedrock's `bedrock-runtime` endpoint takes an inference profile ID (a routing prefix plus the model ID) such as `global.anthropic.claude-sonnet-5-6`. Foundry takes your deployment name. ([Claude Platform on AWS](https://platform.claude.com/docs/en/build-with-claude/claude-platform-on-aws), [Anthropic: Bedrock runtime page](https://platform.claude.com/docs/en/build-with-claude/claude-on-amazon-bedrock-legacy), [Foundry](https://platform.claude.com/docs/en/build-with-claude/claude-in-microsoft-foundry))
- **Sonnet 5.6 rejects common harness settings on every route.** Under API version `2026-10-21` it returns HTTP 400 for any `temperature`, `top_p` or `top_k`, a forced tool, a prefilled assistant turn, disabled or budgeted thinking (the model's reasoning phase), and edits to earlier turns after thinking blocks are sent back. ([Anthropic: Sonnet 5.6 migration guide](https://platform.claude.com/docs/en/models/sonnet-5-6/migration-guide))
- **Sonnet 5.6 cannot be pinned to the EU.** Bedrock has no `eu.` profile for it, so EU Regions reach it only through the global profile. Foundry has no EU data zone and one European region, `swedencentral`. ([AWS: Sonnet 5.6 model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-5-6.html), [Microsoft: region availability](https://learn.microsoft.com/azure/foundry/foundry-models/concepts/models-from-partners#region-availability-by-deployment-type))
- **Feature gaps differ by route.** Bedrock has no Files API, no Message Batches API, no server-side web search, web fetch or code execution (server-side tools are tools the API runs itself), no Agent Skills and no MCP (Model Context Protocol) connector. A Foundry deployment made with default settings is Hosted on Azure when the model is offered there, and it rejects code execution, Agent Skills, the Files API and programmatic tool calling. Claude Platform on AWS is close to the first-party API. ([Bedrock runtime page](https://platform.claude.com/docs/en/build-with-claude/claude-on-amazon-bedrock-legacy), [Foundry](https://platform.claude.com/docs/en/build-with-claude/claude-in-microsoft-foundry), [Claude Platform on AWS](https://platform.claude.com/docs/en/build-with-claude/claude-platform-on-aws))
- **Retention depends on the model.** Opus 5.6 and the Fable models need 30-day retention on every platform unless the organization is approved for zero data retention (ZDR). Sonnet 5.6 and Haiku 5.5 do not. ([Anthropic: API and data retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention))
- **Prices.** Sonnet 5.6 lists at $2 input and $10 output per million tokens. Claude Platform on AWS and Foundry bill those rates. Bedrock geographic profiles (prefixes such as `us.`) cost 10 percent more than global ones, and no AWS-stated Bedrock price for Sonnet 5.6 was confirmed. Claude Code on Bedrock bills at the Opus rate unless you pin a primary model. ([Anthropic: pricing](https://platform.claude.com/docs/en/about-claude/pricing), [Bedrock runtime page](https://platform.claude.com/docs/en/build-with-claude/claude-on-amazon-bedrock-legacy), [Claude Code: Amazon Bedrock](https://code.claude.com/docs/en/amazon-bedrock))
- **Agent runtimes.** AgentCore Runtime runs your own container and loop. AgentCore harness is a managed loop that you configure. Foundry hosted agents run your code, and Microsoft lists the Claude Agent SDK as a supported harness. ([AWS: harness versus Runtime](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/harness-vs-runtime.html), [Microsoft: hosted agents](https://learn.microsoft.com/azure/foundry/agents/concepts/hosted-agents))

## Routes at a glance

| | Claude Platform on AWS | Amazon Bedrock | Microsoft Foundry |
|---|---|---|---|
| What it is | The first-party Claude API, operated by Anthropic and reached through an AWS account | Claude served by AWS on AWS-managed infrastructure | Claude deployed in a Foundry resource, with a hosting option chosen per deployment |
| Inference data processor | Anthropic | AWS. Anthropic staff have no access to the inference infrastructure | Anthropic, as an independent data processor, for both hosting options |
| Sign-in | AWS SigV4 request signing, or an API key created in the AWS Console | AWS SigV4, or a Bedrock API key | An API key, or a token from Microsoft Entra ID (Microsoft's identity service) |
| Billing | AWS Marketplace, in Claude Consumption Units (CCUs) | Sonnet 5.6 is billed through AWS Marketplace | Azure Marketplace, in CCUs |
| Rate limits | Managed by Anthropic, from a capacity pool separate from the first-party API and from Bedrock | Managed by AWS, as are quotas and model lifecycle dates | Default quotas are published by Microsoft |
| `model` value | A first-party ID such as `claude-sonnet-5-6` | An inference profile ID such as `global.anthropic.claude-sonnet-5-6` | Your deployment name; the default name equals the model ID |
| What a harness changes | Base URL, sign-in and one extra header | Model IDs, sign-in, how beta flags are sent, and every feature in the gap table | Base URL, sign-in and deployment names; features depend on the hosting option |
| Sources | [Anthropic](https://platform.claude.com/docs/en/build-with-claude/claude-platform-on-aws), [pricing](https://platform.claude.com/docs/en/about-claude/pricing) | [Anthropic: Mantle page](https://platform.claude.com/docs/en/build-with-claude/claude-in-amazon-bedrock), [Anthropic: runtime page](https://platform.claude.com/docs/en/build-with-claude/claude-on-amazon-bedrock-legacy), [AWS: API keys](https://docs.aws.amazon.com/bedrock/latest/userguide/api-keys.html), [AWS: model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-5-6.html) | [Anthropic](https://platform.claude.com/docs/en/build-with-claude/claude-in-microsoft-foundry), [Microsoft: data privacy](https://learn.microsoft.com/azure/foundry/responsible-ai/claude-models/data-privacy), [Microsoft: quotas](https://learn.microsoft.com/azure/foundry/foundry-models/concepts/claude-models-quotas-limits) |

## Models, IDs and versions

The current lineup is Claude Fable 5.2, Opus 5.6, Sonnet 5.6 and Haiku 5.5. The API IDs carry no date suffix. All four list a 1M-token context window and a 128K-token maximum output. The same IDs are the model IDs on Claude Platform on AWS and the default deployment names in Foundry ([Anthropic: models overview](https://platform.claude.com/docs/en/about-claude/models/overview)). For Bedrock, Anthropic's prefix list gives only `global` and `us` for Fable 5.2, Opus 5.6 and Sonnet 5.6, and all five prefixes (`global`, `us`, `eu`, `jp`, `au`) for Opus 5.5, Sonnet 5.5 and Haiku 5.5. AWS adds `in` for Sonnet 5.6 and GovCloud profiles for both 5.6 models. Anthropic notes that AWS adds prefixes over a model's life, so its list can differ from AWS's model cards. Sonnet 5.6 launched on Bedrock on 21 December 2026. ([Anthropic: Bedrock runtime page](https://platform.claude.com/docs/en/build-with-claude/claude-on-amazon-bedrock-legacy), [AWS: model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-5-6.html), [AWS: launch post](https://aws.amazon.com/blogs/machine-learning/introducing-claude-opus-5-6-and-claude-sonnet-5-6-on-aws/), [Anthropic: Foundry](https://platform.claude.com/docs/en/build-with-claude/claude-in-microsoft-foundry))

| Model | First-party ID | Bedrock base ID | Bedrock profile prefixes | Foundry hosting |
|---|---|---|---|---|
| Fable 5.2 | `claude-fable-5-2` | `anthropic.claude-fable-5-2` | `global`, `us` | Hosted on Anthropic only |
| Opus 5.6 | `claude-opus-5-6` | `anthropic.claude-opus-5-6` | `global`, `us`, AWS GovCloud (US) | Hosted on Anthropic only |
| Sonnet 5.6 | `claude-sonnet-5-6` | `anthropic.claude-sonnet-5-6` | `global`, `us`, `in`, AWS GovCloud (US) | Both options |
| Haiku 5.5 | `claude-haiku-5-5` | `anthropic.claude-haiku-5-5` | `global`, `us`, `eu`, `jp`, `au` | Both options |
| Sources | [Models overview](https://platform.claude.com/docs/en/about-claude/models/overview) | [Runtime page](https://platform.claude.com/docs/en/build-with-claude/claude-on-amazon-bedrock-legacy), [AWS model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-5-6.html) | [Runtime page](https://platform.claude.com/docs/en/build-with-claude/claude-on-amazon-bedrock-legacy), [AWS model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-5-6.html), [AWS launch post](https://aws.amazon.com/blogs/machine-learning/introducing-claude-opus-5-6-and-claude-sonnet-5-6-on-aws/) | [Foundry page](https://platform.claude.com/docs/en/build-with-claude/claude-in-microsoft-foundry) |

| Item | Version or date | Source |
|---|---|---|
| Anthropic Python SDK | 2.x line. v2.24.0 (21 December 2026) added `claude-opus-5-6` and `claude-sonnet-5-6`; v2.25.0 followed on 22 December 2026 | [SDK releases](https://github.com/anthropics/anthropic-sdk-python/releases) |
| API version the current SDK sends | `2026-10-21` by default, also through Bedrock | [Migration guide](https://platform.claude.com/docs/en/models/sonnet-5-6/migration-guide) |
| SDK for Bedrock | Python extra `anthropic[bedrock]`. For Bedrock models numbered 4.6 or lower, Anthropic's page pins `anthropic[bedrock]<2`, the last major before the API-version change | [Mantle page](https://platform.claude.com/docs/en/build-with-claude/claude-in-amazon-bedrock), [runtime page](https://platform.claude.com/docs/en/build-with-claude/claude-on-amazon-bedrock-legacy), [SDK releases](https://github.com/anthropics/anthropic-sdk-python/releases) |
| AgentCore CLI | npm package `@aws/agentcore`; version 1.0 in October 2026. AWS directs users of the Starter Toolkit to it and to the AgentCore Python SDK. The toolkit's final version is 0.3.15; it was archived on 11 December 2026 and its deprecation is planned for 10 June 2027 | [AgentCore release notes](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/release-notes.html) |
| Claude Code, for the Claude apps gateway | v2.1.195 or later; v2.1.290 or later on the gateway server with PostgreSQL 11, 12 or 13 | [Claude apps gateway](https://code.claude.com/docs/en/claude-apps-gateway) |

## Sonnet 5.6 request rules on every route

Anthropic documents these limits as properties of the model, so they apply on the first-party API, on Bedrock and on Foundry. Each violation can return HTTP 400. ([Anthropic: Sonnet 5.6 migration guide](https://platform.claude.com/docs/en/models/sonnet-5-6/migration-guide))

| Request field | Rule, from the [migration guide](https://platform.claude.com/docs/en/models/sonnet-5-6/migration-guide) unless another source is linked |
|---|---|
| `temperature`, `top_p`, `top_k` | Omit all three. Under API version `2026-10-21` any of them returns 400, even at its default value. Earlier API versions return the error only for a non-default value, or for `temperature` and `top_p` together. The vendors document three different rules: the [AWS model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-5-6.html) allows `temperature` 1.0 or `top_p` 0.99 and no `top_k`, and [Microsoft](https://learn.microsoft.com/azure/foundry/foundry-models/concepts/models-from-partners) says Foundry accepts no `temperature` or `top_k` and only `top_p` 0.99. Sending none is the one setting that works on all three |
| `tool_choice` | `auto` or `none` only. Forcing a tool with `any` or `tool` returns 400 |
| Thinking | Omit the field or use adaptive thinking. Disabling it or setting a budget returns 400 |
| Assistant prefill | Do not end `messages` with a prefilled assistant turn |
| Earlier turns | Leave them unchanged once thinking blocks are sent back |
| Computer use | Only `computer_toolset_20260801`; earlier tool versions return 400 |

A harness loop must also handle new stop conditions: `stop_reason` `refusal` with a category (`cyber`, `cryptanalysis`, `bio`, `frontier_llm`, `reasoning_extraction`), `model_context_window_exceeded`, and a schema-mismatch stop reason for structured outputs. A loop that reads only the content counts refusals and truncated turns as model failures. A framework or gateway that adapts requests by model ID needs a release that recognises the new ID. ([Migration guide](https://platform.claude.com/docs/en/models/sonnet-5-6/migration-guide))

## Amazon Bedrock

### Endpoints and sign-in

Bedrock has two inference endpoints. AWS recommends `bedrock-runtime` for most new applications and names Guardrails and cross-Region inference as its capabilities. Per-token pricing for the same model is identical on both. ([AWS: Bedrock endpoints](https://docs.aws.amazon.com/bedrock/latest/userguide/endpoints.html))

| | `bedrock-runtime` | `bedrock-mantle` |
|---|---|---|
| Host | `bedrock-runtime.{region}.amazonaws.com` | `bedrock-mantle.{region}.api.aws` |
| API shapes | InvokeModel, Converse, Chat Completions, Responses, Anthropic Messages | Responses, Chat Completions, Messages |
| Messages API | AWS's sample uses the Anthropic SDK, a short-term key from `aws-bedrock-token-generator`, and base URL `https://bedrock-runtime.us-east-1.amazonaws.com/anthropic` | `https://bedrock-mantle.{region}.api.aws/anthropic/v1/messages`, with server-sent events (SSE) streaming; SDK client `AnthropicBedrockMantle` |
| IAM (AWS access control) action for inference | `bedrock:InvokeModel` | `bedrock-mantle:CreateInference` |
| Model ID | Inference profile ID or its ARN (Amazon Resource Name) | `anthropic.` prefix and no profile prefix, for example `anthropic.claude-sonnet-5-5` |
| Beta flags | InvokeModel reads an `anthropic_beta` array in the request body, sent with `anthropic_version` `bedrock-2023-05-31` | `anthropic-beta` header |
| Sonnet 5.6, Opus 5.6, Fable 5.2 | Served | Not served |
| Quota | Per-account requests per minute (RPM) and tokens per minute (TPM). For Sonnet 5.6, each output token consumes 10 quota tokens. AWS deducts input tokens plus `max_tokens` at the start of each request, so an oversized `max_tokens` causes throttling even when the reply is short | 2 million input TPM by default; up to 5 million input TPM and 500,000 output TPM on request, without further Anthropic approval |

Only betas that Bedrock supports are accepted; Anthropic's example is `compact-2026-09-04`. Anthropic documents the two endpoints on two pages, and model IDs, SDK clients and IAM actions differ between them. AWS documents the Messages API on `bedrock-runtime`, while Anthropic's Bedrock pages describe that endpoint as InvokeModel and Converse only. ([AWS: Bedrock endpoints](https://docs.aws.amazon.com/bedrock/latest/userguide/endpoints.html), [AWS: model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-5-6.html), [AWS: launch post](https://aws.amazon.com/blogs/machine-learning/introducing-claude-opus-5-6-and-claude-sonnet-5-6-on-aws/), [AWS: token burndown](https://docs.aws.amazon.com/bedrock/latest/userguide/quotas-token-burndown.html), [Anthropic: Bedrock runtime page](https://platform.claude.com/docs/en/build-with-claude/claude-on-amazon-bedrock-legacy), [Anthropic: Bedrock Mantle page](https://platform.claude.com/docs/en/build-with-claude/claude-in-amazon-bedrock))

Bedrock accepts IAM credentials with SigV4 request signing, or a Bedrock API key sent as a bearer token. Short-term keys last up to 12 hours (or the session's length, if shorter), work only in the Region where they were generated, inherit the permissions of the IAM principal that generated them, and are AWS's recommendation for production. Long-term keys create an IAM user and are recommended only for exploration. Tools read the key from `AWS_BEARER_TOKEN_BEDROCK`, or it goes in an `Authorization: Bearer` header. IAM controls key use with `bedrock:CallWithBearerToken` and `bedrock-mantle:CallWithBearerToken`, plus the condition key `bedrock:bearerTokenType` (`SHORT_TERM` or `LONG_TERM`). ([AWS: Bedrock API keys](https://docs.aws.amazon.com/bedrock/latest/userguide/api-keys.html))

Claude Code's documented IAM policy grants `bedrock:InvokeModel`, `bedrock:InvokeModelWithResponseStream`, `bedrock:ListInferenceProfiles` and `bedrock:GetInferenceProfile` on inference-profile, application-inference-profile and foundation-model ARNs. It adds `aws-marketplace:ViewSubscriptions` and `aws-marketplace:Subscribe`, on condition that `aws:CalledViaLast` is `bedrock.amazonaws.com`. The Mantle endpoint needs `bedrock-mantle:CreateInference` and `bedrock-mantle:CountTokens` instead. The same page advises a dedicated AWS account for Claude Code, to simplify cost tracking and access control. ([Claude Code: Amazon Bedrock](https://code.claude.com/docs/en/amazon-bedrock))

### Inference profiles and regions

On `bedrock-runtime` you pass an inference profile ID (a prefix, a period and the base model ID) or the profile's ARN. The prefix decides where requests may be routed. A bare base ID such as `anthropic.claude-sonnet-5-6` fails with HTTP 400 in most Regions. ([Anthropic: Bedrock runtime page](https://platform.claude.com/docs/en/build-with-claude/claude-on-amazon-bedrock-legacy), [Anthropic: data residency](https://platform.claude.com/docs/en/manage-claude/data-residency))

For Sonnet 5.6, AWS's availability table shows no In-Region option in any Region. Every EU Region, for example `eu-central-1`, has no geographic profile and can use only the global cross-Region profile. `ap-south-1` has a geographic profile and the global one. `us-gov-east-1` has a geographic profile and no global one. The `us.` profile's source Regions are `us-east-1`, `us-east-2`, `us-west-1`, `us-west-2`, `ca-central-1` and `ca-west-1`; the `in.` profile's are `ap-south-1` and `ap-south-2`. ([AWS: model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-5-6.html))

List the inference profile IDs you can call from a Region; replace `us-west-2` with yours ([Anthropic: Bedrock runtime page](https://platform.claude.com/docs/en/build-with-claude/claude-on-amazon-bedrock-legacy)):
```bash
aws bedrock list-inference-profiles --region us-west-2
```

### Sonnet 5.6 on bedrock-runtime

| Area | What the [AWS model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-5-6.html) says |
|---|---|
| Supported | Structured outputs, Guardrails, invocation logs, application inference profiles, computer use |
| Tools | Client tools accept `tool_choice` `auto` and `none` only. Server-side tool use is limited to tool search (regex and BM25). The `computer_20251124` tool type is not supported |
| Count tokens | Not supported |
| Thinking | Adaptive thinking is always on. Effort is `low`, `medium`, `high`, `xhigh` or `max`; the default is `medium`. Thinking blocks are bound to the AWS account that produced them, which breaks cross-account failover of a conversation in flight |
| Prompt caching | Explicit only, no implicit caching. At least 512 tokens per cache checkpoint, at most 4 checkpoints per request, a lifetime (TTL) of 5 minutes or 1 hour, in `system`, `messages` and `tools` |
| Service tier | Standard only. No Priority, Flex or Reserved |
| Refused requests | A fallback-credit beta, `fallback-credit-2026-07-01` |
| Billing | Through AWS Marketplace. It appears in Cost Explorer under the model provider, not under Amazon Bedrock |

## Claude Platform on AWS

Claude Platform on AWS is the first-party Claude API with AWS in front. AWS supplies sign-in, IAM access control and AWS Marketplace billing. Anthropic runs the models on Anthropic-managed infrastructure, is the data processor and manages rate limits. Paths and model IDs match the first-party API; the base URL, the sign-in method and one header change. ([Anthropic: Claude Platform on AWS](https://platform.claude.com/docs/en/build-with-claude/claude-platform-on-aws))

| Setting | Value, from [Anthropic's page](https://platform.claude.com/docs/en/build-with-claude/claude-platform-on-aws) unless another source is linked |
|---|---|
| Base URL | `https://aws-external-anthropic.{region}.api.aws`, with Claude API paths such as `/v1/messages` |
| SigV4 service name | `aws-external-anthropic`; the signing region must match the region in the URL |
| Required header | `anthropic-workspace-id`, with an ID that looks like `wrkspc_...`. The first-party API can require it too: a personal or service-account Developer API key scoped to the organization must send it on every request, or the API returns a 400 `invalid_request_error` ([Anthropic: API keys](https://platform.claude.com/docs/en/manage-claude/api-keys)) |
| Beta flags | `anthropic-beta` header |
| SDK client | `AnthropicAWS`, in beta; Python extra `anthropic[aws]` |
| Environment variables | `ANTHROPIC_AWS_WORKSPACE_ID`, `AWS_REGION`, `ANTHROPIC_AWS_API_KEY`, `ANTHROPIC_AWS_BASE_URL` |
| IAM for each caller | `aws-external-anthropic:CreateInference` on the workspace, `sts:GetWebIdentityToken` and `sts:TagGetWebIdentityToken`; API-key callers also need `aws-external-anthropic:CallWithBearerToken` |
| Usage caps | New organizations start on the Start tier. At the tier's monthly cap, requests fail with HTTP 429; at a limit you set yourself, with HTTP 400 |
| Available features | Message Batches API, Files API, prompt caching (5-minute, 1-hour and automatic), code execution, Agent Skills, Claude Managed Agents, beta headers |

Before the first call, each AWS account must enable outbound web identity federation once. The gateway uses it to mint a token that it forwards to Anthropic, and the capability is off by default on every AWS account. Signing up creates a new Anthropic organization tied to the AWS account; an existing organization cannot be converted. API keys for this route are created in the AWS Console, and keys from the Claude Console do not work on its endpoint. ([Anthropic: Claude Platform on AWS](https://platform.claude.com/docs/en/build-with-claude/claude-platform-on-aws))

Enable outbound web identity federation, once per AWS account ([Anthropic: Claude Platform on AWS](https://platform.claude.com/docs/en/build-with-claude/claude-platform-on-aws)):
```bash
aws iam enable-outbound-web-identity-federation
```

AWS's user guide and Anthropic's page disagree in places. AWS says HIPAA readiness, spend limits, workspace-level inference-geo controls and multi-agent sessions are not available; Anthropic documents them as available. AWS's launch post puts the 5.6 models on Claude Platform on AWS in North America; Anthropic says all AWS commercial regions are supported. AWS says data may not reside in AWS; Anthropic says workspaces created from 18 September 2026 are processed on AWS infrastructure. Check in your own account. ([AWS: Claude Platform feature support](https://docs.aws.amazon.com/claude-platform/latest/userguide/feature-support.html), [Anthropic: Claude Platform on AWS](https://platform.claude.com/docs/en/build-with-claude/claude-platform-on-aws), [AWS: launch post](https://aws.amazon.com/blogs/machine-learning/introducing-claude-opus-5-6-and-claude-sonnet-5-6-on-aws/))

## Microsoft Foundry

Each Claude deployment in Foundry uses one of two hosting options. Microsoft states that for both, Anthropic is the seller and operator and acts as an independent data processor under Anthropic's terms. ([Microsoft: data privacy for Claude models](https://learn.microsoft.com/azure/foundry/responsible-ai/claude-models/data-privacy), [Anthropic: Claude in Microsoft Foundry](https://platform.claude.com/docs/en/build-with-claude/claude-in-microsoft-foundry))

| | Hosted on Azure | Hosted on Anthropic |
|---|---|---|
| Deployment types | Global Standard, US Data Zone Standard | Global Standard only |
| Where data is processed | On Azure infrastructure. Microsoft's page says: "Your prompts and outputs never leave Azure." | Possibly outside Azure and outside the selected Azure geography |
| Models | Sonnet 5.6, 5.5 and 5; Opus 5.5, 5 and 4.8; Haiku 5.5 and 4.5 | The same models, plus Fable 5.2, 5.1 and 5, Opus 5.6, 4.7 and 4.6, and Sonnet 4.6, which are offered only here |
| How you choose it | Deploy with Default settings, for models offered in both options. Anthropic's [migration guide](https://platform.claude.com/docs/en/models/sonnet-5-6/migration-guide) adds that not every Azure subscription can use the default hosting | Custom settings |

| Setting | Value | Source |
|---|---|---|
| Endpoint | `https://{resource}.services.ai.azure.com/anthropic/v1/messages` | [Anthropic](https://platform.claude.com/docs/en/build-with-claude/claude-in-microsoft-foundry) |
| API key | `api-key` or `x-api-key` header; environment variable `ANTHROPIC_FOUNDRY_API_KEY` | [Anthropic](https://platform.claude.com/docs/en/build-with-claude/claude-in-microsoft-foundry) |
| Entra ID token | `Authorization: Bearer` header, scope `https://ai.azure.com/.default`, with the Foundry User or Cognitive Services User role. Claude Mythos models require this method | [Anthropic](https://platform.claude.com/docs/en/build-with-claude/claude-in-microsoft-foundry) |
| `model` value | The deployment name. The default name equals the model ID, for example `claude-sonnet-5-6` | [Anthropic](https://platform.claude.com/docs/en/build-with-claude/claude-in-microsoft-foundry) |
| SDK client | `AnthropicFoundry`, with Python packages `anthropic` and `azure-identity`; environment variables `ANTHROPIC_FOUNDRY_RESOURCE` and `ANTHROPIC_FOUNDRY_BASE_URL` | [Anthropic](https://platform.claude.com/docs/en/build-with-claude/claude-in-microsoft-foundry) |
| Rate-limit headers | Foundry does not return Anthropic's standard rate-limit headers | [Anthropic](https://platform.claude.com/docs/en/build-with-claude/claude-in-microsoft-foundry) |
| Default pay-as-you-go quota, Global Standard | `claude-sonnet-5-6`: 5,000 requests, 5,000,000 input tokens and 1,000,000 output tokens per minute. `claude-sonnet-5-5`: 40, 40,000 and 8,000. `claude-fable-5-2`: zero | [Microsoft: quotas](https://learn.microsoft.com/azure/foundry/foundry-models/concepts/claude-models-quotas-limits) |
| Subscriptions | Cloud Solution Provider, free-trial and credit-only subscriptions are not supported | [Microsoft: quotas](https://learn.microsoft.com/azure/foundry/foundry-models/concepts/claude-models-quotas-limits) |

| Deployment type and geography | Azure regions, from [Microsoft's availability table](https://learn.microsoft.com/azure/foundry/foundry-models/concepts/models-from-partners#region-availability-by-deployment-type) |
|---|---|
| Global Standard, Americas | `centralus`, `eastus`, `eastus2`, `northcentralus`, `southcentralus`, `westcentralus`, `westus`, `westus3`. West US 2 is not listed |
| Global Standard, Europe | `swedencentral` only, so a Foundry project in any other European region cannot deploy Claude |
| Global Standard, Asia Pacific, Middle East and Africa | None |
| Data Zone Standard | United States only; not available in Europe |
| Fable models | `eastus2` and `swedencentral` only |

## Feature gaps by route

| Route | Documented as not available | Source |
|---|---|---|
| Claude Platform on AWS | Fast mode, OAuth authentication, OpenAI-compatible endpoints, MCP tunnels (only MCP servers on the public internet are supported), parts of the Admin API, the Claude Code workspace and Analytics API | [Anthropic](https://platform.claude.com/docs/en/build-with-claude/claude-platform-on-aws) |
| Bedrock, both endpoints | URL sources and the Files API. Server-side tools: code execution, web search, web fetch, advisor. Agent Skills, the MCP connector, programmatic tool calling. The Message Batches, Models, Admin, Compliance, and Usage and Cost endpoints. The server-side `fallbacks` parameter | [Anthropic: runtime](https://platform.claude.com/docs/en/build-with-claude/claude-on-amazon-bedrock-legacy), [Anthropic: Mantle](https://platform.claude.com/docs/en/build-with-claude/claude-in-amazon-bedrock) |
| Bedrock, `bedrock-runtime` only | Automatic prompt caching (the top-level `cache_control` field) | [Anthropic: runtime](https://platform.claude.com/docs/en/build-with-claude/claude-on-amazon-bedrock-legacy) |
| Foundry, both hosting options | Admin API, Advisor tool, Claude Managed Agents, Compliance API, Models API, Message Batches API, server-side fallback | [Anthropic](https://platform.claude.com/docs/en/build-with-claude/claude-in-microsoft-foundry) |
| Foundry, Hosted on Azure only | Code execution. Web search and web fetch versions later than `web_search_20250305` and `web_fetch_20250910`. Agent Skills, programmatic tool calling, the Files API. Requests that use them return 400 Bad Request by design | [Anthropic](https://platform.claude.com/docs/en/build-with-claude/claude-in-microsoft-foundry) |

## Prices and billing

| Item | Price or rule | Source |
|---|---|---|
| Sonnet 5.6, first-party list price | $2 input and $10 output per million tokens (MTok). Cache writes: $2.50 per MTok for 5 minutes (1.25x input), $4 per MTok for 1 hour (2x). Cache hits: $0.10 per MTok (0.05x input) | [Anthropic: pricing](https://platform.claude.com/docs/en/about-claude/pricing) |
| Message Batches API | 50 percent off input and output: $1 and $5 per MTok for Sonnet 5.6. It stacks with the cache multipliers. Offered on Claude Platform on AWS, not on Bedrock or Foundry | [Anthropic: pricing](https://platform.claude.com/docs/en/about-claude/pricing) |
| US-only inference | 1.1x, for `inference_geo` `us` and for Foundry's US Data Zone Standard | [Anthropic: data residency](https://platform.claude.com/docs/en/manage-claude/data-residency) |
| Claude Platform on AWS and Foundry | Anthropic's standard per-model token rates, converted to CCUs at $0.01 per CCU, metered hourly and invoiced monthly in arrears through the cloud marketplace. No prepaid credits | [Anthropic: pricing](https://platform.claude.com/docs/en/about-claude/pricing) |
| Bedrock geographic profiles | 10 percent above global, for Claude 4.5 and later models outside AWS GovCloud. Global profiles carry no premium | [Anthropic: runtime](https://platform.claude.com/docs/en/build-with-claude/claude-on-amazon-bedrock-legacy) |
| Bedrock batch inference | 50% below on-demand, for Sonnet 5.6 and Opus 5.6. Prompts are uploaded to Amazon S3 and results written to S3. It stands in for the Message Batches API | [AWS: launch post](https://aws.amazon.com/blogs/machine-learning/introducing-claude-opus-5-6-and-claude-sonnet-5-6-on-aws/) |
| Bedrock list price for Sonnet 5.6 | Not confirmed; see Not verified | [AWS: Bedrock pricing](https://aws.amazon.com/bedrock/pricing/) |

## Data residency and retention

| Topic | Rule | Source |
|---|---|---|
| Residency: Claude Platform on AWS | Set `inference_geo` per request or as a workspace default: `global` (the default) or `us`, on Claude 4.6 and later. `us` is the only workspace geo. The workspace's AWS Region selects the gateway endpoint and the IAM scope but does not pin where inference runs | [Anthropic: data residency](https://platform.claude.com/docs/en/manage-claude/data-residency), [Anthropic](https://platform.claude.com/docs/en/build-with-claude/claude-platform-on-aws) |
| Residency: Bedrock | The inference profile prefix decides routing; `inference_geo` does not apply | [Anthropic: data residency](https://platform.claude.com/docs/en/manage-claude/data-residency) |
| Residency: Foundry | The deployment type decides. US Data Zone Standard is the US-only equivalent, and there is no EU data zone. Hosted on Anthropic deployments may process data outside the selected Azure geography | [Anthropic: data residency](https://platform.claude.com/docs/en/manage-claude/data-residency), [Microsoft: regions](https://learn.microsoft.com/azure/foundry/foundry-models/concepts/models-from-partners#region-availability-by-deployment-type), [Microsoft: data privacy](https://learn.microsoft.com/azure/foundry/responsible-ai/claude-models/data-privacy) |
| Covered Models | Fable 5.2, 5.1 and 5, Mythos 5.2, 5.1 and 5, and Opus 5.6 require 30-day data retention on every platform unless the organization qualifies for ZDR. Sonnet 5.6 and Haiku 5.5 are not Covered Models. A Claude API organization with standard retention already meets the requirement | [Anthropic: retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention) |
| First-party ZDR, which Anthropic calls Legacy ZDR | Arranged per organization. Covers the Messages and Token Counting APIs for eligible features, including prompt caching and, in qualified form, structured outputs. Does not cover the Batch API, Files API, code execution, MCP connector, Agent Skills, Claude Managed Agents or the Console. Flagged content may be kept for up to 2 years under any arrangement | [Anthropic: retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention) |
| Bedrock retention mode | Set per Region at account or project level: `none`, `default`, `aws_review`, legacy `provider_data_share` or `inherit`. `bedrock-runtime` and `bedrock-mantle` keep separate settings | [AWS: data retention](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html) |
| Bedrock: Fable 5, 5.1, 5.2 and Opus 5.6 | Callable only after you set `aws_review` (or legacy `provider_data_share`), unless the account is approved for ZDR on the model. Under `aws_review`, AWS keeps inputs and outputs inside the AWS boundary for up to 30 days and may review them. They are not shared with the model provider | [AWS: data retention](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html) |
| Bedrock: Sonnet 5.6 | Not on the list that needs `aws_review`. AWS's abuse-detection page names only Fable 5, 5.1, 5.2, Opus 5.6 and Cyber Verification Program models as retained for up to 30 days | [AWS: data retention](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html), [AWS: abuse detection](https://docs.aws.amazon.com/bedrock/latest/userguide/abuse-detection.html) |
| Foundry | Legacy ZDR is off unless Anthropic enables it for the Azure subscription, on request and subject to its approval; it is independent of any Claude Console organization. HIPAA readiness on Foundry does not cover Claude Code sessions | [Anthropic: Foundry data handling](https://platform.claude.com/docs/en/manage-claude/microsoft-foundry-data-handling) |

Check the account-level retention mode for a Region ([AWS: data retention](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html)):
```bash
aws bedrock get-account-data-retention --region us-east-1
```

Opt an account and Region in to `aws_review`, which lets AWS keep and review content for up to 30 days ([AWS: data retention](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html)):
```bash
aws bedrock put-account-data-retention --mode aws_review --region us-east-1
```

## Agent runtimes

Amazon Bedrock AgentCore is AWS's platform for building, deploying and operating agents. Its documented services are Harness, Runtime, Memory, Gateway, Identity, Code Interpreter, Browser, Observability, Payments, Evaluations, Optimization, Policy and Registry. They work together or alone, with any framework and with any model in or outside Bedrock. On Azure, the managed hosting for code-based agents is Foundry Agent Service hosted agents. ([AWS: What is AgentCore](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/what-is-bedrock-agentcore.html), [Microsoft: Foundry hosted agent](https://learn.microsoft.com/agent-framework/hosting/foundry-hosted-agent))

| | AgentCore Runtime | AgentCore harness | Foundry hosted agents |
|---|---|---|---|
| Status | AgentCore: preview in July 2025, generally available in October 2025 | Public preview in April 2026, generally available on 17 June 2026 | Generally available. The Python Foundry Hosting Responses and Invocations packages are release candidates; the A2A package is experimental |
| You supply | Your own agent loop, in any framework or none, as a container that answers `POST /invocations` and `GET /ping` | Configuration only: an agent declared with `CreateHarness` and run with `InvokeHarness` | Your own code or a preferred agent framework, as a container image, in Python or C# |
| Loop | Yours. AWS's description wraps it with the AgentCore SDK's `BedrockAgentCoreApp` entry point; AWS also documents .zip code deployment and agents that implement both endpoints without the SDK | Managed, powered by the Strands Agents framework and exportable to Strands code. It runs inside Runtime | Yours |
| Isolation | Each session in its own microVM (a small virtual machine) | An isolated microVM with a filesystem and shell | Per-session VM-isolated sandboxes, with a dedicated Microsoft Entra agent identity. Tracing goes to Application Insights |
| Limits | ARM64 by default, x86_64 optional on platform version V2, which is the default for new runtimes since December 2026. Idle timeout 15 minutes and maximum lifetime 8 hours by default | No choice of agent framework, no bidirectional streaming, agent-loop patterns only | Idle timeout of 2 to 240 minutes per agent version; the default is 15 minutes |
| Models | Any, in or outside Bedrock | Amazon Bedrock, OpenAI, Google Gemini or any LiteLLM-compatible provider, switchable mid-session | Not stated on the pages cited |
| Claude | AWS's published pattern is an image with the Claude Code CLI and the Claude Agent SDK. Each task runs in its own microVM session inside a VPC (a private network) with private endpoints to Bedrock, signs model calls with the runtime's IAM execution role, and gets short-lived GitHub tokens from AgentCore Identity | Not the Claude Agent SDK or Claude Code. AWS said at general availability that a Claude Agent SDK export target was coming soon; the current export page still describes only Strands output | Microsoft lists the Claude Agent SDK among supported harnesses and links samples that host it |
| Billing | Not stated on the pages cited | No separate harness charge beyond the AgentCore capabilities used | CPU and memory allocated per active session |
| Sources | [Contract](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/getting-started-custom.html), [comparison](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/harness-vs-runtime.html), [lifecycle](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-lifecycle-settings.html), [release notes](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/release-notes.html), [AWS blog](https://aws.amazon.com/blogs/machine-learning/extend-claude-code-to-remote-sessions-on-amazon-bedrock-agentcore-with-security-controls/), [overview](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/what-is-bedrock-agentcore.html) | [Harness](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/harness.html), [announcement](https://aws.amazon.com/about-aws/whats-new/2026/06/amazon-bedrock-agentcore-harness-generally-available/), [comparison](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/harness-vs-runtime.html), [release notes](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/release-notes.html) | [Hosted agents](https://learn.microsoft.com/azure/foundry/agents/concepts/hosted-agents), [hosting](https://learn.microsoft.com/agent-framework/hosting/foundry-hosted-agent) |

The harness service and the CLI apply different default models, so set the model explicitly ([AWS: harness models](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/harness-models.html)). Two December 2026 changes affect comparisons with earlier runs: `todo_write` is off unless named in `allowedTools`, and tool calls from one model turn run in parallel by default. Other milestones in the release notes: Policy and Evaluations generally available in March 2026, Registry public preview in April, Payments preview in May, AWS Agent Registry generally available in August. Recommendations, Batch Evaluations and A/B Testing became generally available in June or July 2026: the notes file them under July, next to the harness entry that AWS's announcement dates 17 June. ([AWS: AgentCore release notes](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/release-notes.html), [AWS announcement](https://aws.amazon.com/about-aws/whats-new/2026/06/amazon-bedrock-agentcore-harness-generally-available/))

Deploy existing Python agent code to Runtime and invoke it; between `create` and `deploy`, copy your `main.py` and `pyproject.toml` into `app/agent/` ([AWS: deploy Python code](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-get-started-code-deploy-python.html)):
```bash
agentcore create --name DirectDeployProject --template agent-python-minimal
cd DirectDeployProject
agentcore deploy
agentcore invoke --runtime agent \
  --payload '{"prompt":"Hello!"}'
```

Create a project, add a managed harness, deploy it and invoke it; the model ID is the source's example ([AWS: harness models](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/harness-models.html)):
```bash
agentcore create --name ResearchAgentProject --template empty
cd ResearchAgentProject
agentcore add harness \
  --name researcher \
  --model '{"provider":"bedrock","modelId":"global.anthropic.claude-opus-5"}' \
  --system-prompt "You are a research assistant." \
  --tools '[{"type":"agentcore_browser","name":"browser"}]'
agentcore deploy
agentcore invoke --harness researcher \
  --prompt "Summarize this research paper"
```

AWS's security reference architecture for agents recommends session isolation on Runtime with a dedicated execution role, sessions bound to the authenticated user, per-user request and task limits, AgentCore Gateway with Policy in `ENFORCE` mode for tool authorization, VPC egress inspected by AWS Network Firewall, CloudTrail data events for harness invocations, and cumulative task budgets that trusted application code enforces outside the agent's control loop ([AWS: security reference architecture](https://docs.aws.amazon.com/prescriptive-guidance/latest/security-reference-architecture-generative-ai/agent-execution-and-actions.html)). Anthropic's secure-deployment guidance for Claude Code and the Agent SDK centres on isolation (sandbox-runtime, hardened containers, gVisor, Firecracker VMs), least privilege, and a proxy outside the agent's security boundary that injects credentials into outgoing requests. The agent reaches the proxy through `ANTHROPIC_BASE_URL` or `HTTP_PROXY` and `HTTPS_PROXY`, with egress limited to a domain allowlist and all traffic logged at the proxy. The page warns against mounting `~/.ssh`, `~/.aws` or `~/.config` into the agent's container ([Claude Code: secure deployment](https://code.claude.com/docs/en/agent-sdk/secure-deployment)).

### Claude Managed Agents on Amazon Bedrock

Claude Managed Agents is Anthropic's agent harness run as a service. On Bedrock it is in beta (AWS calls it a preview), and AWS operates and bills it. It is also available on Claude Platform on AWS, and not in Foundry. ([Anthropic: Managed Agents on Amazon Bedrock](https://platform.claude.com/docs/en/managed-agents/amazon-bedrock), [Anthropic: Claude Platform on AWS](https://platform.claude.com/docs/en/build-with-claude/claude-platform-on-aws), [Anthropic: Foundry](https://platform.claude.com/docs/en/build-with-claude/claude-in-microsoft-foundry))

| Aspect | On Amazon Bedrock, from [Anthropic's page](https://platform.claude.com/docs/en/managed-agents/amazon-bedrock) |
|---|---|
| Where tools run | Built-in tools run in an AgentCore Runtime sandbox in your account, or on a self-hosted machine |
| MCP tools | Supplied by AgentCore Gateway, including AWS's Web Search Tool |
| Web search and web fetch | Missing only from the built-in agent toolset: naming either in its `configs` returns 400. Web search is available through the gateway |
| Not available | Credential vaults, a Files or Skills API, session budgets, and multi-agent types other than coordinator |
| Credentials and IDs | Bearer tokens and model IDs from the `bedrock-mantle` page do not work |
| Default permissions | The agent toolset and MCP toolsets default to the `auto` policy, under which a call can run without approval. The memory toolset defaults to `always_allow`, including deletes. Tools a gateway adds later inherit the policy |

## Claude Code on these routes

| Variable | Route | Effect | Source |
|---|---|---|---|
| `CLAUDE_CODE_USE_BEDROCK=1` | Bedrock | Selects Bedrock. `AWS_REGION` is optional if the AWS profile already sets a region | [Bedrock](https://code.claude.com/docs/en/amazon-bedrock) |
| `AWS_BEARER_TOKEN_BEDROCK` | Bedrock | Signs in with a Bedrock API key instead of IAM credentials | [Bedrock](https://code.claude.com/docs/en/amazon-bedrock) |
| `ANTHROPIC_BEDROCK_REGION_PREFIX` | Bedrock | Preferred profile prefix: `us`, `eu`, `apac`, `jp`, `au` or `global`. A preference, not a guarantee | [Bedrock](https://code.claude.com/docs/en/amazon-bedrock) |
| `ANTHROPIC_MODEL` | Bedrock | Pins the primary model; background tasks then use it too | [Bedrock](https://code.claude.com/docs/en/amazon-bedrock) |
| `ANTHROPIC_DEFAULT_OPUS_MODEL`, `ANTHROPIC_DEFAULT_SONNET_MODEL`, `ANTHROPIC_DEFAULT_HAIKU_MODEL` | Bedrock, Foundry | Pin the model or deployment behind each alias | [Bedrock](https://code.claude.com/docs/en/amazon-bedrock), [Foundry](https://code.claude.com/docs/en/microsoft-foundry) |
| `ENABLE_PROMPT_CACHING_1H=1` | Bedrock | Requests the 1-hour cache TTL. Prompt caching is on by default | [Bedrock](https://code.claude.com/docs/en/amazon-bedrock) |
| `CLAUDE_CODE_USE_ANTHROPIC_AWS=1` | Claude Platform on AWS | Selects the route, together with `ANTHROPIC_AWS_WORKSPACE_ID` and `AWS_REGION`. The Agent SDK reads the same variables. Unset the Bedrock and Foundry switches, which take precedence | [Claude Platform on AWS](https://code.claude.com/docs/en/claude-platform-on-aws) |
| `CLAUDE_CODE_USE_FOUNDRY=1` | Foundry | Selects Foundry, together with `ANTHROPIC_FOUNDRY_RESOURCE` | [Foundry](https://code.claude.com/docs/en/microsoft-foundry) |
| `ANTHROPIC_FOUNDRY_API_KEY`, `ANTHROPIC_FOUNDRY_AUTH_TOKEN` | Foundry | Alternatives to an Azure CLI sign-in with Entra ID. The auth token takes precedence over the API key and the default credential chain | [Foundry](https://code.claude.com/docs/en/microsoft-foundry) |

On Bedrock, the unpinned defaults are Opus 5.6 as the primary model and Sonnet 5.6 as the small, fast model only where a regional 5.6 profile exists, such as `us-*` Regions. With an EU or Asia Pacific prefix, Opus 5.5 and Sonnet 4.5 stay the defaults until the account lists the 5.6 version under a regional prefix. If an unpinned default is unavailable, Claude Code falls back to an earlier model and shows a notice. Aliases resolve to built-in defaults that can lag the newest release. Opus 5.6 is also unavailable on Bedrock until the retention mode allows it. To run Sonnet 5.6 from an EU Region, pin `global.anthropic.claude-sonnet-5-6` and accept global routing; the page names pinning a model ID as the way to control the prefix. Claude Code's WebSearch tool is not available on Bedrock. ([Claude Code: Amazon Bedrock](https://code.claude.com/docs/en/amazon-bedrock), [AWS: data retention](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html))

Claude Code enforces organization policy through managed settings, which take precedence over local developer configuration. They arrive server-managed, through a macOS plist or the Windows registry, or as a file such as `/etc/claude-code/managed-settings.json`. Keys include `permissions.allow`, `permissions.deny`, `allowManagedPermissionRulesOnly`, `permissions.disableBypassPermissionsMode`, `sandbox.enabled`, `sandbox.network.allowedDomains`, `allowedMcpServers`, `allowManagedHooksOnly`, `allowedProviders`, `availableModels` and `maxEffortLevel`. Usage monitoring is by OpenTelemetry export on all providers ([Claude Code: admin setup](https://code.claude.com/docs/en/admin-setup)). On Bedrock, Foundry and Claude Platform on AWS, Claude Code turns off Anthropic-bound metrics, error reports and `/feedback` uploads by default. Session quality surveys and the WebFetch domain safety check, which contacts `api.anthropic.com`, run on every provider; `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` and `skipWebFetchPreflight` are the documented opt-outs. Session transcripts are stored locally in plaintext under `~/.claude/projects/` for 30 days by default. ([Claude Code: data usage](https://code.claude.com/docs/en/data-usage))

The Claude apps gateway is Anthropic's own LLM gateway (a proxy between coding tools and model providers) for Claude Code. It is a self-hosted server built into the `claude` binary, started with a YAML config file, and the server runs only on the native Linux binary. It adds sign-in through OIDC (OpenID Connect), per-group model access and managed settings, relay of OpenTelemetry (OTLP) telemetry, per-user and per-group spend limits, and routing with failover to Bedrock, Claude Platform on AWS, Google Cloud, Foundry or the Anthropic API. It needs PostgreSQL, HTTPS and a private-network address. Anthropic requires PostgreSQL 11 or later, while AWS's CloudWatch guide says 14 or later. Gateway sessions lose the WebSearch tool, Remote Control and features that need feature-flag fetching, and they use the 5-minute cache TTL unless a policy opts in to 1 hour ([Claude Code: Claude apps gateway](https://code.claude.com/docs/en/claude-apps-gateway), [AWS: CloudWatch guide](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/coding-agents-claude-code-gateway.html)). Anthropic says it does not endorse, maintain or audit other gateway products ([Claude Code: gateways](https://code.claude.com/docs/en/gateways)). Amazon Bedrock Gateway is in preview, with access by request form ([AWS: Bedrock Gateway](https://docs.aws.amazon.com/bedrock/latest/userguide/gateway-coding-tools.html)).

## Third-party reports

Every other source on this page belongs to one of the three vendors behind these routes (Anthropic, AWS or Microsoft). GitHub's documentation is the one outside view: it reports how GitHub Copilot reaches Claude and what its providers have committed to. ([GitHub: model hosting](https://docs.github.com/en/copilot/reference/ai-models/model-hosting))

- Copilot's Claude models (Haiku 4.5 and 5.5, Sonnet 4.6, 5, 5.5 and 5.6, Opus 4.8, 5.5 and 5.6, Fable 5.1 and 5.2) are hosted by Amazon Web Services (Amazon Bedrock), Anthropic PBC and Google Cloud Platform. Azure and Foundry are named only for OpenAI and Microsoft models. ([GitHub](https://docs.github.com/en/copilot/reference/ai-models/model-hosting))
- GitHub says provider agreements ensure the data is not used for training, and it relays Amazon's commitment that Bedrock does not store or log prompts and completions. GitHub also uses prompt caching and applies its own content filters. ([GitHub](https://docs.github.com/en/copilot/reference/ai-models/model-hosting))
- GitHub states a zero data retention agreement with Anthropic for generally available Anthropic features in Copilot. Fable 5.1, Fable 5.2 and Opus 5.6 are outside it by default: Anthropic retains their prompts and outputs for safety classifiers unless the Copilot Business or Enterprise customer is approved for ZDR. ([GitHub](https://docs.github.com/en/copilot/reference/ai-models/model-hosting))

## Advice that is now out of date

| Older advice | What holds now | Source |
|---|---|---|
| Set `temperature` to 1.0 or `top_p` to 0.99 on Sonnet 5.6, as AWS's model card allows | That is safe only on API versions before `2026-10-21`. Send no sampling parameters | [Migration guide](https://platform.claude.com/docs/en/models/sonnet-5-6/migration-guide), [AWS: model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-5-6.html) |
| Force a tool, prefill the assistant turn, disable thinking or rewrite earlier turns | Each can return 400 on Sonnet 5.6. These are limits of the model on every route, not Bedrock quirks | [Migration guide](https://platform.claude.com/docs/en/models/sonnet-5-6/migration-guide) |
| Pass the base model ID to Bedrock | Pass an inference profile ID or ARN. A bare base ID fails with HTTP 400 in most Regions | [Anthropic: runtime](https://platform.claude.com/docs/en/build-with-claude/claude-on-amazon-bedrock-legacy) |
| Install the newest Anthropic SDK for every Claude model on Bedrock | For Bedrock models numbered 4.6 or lower, Anthropic's page pins `anthropic[bedrock]<2`, the last major before the API-version change | [Anthropic: runtime](https://platform.claude.com/docs/en/build-with-claude/claude-on-amazon-bedrock-legacy), [SDK releases](https://github.com/anthropics/anthropic-sdk-python/releases) |
| Claude Code on Bedrock defaults to Opus 5.6 and Sonnet 5.6 everywhere, and in an EU Region it fails on Sonnet 5.6 unless `ANTHROPIC_BEDROCK_REGION_PREFIX=global` is set | The 5.6 defaults apply only where a regional 5.6 profile exists; with an EU or Asia Pacific prefix they stay Opus 5.5 and Sonnet 4.5. Claude Code falls back to a matching profile or an earlier model instead of failing. Pin the model ID to control the prefix | [Claude Code: Amazon Bedrock](https://code.claude.com/docs/en/amazon-bedrock) |
| Follow AgentCore tutorials that use `bedrock-agentcore-starter-toolkit` | The toolkit is archived. Use the AgentCore CLI and the AgentCore Python SDK, and uninstall the toolkit first, because both provide an `agentcore` command | [AgentCore release notes](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/release-notes.html) |
| Run `agentcore add harness` on its own | Create a project and change into it first, as in the command above | [AWS: harness models](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/harness-models.html) |
| Managed Agents on Bedrock cannot search the web | Web search is missing only from the built-in toolset. AgentCore Gateway supplies AWS's Web Search Tool | [Anthropic: Managed Agents on Amazon Bedrock](https://platform.claude.com/docs/en/managed-agents/amazon-bedrock) |

## Not verified

- **Bedrock numbers for Sonnet 5.6.** No AWS-stated list price was confirmed (input, output, cache, batch, global versus geographic); read the price in the Bedrock console or Cost Explorer before budgeting a benchmark ([AWS: Bedrock pricing](https://aws.amazon.com/bedrock/pricing/)). The default RPM and TPM numbers on `bedrock-runtime` were not found either; the [AWS model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-5-6.html) only describes how the quota is consumed.
- **Future availability.** No dates were found for Sonnet 5.6, Opus 5.6 or Fable 5.2 on `bedrock-mantle`, or for `eu.`, `jp.` or `au.` profiles for them. ([Anthropic: Bedrock Mantle page](https://platform.claude.com/docs/en/build-with-claude/claude-in-amazon-bedrock), [Anthropic: Bedrock runtime page](https://platform.claude.com/docs/en/build-with-claude/claude-on-amazon-bedrock-legacy))
- **Claude Platform on AWS.** Which side is current where AWS's guide and Anthropic's page disagree is not settled. ([AWS: feature support](https://docs.aws.amazon.com/claude-platform/latest/userguide/feature-support.html), [Anthropic](https://platform.claude.com/docs/en/build-with-claude/claude-platform-on-aws))
- **AgentCore.** For the Claude Agent SDK, only AWS blog samples were found, not a deployment guide in the developer guide, and whether the harness's Claude Agent SDK export target has shipped is not confirmed ([AWS blog](https://aws.amazon.com/blogs/machine-learning/extend-claude-code-to-remote-sessions-on-amazon-bedrock-agentcore-with-security-controls/), [AWS announcement](https://aws.amazon.com/about-aws/whats-new/2026/06/amazon-bedrock-agentcore-harness-generally-available/)). Payments was in preview in May 2026, and later release-note entries do not state general availability. The status of the previews announced in December 2026 is also open ([AgentCore release notes](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/release-notes.html)).
- **First-party default retention wording.** Anthropic's privacy article (last updated 1 July 2026) is reported to say that API inputs and outputs are deleted within 30 days of receipt or generation, with flagged content kept up to 2 years and trust-and-safety classification scores up to 7 years. The exact wording was not confirmed. ([Anthropic privacy center](https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data))
- **GitHub Copilot routing.** GitHub's hosting page lists three hosts for Claude models but says nothing on whether a user can choose the provider, or on regional data residency. It shows no last-updated date. ([GitHub: model hosting](https://docs.github.com/en/copilot/reference/ai-models/model-hosting))
- **Foundry agents.** The Claude Agent SDK sample that Microsoft links is reported to enable Foundry for Claude Code, but its settings were not confirmed line by line ([Microsoft: hosted agents](https://learn.microsoft.com/azure/foundry/agents/concepts/hosted-agents)). Whether Claude models can be selected for Foundry prompt agents in a given region, and with which tools, was not checked.
