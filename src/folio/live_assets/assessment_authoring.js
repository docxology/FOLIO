/* Assessment forms use exact retained IDs and the dashboard's local write capability. */
(() => {
  "use strict";

  const states = ["observed", "conflicting", "not_observed", "not_applicable", "not_assessed", "abstained"];
  const stances = ["unspecified", "endorses", "rejects", "mixed", "neutral"];
  const engagement = ["unspecified", "substantive", "mentions"];
  const relations = ["support", "challenge", "mixed", "contextual"];
  const words = (value) => String(value).replaceAll("_", " ");
  const short = (id) => id.slice(0, 12);
  const isJudgment = (state) => state === "observed" || state === "conflicting";
  const MAX_OBSERVATIONS = 100;
  const MAX_CITATIONS = 20;
  const MAX_TOTAL_CITATIONS = 200;

  const STATUS = Object.freeze({
    unreviewed: "Unreviewed", changes_requested: "Changes requested", approved: "Approved", rejected: "Rejected",
  });
  const statusLabel = (value) => STATUS[value] ?? String(value).replaceAll("_", " ");

  function node(tag, value, className) {
    const element = document.createElement(tag);
    if (value !== undefined) element.textContent = value;
    if (className) element.className = className;
    return element;
  }

  function button(label, action) {
    const control = node("button", label);
    control.type = "button";
    control.addEventListener("click", action);
    return control;
  }

  function option(value, label, disabled = false) {
    const element = node("option", label);
    element.value = value;
    element.disabled = disabled;
    return element;
  }

  function select(values, placeholder) {
    const control = node("select");
    if (placeholder) control.append(option("", placeholder));
    for (const value of values) control.append(option(value, words(value)));
    return control;
  }

  function field(label, control) {
    const wrapper = node("label", undefined, "assessment-field");
    wrapper.append(node("span", label), control);
    return wrapper;
  }

  function input(maximum, rows = 0) {
    const control = node(rows ? "textarea" : "input");
    if (rows) control.rows = rows;
    control.maxLength = maximum;
    return control;
  }

  function status() {
    const element = node("p", undefined, "muted assessment-status");
    element.setAttribute("role", "status");
    return element;
  }

  function group(title, body) {
    const element = node("fieldset", undefined, "assessment-group");
    element.append(node("legend", title), body);
    return element;
  }

  function passageLabel(passage) {
    const range = passage.start === null || passage.end === null
      ? "Passage" : `Passage [${passage.start}, ${passage.end})`;
    const eligibility = passage.citation_eligibility === "verified"
      ? "" : ` · ${words(passage.citation_eligibility)}`;
    return `${range} · ${short(passage.id)}${eligibility}`;
  }

  function makePassageChoices(control, passages, placeholder, requireVerified = true) {
    control.replaceChildren(option("", placeholder), ...passages.map((item) =>
      option(item.id, passageLabel(item), requireVerified && item.citation_eligibility !== "verified")));
  }

  function mount(host, {inquiryId, api, post, provenance, inspectRecord, onChanged}) {
    const panel = node("div", undefined, "assessment-authoring");
    const intro = node("p",
      "Choose an exact passage and frame from this inquiry. Keep the observation, citation relation, and review decision separate.",
      "muted");
    const contextStatus = status();
    contextStatus.tabIndex = -1;
    const passage = select([], "Choose an inquiry passage");
    const frame = select([], "Choose an inquiry frame");
    const contextChoices = node("div", undefined, "assessment-grid");
    contextChoices.append(field("Assessment passage", passage), field("Assessment frame", frame));
    const refresh = button("Reload assessment context", () => void loadOptions());
    const selectedProof = node("div");
    const receipt = node("div", undefined, "assessment-receipt");
    receipt.tabIndex = -1;
    receipt.setAttribute("role", "status");
    const editor = node("div");
    const records = node("section", undefined, "assessment-records");
    editor.hidden = records.hidden = true;
    panel.append(intro, contextChoices, refresh, contextStatus, selectedProof, receipt, editor, records);
    host.append(panel);

    let passages = [];
    let frames = [];
    let readController;
    let loading = false;
    let busy = false;
    let revision;
    let currentOffset = 0;
    const contextURL = `/api/authoring/assessment-context/${inquiryId}`;

    function stillHere() {
      return panel.isConnected;
    }

    function lock(value) {
      busy = value;
      passage.disabled = frame.disabled = refresh.disabled = loading || busy || Boolean(revision);
      records.inert = loading || busy || Boolean(revision);
    }

    function beginRead() {
      readController?.abort();
      readController = new AbortController();
      loading = true;
      lock(busy);
      return readController;
    }

    function finishRead(request) {
      if (request !== readController) return;
      loading = false;
      lock(busy);
    }

    async function exact(id, signal, params) {
      const data = await provenance(id, signal, params);
      if (data.source_status !== "verified" || data.excerpt?.anchor_id !== id) {
        throw new Error("The passage failed exact source verification.");
      }
      return data.excerpt;
    }

    function proof(firstPage, retained = false) {
      const item = node("div", undefined, "assessment-proof");
      const message = status();
      const quotation = node("blockquote");
      const bounds = status();
      const metadata = node("dl", undefined, "facts");
      const pager = node("div", undefined, "pager");
      item.append(bounds, quotation, metadata, pager, message);
      let current = firstPage;
      let pending = false;

      async function page(start, end) {
        if (pending) return;
        pending = true;
        item.setAttribute("aria-busy", "true");
        try {
          const result = await exact(firstPage.anchor_id, undefined, {start, end});
          if (item.isConnected) {
            current = result;
            draw();
          }
        } catch (failure) {
          message.textContent = failure.message;
        } finally {
          pending = false;
          item.removeAttribute("aria-busy");
        }
      }

      function draw() {
        const excerpt = current;
        bounds.textContent = `Verified replay · Unicode codepoints [${excerpt.start}, ${excerpt.end})`;
        quotation.textContent = excerpt.exact;
        const rows = [
          ["Anchor SHA-256", node("code", excerpt.anchor_id)],
          ["Source SHA-256", node("code", excerpt.source_sha256)],
          ["Text SHA-256", node("code", excerpt.text_sha256)],
          ["Parser", node("span", `${excerpt.parser.name} ${excerpt.parser.version} · ${excerpt.parser.encoding}`)],
          ["Locators", node("span", excerpt.locators.join(" · ") || "None for this span")],
        ];
        metadata.replaceChildren();
        for (const [label, content] of rows) {
          const description = node("dd");
          description.append(content);
          metadata.append(node("dt", label), description);
        }
        pager.replaceChildren();
        if (excerpt.previous_start !== null) {
          pager.append(button("Previous exact citation excerpt",
            () => void page(excerpt.previous_start, excerpt.start)));
        }
        if (excerpt.next_start !== null) {
          pager.append(button("Next exact citation excerpt",
            () => void page(excerpt.next_start, Math.min(excerpt.next_start + 4096, excerpt.scope_end))));
        }
        if (retained) pager.append(button("Inspect exact provenance", () => inspectRecord(excerpt.anchor_id)));
        message.textContent = "";
      }

      draw();
      return item;
    }

    function revealProof(id, container, loadButton, error, retained) {
      if (loadButton.disabled) return;
      loadButton.disabled = true;
      error.textContent = "Replaying the retained source…";
      void exact(id).then((excerpt) => {
        if (!container.isConnected) return;
        container.replaceChildren(proof(excerpt, retained));
        error.textContent = "";
      }).catch((failure) => {
        error.textContent = failure.message;
        loadButton.disabled = false;
      });
    }

    function previewButton(id, label, retained = true) {
      const box = node("div");
      const output = node("div");
      const message = status();
      const load = button(label, () => revealProof(id, output, load, message, retained));
      box.append(load, message, output);
      return box;
    }

    async function loadOptions() {
      const request = beginRead();
      contextStatus.textContent = "Reading declared passages and frames…";
      try {
        const data = await api(contextURL, {}, request.signal);
        if (request.signal.aborted || !stillHere()) return;
        passages = data.passages;
        frames = data.frames;
        const previousPassage = passage.value;
        const previousFrame = frame.value;
        makePassageChoices(passage, passages, "Choose an inquiry passage", false);
        frame.replaceChildren(option("", "Choose an inquiry frame"), ...frames.map((item) =>
          option(item.id, `${item.label} · rubric ${item.rubric_version}`)));
        const eligible = passages.filter((item) => item.citation_eligibility === "verified");
        if (passages.some((item) => item.id === previousPassage)) passage.value = previousPassage;
        else if (eligible.length === 1) passage.value = eligible[0].id;
        else if (passages.length === 1) passage.value = passages[0].id;
        if (frames.some((item) => item.id === previousFrame)) frame.value = previousFrame;
        else if (frames.length === 1) frame.value = frames[0].id;
        if (!passages.length || !frames.length) {
          contextStatus.textContent = "This inquiry needs a verified selected passage and an available frame.";
          editor.hidden = records.hidden = true;
          selectedProof.replaceChildren();
          return;
        }
        await loadPair();
      } catch (failure) {
        if (!request.signal.aborted) contextStatus.textContent = failure.message;
      } finally {
        finishRead(request);
      }
    }

    async function loadPair(keepEditor = false, offset = 0) {
      const request = beginRead();
      if (!keepEditor) {
        receipt.replaceChildren();
        editor.hidden = true;
        selectedProof.replaceChildren();
      }
      records.hidden = true;
      const anchorId = passage.value;
      const frameId = frame.value;
      try {
        if (!anchorId || !frameId) {
          contextStatus.textContent = "Choose a passage and frame to see its positions and assessments.";
          return;
        }
        contextStatus.textContent = "Reading assessment context…";
        const data = await api(contextURL, {anchor_id: anchorId, frame_id: frameId, offset}, request.signal);
        if (request.signal.aborted || !stillHere()) return;
        currentOffset = data.offset;
        renderRecords(data);
        records.hidden = false;
        if (!keepEditor) {
          const excerpt = await exact(anchorId, request.signal);
          if (request.signal.aborted || !stillHere()) return;
          selectedProof.replaceChildren(proof(excerpt));
          editor.replaceChildren(makeEditor(anchorId, frameId, data.positions));
          editor.hidden = false;
        }
        contextStatus.textContent = "";
      } catch (failure) {
        if (!request.signal.aborted) contextStatus.textContent = failure.message;
      } finally {
        finishRead(request);
      }
    }

    function newObservation(position, remove, updateClaim, countCitations, inherited) {
      const box = node("div", undefined, "assessment-observation");
      const label = node("div", undefined, "result-header");
      label.append(node("strong", position.label), button("Remove observation", remove));
      const state = select(states, "Choose an observation state");
      const stance = select(stances);
      const depth = select(engagement);
      const uncertainty = input(1000, 2);
      const confidence = node("input");
      confidence.type = "number";
      confidence.min = "0";
      confidence.max = "1";
      confidence.step = "any";
      const dimensions = node("div", undefined, "assessment-grid");
      dimensions.append(field("Observation state", state), field("Stance", stance),
        field("Engagement", depth), field("Assessor confidence (0–1)", confidence));
      const cite = select([], "Choose a verified passage");
      makePassageChoices(cite, passages, "Choose a verified passage");
      if (passages.filter((item) => item.citation_eligibility === "verified").length === 1) {
        cite.value = passages.find((item) => item.citation_eligibility === "verified").id;
      }
      const relation = select(relations, "Choose its relation");
      const picks = node("div", undefined, "assessment-grid");
      picks.append(field("Citation passage", cite), field("Citation relation", relation));
      const selected = new Map();
      const citationList = node("div", undefined, "assessment-citations");
      const citationMessage = status();

      function addCitation(key, citation, eligible, excerpt) {
        const row = node("div");
        const summary = node("div", undefined, "result-header");
        summary.append(node("strong", `Citation · ${words(citation.relation)} · ${short(key)}`),
          button("Remove citation", () => {
            selected.delete(key);
            row.remove();
            updateClaim();
          }));
        row.append(summary);
        if (eligible) {
          row.append(excerpt ? proof(excerpt) : previewButton(citation.anchor_id,
            `Verify exact citation · ${words(citation.relation)} · ${short(citation.anchor_id)}`, false));
        } else {
          row.append(node("p", "This inherited citation is unavailable for this inquiry. Remove or replace it before saving.", "notice"));
        }
        selected.set(key, {citation, eligible});
        citationList.append(row);
        updateClaim();
      }

      const add = button("Add citation", async () => {
        const id = cite.value;
        const role = relation.value;
        if (!id || !role) {
          citationMessage.textContent = "Choose a citation passage and its relation.";
          return;
        }
        const duplicate = [...selected.values()].some(({citation}) => citation.anchor_id === id);
        if (duplicate || selected.size >= MAX_CITATIONS || countCitations() >= MAX_TOTAL_CITATIONS) {
          citationMessage.textContent = duplicate
            ? "This exact passage is already attached to this observation." : "The citation limit has been reached.";
          return;
        }
        add.disabled = true;
        citationMessage.textContent = "Checking the exact quotation…";
        try {
          const excerpt = await exact(id);
          if (!box.isConnected) return;
          if (countCitations() >= MAX_TOTAL_CITATIONS) {
            citationMessage.textContent = "The assessment has reached its citation limit.";
            return;
          }
          addCitation(id, {anchor_id: id, relation: role}, true, excerpt);
          citationMessage.textContent = "Exact citation attached.";
        } catch (failure) {
          citationMessage.textContent = failure.message;
        } finally {
          add.disabled = false;
        }
      });
      const citations = group("Exact citations", node("div"));
      citations.lastElementChild.append(picks, add, citationMessage, citationList);
      function updateDimensions() {
        const enabled = isJudgment(state.value);
        stance.disabled = depth.disabled = confidence.disabled = !enabled;
        if (!enabled) {
          stance.value = depth.value = "unspecified";
          confidence.value = "";
        }
      }
      state.addEventListener("change", updateDimensions);
      if (inherited) {
        const prior = inherited.observation;
        state.value = prior.state;
        stance.value = prior.stance;
        depth.value = prior.engagement;
        uncertainty.value = prior.expressed_uncertainty ?? "";
        confidence.value = prior.assessor_confidence === null ? "" : String(prior.assessor_confidence);
        for (const id of prior.evidence_ids) {
          const citation = inherited.citations.get(id);
          const eligible = citation?.citation_eligibility === "verified" && passages.some((item) =>
            item.id === citation.anchor_id && item.citation_eligibility === "verified");
          addCitation(id, {anchor_id: citation?.anchor_id, relation: citation?.relation ?? "unavailable"}, eligible);
        }
      }
      updateDimensions();
      box.append(label, node("p", position.definition), node("p", position.scope, "muted"),
        dimensions, field("Expressed uncertainty (optional)", uncertainty), citations);
      return {
        box,
        count: () => selected.size,
        pending: () => add.disabled,
        value() {
          if (!state.value) throw new Error(`Choose an observation state for ${position.label}.`);
          if (isJudgment(state.value) && !selected.size) {
            throw new Error(`Add at least one exact citation for ${position.label}.`);
          }
          if ([...selected.values()].some(({eligible}) => !eligible)) {
            throw new Error(`Remove or replace unavailable citations for ${position.label}.`);
          }
          const citations = [...selected.values()].map(({citation}) => citation);
          if (citations.length > MAX_CITATIONS || new Set(citations.map((citation) => citation.anchor_id)).size !== citations.length) {
            throw new Error(`Use at most ${MAX_CITATIONS} distinct passages for ${position.label}.`);
          }
          return {
            position_key: position.key, state: state.value, stance: stance.value, engagement: depth.value,
            expressed_uncertainty: uncertainty.value.trim() || null,
            assessor_confidence: confidence.value === "" ? null : confidence.valueAsNumber,
            citations,
          };
        },
      };
    }

    function makeEditor(anchorId, frameId, positions, prior) {
      const form = node("form", undefined, "assessment-form");
      const author = input(160);
      const rationale = input(4000, 3);
      const applicability = select(["applicable", "not_applicable", "undetermined"], "Choose applicability");
      const basics = node("div", undefined, "assessment-grid");
      basics.append(field("Assessor", author), field("Applicability", applicability));
      const position = select([], "Choose a frame position");
      const chosen = new Map();
      const observations = node("div", undefined, "assessment-observations");
      const message = status();
      const speaker = input(160);
      const claimType = select(["empirical", "causal", "predictive", "normative", "definitional"], "Choose a claim type");
      const attribution = select(["unknown", "author", "quoted"]);
      const claimGrid = node("div", undefined, "assessment-grid");
      claimGrid.append(field("Claim speaker", speaker), field("Claim type", claimType), field("Claim attribution", attribution));
      const claim = group("Claim cited by this assessment", claimGrid);
      claim.hidden = true;
      const countCitations = () => [...chosen.values()].reduce((total, row) => total + row.count(), 0);
      const updateClaim = () => { claim.hidden = countCitations() === 0 && !prior?.claim; };
      const refreshPositions = () => {
        position.replaceChildren(option("", "Choose a frame position"), ...positions.map((item) =>
          option(item.key, item.label, chosen.has(item.key))));
        add.disabled = chosen.size >= Math.min(MAX_OBSERVATIONS, positions.length);
      };
      function appendObservation(item, inherited) {
        const row = newObservation(item, () => {
          chosen.delete(item.key);
          row.box.remove();
          refreshPositions();
          updateClaim();
        }, updateClaim, countCitations, inherited);
        chosen.set(item.key, row);
        observations.append(row.box);
        refreshPositions();
        updateClaim();
      }
      const add = button("Add observation", () => {
        const item = positions.find((entry) => entry.key === position.value);
        if (!item || chosen.has(item.key) || chosen.size >= MAX_OBSERVATIONS) {
          message.textContent = "Choose an unused frame position.";
          return;
        }
        appendObservation(item);
        message.textContent = "";
      });
      const positionTools = node("div", undefined, "assessment-tools");
      positionTools.append(field("Frame position", position), add);
      const submit = node("button", prior ? "Save assessment revision" : "Save assessment", "assessment-primary");
      submit.type = "submit";
      const content = node("div", undefined, "assessment-stack");
      if (prior) {
        const previous = prior.assessment;
        author.value = prior.assessor ?? "";
        rationale.value = previous.rationale;
        applicability.value = previous.applicability;
        if (prior.claim) {
          speaker.value = prior.claim.speaker;
          claimType.value = prior.claim.claim_type;
          attribution.value = prior.claim.attribution;
        }
        const citations = new Map(prior.citations.map((item) => [item.id, item]));
        for (const observation of previous.observations) {
          const item = positions.find((entry) => entry.key === observation.position_key)
            ?? {key: observation.position_key, label: observation.position_key,
              definition: "This retained position is unavailable in the current frame.", scope: ""};
          appendObservation(item, {observation, citations});
        }
        updateClaim();
        content.append(node("p", "This revision keeps the selected assessment passage and frame. Edit its observations and citations to address the review.", "muted"),
          node("p", `Changes requested by ${previous.review.reviewer}: ${previous.review.note}`),
          node("code", prior.assessment_id));
      }
      content.append(node("p", "The saved assessment starts unreviewed. Leave unspecified dimensions blank when the source gives no basis for judgment.", "muted"),
        basics, field("Assessment rationale", rationale), positionTools, observations, claim);
      const fields = group(prior ? "Revise assessment" : "New assessment", content);
      const controls = node("div", undefined, "assessment-tools");
      controls.append(submit);
      const cancel = prior ? button("Cancel revision", () => endRevision(true)) : null;
      if (cancel) controls.append(cancel);
      form.append(fields, controls, message);
      refreshPositions();

      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (busy || loading) return;
        let items;
        try {
          if (!author.value.trim() || !rationale.value.trim() || !applicability.value) {
            throw new Error("Enter an assessor, applicability, and rationale.");
          }
          if (!chosen.size || [...chosen.values()].some((row) => row.pending())) {
            throw new Error("Add an observation and let any citation checks finish.");
          }
          if (chosen.size > MAX_OBSERVATIONS || countCitations() > MAX_TOTAL_CITATIONS) {
            throw new Error("Reduce the number of observations or citations before saving.");
          }
          items = [...chosen.values()].map((row) => row.value());
          if (applicability.value === "not_applicable" && items.some((item) => isJudgment(item.state))) {
            throw new Error("An inapplicable assessment cannot contain an observed or conflicting position.");
          }
          if (!claim.hidden && (!speaker.value.trim() || !claimType.value)) {
            throw new Error("Identify the cited claim’s speaker and claim type.");
          }
        } catch (failure) {
          message.textContent = failure.message;
          return;
        }
        submit.disabled = fields.disabled = true;
        if (cancel) cancel.disabled = true;
        lock(true);
        message.textContent = prior ? "Rechecking citations and retaining the revision…"
          : "Rechecking citations and retaining the assessment…";
        try {
          const result = await post(prior ? "/api/authoring/assessment-revisions" : "/api/authoring/assessments", {
            inquiry_id: inquiryId, anchor_id: anchorId, frame_id: frameId, assessor: author.value.trim(),
            applicability: applicability.value, rationale: rationale.value.trim(), observations: items,
            ...(prior && {assessment_id: prior.assessment_id}),
            ...(!claim.hidden && {claim: {
              speaker: speaker.value.trim(), claim_type: claimType.value, attribution: attribution.value,
            }}),
          });
          if (!stillHere()) return;
          if (prior) {
            endRevision();
            showReceipt("Assessment revision retained · Unreviewed", result.assessment_id,
              `Revision of ${short(prior.assessment_id)}. Next: a reviewer re-reviews this revision.`);
          } else {
            showReceipt("Assessment retained · Unreviewed", result.assessment_id,
              "Next: open its card below and choose Review this assessment.");
            form.reset();
            chosen.clear();
            observations.replaceChildren();
            refreshPositions();
            updateClaim();
            message.textContent = "Assessment retained.";
          }
          await loadPair(true);
          if (stillHere()) receipt.focus();
          await onChanged();
        } catch (failure) {
          message.textContent = failure.message;
        } finally {
          submit.disabled = fields.disabled = false;
          if (cancel) cancel.disabled = false;
          lock(false);
        }
      });
      return form;
    }

    function beginRevision(item, positions, opener) {
      if (busy || loading || revision) return;
      const form = makeEditor(passage.value, frame.value, positions, item);
      revision = {previous: editor.firstElementChild, opener};
      editor.replaceChildren(form);
      editor.hidden = false;
      lock(busy);
      form.querySelector("input").focus();
    }

    function endRevision(restoreFocus = false) {
      const {previous, opener} = revision;
      revision = undefined;
      editor.replaceChildren(...(previous ? [previous] : []));
      editor.hidden = !previous;
      lock(busy);
      if (restoreFocus) opener.focus();
    }

    function showReceipt(label, id, next) {
      receipt.replaceChildren(node("strong", label), node("code", id));
      if (next) receipt.append(node("p", next, "muted"));
      receipt.append(button("Inspect retained record", () => inspectRecord(id)));
    }

    function reviewForm(item) {
      const rereview = Boolean(item.assessment.revision_of);
      const form = node("form", undefined, "assessment-form");
      const reviewer = input(160);
      const decision = select(["approved", "rejected", "changes_requested"], "Choose a decision");
      const note = input(4000, 3);
      const choices = node("div", undefined, "assessment-grid");
      choices.append(field("Reviewer", reviewer), field("Review decision", decision));
      const submit = node("button", rereview ? "Publish re-review" : "Publish review", "assessment-primary");
      submit.type = "submit";
      const content = node("div", undefined, "assessment-stack");
      content.append(node("p", "This decision appends an assessment version linked to the assessment you are reviewing.", "muted"),
        choices, field("Review note", note));
      const fields = group("Review decision", content);
      const message = status();
      form.append(fields, submit, message);
      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (busy || loading) return;
        if (!reviewer.value.trim() || !decision.value || !note.value.trim()) {
          message.textContent = "Enter a reviewer, decision, and note.";
          return;
        }
        submit.disabled = fields.disabled = true;
        lock(true);
        message.textContent = "Rechecking the exact citations and retaining the decision…";
        try {
          const result = await post("/api/authoring/reviews", {
            inquiry_id: inquiryId, assessment_id: item.assessment_id, reviewer: reviewer.value.trim(),
            status: decision.value, note: note.value.trim(),
          });
          if (!stillHere()) return;
          const decided = result.assessment.review.status;
          showReceipt(`${rereview ? "Re-review" : "Review"} retained · ${statusLabel(decided)}`, result.assessment_id, {
            changes_requested: "Next: the assessor chooses Revise this assessment on the current card.",
            approved: "Decision recorded. This approved version is now the current assessment.",
            rejected: "Decision recorded. The rejected version remains inspectable in the history.",
          }[decided]);
          await loadPair(true);
          if (stillHere()) receipt.focus();
          await onChanged();
        } catch (failure) {
          message.textContent = failure.message;
        } finally {
          submit.disabled = fields.disabled = false;
          lock(false);
        }
      });
      return form;
    }

    function lineage(assessment, known) {
      if (!assessment.revision_of) return null;
      const prior = known.get(assessment.revision_of);
      const priorStatus = prior ? statusLabel(prior.assessment.review.status) : "status on another page";
      return assessment.review.status === "unreviewed"
        ? `Revision of ${short(assessment.revision_of)} (${priorStatus})`
        : `Review decision on ${short(assessment.revision_of)} (${priorStatus})`;
    }

    function assessmentCard(item, positions, current, known = new Map()) {
      const assessment = item.assessment;
      const review = assessment.review;
      const assessor = item.assessor ?? "Assessor unavailable";
      const card = node("details", undefined, "assessment-card");
      const detail = node("div", undefined, "assessment-stack");
      const summary = node("summary");
      const origin = lineage(assessment, known);
      summary.append(node("span", statusLabel(review.status), `assessment-badge assessment-badge-${review.status}`),
        ` ${assessor} · ${short(item.assessment_id)}${origin ? ` · ${origin}` : ""}`);
      card.append(summary, detail);
      const citations = new Map(item.citations.map((citation) => [citation.id, citation]));
      detail.append(
        node("p", `${assessor} · ${item.created_at ?? "Time unavailable"} · ${words(assessment.applicability)}`, "muted"),
        node("p", assessment.rationale || "No rationale recorded."),
        node("code", item.assessment_id),
        button("Inspect assessment record", () => inspectRecord(item.assessment_id)),
      );
      if (item.authored_inquiry_id) {
        detail.append(button(`Authored in inquiry ${short(item.authored_inquiry_id)}`,
          () => inspectRecord(item.authored_inquiry_id)));
      }
      for (const observation of assessment.observations) {
        const name = positions.find((position) => position.key === observation.position_key)?.label
          ?? observation.position_key;
        const row = node("div", undefined, "assessment-review-observation");
        const facts = [observation.state, observation.stance, observation.engagement].map(words);
        if (observation.assessor_confidence !== null) facts.push(`confidence ${observation.assessor_confidence}`);
        row.append(node("strong", name), node("p", facts.join(" · "), "muted"));
        if (observation.expressed_uncertainty) row.append(node("p", observation.expressed_uncertainty));
        for (const id of observation.evidence_ids) {
          const citation = citations.get(id);
          if (citation?.anchor_id && citation.citation_eligibility === "verified") {
            row.append(
              previewButton(citation.anchor_id, `Verify exact citation · ${words(citation.relation)} · ${short(citation.anchor_id)}`),
              button(`Inspect evidence ${short(id)}`, () => inspectRecord(id)),
            );
          } else {
            row.append(node("p", `Citation ${short(id)} · ${words(citation?.citation_eligibility ?? "unavailable")}`, "notice"));
          }
        }
        detail.append(row);
      }
      if (review.status !== "unreviewed") {
        detail.append(node("p", `Reviewer: ${review.reviewer} · ${review.reviewed_at}`, "muted"), node("p", review.note));
      }
      if (assessment.revision_of) {
        detail.append(node("p", origin, "assessment-lineage"),
          button("Inspect predecessor assessment", () => inspectRecord(assessment.revision_of)));
      }
      if (current && item.reviewable) {
        const open = button(assessment.revision_of ? "Re-review this assessment" : "Review this assessment", () => {
          const form = reviewForm(item);
          open.replaceWith(form);
          form.querySelector("input").focus();
        });
        detail.append(open);
      } else if (current && review.status === "unreviewed") {
        detail.append(node("p", "Review requires an eligible current assessment and verified exact citations.", "notice"));
      }
      if (current && item.revisable) {
        const revise = button("Revise this assessment", () => beginRevision(item, positions, revise));
        detail.append(revise);
      }
      return card;
    }

    function renderRecords(data) {
      const known = new Map([...data.current, ...data.ambiguous, ...data.historical].map((item) => [item.assessment_id, item]));
      records.replaceChildren(node("h4", "Current assessments"));
      if (!data.current.length) records.append(node("p", data.total
        ? "No current assessments on this page." : "No current assessments for this passage and frame.", "muted"));
      for (const item of data.current) records.append(assessmentCard(item, data.positions, true, known));
      if (data.ambiguous.length) {
        records.append(node("h4", "Ambiguous assessment history"), node("p",
          "These versions have competing successors. Their exact records remain available for inspection.", "notice"));
        for (const item of data.ambiguous) records.append(assessmentCard(item, data.positions, false, known));
      }
      if (data.historical.length) {
        const history = node("details");
        history.append(node("summary", `Assessment history (${data.historical.length})`));
        for (const item of data.historical) history.append(assessmentCard(item, data.positions, false, known));
        records.append(history);
      }
      if (currentOffset || data.next_offset !== null) {
        const navigation = node("div", undefined, "pager");
        const count = data.current.length + data.historical.length + data.ambiguous.length;
        navigation.append(node("span", `${currentOffset + 1}–${currentOffset + count} of ${data.total} assessment versions`, "muted"));
        if (currentOffset) navigation.append(button("Previous assessment versions",
          () => void loadPair(true, Math.max(0, currentOffset - 24))));
        if (data.next_offset !== null) navigation.append(button("Next assessment versions",
          () => void loadPair(true, data.next_offset)));
        records.append(navigation);
      }
    }

    passage.addEventListener("change", () => void loadPair());
    frame.addEventListener("change", () => void loadPair());
    void loadOptions();
    contextStatus.focus({preventScroll: true});
  }

  window.FolioAssessmentAuthoring = Object.freeze({mount});
})();
