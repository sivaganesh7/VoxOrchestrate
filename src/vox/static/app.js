const $ = (id) => document.getElementById(id);
let state;
let health;
let pendingCall;
let reviewTarget;
let apiToken = sessionStorage.getItem("vox-token") || "";
function toast(message) {
  $("toast").textContent = message;
  $("toast").hidden = false;
  setTimeout(() => {
    $("toast").hidden = true;
  }, 6000);
}
async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(apiToken ? { Authorization: `Bearer ${apiToken}` } : {}),
      ...options.headers,
    },
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(
      typeof error.detail === "string"
        ? error.detail
        : `Request failed (${response.status})`,
    );
  }
  return response.json();
}
function el(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}
async function refresh() {
  state = await api("/api/snapshot");
  health = await api("/health");
  $("health").textContent =
    `● ${health.extractor === "demo" ? "Demo extractor" : "LLM extractor"} / ${health.database}`;
  $("m-scheduled").textContent = state.schedule.length;
  $("m-confirmed").textContent = state.visits.filter(
    (v) => v.status === "confirmed",
  ).length;
  const reviews = state.visits.filter((v) =>
    ["human_review", "opted_out"].includes(v.status),
  );
  $("m-review").textContent = reviews.length;
  $("m-waiting").textContent = state.waiting_list.length;
  $("service-date").textContent = state.visits[0]?.service_date || "No visits";
  $("audit-state").textContent =
    `${state.audit_pending} audit documents pending delivery`;
  $("storage-status").textContent = health.mongo_configured
    ? `${health.database} stores bookings. ${state.audit_pending} documents await MongoDB delivery; delivered events are marked below.`
    : `${health.database} stores bookings and audit evidence locally. MongoDB is not configured; pending documents are retained for later delivery.`;
  $("retry-audit").disabled = !health.mongo_configured || !state.audit_pending;
  const selected = $("visit").value;
  $("visit").replaceChildren();
  for (const v of state.visits.filter(
    (v) => !["cancelled", "waitlisted", "opted_out"].includes(v.status),
  )) {
    const customer = state.customers.find((c) => c.id === v.customer_id);
    const option = el(
      "option",
      `${customer.name} · ${v.id} · ${v.appliance.replaceAll("_", " ")} · ${v.status}`,
    );
    option.value = v.id;
    $("visit").append(option);
  }
  if ([...$("visit").options].some((o) => o.value === selected))
    $("visit").value = selected;
  $("schedule-body").replaceChildren();
  for (const tech of state.technicians) {
    const row = el("tr");
    row.append(el("td", tech.name));
    for (const slot of [
      "09:00-11:00",
      "11:00-13:00",
      "14:00-16:00",
      "16:00-18:00",
    ]) {
      const cell = el("td");
      const booking = state.schedule.find(
        (s) => s.technician_id === tech.id && s.slot === slot,
      );
      if (booking) {
        const v = state.visits.find((v) => v.id === booking.visit_id);
        const c = state.customers.find((c) => c.id === v.customer_id);
        const card = el("div", undefined, `booking ${v.status}`);
        card.title = v.reason;
        card.append(
          el("strong", `${c.name} · ${v.id}`),
          el("small", v.appliance.replaceAll("_", " ")),
          el("small", v.status.replaceAll("_", " ")),
        );
        cell.append(card);
      } else cell.append(el("div", "Available", "available"));
      row.append(cell);
    }
    $("schedule-body").append(row);
  }
  $("review-list").replaceChildren();
  if (!reviews.length)
    $("review-list").append(
      el(
        "p",
        "All clear. Cases needing judgment will appear here.",
        "review-empty",
      ),
    );
  for (const v of reviews) {
    const card = el("div", undefined, "review-card");
    const copy = el("div", undefined, "review-copy");
    copy.append(
      el(
        "strong",
        `${v.id} · ${state.customers.find((c) => c.id === v.customer_id).name}`,
      ),
      el("p", v.reason),
    );
    card.append(copy);
    for (const [action, label] of [
      ["keep_pending", "Add review note"],
      ["cancel", "Cancel visit"],
    ]) {
      const button = el("button", label);
      button.onclick = () => {
        reviewTarget = { visit: v.id, action };
        $("review-title").textContent = `${label} · ${v.id}`;
        $("review-context").textContent =
          action === "cancel"
            ? "Cancelling releases the reservation and may book an eligible waiting-list customer. Record why the customer’s visit should be cancelled."
            : "Record your follow-up. This keeps the case pending and preserves the reservation.";
        $("review-note").value = "";
        $("review-error").textContent = "";
        $("review-dialog").showModal();
        $("review-note").focus();
      };
      card.append(button);
    }
    $("review-list").append(card);
  }
  $("waiting-list").replaceChildren();
  for (const entry of [...state.waiting_list].sort(
    (a, b) => a.position - b.position,
  )) {
    const visit = state.visits.find((v) => v.id === entry.visit_id);
    const customer = state.customers.find((c) => c.id === visit.customer_id);
    const card = el("article", undefined, "waiting-card");
    card.append(
      el("strong", `${entry.position}. ${customer.name} · ${visit.id}`),
      el("p", visit.appliance.replaceAll("_", " ")),
      el("p", entry.available_slots.join(" / "), "hint"),
      el(
        "span",
        entry.preconsented ? "Advance consent recorded" : "Consent required",
        "pill",
      ),
    );
    $("waiting-list").append(card);
  }
  if (!state.waiting_list.length)
    $("waiting-list").append(el("p", "No customers waiting.", "reason"));
  renderActivity();
}

function renderResult(result) {
  $("result-status").textContent = result.status
    .replaceAll("_", " ")
    .toUpperCase();
  $("result-status").className = `pill status-${result.status}`;
  for (const node of ["calling", "detail", "decision"])
    $(`node-${node}`).classList.toggle("visited", result.route.includes(node));
  $("result").replaceChildren(
    el("p", `${result.visit_id} · Saved response`, "hint"),
    el("p", result.message, "message"),
    el("p", result.reason, "reason"),
    el("p", `Route: ${result.route.join(" → ")}`, "hint"),
  );
  if (result.details) {
    const details = el("dl", undefined, "detail-grid");
    for (const [key, label] of [
      ["problem", "Appliance problem"],
      ["landmark", "Address landmark"],
      ["preferred_slot", "Requested slot"],
      ["language", "Language"],
    ])
      details.append(
        el("dt", label),
        el("dd", result.details[key] || "Needs clarification"),
      );
    $("result").append(details);
  }
  if (result.faq)
    $("result").append(
      el(
        "p",
        `${result.faq.answer} [source: ${result.faq.source_id || "human handoff"}]`,
        "reason",
      ),
    );
  const json = el("details");
  json.append(
    el("summary", "Inspect structured JSON"),
    el("pre", JSON.stringify(result, null, 2), "result-json"),
  );
  $("result").append(json);
}

function renderActivity() {
  const search = $("activity-search").value.toLowerCase().trim();
  $("activity-list").replaceChildren();
  const entries = (state?.activity || []).filter((entry) => {
    const visit = state.visits.find((v) => v.id === entry.document.visit_id);
    const customer = state.customers.find((c) => c.id === visit?.customer_id);
    return `${JSON.stringify(entry.document)} ${customer?.name || ""}`
      .toLowerCase()
      .includes(search);
  });
  for (const entry of entries) {
    const doc = entry.document;
    const row = el("details", undefined, "activity-row");
    const summary = el("summary");
    const visit = state.visits.find((v) => v.id === doc.visit_id);
    const customer = state.customers.find((c) => c.id === visit?.customer_id);
    summary.append(
      el("strong", `${customer?.name || "Customer"} · ${doc.visit_id}`),
      el(
        "span",
        (doc.decision?.status || doc.action || "recorded").replaceAll("_", " "),
        "pill",
      ),
      el("span", new Date(doc.timestamp).toLocaleString(), "muted"),
    );
    row.append(
      summary,
      el("p", doc.note || doc.decision?.reason || "", "reason"),
      el(
        "p",
        `${doc.source || "agent workflow"} · ${entry.delivered ? "Delivered to MongoDB" : "Saved in SQL · delivery pending"}`,
        "hint",
      ),
    );
    for (const line of doc.transcript || [])
      row.append(
        el(
          "p",
          `${line.role}: ${line.text || (line.key ? `Key ${line.key}` : "No answer")}`,
          "transcript-line",
        ),
      );
    if (doc.decision?.route) {
      const open = el("button", "View agent decision");
      open.onclick = () => {
        renderResult(doc.decision);
        $("result").scrollIntoView({ behavior: "smooth", block: "center" });
      };
      row.append(open);
    }
    row.append(el("pre", JSON.stringify(doc, null, 2), "result-json"));
    $("activity-list").append(row);
  }
  if (!entries.length)
    $("activity-list").append(
      el(
        "p",
        search
          ? "No matching activity."
          : "No saved activity yet. Run a conversation to capture the transcript and decision.",
        "review-empty",
      ),
    );
}
const complete =
  "Problem: refrigerator not cooling; landmark: City Library; morning";
const scenarios = {
  confirm: ["V001", "1", complete, "What is the inspection fee?"],
  hindi: ["V001", "1", "समस्या: फ्रिज ठंडा नहीं; पता: मंदिर के पास; सुबह", ""],
  invalid: ["V010", "7", "", ""],
  noanswer: ["V010", "", "", ""],
  cancel: ["V010", "1", "Actually, I will not be home", ""],
  vague: ["V010", "1", "Come sometime after lunch, maybe", ""],
  full: ["V010", "3", complete, ""],
  urgent: ["V010", "1", "There is a burning smell from the appliance", ""],
  unknown: ["V010", "1", complete, "How much will the repair cost?"],
  optout: ["V010", "1", "Do not call me again", ""],
};
$("scenario").onchange = () => {
  const s = scenarios[$("scenario").value];
  if (!s) return;
  if ([...$("visit").options].some((o) => o.value === s[0]))
    $("visit").value = s[0];
  else {
    toast(
      "Scenario customer is no longer active. Use another active visit or a fresh demo database.",
    );
    $("scenario").value = "custom";
    return;
  }
  $("key").value = s[1];
  $("reply").value = s[2];
  $("question").value = s[3];
};
$("call-form").onsubmit = async (event) => {
  event.preventDefault();
  $("run").disabled = true;
  $("run").textContent = "Processing conversation…";
  const input = {
    visit_id: $("visit").value,
    key: $("key").value || null,
    text: $("reply").value,
    question: $("question").value,
  };
  // Reuse the event ID after an uncertain network failure for the same input.
  const signature = JSON.stringify(input);
  if (!pendingCall || pendingCall.signature !== signature)
    pendingCall = {
      signature,
      payload: { ...input, event_id: crypto.randomUUID() },
    };
  try {
    const result = await api("/api/calls", {
      method: "POST",
      body: JSON.stringify(pendingCall.payload),
    });
    pendingCall = null;
    renderResult(result);
    await refresh();
  } catch (e) {
    toast(e.message);
  } finally {
    $("run").disabled = false;
    $("run").textContent = "Run agent workflow →";
  }
};
$("activity-search").oninput = renderActivity;
$("refresh-button").onclick = async () => {
  $("refresh-button").disabled = true;
  try {
    await refresh();
    toast("Workspace refreshed.");
  } catch (e) {
    toast(e.message);
  } finally {
    $("refresh-button").disabled = false;
  }
};
$("review-close").onclick = () => $("review-dialog").close();
$("review-form").onsubmit = async (event) => {
  event.preventDefault();
  const note = $("review-note").value.trim();
  if (note.length < 5) {
    $("review-error").textContent =
      "Enter a meaningful note of at least five characters.";
    return;
  }
  $("review-save").disabled = true;
  try {
    await api(`/api/reviews/${reviewTarget.visit}`, {
      method: "POST",
      body: JSON.stringify({ action: reviewTarget.action, note }),
    });
    $("review-dialog").close();
    await refresh();
    toast("Review decision saved.");
  } catch (e) {
    $("review-error").textContent = e.message;
  } finally {
    $("review-save").disabled = false;
  }
};
$("retry-audit").onclick = async () => {
  $("retry-audit").disabled = true;
  try {
    const result = await api("/api/audit/retry", { method: "POST" });
    await refresh();
    toast(`${result.delivered} audit documents delivered.`);
  } catch (e) {
    toast(e.message);
    $("retry-audit").disabled = false;
  }
};
$("export-button").onclick = async () => {
  try {
    const response = await fetch("/api/schedule.csv", {
      headers: apiToken ? { Authorization: `Bearer ${apiToken}` } : {},
    });
    if (!response.ok)
      throw new Error(
        `Export failed (${response.status}). Check your API token.`,
      );
    const url = URL.createObjectURL(await response.blob());
    const link = el("a");
    link.href = url;
    link.download = "vox-schedule.csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (e) {
    toast(e.message);
  }
};
for (const link of document.querySelectorAll('nav a[href^="#"]'))
  link.onclick = () => {
    document.querySelector("nav .active")?.classList.remove("active");
    link.classList.add("active");
  };
$("token-button").onclick = () => {
  const value = prompt("API token (stored only for this browser session):");
  if (value === null) return;
  apiToken = value;
  sessionStorage.setItem("vox-token", value);
  refresh().catch((e) => toast(e.message));
};
refresh()
  .then(() => {
    const latest = state.activity.find((entry) => entry.document.decision?.route);
    if (latest) renderResult(latest.document.decision);
  })
  .catch((e) => {
    $("health").textContent = "Connection needs attention";
    toast(e.message);
  });
