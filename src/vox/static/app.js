const $ = (id) => document.getElementById(id);
let state;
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
  const health = await api("/health");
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
      button.onclick = async () => {
        const note = prompt(
          "Record the human decision (at least 5 characters):",
        );
        if (!note) return;
        try {
          await api(`/api/reviews/${v.id}`, {
            method: "POST",
            body: JSON.stringify({ action, note }),
          });
          await refresh();
        } catch (e) {
          toast(e.message);
        }
      };
      card.append(button);
    }
    $("review-list").append(card);
  }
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
  else
    toast(
      "Scenario customer is no longer active. Use another active visit or a fresh demo database.",
    );
  $("key").value = s[1];
  $("reply").value = s[2];
  $("question").value = s[3];
};
$("call-form").onsubmit = async (event) => {
  event.preventDefault();
  $("run").disabled = true;
  try {
    const result = await api("/api/calls", {
      method: "POST",
      body: JSON.stringify({
        visit_id: $("visit").value,
        event_id: crypto.randomUUID(),
        key: $("key").value || null,
        text: $("reply").value,
        question: $("question").value,
      }),
    });
    $("result-status").textContent = result.status
      .replaceAll("_", " ")
      .toUpperCase();
    for (const node of ["calling", "detail", "decision"])
      $(`node-${node}`).classList.toggle(
        "visited",
        result.route.includes(node),
      );
    $("result").replaceChildren(
      el("p", result.message, "message"),
      el("p", result.reason, "reason"),
      el("p", `Route: ${result.route.join(" → ")}`, "hint"),
    );
    if (result.faq)
      $("result").append(
        el(
          "p",
          `${result.faq.answer} [source: ${result.faq.source_id || "human handoff"}]`,
          "reason",
        ),
      );
    $("result").append(
      el("pre", JSON.stringify(result, null, 2), "result-json"),
    );
    await refresh();
  } catch (e) {
    toast(e.message);
  } finally {
    $("run").disabled = false;
  }
};
$("token-button").onclick = () => {
  const value = prompt("API token (stored only for this browser session):");
  if (value === null) return;
  apiToken = value;
  sessionStorage.setItem("vox-token", value);
  refresh().catch((e) => toast(e.message));
};
refresh().catch((e) => {
  $("health").textContent = "Connection needs attention";
  toast(e.message);
});
