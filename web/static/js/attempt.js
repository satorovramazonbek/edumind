/*
 * Test yechish sahifasi: taymer, avtosaqlash va javoblarni yo'qotmaslik.
 *
 * - Har o'zgarishda javoblar localStorage'ga yoziladi va serverga (avtosaqlash) yuboriladi.
 * - Server saqlamaguncha yozuv "sinxronlanmagan" bo'lib turadi: sahifa yangilansa yoki
 *   internet uzilgan bo'lsa, keyingi ochilishda javoblar tiklanadi va qayta yuboriladi.
 * - Vaqt tugaganda forma avtomatik topshiriladi (server ham muddatni o'zi tekshiradi).
 */
(function () {
  "use strict";

  const form = document.getElementById("attempt-form");
  if (!form) return;

  const storageKey = "edumind-attempt-" + form.dataset.attempt;
  const autosaveUrl = form.dataset.autosaveUrl;
  const submitUrl = form.dataset.submitUrl;
  const statusEl = document.getElementById("save-status");
  const answeredEl = document.getElementById("answered-count");
  const csrf = form.querySelector("[name=csrfmiddlewaretoken]").value;
  let submitting = false;
  let dirty = false;
  let saveTimer = null;
  let inFlight = false;

  function setStatus(text, cls) {
    if (!statusEl) return;
    statusEl.textContent = text;
    statusEl.className = cls || "text-muted";
  }

  function timeNow() {
    return new Date().toLocaleTimeString("uz-UZ", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  }

  // ------------------------------------------------------------ localStorage

  function collect() {
    const values = {};
    for (const [name, value] of new FormData(form)) {
      if (!name.startsWith("q-")) continue;
      (values[name] = values[name] || []).push(value);
    }
    return values;
  }

  function store(synced) {
    try {
      localStorage.setItem(storageKey, JSON.stringify({ synced: synced, values: collect() }));
    } catch (e) { /* xotira to'la yoki o'chirilgan — server saqlashi yetarli */ }
  }

  function restore() {
    let saved;
    try { saved = JSON.parse(localStorage.getItem(storageKey) || "null"); } catch (e) { saved = null; }
    if (!saved || saved.synced) return false;
    form.querySelectorAll("[name^='q-']").forEach(function (input) {
      const values = saved.values[input.name] || [];
      if (input.type === "radio" || input.type === "checkbox") {
        input.checked = values.includes(input.value);
      } else {
        input.value = values[0] || "";
      }
    });
    return true;
  }

  function updateAnswered() {
    if (!answeredEl) return;
    const cards = form.querySelectorAll(".question-card");
    let count = 0;
    cards.forEach(function (card) {
      const filled = Array.from(card.querySelectorAll("[name^='q-']")).some(function (input) {
        return input.type === "radio" || input.type === "checkbox" ? input.checked : input.value.trim() !== "";
      });
      if (filled) count++;
    });
    answeredEl.textContent = count;
  }

  // ------------------------------------------------------------ avtosaqlash

  async function save() {
    if (submitting || inFlight || !dirty) return;
    inFlight = true;
    dirty = false;
    setStatus("Saqlanmoqda…");
    try {
      const response = await fetch(autosaveUrl, {
        method: "POST",
        body: new FormData(form),
        headers: { "X-CSRFToken": csrf, "X-Requested-With": "fetch" },
        credentials: "same-origin",
      });
      const data = await response.json().catch(function () { return {}; });
      if (response.status === 409 && data.redirect) {
        localStorage.removeItem(storageKey);
        window.location.href = data.redirect;
        return;
      }
      if (!response.ok) throw new Error("HTTP " + response.status);
      if (!dirty) store(true);
      setStatus("Saqlandi " + timeNow(), "text-success");
      if (typeof data.remaining === "number") timer.sync(data.remaining);
    } catch (e) {
      dirty = true;
      setStatus("Saqlanmadi — internetni tekshiring. Javoblar brauzerda saqlab turiladi.", "text-danger");
    } finally {
      inFlight = false;
      if (dirty) schedule(5000);
    }
  }

  function schedule(delay) {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(save, delay);
  }

  function onChange() {
    dirty = true;
    store(false);
    updateAnswered();
    schedule(800);
  }

  form.addEventListener("change", onChange);
  form.addEventListener("input", function (e) { if (e.target.type === "text") onChange(); });
  window.addEventListener("online", function () { if (dirty) save(); });

  form.querySelectorAll(".clear-choice").forEach(function (btn) {
    btn.addEventListener("click", function () {
      btn.closest(".question-card").querySelectorAll("input[type=radio]").forEach(function (r) { r.checked = false; });
      onChange();
    });
  });

  // ------------------------------------------------------------ topshirish

  form.addEventListener("submit", function (e) {
    const isSubmit = e.submitter && e.submitter.id === "submit-btn";
    if (isSubmit && !submitting) {
      const total = form.querySelectorAll(".question-card").length;
      const answered = parseInt(answeredEl ? answeredEl.textContent : total, 10);
      const msg = answered < total
        ? (total - answered) + " ta savolga javob berilmagan. Baribir topshirasizmi?"
        : "Testni topshirasizmi? Keyin javoblarni o'zgartirib bo'lmaydi.";
      if (!window.confirm(msg)) { e.preventDefault(); return; }
    }
    submitting = true;
    clearTimeout(saveTimer);
    if (isSubmit) localStorage.removeItem(storageKey);
    else store(true);
  });

  function autoSubmit() {
    if (submitting) return;
    submitting = true;
    localStorage.removeItem(storageKey);
    setStatus("Vaqt tugadi — test topshirilmoqda…", "text-danger");
    form.action = submitUrl;
    form.submit();
  }

  // ------------------------------------------------------------ taymer

  const timer = (function () {
    const box = document.getElementById("timer");
    const valueEl = document.getElementById("timer-value");
    if (!box || form.dataset.remaining === undefined) return { sync: function () {} };
    let endAt = Date.now() + parseInt(form.dataset.remaining, 10) * 1000;

    function pad(n) { return String(n).padStart(2, "0"); }

    function tick() {
      const left = Math.max(0, Math.round((endAt - Date.now()) / 1000));
      const h = Math.floor(left / 3600), m = Math.floor((left % 3600) / 60), s = left % 60;
      valueEl.textContent = (h ? h + ":" + pad(m) : m) + ":" + pad(s);
      box.classList.toggle("text-bg-primary", left > 60);
      box.classList.toggle("text-bg-danger", left <= 60);
      if (left === 0) { clearInterval(handle); autoSubmit(); }
    }

    const handle = setInterval(tick, 1000);
    tick();
    return { sync: function (seconds) { endAt = Date.now() + seconds * 1000; } };
  })();

  // ------------------------------------------------------------ ishga tushirish

  if (restore()) {
    setStatus("Saqlanmagan javoblar tiklandi, saqlanmoqda…", "text-warning");
    dirty = true;
    save();
  } else {
    store(true);
  }
  updateAnswered();
  setInterval(function () { if (dirty) save(); }, 30000);
})();
