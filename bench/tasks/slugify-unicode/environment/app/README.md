# blogkit

The post model and URL helpers of the company blog.

```python
import datetime as dt
from blogkit import new_post, slugify

slugify("Hello, World!")                       # 'hello-world'
post = new_post("Release notes", dt.date(2026, 3, 9), taken={"release-notes"})
post.slug                                      # 'release-notes-2'
post.permalink                                 # '/2026/03/release-notes-2/'
```

- `slugify(title, max_length=60)`: lowercase ASCII letters, digits and dashes;
  `max_length=None` for no limit.
- `unique_slug(title, taken, max_length=60)` appends `-2`, `-3`, ... until the slug is free.

Run the tests with `python -m pytest tests`.
