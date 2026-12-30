# Platform reference (checked 2026-12-30)

Confirm on the source page before relying on a line; the date above is when each was read.

## Model IDs for Claude Sonnet 5.6

| Platform | Model string | Source |
|---|---|---|
| Claude API | `claude-sonnet-5-6` | https://platform.claude.com/docs/en/about-claude/pricing |
| Claude Platform on AWS | `claude-sonnet-5-6` | https://platform.claude.com/docs/en/build-with-claude/claude-platform-on-aws |
| Amazon Bedrock (bedrock-runtime only) | `global.anthropic.claude-sonnet-5-6`, `us.anthropic.claude-sonnet-5-6`, `in.anthropic.claude-sonnet-5-6` | https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-5-6.html |
| Microsoft Foundry | your deployment name, by default `claude-sonnet-5-6` | https://platform.claude.com/docs/en/build-with-claude/claude-in-microsoft-foundry |

Bedrock geographic profiles cost 10 percent more than `global.`. Sonnet 5.6 is not served on the `bedrock-mantle` endpoint.

## Credentials and client per platform

| Platform | Credentials | Anthropic Python SDK client |
|---|---|---|
| Claude API | `ANTHROPIC_API_KEY`, or a profile from `ant auth login` | `Anthropic()` |
| Claude Platform on AWS | AWS credentials, `AWS_REGION`, `ANTHROPIC_AWS_WORKSPACE_ID`; one-time outbound web identity federation per AWS account | `AnthropicAWS()` |
| Amazon Bedrock | AWS credentials (IAM), or a Bedrock API key in `AWS_BEARER_TOKEN_BEDROCK`; `AWS_REGION` | `AnthropicBedrock()` |
| Microsoft Foundry | `ANTHROPIC_FOUNDRY_API_KEY` or an Entra ID token; resource name | `AnthropicFoundry(resource=..., api_key=...)` |

## Harness configuration

### Claude Code (https://code.claude.com/docs/en/amazon-bedrock, /microsoft-foundry, /claude-platform-on-aws)

| Platform | Variables |
|---|---|
| Bedrock | `CLAUDE_CODE_USE_BEDROCK=1`, `AWS_REGION`; pin with `ANTHROPIC_DEFAULT_SONNET_MODEL=global.anthropic.claude-sonnet-5-6`; from an EU Region set `ANTHROPIC_BEDROCK_REGION_PREFIX=global` or pin a model that has an `eu.` profile |
| Claude Platform on AWS | `CLAUDE_CODE_USE_ANTHROPIC_AWS=1`, `ANTHROPIC_AWS_WORKSPACE_ID`, `AWS_REGION` |
| Foundry | `CLAUDE_CODE_USE_FOUNDRY=1`, `ANTHROPIC_FOUNDRY_RESOURCE`, and `ANTHROPIC_FOUNDRY_API_KEY` or Entra ID; pin `ANTHROPIC_DEFAULT_SONNET_MODEL` to the deployment name |

A provider variable left in a shell profile silently redirects every later session. Check `/status`.

### Goose 1.64 (https://goose-docs.ai/docs/getting-started/providers.md)

| Platform | Variables |
|---|---|
| Bedrock | `GOOSE_PROVIDER=aws_bedrock`, `GOOSE_MODEL=global.anthropic.claude-sonnet-5-6`, AWS credentials in the environment before start; prompt caching only with `BEDROCK_ENABLE_CACHING=true` |
| Foundry | `GOOSE_PROVIDER=azure_foundry`, `AZURE_FOUNDRY_ENDPOINT`, `AZURE_FOUNDRY_API_KEY` or `AZURE_FOUNDRY_AD_TOKEN` |
| Claude API | `GOOSE_PROVIDER=anthropic`, `GOOSE_MODEL=claude-sonnet-5-6`, `ANTHROPIC_API_KEY` |

### GitHub Copilot CLI (https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/use-byok-models)

Bring-your-own-model provider types are `openai`, `azure`, `anthropic` and `google`: set `COPILOT_PROVIDER_TYPE`, `COPILOT_PROVIDER_BASE_URL`, `COPILOT_PROVIDER_API_KEY` and `COPILOT_MODEL`. Amazon Bedrock is not a user-level provider type; it is named only for organization-level custom models.

### This repository's SDK harness

`python -m sdk_harness run "task" --provider anthropic|aws|bedrock|foundry`. See `sdk_harness/providers.py` for the variables each one reads. Only `anthropic` has been run by the benchmark.

## Data handling

- Bedrock: AWS is the data processor. Opus 5.6 and the Fable models need the `aws_review` retention mode (content kept up to 30 days inside AWS); Sonnet 5.6 does not. https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html
- Claude Platform on AWS and Foundry: Anthropic is the data processor.
- Azure regions for Claude: https://learn.microsoft.com/azure/foundry/foundry-models/concepts/models-from-partners#region-availability-by-deployment-type
