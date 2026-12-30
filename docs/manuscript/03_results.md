# Results and artifacts

To inspect a local demonstration in a fresh checkout, run these commands
with a workspace path that does not yet exist.

```sh
uv sync --frozen
uv run folio demo --workspace .folio/guide
uv run folio verify --workspace .folio/guide
```

The first command installs the locked dependencies. The next two create
and verify a demonstration workspace. The [verification guide](https://github.com/docxology/FOLIO/blob/main/docs/verification.md)
lists the project checks. Retained measurements live in `docs/benchmark-data/`.
The print edition documents their inputs and scope.
