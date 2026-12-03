(() => {
  "use strict";

  const formats = new Set(["txt", "md", "docx", "pdf"]);
  const number = new Intl.NumberFormat().format;
  const node = (tag, text, className) => {
    const element = document.createElement(tag);
    if (text !== undefined) element.textContent = text;
    if (className) element.className = className;
    return element;
  };
  function button(text, action) {
    const element = node("button", text);
    element.type = "button";
    element.addEventListener("click", action);
    return element;
  }

  function mount(host, {api, inspect, onChanged, onMode}) {
    let state;
    let anchors;
    let inquiries;
    let anchorHost;
    let inquiryHost;

    async function request(path, {params = {}, body, type, signal} = {}) {
      if (!state?.writable || !state.token) throw new Error("Authoring is disabled on this server.");
      const query = new URLSearchParams(params);
      const headers = {Accept: "application/json", "X-Folio-Token": state.token};
      if (type) headers["Content-Type"] = type;
      const response = await fetch(path + (query.size ? "?" + query : ""), {
        method: body === undefined ? "GET" : "POST", body, headers,
        credentials: "omit", cache: "no-store", signal,
      });
      const data = await response.json();
      if (!response.ok) {
        throw Object.assign(new Error(data.error?.message ?? "The local authoring request failed."),
          {retryable: response.status === 503});
      }
      return data;
    }

    function post(path, body) {
      return request(path, {body: JSON.stringify(body), type: "application/json"});
    }

    function importP3IF(file, {preview, signal} = {}) {
      const path = preview ? "/api/authoring/p3if-preview" : "/api/authoring/p3if";
      return request(path, {body: file, type: "application/octet-stream", signal});
    }

    async function changed() {
      await onChanged();
      await inquiries?.refresh();
    }

    function focusPanel(panel) {
      panel.scrollIntoView({block: "start"});
      panel.focus({preventScroll: true});
    }

    function openAnchor(identity, bounds, options = {}) {
      if (!anchors) return;
      if (options.origin) location.hash = "#authoring";
      focusPanel(anchorHost);
      void anchors.open(identity, bounds, options);
    }

    function useInInquiry(entry) {
      if (!inquiries) return false;
      inquiries.reset();
      const selected = inquiries.includeFramework(entry);
      location.hash = "#authoring";
      window.requestAnimationFrame(() => focusPanel(inquiryHost));
      return selected;
    }

    function useChangeInInquiry(draft) {
      if (!inquiries?.includeChange(draft)) return false;
      location.hash = "#authoring";
      window.requestAnimationFrame(() => focusPanel(inquiryHost));
      return true;
    }

    function ingestPanel() {
      const panel = node("section", undefined, "author-ingest");
      const form = node("form", undefined, "author-ingest-form");
      const label = node("label", "Local source file");
      const file = node("input");
      file.type = "file";
      file.accept = ".txt,.md,.docx,.pdf";
      file.required = true;
      label.append(file);
      const submit = node("button", "Ingest document");
      submit.type = "submit";
      form.append(label, submit);
      const status = node("p", undefined, "muted");
      status.setAttribute("role", "status");
      const receipt = node("div", undefined, "author-receipt");
      panel.append(node("h3", "Ingest a document"), node("p",
        `Choose a TXT, Markdown, DOCX, or PDF file up to ${number(state.max_document_bytes / (1024 * 1024))} MiB. FOLIO retains the original bytes and its parser’s exact extracted text.`, "muted"),
        form, status, receipt);
      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const source = file.files[0];
        const format = source?.name.split(".").at(-1).toLowerCase();
        if (!source || !formats.has(format) || !source.name.includes(".")) {
          status.textContent = "Choose a file with a .txt, .md, .docx, or .pdf extension.";
          return;
        }
        if (source.size > state.max_document_bytes) {
          status.textContent = "The source exceeds this server’s upload limit.";
          return;
        }
        file.disabled = submit.disabled = true;
        receipt.replaceChildren();
        status.textContent = "Verifying and retaining the selected file…";
        try {
          const result = await request("/api/authoring/documents", {
            params: {format}, body: source, type: "application/octet-stream",
          });
          status.textContent = "Document retained.";
          receipt.append(node("p", source.name), node("code", result.document_id),
            button("Select an anchor", () => openAnchor(result.document_id)),
            button("Inspect document", () => inspect(result.document_id)));
          void changed();
          file.value = "";
        } catch (failure) {
          status.textContent = failure.message;
        } finally {
          file.disabled = submit.disabled = false;
        }
      });
      return panel;
    }

    function draw() {
      const ingest = ingestPanel();
      anchorHost = node("div", undefined, "author-stage");
      inquiryHost = node("div", undefined, "author-stage");
      anchorHost.tabIndex = inquiryHost.tabIndex = -1;
      const retained = node("div", undefined, "author-receipt");
      const steps = node("div", undefined, "author-steps");
      steps.append(ingest, anchorHost, retained, inquiryHost);
      host.replaceChildren(steps);

      anchors = window.FolioAnchorAuthoring.mount(anchorHost, {
        api,
        save: (selection) => post("/api/authoring/anchors", selection),
        onSaved: (receipt) => {
          retained.replaceChildren(
            node("p", `Anchor ${receipt.anchor_id.slice(0, 12)} retained. Next: select it in a new inquiry, then publish the inquiry to assess and review it.`, "muted"),
            button("Use this passage and source in inquiry", () => {
              inquiries.reset();
              if (inquiries.includeAnchor(receipt.anchor_id, receipt.anchor)) focusPanel(inquiryHost);
            }), button("Inspect saved anchor", () => inspect(receipt.anchor_id)));
          void changed();
        },
      });
      inquiries = window.FolioInquiryAuthoring.mount(inquiryHost, {
        loadChoices: (kind, {offset, documentId}) => request("/api/authoring/choices", {
          params: documentId ? {kind, offset, document_id: documentId} : {kind, offset},
        }),
        createInquiry: (specification) => post("/api/authoring/inquiries", specification),
        openInquiry: (id) => inspect(id, "inquiry"),
        onCreated: async (receipt) => {
          await inspect(receipt.inquiry_id, "inquiry");
          await onChanged();
        },
      });
    }

    async function start() {
      try {
        state = await api("/api/authoring");
        if (state.writable) draw();
        else {
          const info = node("p", "Authoring is disabled. To enable local writes, start FOLIO with ", "notice");
          info.append(node("code", "folio serve --write"), ".");
          host.replaceChildren(info);
        }
        onMode(state.writable, state.max_p3if_bytes);
      } catch (failure) {
        host.replaceChildren(node("p", failure.message, "notice"), button("Check authoring access", start));
      }
    }

    void start();
    return {
      openAnchor, writable: () => Boolean(anchors), post, importP3IF, useInInquiry, useChangeInInquiry,
      read: (path, params, signal) => request(path, {params, signal}),
    };
  }

  window.FolioAuthoring = Object.freeze({mount});
})();
