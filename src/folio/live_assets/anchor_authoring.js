/* Verify and select an immutable half-open Unicode span before saving an anchor. */
(() => {
  "use strict";

  const DIGEST = /^[0-9a-f]{64}$/;
  const MAX_SPAN = 4096;
  const number = new Intl.NumberFormat().format;
  const range = (start, end) => `[${number(start)}, ${number(end)})`;

  function node(tag, text, className) {
    const element = document.createElement(tag);
    if (text !== undefined) element.textContent = text;
    if (className) element.className = className;
    return element;
  }

  function button(text, action, type = "button") {
    const element = node("button", text);
    element.type = type;
    if (action) element.addEventListener("click", action);
    return element;
  }

  function label(text, control) {
    const element = node("label");
    element.append(node("span", text), control);
    return element;
  }

  function input(numeric = false) {
    const element = node("input");
    element.type = "text";
    element.spellcheck = false;
    element.autocomplete = "off";
    if (numeric) {
      element.inputMode = "numeric";
      element.maxLength = 8;
    } else {
      element.maxLength = 64;
      element.autocapitalize = "off";
    }
    return element;
  }

  function offset(value) {
    if (!/^\d{1,8}$/.test(value)) return null;
    const parsed = Number(value);
    return Number.isSafeInteger(parsed) ? parsed : null;
  }

  function ordered(start, end) {
    return Number.isSafeInteger(start) && Number.isSafeInteger(end)
      && start >= 0 && start < end && end - start <= MAX_SPAN;
  }

  function projection(codepoints) {
    // Textareas display CRLF and CR as LF and report offsets in UTF-16 code units.
    // Only boundary positions are mapped. The original codepoints stay untouched.
    const boundaries = [0];
    let display = "";
    for (let index = 0; index < codepoints.length; index += 1) {
      const character = codepoints[index];
      if (character === "\r" && codepoints[index + 1] === "\n") index += 1;
      display += character === "\r" ? "\n" : character;
      boundaries[display.length] = index + 1;
    }
    return { display, boundaries };
  }

  function verified(data, identity, bounds) {
    const excerpt = data.excerpt;
    if (data.record_id !== identity || data.record_kind !== "document") {
      throw new Error("The response does not identify the requested document.");
    }
    if (data.source_status !== "verified" || !excerpt) {
      const message = {
        unavailable: "The retained source or its parser is unavailable.",
        integrity_failure: "The retained source failed exact verification.",
        budget: "Source verification reached its bounded replay budget.",
      }[data.source_status];
      throw new Error(message ?? "No verified document text is available.");
    }
    const { start, end, scope_start: lower, scope_end: upper, exact } = excerpt;
    if (excerpt.document_id !== identity || excerpt.anchor_id !== null
        || !DIGEST.test(excerpt.source_sha256) || !DIGEST.test(excerpt.text_sha256)
        || ![lower, upper, start, end].every(Number.isSafeInteger)
        || lower !== 0 || start < lower || start > end || end > upper || end - start > MAX_SPAN
        || typeof exact !== "string" || (bounds && (bounds.start !== start || bounds.end !== end))) {
      throw new Error("The verified excerpt does not match the requested source and bounds.");
    }
    const codepoints = Array.from(exact);
    if (codepoints.length !== end - start) {
      throw new Error("The verified text does not match its Unicode codepoint bounds.");
    }
    return { ...excerpt, codepoints, ...projection(codepoints) };
  }

  function identical(anchor, draft) {
    return anchor?.document_id === draft.document_id && anchor.start === draft.start
      && anchor.end === draft.end && anchor.exact === draft.exact;
  }

  function mount(host, { api, save, documentId, onSaved }) {
    const panel = node("section", undefined, "anchor-authoring");
    const heading = node("h3", "Create an exact anchor");
    const intro = node("p", "Open a retained document, choose a verified passage, then save its immutable range.", "muted");
    const originNote = node("p", undefined, "notice anchor-authoring-origin");
    originNote.hidden = true;
    const openForm = node("form", undefined, "anchor-authoring-open");
    const sourceInput = input();
    sourceInput.required = true;
    sourceInput.pattern = "[a-f0-9]{64}";
    const openButton = button("Open document", null, "submit");
    openForm.append(label("Document SHA-256", sourceInput), openButton);

    const sourceStatus = node("p", undefined, "muted anchor-authoring-status");
    sourceStatus.setAttribute("role", "status");
    const reader = node("div", undefined, "anchor-authoring-reader");
    reader.hidden = true;
    const facts = node("dl", undefined, "facts");
    const excerptLabel = node("p", undefined, "anchor-authoring-range");
    const excerptInput = node("textarea", undefined, "anchor-authoring-excerpt");
    excerptInput.readOnly = true;
    excerptInput.spellcheck = false;
    excerptInput.dir = "auto";
    excerptInput.rows = 7;
    const excerptPager = node("div", undefined, "pager");
    const previous = button("Previous source excerpt", () => void navigate(-1));
    const next = button("Next source excerpt", () => void navigate(1));
    const useSelection = button("Use selected text", selectText);
    excerptPager.append(previous, next, useSelection);

    const spanPanel = node("div", undefined, "anchor-authoring-span");
    const startInput = input(true);
    const endInput = input(true);
    const spanControls = node("div", undefined, "anchor-authoring-bounds");
    const verifyButton = button("Verify span", async () => {
      const bounds = readBounds();
      if (bounds && await load(page.document_id, bounds, bounds)) previewStatus.focus();
    });
    spanControls.append(label("Start codepoint", startInput), label("End codepoint (exclusive)", endInput), verifyButton);
    const previewStatus = node("p", undefined, "muted anchor-authoring-status");
    previewStatus.tabIndex = -1;
    previewStatus.setAttribute("role", "status");
    const preview = node("pre", undefined, "anchor-authoring-preview");
    preview.hidden = true;
    const saveButton = button("Save exact anchor", () => void publish());
    const saveStatus = node("p", undefined, "anchor-authoring-status");
    saveStatus.setAttribute("role", "status");
    const saved = node("p", undefined, "anchor-authoring-saved");
    saved.hidden = true;
    spanPanel.append(spanControls, previewStatus, preview, saveButton, saveStatus, saved);
    reader.append(facts, excerptLabel, label("Verified source text", excerptInput), excerptPager, spanPanel);
    panel.append(heading, intro, originNote, openForm, sourceStatus, reader);
    host.replaceChildren(panel);

    let page = null;
    let request = null;
    let saving = false;
    let destroyed = false;
    let lastSaved = null;

    function readBounds() {
      const start = offset(startInput.value);
      const end = offset(endInput.value);
      return page && ordered(start, end) && end <= page.scope_end ? { start, end } : null;
    }

    function inExcerpt(bounds) {
      return bounds && page.start <= bounds.start && bounds.end <= page.end;
    }

    function draft() {
      const bounds = readBounds();
      if (!inExcerpt(bounds)) return null;
      return {
        document_id: page.document_id,
        ...bounds,
        exact: page.codepoints.slice(bounds.start - page.start, bounds.end - page.start).join(""),
      };
    }

    function sync() {
      const busy = Boolean(request) || saving;
      sourceInput.disabled = openButton.disabled = saving;
      reader.hidden = !page;
      if (!page) return;
      previous.disabled = busy || page.start <= page.scope_start;
      next.disabled = busy || page.end >= page.scope_end;
      excerptInput.disabled = busy;
      startInput.disabled = endInput.disabled = busy || page.scope_end === 0;
      useSelection.disabled = busy || !page.codepoints.length;
      const bounds = readBounds();
      verifyButton.disabled = busy || !bounds || inExcerpt(bounds);
      const candidate = draft();
      saveButton.disabled = busy || !candidate || identical(lastSaved, candidate);
      preview.hidden = !candidate;
      preview.textContent = candidate?.exact ?? "";
      if (page.scope_end === 0) previewStatus.textContent = "The verified source contains no text.";
      else if (candidate) {
        previewStatus.textContent = `Exact preview ${range(candidate.start, candidate.end)} · ${number(candidate.end - candidate.start)} Unicode codepoints`;
      } else if (bounds) previewStatus.textContent = "Verify this span to read exact text outside the displayed excerpt.";
      else previewStatus.textContent = "Select text above or enter ordered codepoint offsets within the document, up to 4,096 codepoints.";
    }

    function setBounds(bounds) {
      startInput.value = bounds ? String(bounds.start) : "";
      endInput.value = bounds ? String(bounds.end) : "";
    }

    function displayPage() {
      const provenance = [
        ["Document SHA-256", page.document_id],
        ["Source SHA-256", page.source_sha256],
        ["Text SHA-256", page.text_sha256],
        ["Parser", `${page.parser.name} ${page.parser.version}`],
      ];
      facts.replaceChildren(...provenance.flatMap(([name, value]) => [
        node("dt", name), node("dd", value),
      ]));
      excerptInput.value = page.display;
      excerptInput.setSelectionRange(0, 0);
      excerptLabel.textContent = `Verified excerpt ${range(page.start, page.end)} of ${range(page.scope_start, page.scope_end)}`
        + (page.unavailable_regions ? ` · ${number(page.unavailable_regions)} unavailable source regions` : "");
    }

    async function load(identity, bounds, selected) {
      if (destroyed || saving) return;
      request?.abort();
      const pending = new AbortController();
      request = pending;
      if (page?.document_id !== identity) {
        page = null;
        setBounds(null);
      }
      sourceStatus.textContent = "Verifying retained source text…";
      saveStatus.textContent = "";
      sync();
      try {
        const result = await api(`/api/provenance/${identity}`, bounds ?? {}, pending.signal);
        if (destroyed || request !== pending) return;
        page = verified(result, identity, bounds);
        displayPage();
        setBounds(selected);
        sourceStatus.textContent = "Source replay verified. Offsets use the retained Unicode text.";
        return true;
      } catch (error) {
        if (destroyed || request !== pending) return;
        sourceStatus.textContent = error instanceof Error ? error.message : "Source verification failed.";
      } finally {
        if (!destroyed && request === pending) {
          request = null;
          sync();
        }
      }
    }

    async function open(identity, bounds = {}, { origin } = {}) {
      if (destroyed || saving) return;
      originNote.hidden = origin !== "search";
      originNote.textContent = origin === "search"
        ? "Prefilled from a search hit. Search stayed read-only: nothing is retained until you verify this span and choose Save exact anchor."
        : "";
      if (typeof identity !== "string" || !DIGEST.test(identity)) {
        sourceStatus.textContent = "Enter a complete lowercase SHA-256 document ID.";
        return;
      }
      if (bounds.start !== undefined || bounds.end !== undefined) {
        if (!ordered(bounds.start, bounds.end)) {
          sourceStatus.textContent = "Use an ordered span of at most 4,096 Unicode codepoints.";
          return;
        }
        const selection = { start: bounds.start, end: bounds.end };
        sourceInput.value = identity;
        if (await load(identity, selection, selection) && origin) previewStatus.focus();
      } else {
        sourceInput.value = identity;
        await load(identity, null, null);
      }
    }

    async function navigate(direction) {
      if (!page || saving || request) return;
      const { document_id: identity, start, end, scope_start: lower, scope_end: upper } = page;
      const bounds = direction < 0
        ? { start: Math.max(lower, start - MAX_SPAN), end: start }
        : { start: end, end: Math.min(end + MAX_SPAN, upper) };
      if (ordered(bounds.start, bounds.end) && await load(identity, bounds, null)) excerptInput.focus();
    }

    function selectText() {
      if (!page || saving || request) return;
      const start = page.boundaries[excerptInput.selectionStart];
      const end = page.boundaries[excerptInput.selectionEnd];
      if (!ordered(start, end)) {
        saveStatus.textContent = "Select a nonempty span with complete Unicode characters.";
        excerptInput.focus();
        return;
      }
      setBounds({ start: page.start + start, end: page.start + end });
      saveStatus.textContent = "";
      sync();
    }

    async function publish() {
      const candidate = draft();
      if (!candidate || request || saving || identical(lastSaved, candidate)) return;
      saving = true;
      saveStatus.textContent = "Saving the verified anchor…";
      sync();
      try {
        const receipt = await save(candidate);
        if (!DIGEST.test(receipt?.anchor_id) || !identical(receipt.anchor, candidate)
            || receipt.anchor.offset_unit !== "unicode_codepoint") {
          throw new Error("The save response did not confirm the approved anchor. Inspect the workspace before retrying.");
        }
        lastSaved = candidate;
        if (!destroyed) {
          saveStatus.textContent = "Exact anchor saved. Next: use this passage and its source in an inquiry.";
          originNote.hidden = true;
          saved.replaceChildren(node("strong", "Saved anchor"), node("code", receipt.anchor_id));
          saved.hidden = false;
        }
        try {
          await onSaved?.(receipt);
        } catch {
          if (!destroyed) saveStatus.textContent = "Exact anchor saved. The workspace view could not refresh.";
        }
      } catch (error) {
        if (!destroyed) saveStatus.textContent = error instanceof Error ? error.message : "Anchor save failed.";
      } finally {
        saving = false;
        if (!destroyed) sync();
      }
    }

    openForm.addEventListener("submit", (event) => {
      event.preventDefault();
      void open(sourceInput.value);
    });
    for (const field of [startInput, endInput]) {
      field.addEventListener("input", () => {
        saveStatus.textContent = "";
        sync();
      });
    }
    sync();
    if (documentId) void open(documentId);
    return {
      open,
      destroy() {
        destroyed = true;
        request?.abort();
        panel.remove();
      },
    };
  }

  window.FolioAnchorAuthoring = Object.freeze({ mount });
})();
