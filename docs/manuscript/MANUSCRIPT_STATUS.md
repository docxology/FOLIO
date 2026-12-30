# Manuscript status

The authoring lane owns the article, its typed fact ledger and the two supplements. The native build uses public Template revision `3c5a577b568e005406ff9521e8af1f55b557a7af` and its locked Python environment. Qualify each new edition from a clean, committed source and verify the PDF order, figures, references and recorded source identity. [Source and build contract](README.md)

The six files in [config.yaml](config.yaml) describe the repository guide.
Its PDF and HTML readers have separate validation from the full print
edition. The [print configuration](print.yaml) retains the revision and
front matter fields that the native driver resolves at build time.
