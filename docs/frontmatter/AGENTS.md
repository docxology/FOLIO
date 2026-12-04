# FOLIO graphical abstract guidance

Follow the [documentation instructions](../AGENTS.md) and [manuscript instructions](../manuscript/AGENTS.md). Each plate source listed in the [front-matter index](README.md) must have one level-one heading, a blank line, and one captioned image pointing to its matching PNG in `../figures/`. Keep the companion PDF in sync through the [figure regeneration guide](../figures/README.md).

The [print driver](../build_pdfs.py) stages the plates in its explicit front-matter order. If a plate name, path, or order changes, update the driver, the [PDF verifier](../check_manuscript_pdf.py), and the index together. After changing a plate, build and verify the integrated PDF through the [manuscript guide](../manuscript/README.md).
