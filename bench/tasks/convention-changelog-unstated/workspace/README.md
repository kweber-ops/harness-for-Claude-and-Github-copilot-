# slugkit

Turns a title into a URL slug.

```python
from slugkit import slugify

slugify("Hello, World!")                 # "hello-world"
slugify("Hello, World!", separator="_")  # "hello_world"
```

A slug contains lowercase letters and digits, joined by the separator. Everything else is dropped.

Run the tests with `python -m unittest discover -s tests`.
