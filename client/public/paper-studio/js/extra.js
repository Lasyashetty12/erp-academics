// Question pages: View (college database), Documents, Papers, Tagging  ·  Tests page: Students Errors
import { esc, renderMath, figureEl } from "./render.js";
import { icon } from "./icons.js";

export function initExtra({ view, shell, toast, store, modal, newPaper, questionTabs, testsTabs }) {
  const $ = (s, r = view) => r.querySelector(s);
  const getJSON = async (path, body) => {
    const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : undefined);
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || d.error || `Request failed (${r.status})`);
    return d;
  };
  const empty = (msg, ic = "papers") => `<div class="card narrow empty">${icon(ic, 34)}<p>${esc(msg)}</p></div>`;
  const head = (title, ic, actionHTML = "") => `<div class="pg-head"><h2>${icon(ic, 20)} ${esc(title)}</h2>${actionHTML}</div>`;

  // ------------------------------------------------------------------ View: pick subject, chapter, topic, load questions
  const vs = { subject: "", chapter: "", topic: "", picked: new Map() };
  async function viewFind() {
    shell("Questions", { label: "Back to Questions", href: "#db" }, questionTabs("db"));
    const saved = await store.listQuestions().catch(() => []);
    view.innerHTML = `<div class="card narrow"><div class="card-h"><span class="dot"></span> College Questions
        <span class="sp"></span><a class="btn btn-sm" href="#bank">${icon("bank", 14)} Saved questions (${saved.length})</a></div>
      <label class="fl">Select subject
        <select class="f-sub"><option value="">Select subject</option>
          ${["Physics", "Chemistry", "Mathematics", "Biology"].map((s) => `<option ${vs.subject === s ? "selected" : ""}>${s}</option>`).join("")}</select></label>
      <div class="fl2">
        <label class="fl">Select chapter <span class="req">*</span><select class="f-ch" disabled><option value="">Please select subject first</option></select></label>
        <label class="fl">Select topic <span class="req">*</span><select class="f-top" disabled><option value="">Please select chapter first</option></select></label>
      </div>
      <div class="card-f"><button class="btn btn-blue f-go" disabled>Load Questions</button></div></div>
      <div class="bank-tools db-picked-bar" hidden>
        <span class="db-picked muted"></span>
        <button class="btn btn-sm db-add" disabled>${icon("download", 14)} Add selected to bank</button>
        <button class="btn btn-blue btn-sm db-paper" disabled>${icon("papers", 14)} Create paper from selected</button>
      </div>
      <p class="db-status muted center"></p><div class="qcards db-list"></div>`;
    const sub = $(".f-sub"), ch = $(".f-ch"), top = $(".f-top"), go = $(".f-go");
    const status = (m, err) => { const s = $(".db-status"); s.textContent = m; s.style.color = err ? "var(--red)" : ""; };
    let chapters = [];
    const pickedInfo = () => {
      const n = vs.picked.size;
      $(".db-picked").textContent = n ? `${n} question${n > 1 ? "s" : ""} selected` : "Tick questions to use them";
      $(".db-add").disabled = $(".db-paper").disabled = !n;
    };
    const fillChapters = async () => {
      ch.innerHTML = `<option value="">Loading…</option>`; ch.disabled = true; top.disabled = true; go.disabled = true;
      if (!vs.subject) { ch.innerHTML = `<option value="">Please select subject first</option>`; return; }
      try { chapters = await getJSON(`/api/wizard/chapters?subject=${encodeURIComponent(vs.subject)}&klass=Both`); }
      catch (e) { ch.innerHTML = `<option value="">Couldn't load</option>`; return status(e.message, true); }
      status("");
      ch.innerHTML = `<option value="">Select chapter</option>` + chapters.map((c, i) => `<option value="${i}">${esc(c.chapter || "(no chapter)")} · Class ${esc(c.klass)} (${c.count})</option>`).join("");
      ch.disabled = false;
    };
    const fillTopics = async () => {
      const c = chapters[+vs.chapter];
      top.innerHTML = `<option value="">Please select chapter first</option>`; top.disabled = true; go.disabled = !c;
      if (!c) return;
      try {
        const t = await getJSON("/api/wizard/topics", { picks: [{ db: c.db, chapter: c.chapter }] });
        top.innerHTML = `<option value="">All topics</option>` + t.filter((x) => x.topic).map((x) => `<option value="${esc(x.topic)}">${esc(x.topic)} (${x.count})</option>`).join("");
        top.disabled = false;
      } catch (e) { status(e.message, true); }
    };
    sub.onchange = () => { vs.subject = sub.value; vs.chapter = ""; vs.topic = ""; fillTopics(); fillChapters(); };
    ch.onchange = () => { vs.chapter = ch.value; vs.topic = ""; fillTopics(); };
    top.onchange = () => { vs.topic = top.value; };
    if (vs.subject) { await fillChapters(); if (vs.chapter) { ch.value = vs.chapter; await fillTopics(); top.value = vs.topic; } }

    function card(q, n) {
      const el = document.createElement("div");
      el.className = "qcard";
      el.innerHTML = `<div class="qcard-top"><label class="chip sq" title="Select"><input type="checkbox" ${vs.picked.has(q.id) ? "checked" : ""}></label>
          <span class="chip">${icon("bank", 11)} ${esc(q.subject)}</span>${q.chapter ? `<span class="chip">${esc(q.chapter)}</span>` : ""}
          ${q.type === "NUMERICAL" ? `<span class="chip">Numerical</span>` : ""}</div>
        <div class="qcard-q"><b>Q${n}.</b><span class="t"></span></div>
        ${q.type === "NUMERICAL" ? `<div class="qopt ok"><span class="l">✓</span><span class="t">${esc(q.numAnswer)}</span></div>`
          : q.options.map((o, i) => `<div class="qopt ${q.answer.includes(i) ? "ok" : ""}"><span class="l">${"ABCD"[i]}</span><span class="t" data-o="${i}"></span></div>`).join("")}
        ${q.solution ? `<div class="qsol"><span class="t"></span></div>` : ""}`;
      const t = el.querySelector(".qcard-q .t");
      renderMath(t, q.text);
      for (const f of q.images) t.appendChild(figureEl({ ...f, width: 55 }));
      el.querySelectorAll("[data-o]").forEach((o) => renderMath(o, q.options[+o.dataset.o].text));
      if (q.solution) renderMath(el.querySelector(".qsol .t"), q.solution);
      el.querySelector("input").onchange = (e) => { e.target.checked ? vs.picked.set(q.id, q) : vs.picked.delete(q.id); pickedInfo(); };
      return el;
    }
    go.onclick = async () => {
      const c = chapters[+vs.chapter]; if (!c) return;
      $(".db-list").innerHTML = ""; status("Loading questions…"); go.disabled = true;
      try {
        const qs = await getJSON("/api/wizard/browse", { picks: [{ db: c.db, chapter: c.chapter }], topics: vs.topic ? [vs.topic] : [], search: "" });
        qs.forEach((q, i) => $(".db-list").appendChild(card(q, i + 1)));
        status(qs.length ? `Showing ${qs.length} question${qs.length > 1 ? "s" : ""}` : "No questions match.");
        $(".db-picked-bar").hidden = !qs.length; pickedInfo();
      } catch (e) { status(e.message, true); }
      go.disabled = false;
    };
    const copyPicked = async () => {
      const list = [...vs.picked.values()].map((q, i) => ({ ...q, createdAt: Date.now() + i }));
      for (const q of list) await store.saveQuestion(q);
      return list;
    };
    $(".db-add").onclick = async () => { const l = await copyPicked(); toast(`${l.length} questions added to the bank.`); vs.picked.clear(); pickedInfo(); view.querySelectorAll(".qcard input").forEach((i) => (i.checked = false)); };
    $(".db-paper").onclick = async () => {
      const order = ["Physics", "Chemistry", "Mathematics", "Biology"];
      const l = (await copyPicked()).sort((a, b) => (order.indexOf(a.subject) + 1 || 9) - (order.indexOf(b.subject) + 1 || 9) || a.createdAt - b.createdAt);
      const p = newPaper(l.map((q) => q.id), l);
      await store.savePaper(p); vs.picked.clear(); location.hash = `paper/${p.id}`;
    };
  }

  // ------------------------------------------------------------------ Documents
  async function viewDocuments() {
    shell("Questions", { label: "Back to Questions", href: "#db" }, questionTabs("documents"));
    const docs = (await store.listDocuments().catch(() => [])).sort((a, b) => (a.createdAt || 0) - (b.createdAt || 0));
    view.innerHTML = `<div class="pg">${head("Question Documents", "layers", `<button class="btn btn-blue btn-sm d-new">${icon("plus", 14)} New</button>`)}
      <div class="rows">${docs.length ? docs.map((d, i) => `<div class="row-card" data-id="${esc(d.id)}">
          <div class="rc-main"><b>${i + 1}. ${esc(d.name)}</b><span class="muted">${esc(d.description || "")}</span></div>
          <button class="btn btn-ico d-edit" title="Edit">${icon("edit", 15)}</button>
          <button class="btn btn-ico d-del" title="Delete" style="background:#e5b4b7;border-color:#e5b4b7">${icon("trash", 15)}</button></div>`).join("")
        : empty("No documents yet. Press New to add one.", "layers")}</div></div>`;
    const form = (d = {}) => {
      const m = modal(d.id ? "Edit document" : "New document", `<label class="fl">Name <span class="req">*</span><input class="d-name" value="${esc(d.name || "")}" placeholder="e.g. 2023 NEET WORKSHOP"></label>
        <label class="fl">Description<input class="d-desc" value="${esc(d.description || "")}" placeholder="Short note"></label>
        <div class="card-f"><button class="btn btn-blue d-save">Save</button></div>`);
      m.el.querySelector(".d-save").onclick = async () => {
        const name = m.el.querySelector(".d-name").value.trim();
        if (!name) return toast("Enter a name.", "err");
        await store.saveDocument({ ...d, id: d.id || store.uid("doc"), name, description: m.el.querySelector(".d-desc").value.trim(), createdAt: d.createdAt || Date.now() });
        m.close(); viewDocuments();
      };
    };
    $(".d-new").onclick = () => form();
    view.querySelectorAll(".row-card").forEach((r) => {
      const d = docs.find((x) => x.id === r.dataset.id);
      r.querySelector(".d-edit").onclick = () => form(d);
      r.querySelector(".d-del").onclick = async () => { if (confirm(`Delete "${d.name}"? Questions keep their text.`)) { await store.deleteDocument(d.id); viewDocuments(); } };
    });
  }

  // ------------------------------------------------------------------ Papers
  async function viewPapers() {
    shell("Questions", { label: "Back to Questions", href: "#db" }, questionTabs("qpapers"));
    const ps = (await store.listPapers().catch(() => [])).filter((p) => !p.test).sort((a, b) => (b.updatedAt || 0) - (a.updatedAt || 0));
    view.innerHTML = `<div class="pg">${head("Question Papers", "papers", `<a class="btn btn-blue btn-sm" href="#db" id="p-new">${icon("plus", 14)} New Paper</a>`)}
      <div class="rows">${ps.length ? ps.map((p, i) => `<a class="row-card" href="#paper/${esc(p.id)}">
          <div class="rc-main"><b>${i + 1}. ${esc(p.name || p.header?.examTitle || "Paper")}</b>
          <span class="muted">${p.questionIds.length} questions${p.header?.subject ? " · " + esc(p.header.subject) : ""}</span></div></a>`).join("")
        : empty("Question papers list is empty.")}</div></div>`;
    $("#p-new").onclick = () => toast("Open View, tick questions, then press Create paper from selected.");
  }

  // ------------------------------------------------------------------ Tagging (document / level on saved questions)
  async function viewTagging() {
    shell("Questions", { label: "Back to Questions", href: "#db" }, questionTabs("tagging"));
    view.innerHTML = `<div class="card narrow"><div class="card-h"><span class="dot"></span> Question Tagging</div>
      <label class="fl">Select type <span class="req">*</span><select class="t-type"><option value="">Select tag type</option>
        <option value="document">Document</option><option value="level">Level</option></select></label>
      <div class="card-f"><button class="btn btn-blue t-go">Load Questions</button></div></div><div class="t-list"></div>`;
    $(".t-go").onclick = async () => {
      const type = $(".t-type").value;
      if (!type) return toast("Select a tag type first.", "err");
      const [qs, docs] = await Promise.all([store.listQuestions(), type === "document" ? store.listDocuments() : []]);
      const box = $(".t-list");
      if (!qs.length) { box.innerHTML = empty("No saved questions yet. Add some from View or New.", "bank"); return; }
      const opts = type === "document"
        ? `<option value="">No document</option>` + docs.map((d) => `<option value="${esc(d.id)}">${esc(d.name)}</option>`).join("")
        : `<option value="">No level</option>` + [["1", "L1 · Easy"], ["2", "L2 · Medium"], ["3", "L3 · Difficult"], ["4", "L4 · Very hard"]].map(([v, l]) => `<option value="${v}">${l}</option>`).join("");
      box.innerHTML = `<div class="qcards">` + qs.map((q, i) => `<div class="qcard" data-id="${esc(q.id)}"><div class="qcard-top">
          <span class="chip">${esc(q.subject || "")}</span>${q.chapter ? `<span class="chip">${esc(q.chapter)}</span>` : ""}<span class="sp"></span>
          <select class="tag-sel">${opts}</select></div><div class="qcard-q"><b>Q${i + 1}.</b><span class="t"></span></div></div>`).join("") + `</div>`;
      box.querySelectorAll(".qcard").forEach((el, i) => {
        const q = qs[i], sel = el.querySelector(".tag-sel");
        renderMath(el.querySelector(".t"), q.text);
        sel.value = String(type === "document" ? q.documentId || "" : q.level || "");
        sel.onchange = async () => {
          const next = { ...q };
          if (type === "document") next.documentId = sel.value; else next.level = sel.value ? +sel.value : "";
          await store.saveQuestion(next); Object.assign(q, next); toast("Tag saved.");
        };
      });
    };
  }

  // ------------------------------------------------------------------ Tests: Students Errors
  async function viewErrors() {
    shell("Tests", { label: "Back to Tests", href: "#tests/unpublished", crumbs: ["Tests"] }, testsTabs("errors"));
    const sel = (n, label, ph) => `<label class="fl">${n}. ${label}<span class="req">*</span><select disabled><option>${ph}</option></select></label>`;
    view.innerHTML = `<div class="err-grid"><div class="card"><div class="err-tabs"><button class="on">${icon("eye", 14)} Student</button><button>${icon("printer", 14)} Print</button></div>
      ${sel(1, "Select Section", "Select section")}${sel(2, "Select Student", "Select section first")}${sel(3, "Select subject", "Select subject")}
      ${sel(4, "Questions Type", "Wrong, Skipped or Both…")}${sel(5, "Selection Type", "Between Dates, Tests wise")}
      <div class="card-f"><button class="btn btn-blue" disabled>Load Questions</button></div></div>
      <div class="card empty">${icon("papers", 40)}<p>Questions list is empty</p>
      <p class="muted" style="font-size:12.5px">A student's wrong and skipped questions will list here once student answers from online tests are connected.</p></div></div>`;
  }

  return { find: viewFind, documents: viewDocuments, qpapers: viewPapers, tagging: viewTagging, errors: viewErrors };
}
