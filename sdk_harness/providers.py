"""The same loop on four platforms. Only client construction and the model ID differ.

    anthropic   Claude API                  ANTHROPIC_API_KEY, or an `ant auth login` profile
    aws         Claude Platform on AWS      AWS credentials + AWS_REGION + ANTHROPIC_AWS_WORKSPACE_ID
    bedrock     Amazon Bedrock              AWS credentials + AWS_REGION
    foundry     Microsoft Foundry (Azure)   ANTHROPIC_FOUNDRY_RESOURCE + ANTHROPIC_FOUNDRY_API_KEY

Only `anthropic` has been run by this repository's benchmark. The other three build the client the
way the SDK documents; install the matching extra first, for example `pip install "anthropic[aws]"`.

Feature differences that matter to the loop (Anthropic's platform table, December 2026):
server-side refusal fallbacks exist only on the Claude API, so they are switched off elsewhere;
Bedrock has no web tools, no Models API and no task budgets.
"""

from __future__ import annotations

import os

import anthropic

from .config import HarnessConfig

PROVIDERS = ("anthropic", "aws", "bedrock", "foundry")


def make_client(cfg: HarnessConfig):
    if cfg.provider == "anthropic":
        return anthropic.Anthropic()
    if cfg.provider == "aws":
        # Anthropic-operated, bare model IDs, SigV4 auth. Region and workspace ID have no default.
        return anthropic.AnthropicAWS()
    if cfg.provider == "bedrock":
        # Sonnet 5.6 is served on bedrock-runtime, which is what this client talks to.
        return anthropic.AnthropicBedrock()
    if cfg.provider == "foundry":
        return anthropic.AnthropicFoundry(
            resource=_need("ANTHROPIC_FOUNDRY_RESOURCE"),
            api_key=_need("ANTHROPIC_FOUNDRY_API_KEY"),
        )
    raise ValueError(f"unknown provider {cfg.provider!r}; expected one of {PROVIDERS}")


def model_id(cfg: HarnessConfig) -> str:
    """The model string this platform expects for cfg.model."""
    if cfg.provider == "bedrock" and "anthropic." not in cfg.model:
        # Bedrock wants an inference-profile prefix: global. or a geography such as us. or eu.
        return os.environ.get("HARNESS_BEDROCK_PREFIX", "global.anthropic.") + cfg.model
    if cfg.provider == "foundry":
        # On Foundry the string is the name of your deployment; by default that is the model ID.
        return os.environ.get("HARNESS_FOUNDRY_DEPLOYMENT", cfg.model)
    return cfg.model


def supports_server_fallbacks(cfg: HarnessConfig) -> bool:
    return cfg.provider == "anthropic"


def _need(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"{name} is not set; this provider needs it (see the table at the top of providers.py)")
    return value
