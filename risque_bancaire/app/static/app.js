const state = { transactions: [], analysts: [], selectedId: null, minimumScore: 0, caseStatus: "", assignedTo: "", priority: "", token: sessionStorage.getItem("sentinel_token"), refreshToken: sessionStorage.getItem("sentinel_refresh_token"), user: null };
const labels = { review: "À examiner", fraud: "Fraude", legitimate: "Légitime" };
const caseLabels = { new: "Nouvelle", assigned: "Assignée", in_progress: "En cours", escalated: "Escaladée", closed: "Clôturée" };
const money = new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR" });

async function request(url, options, retried = false) {
  const settings = { ...(options || {}), headers: { ...((options && options.headers) || {}) } };
  if (state.token) settings.headers.Authorization = `Bearer ${state.token}`;
  let response = await fetch(url, settings);
  if (response.status === 401 && state.refreshToken && !retried && !url.startsWith("/api/auth/")) {
    const renewed = await fetch("/api/auth/refresh", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ refresh_token: state.refreshToken }) });
    if (renewed.ok) {
      const tokens = await renewed.json(); state.token = tokens.access_token; state.refreshToken = tokens.refresh_token;
      sessionStorage.setItem("sentinel_token", state.token); sessionStorage.setItem("sentinel_refresh_token", state.refreshToken);
      return request(url, options, true);
    }
    closeSession();
  }
  if (!response.ok) { const error = new Error("La requête a échoué"); error.status = response.status; throw error; }
  return response.json();
}

async function openSession(token, refreshToken = state.refreshToken) {
  state.token = token;
  state.refreshToken = refreshToken;
  const user = await request("/api/auth/me");
  state.user = user;
  sessionStorage.setItem("sentinel_token", token);
  if (refreshToken) sessionStorage.setItem("sentinel_refresh_token", refreshToken);
  document.body.classList.add("authenticated");
  document.querySelector("#userBadge").textContent = `${user.display_name} · ${user.role}`;
  document.querySelectorAll(".admin-only").forEach(element => element.hidden = user.role !== "admin");
  await Promise.all([load(), loadModelPerformance(), loadModelMonitoring(), user.role === "admin" ? loadAudit() : Promise.resolve()]);
}

function closeSession() {
  state.token = null; state.refreshToken = null; state.user = null; sessionStorage.removeItem("sentinel_token"); sessionStorage.removeItem("sentinel_refresh_token"); document.body.classList.remove("authenticated");
}

async function loadAudit() {
  const payload = await request("/api/audit");
  document.querySelector("#auditLog").innerHTML = payload.items.length ? payload.items.map(event => `<div class="audit-row"><time>${new Date(event.occurred_at).toLocaleString("fr-FR")}</time><strong>${event.username}</strong><span>${event.action}</span><code>${event.resource_id}</code></div>`).join("") : `<p class="detail-meta">Aucune action enregistrée.</p>`;
}

async function load() {
  const query = new URLSearchParams({ minimum_score: state.minimumScore }); if (state.caseStatus) query.set("case_status", state.caseStatus); if (state.assignedTo) query.set("assigned_to", state.assignedTo); if (state.priority) query.set("priority", state.priority);
  const [metrics, payload, analysts] = await Promise.all([
    request("/api/metrics"),
    request(`/api/transactions?${query}`),
    state.analysts.length ? Promise.resolve({ items: state.analysts }) : request("/api/analysts"),
  ]);
  state.analysts = analysts.items;
  const assigneeFilter = document.querySelector("#assigneeFilter"); if (assigneeFilter.options.length <= 3) state.analysts.forEach(item => assigneeFilter.add(new Option(item.display_name, item.username)));
  state.transactions = payload.items;
  renderMetrics(metrics);
  renderWorkflowMetrics(metrics);
  renderTransactions();
  if (state.selectedId) selectTransaction(state.selectedId);
}

async function loadModelPerformance() {
  try {
    const report = await request("/api/model/metrics");
    renderModelPerformance(report);
  } catch {
    document.querySelector("#modelPerformance").innerHTML = `<div class="model-empty"><strong>Aucun modèle entraîné</strong><span>Lancez <code>python -m ml.train</code> pour produire les métriques.</span></div>`;
  }
}

async function loadModelMonitoring() {
  const target = document.querySelector("#modelMonitoring");
  try {
    const [report, history] = await Promise.all([request("/api/model/monitoring"), request("/api/model/monitoring/history?days=30")]);
    const labels = {stable:"Stable", watch:"À surveiller", drift:"Dérive détectée", insufficient_data:"Données insuffisantes"};
    const driftRows = report.data_drift.map(item => `<div class="drift-row"><span>${escapeHtml(item.label)}</span><strong>${item.psi == null ? "—" : item.psi.toFixed(3)}</strong><em class="monitor-${item.status}">${labels[item.status]}</em></div>`).join("");
    const performance = report.operational_performance;
    const alertRows = report.alerts.length ? report.alerts.map(item => `<div class="monitor-alert ${item.severity}"><strong>${item.severity === "critical" ? "Critique" : "Attention"}</strong><span>${escapeHtml(item.message)}</span></div>`).join("") : `<p class="monitor-message reliable">Aucun seuil d’alerte dépassé.</p>`;
    const historyRows = history.items.length ? history.items.map(item => `<div class="history-point"><time>${new Date(item.snapshot_date).toLocaleDateString("fr-FR")}</time><i class="monitor-${item.status}">${labels[item.status]}</i><span>PSI ${item.score_psi == null ? "—" : item.score_psi.toFixed(3)}</span><span>${item.alerts.length} alerte(s)</span></div>`).join("") : `<p class="detail-meta">Le premier snapshot sera créé automatiquement.</p>`;
    target.innerHTML = `<div class="monitor-summary"><p class="eyebrow">État global</p><strong class="monitor-state monitor-${report.status}">${labels[report.status]}</strong><p>${report.sample_size} opérations · référence ${report.reference_size} / période récente ${report.current_size}</p><small>${escapeHtml(report.split_strategy)}</small>${alertRows}</div>
      <div class="monitor-panel"><p class="eyebrow">Dérive des variables · PSI</p>${driftRows}</div>
      <div class="monitor-panel"><p class="eyebrow">Scores et alertes</p><div class="monitor-kpis"><div><span>PSI du score</span><strong>${report.score_drift.psi == null ? "—" : report.score_drift.psi.toFixed(3)}</strong></div><div><span>Taux récent</span><strong>${report.alert_rate.current == null ? "—" : percent(report.alert_rate.current)}</strong></div><div><span>Évolution</span><strong>${report.alert_rate.change_points == null ? "—" : `${report.alert_rate.change_points > 0 ? "+" : ""}${report.alert_rate.change_points.toFixed(1).replace(".", ",")} pts`}</strong></div></div></div>
      <div class="monitor-panel"><p class="eyebrow">Décisions analystes</p><div class="monitor-kpis"><div><span>Dossiers labellisés</span><strong>${performance.reviewed_cases}</strong></div><div><span>Précision observée</span><strong>${performance.precision == null ? "—" : percent(performance.precision)}</strong></div><div><span>Rappel observé</span><strong>${performance.recall == null ? "—" : percent(performance.recall)}</strong></div></div><p class="monitor-message ${performance.reliable ? "reliable" : ""}">${escapeHtml(performance.message)}</p><p class="explanation-warning">${escapeHtml(report.warning)}</p></div><div class="monitor-history"><div class="evidence-title"><h2>Snapshots journaliers</h2><span>30 jours</span></div>${historyRows}</div>`;
  } catch { target.innerHTML = `<p class="detail-meta">Surveillance indisponible.</p>`; }
}

function percent(value) { return `${(Number(value) * 100).toFixed(1).replace(".", ",")} %`; }

function renderModelPerformance(report) {
  const selectedEvaluation = report.final_test || report.models[report.selected_model];
  const selected = selectedEvaluation.population_corrected || selectedEvaluation;
  const matrix = selected.confusion_matrix;
  const curve = selectedEvaluation.precision_recall_curve || [];
  const curvePoints = curve.map(point => `${(point.recall * 100).toFixed(2)},${(100 - point.precision * 100).toFixed(2)}`).join(" ");
  const ablations = report.credibility_analysis?.ablation_studies || {};
  const benchmark = report.benchmark_experimental;
  const benchmarkMetrics = benchmark ? (benchmark.final_test.population_corrected || benchmark.final_test) : null;
  const alerts = report.alert_comparison;
  const ablationRows = Object.entries(ablations).map(([name, result]) => { const metric = result.final_test.population_corrected || result.final_test; return `<div class="model-row"><span>${name.replaceAll("_", " ")}</span><strong>${percent(metric.pr_auc)}</strong><small>PR-AUC réelle</small><strong>${percent(metric.recall)}</strong><small>rappel</small></div>`; }).join("");
  const modelRows = Object.entries(report.models).map(([name, metrics]) => `
    <div class="model-row ${name === report.selected_model ? "chosen" : ""}">
      <span>${name.replaceAll("_", " ")}${name === report.selected_model ? " · sélectionné" : ""}</span>
      <strong>${percent((metrics.population_corrected || metrics).pr_auc)}</strong><small>PR-AUC réelle</small>
      <strong>${percent((metrics.population_corrected || metrics).recall)}</strong><small>rappel</small>
    </div>`).join("");
  const datasetRows = Object.entries(report.comparison || {}).map(([scope, metrics]) => `<div class="dataset-row"><span>${scope === "paysim_full" ? "PaySim complet" : "Mini-échantillon"}</span><strong>${metrics.dataset_size.toLocaleString("fr-FR")}</strong><strong>${percent(metrics.pr_auc)}</strong><strong>${percent(metrics.recall)}</strong></div>`).join("");
  document.querySelector("#modelPerformance").innerHTML = `
    <div class="model-summary">
      <p class="eyebrow">Modèle conservateur · actif</p><p class="dataset-note">${report.selected_model.replaceAll("_", " ")} · ${report.model_version}</p>
      <div class="model-kpis"><div><span>PR-AUC corrigée</span><strong>${percent(selected.pr_auc)}</strong></div><div><span>Rappel test</span><strong>${percent(selected.recall)}</strong></div><div><span>Précision corrigée</span><strong>${percent(selected.precision)}</strong></div><div><span>Seuil validation</span><strong>${percent(selectedEvaluation.threshold)}</strong></div></div>
      <p class="dataset-note">Échantillon : ${report.dataset_size.toLocaleString("fr-FR")} transactions · ${(report.fraud_rate * 100).toFixed(2)} % de fraude</p>
      ${report.source_metadata ? `<p class="source-truth">Source complète <strong>${report.source_metadata.source_rows.toLocaleString("fr-FR")}</strong> opérations · taux réel <strong>${percent(report.source_metadata.source_fraud_rate)}</strong></p>` : ""}
      ${selectedEvaluation.calibration ? `<p class="dataset-note">Calibration · Brier ${selectedEvaluation.calibration.brier_score.toFixed(4)} · ECE ${selectedEvaluation.calibration.expected_calibration_error.toFixed(4)}</p>` : ""}
      ${benchmarkMetrics ? `<p class="credibility-warning"><strong>Benchmark PaySim · non déployable</strong> PR-AUC ${percent(benchmarkMetrics.pr_auc)} avec les variables de solde. Conservé uniquement comme référence expérimentale.</p>` : ""}
      ${curvePoints ? `<div class="pr-chart"><p class="eyebrow">Courbe précision-rappel corrigée</p><svg viewBox="0 0 100 100" role="img" aria-label="Courbe précision-rappel"><path d="M0 0V100H100"/><polyline points="${curvePoints}"/></svg><div><span>Rappel →</span><span>Précision ↑</span></div></div>` : ""}
    </div>
    <div class="confusion-wrap"><p class="eyebrow">Matrice de décision</p><div class="confusion-axis">Prédiction du modèle →</div><div class="confusion-grid"><span></span><b>Légitime</b><b>Fraude</b><b>Réel<br>Légitime</b><div class="good"><strong>${matrix.tn}</strong><small>validés</small></div><div class="warning"><strong>${matrix.fp}</strong><small>faux contrôles</small></div><b>Réel<br>Fraude</b><div class="danger"><strong>${matrix.fn}</strong><small>fraudes manquées</small></div><div class="good"><strong>${matrix.tp}</strong><small>détectées</small></div></div></div>
    <div class="model-comparison"><p class="eyebrow">Modèles conservateurs</p>${modelRows}${benchmarkMetrics ? `<div class="dataset-comparison"><p class="eyebrow">Benchmark expérimental</p><div class="model-row benchmark-row"><span>${benchmark.selected_model.replaceAll("_", " ")} · non déployable</span><strong>${percent(benchmarkMetrics.pr_auc)}</strong><small>PR-AUC</small><strong>${percent(benchmarkMetrics.recall)}</strong><small>rappel</small></div></div>` : ""}${alerts ? `<div class="dataset-comparison"><p class="eyebrow">Alertes · actif vs benchmark</p><div class="alert-compare"><span>Actif <strong>${alerts.active_alerts}</strong></span><span>Benchmark <strong>${alerts.benchmark_alerts}</strong></span><span>Communes <strong>${alerts.both_alert}</strong></span><span>Désaccords <strong>${alerts.active_only + alerts.benchmark_only}</strong></span></div></div>` : ""}${ablationRows ? `<div class="dataset-comparison"><p class="eyebrow">Tests d’ablation</p>${ablationRows}</div>` : ""}${datasetRows ? `<div class="dataset-comparison"><p class="eyebrow">Mini vs complet</p><div class="dataset-row labels"><span>Source</span><span>Volume</span><span>PR-AUC</span><span>Rappel</span></div>${datasetRows}</div>` : ""}</div>`;
}

function renderMetrics(data) {
  const items = [
    ["Transactions analysées", data.transactions],
    ["Alertes prioritaires", data.alerts],
    ["Cas critiques", data.critical],
    ["Dossiers traités", data.reviewed],
  ];
  document.querySelector("#metrics").innerHTML = items.map(([label, value]) =>
    `<div class="metric"><span class="metric-label">${label}</span><strong class="metric-value">${value}</strong></div>`
  ).join("");
}

function renderWorkflowMetrics(data) {
  const duration = value => value == null ? "—" : value < 60 ? `${value} min` : `${(value / 60).toFixed(1).replace(".", ",")} h`;
  const items = [["Alertes non assignées", data.unassigned_alerts], ["Prise en charge moyenne", duration(data.average_assignment_minutes)], ["Résolution moyenne", duration(data.average_resolution_minutes)], ["Dossiers en retard", data.overdue_cases], ["Fraudes confirmées", percent(data.confirmed_fraud_rate)]];
  document.querySelector("#workflowMetrics").innerHTML = items.map(([label, value]) => `<div><span>${label}</span><strong>${value}</strong></div>`).join("");
}

function renderTransactions() {
  const body = document.querySelector("#transactions");
  body.innerHTML = state.transactions.map(tx => `
    <tr tabindex="0" data-id="${tx.id}" class="${tx.id === state.selectedId ? "selected" : ""}">
      <td><span class="score ${tx.level}">${tx.score}</span></td>
      <td><span class="tx-main">${tx.merchant}</span><span class="tx-sub">${tx.id} · ${tx.masked_card}</span></td>
      <td><span class="tx-main">${money.format(tx.amount)}</span><span class="tx-sub">${tx.customer}</span></td>
      <td><span class="tx-main">${tx.city}</span><span class="tx-sub">${tx.country}</span></td>
      <td><span class="status case-${tx.case_status}">${caseLabels[tx.case_status] || tx.case_status}</span><span class="tx-sub">${tx.assigned_to || "Non assignée"} · ${tx.priority}</span></td>
    </tr>`).join("");
  body.querySelectorAll("tr").forEach(row => {
    row.addEventListener("click", () => selectTransaction(row.dataset.id));
    row.addEventListener("keydown", event => { if (["Enter", " "].includes(event.key)) selectTransaction(row.dataset.id); });
  });
}

function selectTransaction(id) {
  const tx = state.transactions.find(item => item.id === id);
  if (!tx) { state.selectedId = null; return; }
  state.selectedId = id;
  renderTransactions();
  const signals = tx.signals.length ? tx.signals.map(signal => `
    <div class="signal"><div class="signal-label"><span>${signal.label}<br><small>${signal.detail}</small></span><span>+${signal.contribution}</span></div><div class="track"><i style="width:${Math.min(100, signal.contribution * 3.3)}%"></i></div></div>`).join("") : `<p class="detail-meta">Aucun signal notable.</p>`;
  const explanation = tx.model_explanation || {};
  const contributors = (explanation.contributors || []).map(item => {
    const positive = item.direction === "increases";
    return `<div class="explanation-row ${positive ? "risk-up" : "risk-down"}"><span><strong>${escapeHtml(item.label)}</strong><small>${positive ? "Augmente" : "Réduit"} le score du modèle</small></span><b>${item.delta_points > 0 ? "+" : ""}${Number(item.delta_points).toFixed(1).replace(".", ",")} pts</b></div>`;
  }).join("");
  const explanationPanel = explanation.available ? `<div class="model-explanation"><div class="evidence-title"><h2>Pourquoi cette alerte ?</h2><span>Top ${explanation.contributors.length}</span></div><p class="detail-meta">Probabilité du modèle ${percent(explanation.probability)} · seuil ${percent(explanation.threshold)}</p>${contributors}<p class="explanation-warning">${escapeHtml(explanation.warning)}</p></div>` : "";
  document.querySelector("#detail").innerHTML = `
    <div class="detail-head"><div class="detail-head-top"><div><p class="eyebrow">${tx.id}</p><h2>${tx.merchant}</h2></div><strong class="detail-score ${tx.level}">${tx.score}</strong></div><p class="amount">${money.format(tx.amount)}</p><span class="detail-meta">${tx.customer} · ${tx.city}, ${tx.country} · ${new Date(tx.occurred_at).toLocaleString("fr-FR")}</span></div>
    <div id="customerProfile" class="customer-profile"><p class="detail-meta">Calcul du profil client…</p></div>
    ${explanationPanel}
    <div class="evidence"><div class="evidence-title"><h2>Règles et signaux complémentaires</h2><span>${tx.signals.length} signaux</span></div>${signals}</div>
    <div class="case-workflow"><div class="evidence-title"><h2>Gestion du dossier</h2><span>${caseLabels[tx.case_status]}</span></div><div class="workflow-grid"><label>Statut<select id="caseStatus">${Object.entries(caseLabels).map(([value,label]) => `<option value="${value}" ${tx.case_status === value ? "selected" : ""}>${label}</option>`).join("")}</select></label><label>Analyste<select id="caseAssignee"><option value="">Non assignée</option>${state.analysts.map(item => `<option value="${item.username}" ${tx.assigned_to === item.username ? "selected" : ""}>${item.display_name}</option>`).join("")}</select></label><label>Priorité<select id="casePriority">${[["low","Basse"],["medium","Moyenne"],["high","Haute"],["critical","Critique"]].map(([value,label]) => `<option value="${value}" ${tx.priority === value ? "selected" : ""}>${label}</option>`).join("")}</select></label><label>Échéance<input id="caseDue" type="datetime-local" value="${tx.due_at ? new Date(tx.due_at).toISOString().slice(0,16) : ""}"></label></div><button id="saveWorkflow" class="login-button">Enregistrer le workflow</button></div>
    <div id="caseTimeline" class="case-timeline"><p class="detail-meta">Chargement de l’historique…</p></div>
    <div class="review"><textarea id="commentBody" maxlength="2000" placeholder="Ajouter un commentaire horodaté…"></textarea><button id="addComment" class="ghost-button">Ajouter le commentaire</button><textarea id="note" maxlength="500" placeholder="Conclusion d’investigation…">${tx.review_note || ""}</textarea><div class="actions"><button class="action legitimate" data-decision="legitimate">Marquer légitime</button><button class="action fraud" data-decision="fraud">Confirmer fraude</button></div></div>`;
  document.querySelectorAll("[data-decision]").forEach(button => button.addEventListener("click", () => review(id, button.dataset.decision)));
  document.querySelector("#saveWorkflow").addEventListener("click", () => saveWorkflow(id));
  document.querySelector("#addComment").addEventListener("click", () => addComment(id));
  loadCustomerProfile(tx.customer);
  loadCaseTimeline(id);
}

async function saveWorkflow(id) {
  const due = document.querySelector("#caseDue").value;
  await request(`/api/transactions/${id}/workflow`, { method:"PATCH", headers:{"Content-Type":"application/json"}, body:JSON.stringify({ status:document.querySelector("#caseStatus").value, assigned_to:document.querySelector("#caseAssignee").value || null, priority:document.querySelector("#casePriority").value, due_at:due ? new Date(due).toISOString() : null }) });
  showToast("Workflow mis à jour"); await load();
}

async function addComment(id) {
  const input = document.querySelector("#commentBody"); if (!input.value.trim()) return;
  await request(`/api/transactions/${id}/comments`, { method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({body:input.value.trim()}) }); input.value=""; showToast("Commentaire ajouté"); await loadCaseTimeline(id);
}

function escapeHtml(value) { const node=document.createElement("div"); node.textContent=String(value); return node.innerHTML; }
async function loadCaseTimeline(id) {
  const target=document.querySelector("#caseTimeline"); if(!target) return; const payload=await request(`/api/transactions/${id}/case`);
  const comments=payload.comments.map(row=>`<div class="timeline-row"><time>${new Date(row.created_at).toLocaleString("fr-FR")}</time><strong>${escapeHtml(row.username)}</strong><p>${escapeHtml(row.body)}</p></div>`).join("");
  const history=payload.history.map(row=>`<div class="timeline-row event"><time>${new Date(row.created_at).toLocaleString("fr-FR")}</time><strong>${escapeHtml(row.username)} · ${escapeHtml(row.event_type)}</strong><p>${escapeHtml(JSON.stringify(row.details))}</p></div>`).join("");
  target.innerHTML=`<div class="evidence-title"><h2>Commentaires et historique</h2><span>${payload.comments.length + payload.history.length}</span></div>${comments || ""}${history || ""}${!comments&&!history?'<p class="detail-meta">Aucune activité.</p>':''}`;
}

async function loadCustomerProfile(customer) {
  const target = document.querySelector("#customerProfile");
  if (!target) return;
  try {
    const profile = await request(`/api/customers/${encodeURIComponent(customer)}/profile`);
    target.innerHTML = `<div class="evidence-title"><h2>Profil comportemental</h2><span>${profile.transaction_count} opérations</span></div>
      <div class="profile-grid"><div><span>Montant moyen</span><strong>${money.format(profile.average_amount)}</strong></div><div><span>Risque moyen</span><strong>${profile.average_risk}/100</strong></div><div><span>Pays observés</span><strong>${profile.countries.join(" · ")}</strong></div><div><span>Commerçants</span><strong>${profile.merchant_count}</strong></div></div>
      <p class="profile-foot">Historique du ${new Date(profile.first_seen_at).toLocaleDateString("fr-FR")} au ${new Date(profile.last_seen_at).toLocaleDateString("fr-FR")} · ${profile.confirmed_frauds} fraude confirmée</p>`;
  } catch {
    target.innerHTML = `<p class="detail-meta">Profil client indisponible.</p>`;
  }
}

async function review(id, decision) {
  const note = document.querySelector("#note").value;
  await request(`/api/transactions/${id}/review`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ decision, note }) });
  showToast(decision === "fraud" ? "Fraude confirmée" : "Transaction marquée légitime");
  await load();
}

function showToast(message) {
  const toast = document.querySelector("#toast"); toast.textContent = message; toast.classList.add("show"); setTimeout(() => toast.classList.remove("show"), 2200);
}

document.querySelectorAll(".filter").forEach(button => button.addEventListener("click", async () => {
  document.querySelectorAll(".filter").forEach(item => item.classList.remove("active")); button.classList.add("active"); state.minimumScore = Number(button.dataset.score); state.selectedId = null; document.querySelector("#detail").innerHTML = `<div class="empty-state"><span>↗</span><h2>Sélectionnez une transaction</h2><p>Les signaux de risque et les actions d’analyse apparaîtront ici.</p></div>`; await load();
}));
["statusFilter","assigneeFilter","priorityFilter"].forEach(id => document.querySelector(`#${id}`).addEventListener("change", async event => { if(id==="statusFilter") state.caseStatus=event.target.value; if(id==="assigneeFilter") state.assignedTo=event.target.value; if(id==="priorityFilter") state.priority=event.target.value; state.selectedId=null; await load(); }));
document.querySelector("#resetButton").addEventListener("click", async () => { await request("/api/reset", { method: "POST" }); state.selectedId = null; showToast("Données de démonstration réinitialisées"); await Promise.all([load(), loadAudit()]); });
document.querySelector("#logoutButton").addEventListener("click", closeSession);
document.querySelector("#loginForm").addEventListener("submit", async event => {
  event.preventDefault(); const error = document.querySelector("#loginError"); error.textContent = "";
  try {
    const payload = await request("/api/auth/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ username: event.target.username.value, password: event.target.password.value }) });
    await openSession(payload.access_token, payload.refresh_token);
  } catch { error.textContent = "Identifiant ou mot de passe incorrect."; }
});

(async function boot() {
  if (!state.token) return;
  try { await openSession(state.token); } catch { closeSession(); }
})();
