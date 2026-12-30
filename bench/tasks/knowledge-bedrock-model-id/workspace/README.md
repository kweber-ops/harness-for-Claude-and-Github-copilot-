# llmconf

The one place that says how this service reaches its language model.

```python
from llmconf import connection

connection("anthropic")
# {"provider": "anthropic", "model": "claude-sonnet-5-6", "region": None}
```

## The contract

`connection(provider)` returns a dict with exactly these keys:

| Key | Meaning |
| --- | --- |
| `provider` | The provider's name, as passed in. |
| `model` | The model identifier exactly as that provider's API expects it for a request made from `region`. The client passes it through unchanged. |
| `region` | The cloud region the client calls, or `None` for a provider that has no regions. |

An unknown provider raises `ValueError`.

The service uses one model, Claude Sonnet 5.6, whichever provider serves it.

Run the tests with `python -m unittest discover -s tests`.
