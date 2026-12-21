# Maintaining the FOLIO API guides

Use the [API index](README.md) and [Python module map](python.md) to find
interfaces and their owning modules. Check imports, request fields, returned
models and errors against [package source](../../src/folio/) and
[tests](../../tests/). Cross-check serialized fields against the [JSON Schemas](../../schemas/).

Update the [detailed API reference](../api.md) when a command, HTTP route or
operation contract changes. Its Markdown also feeds the technical supplement.
Keep the [documentation index](../README.md) and relevant workflow guide
aligned with the checked behavior. Follow the [manuscript guide](../manuscript/README.md)
for the fact-ledger and pinned PDF checks when the print source changes.
