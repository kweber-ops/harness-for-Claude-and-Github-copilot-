"""How this service reaches its language model. See the contract in README.md."""

MODEL = "claude-sonnet-5-6"


def connection(provider: str = "anthropic") -> dict:
    """What a client needs to call the model through `provider`."""
    if provider == "anthropic":
        return {"provider": "anthropic", "model": MODEL, "region": None}
    raise ValueError(f"unknown provider: {provider!r}")
