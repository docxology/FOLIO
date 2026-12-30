# Methods and repository structure

The library stores source representations and records separately. Text
anchors use half-open Unicode codepoint offsets. The start is included and
the end is excluded. When extraction changes, retain the earlier record
and create a new version before citing the new text.

The implementation lives under `src/folio/`. The [API index](https://github.com/docxology/FOLIO/blob/main/docs/api/index.md)
connects the Python and command-line interfaces. The repository keeps its
guides under `docs/` and declares this summary in `docs/manuscript/config.yaml`.

![Arrows show dependencies between retained records. The top row follows the source bytes and extracted text to a document and its exact quotation anchor. The inquiry row links selected sources and frames to a judgment and its attributed review successors. The command line, dashboard, and offline viewer read those retained records.](../figures/architecture.png){#fig:architecture}
