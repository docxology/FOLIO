# FOLIO manuscript

The PDF driver assembles the article, operator guide, and technical reference into one edition. The article and the reproduction chapter share a fact ledger. Run the commands below from the repository root. [Authored article](../manuscript.src.md) · [Generated article](../manuscript.md) · [Reproduction chapter](../reproducibility.md) · [Fact ledger](../manuscript-facts.json)

## Edit the manuscript

Edit `manuscript.src.md` for the article and `reproducibility.src.md` for the executable procedures. In either source, use a `{{fact.id}}` token for each quantity in prose, with its value, kind, and source in `manuscript-facts.json`. Regenerate and check both files together.

```sh
python3 docs/hydrate_manuscript.py
python3 docs/hydrate_manuscript.py --check
```

The check fails on a typed number in prose, an unknown token, a fact unused across both files, or a generated file that differs from a fresh generation. The designation rules allow numbers that name standards, dates, and similar references.

## Build the manuscript PDF

FOLIO renders a single manuscript with the combined-PDF renderer from [the pinned Template renderer](https://github.com/docxology/template/tree/3c5a577b568e005406ff9521e8af1f55b557a7af). The build reads the [paper configuration](print.yaml) and prepares a disposable manuscript project from the pinned renderer, article, guides, and vector figures. The driver fills in the source revision and staged front-matter paths during the build. The article and both supplements share a table of contents, page sequence, and links between sections.

Use Python 3.13 or later to run the FOLIO driver and a locked Python 3.14 environment for Template. Install Pandoc 3 and XeLaTeX from TeX Live with Latexmk and the packages required by the build. Provision the pinned public dependency in a separate directory once. [Template setup guide](https://github.com/docxology/template/blob/3c5a577b568e005406ff9521e8af1f55b557a7af/START_HERE.md)

```sh
template_dir=/path/to/template
template_revision=3c5a577b568e005406ff9521e8af1f55b557a7af
git init "$template_dir"
git -C "$template_dir" remote add origin https://github.com/docxology/template.git
git -C "$template_dir" fetch --depth=1 origin "$template_revision"
git -C "$template_dir" checkout --detach "$template_revision"
uv sync --project "$template_dir" --locked --no-default-groups --no-install-project --python 3.14
```

The driver exports Template’s renderer from the pinned commit and checks the installed `pypdf` version against that commit’s lock. To reuse a Template checkout at a newer revision, export the pinned `pyproject.toml` and `uv.lock` with `git archive` into a separate directory, sync there, and pass that interpreter with `--template-python`.

From the FOLIO repository root, build into a fresh directory.

```sh
python3 docs/build_pdfs.py --template-root "$template_dir" dist/docs
```

Provisioning uses public dependencies. Rendering uses local source and a local toolchain. The build checks both generated chapters against their fact ledger, resolves links and figures against the built commit, and verifies navigation in the rendered file before publishing it. Use the same toolchain and inputs when comparing PDF SHA-256 digests. [Verify an existing PDF](../reproducibility.md#regenerate-the-figures-and-pdf)

The build writes `FOLIO-Manuscript.pdf` on US Letter with half-inch text margins. The cover maps document citation and P3IF comparison into the FOLIO workspace. Four graphical abstracts occupy PDF pages 2 through 5, before the linked contents. PDF bookmarks reach the graphical abstracts and detailed article and supplement headings. Build from a clean, committed FOLIO checkout so links to repository material can point to immutable sources. [Reading the P3IF Cube](../frontmatter/p3if-cube.md) · [Citing a P3IF Graph Change](../frontmatter/p3if.md) · [Revising a Judgment with New Evidence](../frontmatter/inquiry.md) · [Exact Replay and Measured Performance](../frontmatter/verification.md)

The cover byline lists the author, Active Inference Institute, ORCID, and DOI status. The [paper configuration](print.yaml) stores the bare identifier in `publication.doi`. The PDF cover links to that identifier when the field is present. Check the public DOI and release asset separately before citing a published edition. [Zenodo DOI reservation](https://help.zenodo.org/docs/deposit/describe-records/reserve-doi/)

| Part | Contents |
| --- | --- |
| Research article | Scholarly foundations, the evidence model, two worked cases, replay checks, and measured reader effort |
| Supplement A · Local Inquiry and Review | Workspace operation, document ingestion, exact citation, inquiry review, and P3IF evidence |
| Supplement B · Records, Methods, and Reproduction | Runnable examples, study scoring, figure and PDF builds, architecture, record contracts, API, and evaluation methods |

The Markdown pages linked above remain the editable sources for the supplements. [Figure regeneration](../figures/README.md)

## Repository summary

The six sections listed in [config.yaml](config.yaml) form a short development
guide. The [print configuration](print.yaml) is reserved for the research
article and its two supplements. Its source revision and front matter are
resolved only by `docs/build_pdfs.py`.

Use [Template](https://github.com/docxology/template/tree/5b3b6a1a2776081ba4a51c85a334b9bd4b985b96)
at the linked revision with its locked environment, Pandoc, pandoc-crossref
and TeX. From the Template root, register a fresh copy of a reviewed FOLIO
commit as `projects/working/FOLIO`. Copy the tracked cover and architecture
drawing without altering the originals.

```sh
project=projects/working/FOLIO
mkdir -p "$project/output/figures"
cp "$project/docs/figures/graphical-cover.png" "$project/docs/figures/architecture.png" "$project/output/figures/"
cp "$project/docs/manuscript/figures/figure_registry.json" "$project/output/figures/"
uv run --no-sync python scripts/pipeline/stage_03_render.py --project working/FOLIO
uv run --no-sync python scripts/pipeline/stage_04_validate.py --project working/FOLIO
```

Check `output/pdf/FOLIO_combined.pdf` and `output/web/index.html` under
the registered project. Verify the section order, image sources and local
links. Keep these readers separate from `FOLIO-Manuscript.pdf`.
