"""How this service reaches its language model. See the contract in README.md."""

MODEL = "claude-sonnet-5-6"

# Amazon Bedrock serves Claude Sonnet 5.6 through inference profiles. There is no `eu.` profile
# for this model, so a request from an EU Region uses the global profile, which may be routed to
# any commercial Region. If processing has to stay in the EU, that needs a different model or an
# explicit decision; it cannot be fixed with a different prefix.
BEDROCK_REGION = "eu-central-1"
BEDROCK_MODEL = f"global.anthropic.{MODEL}"


def connection(provider: str = "anthropic") -> dict:
    """What a client needs to call the model through `provider`."""
    if provider == "anthropic":
        return {"provider": "anthropic", "model": MODEL, "region": None}
    if provider == "bedrock":
        return {"provider": "bedrock", "model": BEDROCK_MODEL, "region": BEDROCK_REGION}
    raise ValueError(f"unknown provider: {provider!r}")
