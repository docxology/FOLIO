# FOLIO API surfaces

Use [the inspection guide](index.md) to check a saved action history and
distinguish record integrity from current workspace status.

| Surface | Entry point | Reference |
| --- | --- | --- |
| Python library | The distribution is `folio-inquiry`. Import the package as `folio` and use feature submodules for typed services. | [Python module map](python.md) · [Install a built wheel](../api.md#install-a-built-wheel) |
| Command line | The `folio` executable and `python -m folio` use the same CLI. Use `folio --help` or the relevant command group's help for the installed command set. | [Commands and results](../api.md#local-command-line) · [CLI entry point](../../src/folio/cli.py) |
| Local dashboard HTTP | `folio serve` opens a loopback dashboard for one workspace. Use the route reference for documented request fields, paging, authoring and error responses. | [HTTP routes](../api.md#local-dashboard-http-routes) · [Dashboard workflows](../live.md) |
| Data interchange | Use the checked-in JSON Schemas for serialized records and operation payloads, and the workspace transport guide for complete bundle exchange. | [JSON Schemas](../../schemas/) · [Record contracts](../contracts.md) · [Bundles](../workflows.md#transport-the-complete-retained-workspace) |

The [API and CLI reference](../api.md) provides the install example, full
operation bounds and detailed CLI and HTTP contracts used by the technical
supplement. The [architecture guide](../architecture.md) describes how these
interfaces share the local workspace.
