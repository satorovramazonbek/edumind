/*
 * Test yechish sahifasi: taymer, avtosaqlash va javoblarni yo'qotmaslik.
 *
 * - Har o'zgarishda javoblar localStorage'ga yoziladi va serverga (avtosaqlash) yuboriladi.
 * - Server saqlamaguncha yozuv "sinxronlanmagan" bo'lib turadi: sahifa yangilansa yoki
 *   internet uzilgan bo'lsa, keyingi ochilishda javoblar tiklanadi va qayta yuboriladi.
 * - "Topshirish" avval javoblarni saqlaydi; saqlanmasa talaba sahifada qoladi.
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
  const csrfInput = form.querySelector("[name=csrfmiddlewaretoken]");
  const RETRY_MS = 5000;
  let submitting = false;
  let dirty = false;
  let saveTimer = null;
  let inFlight = null; // davom etayotgan avtosaqlash (Promise)
  let closed = false; // server urinishni yakunlagan, natija sahifasiga o'tilmoqda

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

  // Sessiya tugab, boshqa oynada qayta kirilganda CSRF token yangilanadi — cookie'dagisi olinadi
  function refreshCsrf() {
    const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    if (match) csrfInput.value = decodeURIComponent(match[1]);
  }

  /* Javoblarni serverga yuboradi. true — saqlandi; false — saqlanmadi (holat matni yozilgan). */
  async function push() {
    refreshCsrf();
    dirty = false;
    setStatus("Saqlanmoqda…");
    try {
      const response = await fetch(autosaveUrl, {
        method: "POST",
        body: new FormData(form),
        headers: { "X-Requested-With": "fetch" },
        credentials: "same-origin",
      });
      const data = await response.json().catch(function () { return {}; });
      if (response.status === 409 && data.redirect) {
        closed = true;
        localStorage.removeItem(storageKey);
        window.location.href = data.redirect;
        return false;
      }
      // Sessiya tugasa, server login sahifasiga yo'naltiradi va javob 200 (HTML) bo'ladi:
      // saqlangani faqat {"ok": true} bilan tasdiqlanadi
      if (response.redirected) {
        dirty = true;
        setStatus("Saqlanmadi — sessiya tugagan. Saytga boshqa oynada qayta kiring, javoblar shu yerda turadi.", "text-danger");
        return false;
      }
      if (!response.ok || data.ok !== true) throw new Error("HTTP " + response.status);
      if (!dirty) store(true);
      setStatus("Saqlandi " + timeNow(), "text-success");
      if (typeof data.remaining === "number") timer.sync(data.remaining);
      return true;
    } catch (e) {
      dirty = true;
      setStatus("Saqlanmadi — internetni tekshiring. Javoblar brauzerda saqlab turiladi.", "text-danger");
      return false;
    }
  }

  async function save() {
    if (submitting || inFlight || !dirty) return;
    inFlight = push();
    await inFlight;
    inFlight = null;
    if (dirty && !closed) schedule(RETRY_MS);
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

  /*
   * Avval javoblar fetch bilan saqlanadi, keyin sahifadan chiqiladi: internet yo'q bo'lsa
   * talaba shu sahifada qoladi va hech narsa yo'qolmaydi.
   */
  async function submitTest() {
    submitting = true;
    clearTimeout(saveTimer);
    if (inFlight) await inFlight;
    if (closed) return true;
    if (!(await push())) {
      submitting = closed;
      return closed;
    }
    localStorage.removeItem(storageKey);
    form.action = submitUrl;
    form.submit();
    return true;
  }

  form.addEventListener("submit", async function (e) {
    e.preventDefault();
    if (submitting) return;
    if (!e.submitter || e.submitter.id !== "submit-btn") {
      dirty = true;
      save();
      return;
    }
    const total = form.querySelectorAll(".question-card").length;
    const answered = parseInt(answeredEl ? answeredEl.textContent : total, 10);
    const msg = answered < total
      ? (total - answered) + " ta savolga javob berilmagan. Baribir topshirasizmi?"
      : "Testni topshirasizmi? Keyin javoblarni o'zgartirib bo'lmaydi.";
    if (!window.confirm(msg) || submitting) return;
    if (!(await submitTest())) {
      setStatus("Test topshirilmadi. " + statusEl.textContent, "text-danger");
      schedule(RETRY_MS);
    }
  });

  // Vaqt tugadi. Internet bo'lmasa, aloqa tiklanguncha qayta uriniladi (server muddatdan keyin
  // kelgan javobni qabul qilmaydi, saqlanganlari bilan testni o'zi yakunlaydi).
  async function autoSubmit() {
    if (closed) return;
    if (!submitting) { // aks holda "Topshirish" bosilgan, uning natijasi kutiladi
      if (await submitTest()) return;
      setStatus("Vaqt tugadi. " + statusEl.textContent, "text-danger");
    }
    setTimeout(autoSubmit, RETRY_MS);
  }

  // "Orqaga" bosilganda brauzer xotirasidagi eski nusxa emas, serverdagi holat ko'rsatiladi
  window.addEventListener("pageshow", function (e) { if (e.persisted) window.location.reload(); });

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
