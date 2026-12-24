/* NoodleBox · ComfyUI Desktop — Extended UX Controller
 * Features:
 * - Multi-backend switcher & one-click Free VRAM
 * - Global Undo stack (Ctrl+Z + topbar button)
 * - Prompt one-click copy buttons, toggleable field hints, lexicon trigger & custom context menu + 1-time tip
 * - History right-click context menu (prompt & tagger history)
 * - Drag-and-drop PNG to reproduce workflow & params (or guide to Tagger)
 * - Workflow missing-node / missing-model health check badge
 * - Friendly unconfigured modal for Tagger & LLM Polish
 * - Reorganized 5-Tab Settings Modal
 * - First-run Veteran / Beginner Hardware Onboarding Wizard + Agent Handoff export
 */
(function () {
  const NB = {
    cfg: null,
    activeBackend: null,
    taggerReady: { ready: false },
    llmReady: false,
    undoStack: [],
    maxUndo: 25,
    isApplyingUndo: false,
    ctxMenuEl: null,
    dlTimer: null,
  };

  const t = (zh, en) => (window.NoodleI18n ? window.NoodleI18n.t(zh, en) : zh);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");

  function toast(msg, type = "info") {
    if (typeof window.showToast === "function") {
      try { window.showToast(msg, type); return; } catch (_) {}
    }
    let el = document.getElementById("nbToast");
    if (!el) {
      el = document.createElement("div");
      el.id = "nbToast";
      el.style.cssText = "position:fixed;bottom:24px;right:24px;z-index:99999;padding:10px 16px;border-radius:10px;background:#1e293b;color:#fff;font-size:13px;box-shadow:0 8px 24px rgba(0,0,0,.35);transition:opacity .25s;";
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.style.opacity = "1";
    clearTimeout(el._tm);
    el._tm = setTimeout(() => { el.style.opacity = "0"; }, 2600);
  }

  function injectStyles() {
    if (document.getElementById("nbExtStyles")) return;
    const st = document.createElement("style");
    st.id = "nbExtStyles";
    st.textContent = `
      .nb-top-group { display:inline-flex; align-items:center; gap:6px; margin-left:8px; }
      .nb-btn { height:30px; padding:0 10px; border-radius:8px; border:1px solid rgba(128,128,128,.28); background:rgba(128,128,128,.1); color:inherit; font-size:12px; cursor:pointer; display:inline-flex; align-items:center; gap:5px; transition:all .15s; }
      .nb-btn:hover { background:rgba(99,102,241,.18); border-color:rgba(99,102,241,.5); }
      .nb-btn:disabled { opacity:.45; cursor:not-allowed; }
      .nb-btn-primary { background:#6366f1; color:#fff; border-color:#6366f1; }
      .nb-btn-primary:hover { background:#4f46e5; }
      .nb-select { height:30px; padding:0 8px; border-radius:8px; border:1px solid rgba(128,128,128,.28); background:var(--bg-card, #181a1f); color:inherit; font-size:12px; max-width:155px; }
      .nb-copy-btn { margin-left:8px; height:22px; padding:0 8px; font-size:11px; border-radius:6px; border:1px solid rgba(128,128,128,.3); background:rgba(128,128,128,.1); color:inherit; cursor:pointer; vertical-align:middle; }
      .nb-copy-btn:hover { background:rgba(99,102,241,.2); border-color:#6366f1; }
      .nb-hide-hints .nb-hint-paren { display:none !important; }
      .nb-ctx-menu { position:fixed; z-index:99990; min-width:175px; background:var(--bg-elevated, #1d2026); color:var(--text-primary, #f1f5f9); border:1px solid rgba(128,128,128,.3); border-radius:10px; padding:5px; box-shadow:0 12px 32px rgba(0,0,0,.45); font-size:12.5px; }
      .nb-ctx-item { padding:7px 10px; border-radius:6px; cursor:pointer; display:flex; align-items:center; justify-content:space-between; gap:10px; }
      .nb-ctx-item:hover { background:rgba(99,102,241,.22); }
      .nb-ctx-sep { height:1px; background:rgba(128,128,128,.2); margin:4px 0; }
      .nb-tip-bubble { position:fixed; z-index:99980; background:#4f46e5; color:#fff; padding:8px 12px; border-radius:9px; font-size:12px; box-shadow:0 8px 20px rgba(79,70,229,.4); pointer-events:none; animation:nbFade .2s ease; }
      @keyframes nbFade { from{opacity:0;transform:translateY(4px)} to{opacity:1;transform:none} }
      .nb-modal-mask { position:fixed; inset:0; z-index:99950; background:rgba(0,0,0,.58); backdrop-filter:blur(4px); display:flex; align-items:center; justify-content:center; padding:18px; }
      .nb-modal { width:min(820px, 95vw); max-height:88vh; background:var(--bg-card, #16181d); color:var(--text-primary, #f1f5f9); border:1px solid rgba(128,128,128,.28); border-radius:14px; display:flex; flex-direction:column; overflow:hidden; box-shadow:0 24px 60px rgba(0,0,0,.55); }
      .nb-modal-hd { padding:14px 18px; border-bottom:1px solid rgba(128,128,128,.2); display:flex; align-items:center; justify-content:space-between; font-weight:600; font-size:15px; }
      .nb-modal-bd { padding:16px 18px; overflow-y:auto; flex:1; font-size:13px; line-height:1.55; }
      .nb-modal-ft { padding:12px 18px; border-top:1px solid rgba(128,128,128,.2); display:flex; justify-content:flex-end; gap:8px; }
      .nb-tabs { display:flex; gap:6px; border-bottom:1px solid rgba(128,128,128,.2); padding:0 18px; background:rgba(128,128,128,.05); flex-wrap:wrap; }
      .nb-tab { padding:10px 12px; font-size:12.5px; cursor:pointer; border-bottom:2px solid transparent; opacity:.75; }
      .nb-tab.active { border-bottom-color:#6366f1; opacity:1; font-weight:600; color:#818cf8; }
      .nb-row { display:flex; align-items:center; justify-content:space-between; gap:12px; padding:9px 0; border-bottom:1px dashed rgba(128,128,128,.18); }
      .nb-field { display:flex; flex-direction:column; gap:5px; margin-bottom:12px; }
      .nb-input { width:100%; box-sizing:border-box; padding:7px 10px; border-radius:8px; border:1px solid rgba(128,128,128,.3); background:rgba(128,128,128,.08); color:inherit; font-size:12.5px; }
      .nb-card { padding:12px; border-radius:10px; border:1px solid rgba(128,128,128,.25); background:rgba(128,128,128,.06); margin-bottom:10px; }
      .nb-badge { display:inline-flex; align-items:center; gap:4px; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:600; }
      .nb-badge-ok { background:rgba(16,185,129,.18); color:#34d399; }
      .nb-badge-warn { background:rgba(245,158,11,.2); color:#fbbf24; }
      .nb-drop-overlay { position:fixed; inset:0; z-index:99995; background:rgba(79,70,229,.22); border:3px dashed #818cf8; display:flex; align-items:center; justify-content:center; font-size:20px; font-weight:700; color:#fff; pointer-events:none; backdrop-filter:blur(2px); }
    `;
    document.head.appendChild(st);
  }

  // -------------------------------------------------------------------------
  // 1. Config Load & Apply UI Habits + Adaptive Quick Folders
  // -------------------------------------------------------------------------
  async function loadNBConfig() {
    try {
      const r = await fetch("/api/noodlebox/config", { cache: "no-store" });
      const d = await r.json();
      if (d.ok) {
        NB.cfg = d.config;
        NB.activeBackend = d.active_backend;
        NB.taggerReady = d.tagger_ready || { ready: false };
        NB.llmReady = !!d.llm_ready;
        applyUIHabits();
        renderBackendSwitcher();
        updateQuickFolderDisplay();
        if (window.NoodleI18n) window.NoodleI18n.apply(NB.cfg.language || "zh");
        let lsDone = false;
        try { lsDone = localStorage.getItem("nb_onboarding_done") === "1"; } catch (_) {}
        if (!NB.cfg.onboarding_completed && !lsDone) {
          setTimeout(() => openOnboardingWizard(), 450);
        }
        if ((NB.cfg.updates || {}).auto_check) {
          setTimeout(checkUpdatesSilent, 2500);
        }
      }
    } catch (e) {
      console.warn("NoodleBox config load error:", e);
    }
  }

  async function saveNBConfig(patch) {
    const r = await fetch("/api/noodlebox/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    });
    const d = await r.json();
    if (d.ok) {
      NB.cfg = d.config;
      NB.activeBackend = d.active_backend;
      applyUIHabits();
      renderBackendSwitcher();
      updateQuickFolderDisplay();
      if (window.NoodleI18n && patch.language) window.NoodleI18n.apply(NB.cfg.language);
    }
    return d;
  }

  function applyUIHabits() {
    if (!NB.cfg) return;
    const h = NB.cfg.ui_habits || {};

    // Appearance box visibility
    const appBox = document.getElementById("genAppearance");
    if (appBox) {
      const wrap = appBox.closest(".field-group, .form-group, div");
      if (wrap) wrap.style.display = h.show_appearance_box ? "" : "none";
    }
    // LoRA box visibility
    const loraBox = document.getElementById("genLoraPrompt");
    if (loraBox) {
      const wrap = loraBox.closest(".field-group, .form-group, div");
      if (wrap) wrap.style.display = h.show_lora_box !== false ? "" : "none";
    }
    // SeedVR2 Upscale visibility
    const upEl = document.getElementById("genUpscale");
    if (upEl) {
      const wrap = upEl.closest(".field-group, .form-group, div");
      if (wrap) wrap.style.display = h.show_seedvr2_upscale ? "" : "none";
    }
    // Field helper hints toggle
    document.body.classList.toggle("nb-hide-hints", h.show_field_hints === false);

    // Default save prefix
    const prefEl = document.getElementById("genPrefix");
    if (prefEl && (prefEl.value === "studio/MOSS" || !prefEl.value)) {
      prefEl.value = h.default_save_prefix || "noodlebox";
    }

    // Hidden sidebar tabs
    const hidden = new Set(h.hidden_tabs || []);
    document.querySelectorAll(".nav-item[data-tab]").forEach((btn) => {
      const tab = btn.getAttribute("data-tab");
      btn.style.display = hidden.has(tab) ? "none" : "";
    });
  }

  function updateQuickFolderDisplay() {
    const b = NB.activeBackend || {};
    const rootSpan = document.getElementById("nbQuickRootPath");
    const rootText = b.is_remote
      ? t("远程后端模式", "Remote Backend")
      : (b.comfy_root || b.output_dir || t("未配置本地目录", "Local Path Not Set"));
    if (rootSpan) rootSpan.textContent = rootText;
    // P1-16: Hide real sidebar-footer quick-folder buttons when using a remote backend
    document.querySelectorAll(".sidebar-footer, .sidebar-quick, .quick-folders, [onclick*='openPreset('], [onclick*='openFolder(']").forEach((el) => {
      el.style.display = b.is_remote ? "none" : "";
    });
  }

  // -------------------------------------------------------------------------
  // 2. Topbar: Multi-Backend Switcher + Global Undo + Free VRAM + Settings Hook
  // -------------------------------------------------------------------------
  function setupTopbarControls() {
    const taskBtn = document.querySelector("[onclick*='Task'], #tasksBtn, .topbar-right, header");
    const container =
      document.querySelector(".topbar-actions, .header-actions, .topbar-right") ||
      (taskBtn ? taskBtn.parentElement : null);
    if (!container || document.getElementById("nbTopControls")) return;

    const grp = document.createElement("div");
    grp.id = "nbTopControls";
    grp.className = "nb-top-group";
    grp.innerHTML = `
      <select id="nbBackendSelect" class="nb-select" title="切换 ComfyUI 后端"></select>
      <button type="button" id="nbUndoBtn" class="nb-btn" disabled title="撤回上一步操作 (Ctrl+Z)">↶ <span data-nb-zh="撤回" data-nb-en="Undo">撤回</span></button>
      <button type="button" id="nbFreeVramBtn" class="nb-btn" title="释放 ComfyUI 显存">🧹 <span data-nb-zh="释放显存" data-nb-en="Free VRAM">释放显存</span></button>
    `;
    container.prepend(grp);

    document.getElementById("nbBackendSelect").addEventListener("change", async (e) => {
      const prevId = NB.activeBackend ? NB.activeBackend.id : "";
      const nextId = e.target.value;
      if (!nextId || nextId === prevId) return;
      pushUndo(t("切换 ComfyUI 后端", "Switch ComfyUI Backend"), () => switchBackend(prevId, true));
      await switchBackend(nextId, false);
    });

    document.getElementById("nbUndoBtn").addEventListener("click", performUndo);
    document.getElementById("nbFreeVramBtn").addEventListener("click", freeVram);
  }

  function renderBackendSwitcher() {
    const sel = document.getElementById("nbBackendSelect");
    if (!sel || !NB.cfg) return;
    const list = NB.cfg.backends || [];
    const activeId = NB.cfg.active_backend_id || (list[0] && list[0].id);
    sel.innerHTML = list
      .map((b) => `<option value="${esc(b.id)}" ${b.id === activeId ? "selected" : ""}>${esc(b.name || b.url)}</option>`)
      .join("");
  }

  async function switchBackend(id, silent) {
    try {
      const r = await fetch("/api/noodlebox/backend/switch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id }),
      });
      const d = await r.json();
      if (d.ok) {
        NB.activeBackend = d.active_backend;
        NB.cfg.active_backend_id = id;
        renderBackendSwitcher();
        updateQuickFolderDisplay();
        if (!silent) toast(t(`已切换后端：${d.active_backend.name}`, `Switched backend: ${d.active_backend.name}`), "success");
      }
    } catch (_) {}
  }

  async function freeVram() {
    try {
      const r = await fetch("/api/comfy/free", { method: "POST" });
      const d = await r.json();
      if (d.ok) toast(t("已发送释放显存指令", "VRAM unload requested"), "success");
      else toast(t("释放显存失败（请确认 ComfyUI 已启动）", "Free VRAM failed (is ComfyUI running?)"), "error");
    } catch (_) {
      toast(t("无法连接 ComfyUI", "Cannot reach ComfyUI"), "error");
    }
  }

  // -------------------------------------------------------------------------
  // 3. Global Undo Stack (Ctrl+Z + Topbar Button)
  // -------------------------------------------------------------------------
  function pushUndo(label, restoreFn) {
    if (NB.isApplyingUndo) return;
    NB.undoStack.push({ label, restoreFn, ts: Date.now() });
    if (NB.undoStack.length > NB.maxUndo) NB.undoStack.shift();
    updateUndoBtn();
  }

  function updateUndoBtn() {
    const btn = document.getElementById("nbUndoBtn");
    if (!btn) return;
    const top = NB.undoStack[NB.undoStack.length - 1];
    btn.disabled = !top;
    btn.title = top
      ? `${t("撤回", "Undo")}: ${top.label} (Ctrl+Z)`
      : t("暂无可撤回操作 (Ctrl+Z)", "Nothing to undo (Ctrl+Z)");
  }

  async function performUndo() {
    const item = NB.undoStack.pop();
    updateUndoBtn();
    if (!item) return;
    NB.isApplyingUndo = true;
    try {
      await item.restoreFn();
      toast(`${t("已撤回", "Undone")}: ${item.label}`, "info");
    } finally {
      NB.isApplyingUndo = false;
    }
  }

  function bindGlobalUndoTrackers() {
    const trackedFields = [
      { id: "genPos", label: () => t("编辑正向提示词", "Edit Positive Prompt") },
      { id: "genNeg", label: () => t("编辑反向提示词", "Edit Negative Prompt") },
      { id: "genAppearance", label: () => t("编辑人物外观", "Edit Appearance") },
      { id: "genLoraPrompt", label: () => t("编辑 LoRA 触发词", "Edit LoRA Triggers") },
      { id: "genRatio", label: () => t("修改画幅比例", "Change Aspect Ratio") },
      { id: "genSteps", label: () => t("修改采样步数", "Change Steps") },
      { id: "genCfg", label: () => t("修改 CFG", "Change CFG") },
      { id: "genSeed", label: () => t("修改随机种子", "Change Seed") },
      { id: "genBatchCount", label: () => t("修改出图数量", "Change Batch Count") },
      { id: "genUpscale", label: () => t("修改放大选项", "Change Upscale") },
    ];

    trackedFields.forEach(({ id, label }) => {
      const el = document.getElementById(id);
      if (!el) return;
      el.dataset.nbLastVal = el.value;
      const onChange = () => {
        const prev = el.dataset.nbLastVal ?? "";
        const cur = el.value;
        if (prev !== cur) {
          pushUndo(label(), () => {
            el.value = prev;
            el.dataset.nbLastVal = prev;
            el.dispatchEvent(new Event("input", { bubbles: true }));
            el.dispatchEvent(new Event("change", { bubbles: true }));
          });
          el.dataset.nbLastVal = cur;
        }
      };
      el.addEventListener("change", onChange);
      if (el.tagName === "TEXTAREA") {
        let deb = null;
        el.addEventListener("input", () => {
          clearTimeout(deb);
          deb = setTimeout(onChange, 700);
        });
      }
    });

    document.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && !e.shiftKey) {
        const active = document.activeElement;
        const isTyping = active && (active.tagName === "TEXTAREA" || active.tagName === "INPUT");
        if (!isTyping || NB.undoStack.length > 0) {
          if (NB.undoStack.length > 0 && !isTyping) {
            e.preventDefault();
            performUndo();
          }
        }
      }
    });
  }

  // -------------------------------------------------------------------------
  // 4. Prompt Labels: Copy Buttons + Toggleable Hints + Lexicon Button + Context Menu + 1-Time Tip
  // -------------------------------------------------------------------------
  function enhancePromptBoxes() {
    const boxes = [
      { id: "genPos", copyZh: "复制正向", copyEn: "Copy Pos" },
      { id: "genNeg", copyZh: "复制反向", copyEn: "Copy Neg" },
      { id: "genAppearance", copyZh: "复制外观", copyEn: "Copy App." },
      { id: "genLoraPrompt", copyZh: "复制 LoRA", copyEn: "Copy LoRA" },
    ];

    boxes.forEach(({ id, copyZh, copyEn }) => {
      const ta = document.getElementById(id);
      const lbl = document.querySelector(`label[for="${id}"]`);
      if (!ta || !lbl || lbl.dataset.nbEnhanced) return;
      lbl.dataset.nbEnhanced = "1";

      // Wrap parenthetical helper text inside .nb-hint-paren so Settings can toggle it
      const rawHtml = lbl.innerHTML;
      const m = rawHtml.match(/^([^（(]+)([（(].*[）)])$/);
      if (m) {
        let hintText = m[2];
        if (!hintText.includes("右键")) {
          hintText = hintText.replace(/[）)]$/, "；支持右键选词库）");
        }
        lbl.innerHTML = `${m[1]}<span class="nb-hint-paren">${hintText}</span>`;
      }

      // One-click copy button
      const copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.className = "nb-copy-btn";
      copyBtn.setAttribute("data-nb-zh", copyZh);
      copyBtn.setAttribute("data-nb-en", copyEn);
      copyBtn.textContent = t(copyZh, copyEn);
      copyBtn.addEventListener("click", async (e) => {
        e.preventDefault();
        if (!ta.value.trim()) {
          toast(t("输入框为空", "Input is empty"), "info");
          return;
        }
        await navigator.clipboard.writeText(ta.value);
        const old = copyBtn.textContent;
        copyBtn.textContent = t("已复制 ✓", "Copied ✓");
        setTimeout(() => { copyBtn.textContent = old; }, 1200);
      });
      lbl.appendChild(copyBtn);

      // Explicit Lexicon button (teaches right-click discovery!)
      const lexBtn = document.createElement("button");
      lexBtn.type = "button";
      lexBtn.className = "nb-copy-btn";
      lexBtn.setAttribute("data-nb-zh", "词库");
      lexBtn.setAttribute("data-nb-en", "Lexicon");
      lexBtn.title = t("打开提示词分类（也可在框内右键快速呼出）", "Open Prompt Categories (or right-click inside box)");
      lexBtn.textContent = t("词库", "Lexicon");
      lexBtn.addEventListener("click", (e) => {
        e.preventDefault();
        openLexiconQuickPicker(ta);
      });
      lbl.appendChild(lexBtn);

      // One-time 3-second discovery tip bubble on first focus
      ta.addEventListener("focus", () => {
        if (!NB.cfg || (NB.cfg.ui_habits && NB.cfg.ui_habits.seen_context_tip)) return;
        NB.cfg.ui_habits.seen_context_tip = true;
        saveNBConfig({ ui_habits: { seen_context_tip: true } });
        const rect = ta.getBoundingClientRect();
        const tip = document.createElement("div");
        tip.className = "nb-tip-bubble";
        tip.style.left = `${Math.max(12, rect.left + 8)}px`;
        tip.style.top = `${Math.max(12, rect.top - 38)}px`;
        tip.textContent = t(
          "💡 小技巧：框内右键可快速选词库分类 / 一键剪切 / 清空",
          "💡 Tip: Right-click inside the box for Lexicon / Cut All / Clear All"
        );
        document.body.appendChild(tip);
        setTimeout(() => tip.remove(), 3000);
      });
    });
  }

  function showContextMenu(x, y, items) {
    closeContextMenu();
    const menu = document.createElement("div");
    menu.className = "nb-ctx-menu";
    items.forEach((it) => {
      if (it.sep) {
        const sep = document.createElement("div");
        sep.className = "nb-ctx-sep";
        menu.appendChild(sep);
        return;
      }
      const row = document.createElement("div");
      row.className = "nb-ctx-item";
      row.textContent = it.label;
      row.addEventListener("click", () => {
        closeContextMenu();
        it.onClick && it.onClick();
      });
      menu.appendChild(row);
    });
    document.body.appendChild(menu);
    const mw = menu.offsetWidth || 180;
    const mh = menu.offsetHeight || 160;
    menu.style.left = `${Math.min(x, window.innerWidth - mw - 10)}px`;
    menu.style.top = `${Math.min(y, window.innerHeight - mh - 10)}px`;
    NB.ctxMenuEl = menu;
  }

  function closeContextMenu() {
    if (NB.ctxMenuEl) {
      NB.ctxMenuEl.remove();
      NB.ctxMenuEl = null;
    }
  }

  document.addEventListener("click", closeContextMenu);
  document.addEventListener("scroll", closeContextMenu, true);

  function openLexiconQuickPicker(targetTextarea) {
    // If legacy app has a saved prompts or lexicon tab/modal, open a quick inline picker
    const presets = {
      [t("画质增强", "Quality")]: ["masterpiece, best quality, ultra-detailed", "8k uhd, sharp focus, intricate details", "photorealistic, raw photo, DSLR"],
      [t("光影氛围", "Lighting")]: ["cinematic lighting, volumetric fog", "golden hour sunlight, soft rim light", "neon cyberpunk glow, moody shadows"],
      [t("镜头构图", "Camera")]: ["close-up portrait, 85mm lens, shallow depth of field", "wide angle shot, dramatic perspective", "bird's eye view, symmetrical composition"],
      [t("艺术风格", "Style")]: ["anime style, cel shading, vibrant colors", "oil painting, impasto brushstrokes", "minimalist 3D isometric render, studio lighting"],
    };
    const cats = Object.keys(presets);
    let activeCat = cats[0];

    const mask = createModal(t("提示词分类词库", "Prompt Lexicon"), "", [
      { label: t("关闭", "Close"), onClick: () => mask.remove() },
    ]);
    const bd = mask.querySelector(".nb-modal-bd");

    function render() {
      bd.innerHTML = `
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px;">
          ${cats.map((c) => `<button type="button" class="nb-btn ${c === activeCat ? "nb-btn-primary" : ""}" data-cat="${c}">${c}</button>`).join("")}
        </div>
        <div style="display:flex;flex-direction:column;gap:8px;">
          ${presets[activeCat].map((p) => `<div class="nb-card" style="cursor:pointer;display:flex;justify-content:space-between;align-items:center;" data-prompt="${p.replace(/"/g, "&quot;")}">
            <span>${p}</span><span class="nb-badge nb-badge-ok">+ ${t("插入", "Insert")}</span>
          </div>`).join("")}
        </div>
      `;
      bd.querySelectorAll("[data-cat]").forEach((b) => b.addEventListener("click", () => { activeCat = b.dataset.cat; render(); }));
      bd.querySelectorAll("[data-prompt]").forEach((card) => card.addEventListener("click", () => {
        const val = card.dataset.prompt;
        const prev = targetTextarea.value;
        pushUndo(t("插入词库提示词", "Insert Lexicon Prompt"), () => {
          targetTextarea.value = prev;
          targetTextarea.dataset.nbLastVal = prev;
        });
        targetTextarea.value = prev ? `${prev.replace(/,\s*$/, "")}, ${val}` : val;
        targetTextarea.dataset.nbLastVal = targetTextarea.value;
        targetTextarea.dispatchEvent(new Event("input", { bubbles: true }));
        toast(t("已插入提示词", "Prompt inserted"), "success");
      }));
    }
    render();
  }

  // -------------------------------------------------------------------------
  // 5. History Right-Click Menu (Prompt History & Tagger History)
  // -------------------------------------------------------------------------
  function bindHistoryContextMenu() {
    document.addEventListener("contextmenu", (e) => {
      const card = e.target.closest(".prompt-row, .history-item, .prompt-history-item, .tagger-history-item, [data-history-id], [data-prompt-id]");
      if (!card) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      const text = (card.querySelector(".prompt-row-text, .prompt-text, .hist-text, pre, code")?.textContent || card.innerText || "").trim();
      const hid = card.dataset.historyId || card.dataset.promptId || card.dataset.id || "";
      const isTagger = card.classList.contains("tagger-history-item") || !!card.closest("#tab-tagger, [data-panel='tagger']");

      showContextMenu(e.clientX, e.clientY, [
        {
          label: `✨ ${t("一键回填到正向框", "Fill Positive Prompt")}`,
          onClick: () => {
            const pos = document.getElementById("genPos");
            if (!pos) return;
            const prev = pos.value;
            pushUndo(t("回填历史提示词", "Fill History Prompt"), () => { pos.value = prev; });
            pos.value = text;
            pos.dispatchEvent(new Event("input", { bubbles: true }));
            if (typeof window.switchTab === "function") window.switchTab("generate");
            toast(t("已回填到正向提示词", "Filled into Positive Prompt"), "success");
          },
        },
        {
          label: `📋 ${t("复制提示词", "Copy Prompt")}`,
          onClick: async () => {
            await navigator.clipboard.writeText(text);
            toast(t("已复制", "Copied"), "success");
          },
        },
        { sep: true },
        {
          label: `🗑️ ${t("删除此条记录", "Delete Record")}`,
          onClick: async () => {
            if (!hid) {
              card.style.display = "none";
              pushUndo(t("隐藏历史记录", "Hide History Entry"), () => { card.style.display = ""; });
              return;
            }
            const url = isTagger ? "/api/tagger/history/delete" : "/api/prompt-history/delete";
            const payload = isTagger ? { id: hid } : { ids: [hid] };
            const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
            const d = await r.json();
            if (d.ok) {
              card.remove();
              if (!isTagger && d.removed && d.removed.length) {
                pushUndo(t("删除历史记录", "Delete History Record"), async () => {
                  await fetch("/api/prompt-history/restore", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ records: d.removed }),
                  });
                });
              }
              toast(t("已删除记录（可撤回）", "Deleted (undoable)"), "info");
            }
          },
        },
      ]);
    });
  }

  // -------------------------------------------------------------------------
  // 6. Drag-and-Drop PNG to Reproduce Workflow + Params
  // -------------------------------------------------------------------------
  function bindPngDragDrop() {
    let overlay = null;
    window.addEventListener("dragover", (e) => {
      if (e.dataTransfer && Array.from(e.dataTransfer.types || []).includes("Files")) {
        e.preventDefault();
        if (!overlay) {
          overlay = document.createElement("div");
          overlay.className = "nb-drop-overlay";
          overlay.textContent = t("松开拖入 ComfyUI PNG 原图，一键复现工作流与参数", "Drop ComfyUI PNG to reproduce workflow & parameters");
          document.body.appendChild(overlay);
        }
      }
    });
    window.addEventListener("dragleave", (e) => {
      if (e.clientX <= 0 || e.clientY <= 0) { overlay?.remove(); overlay = null; }
    });
    window.addEventListener("drop", async (e) => {
      if (overlay) { overlay.remove(); overlay = null; }
      // P1-02: Do not hijack PNG drops targeted at the Image Tagger panel
      if (e.target && e.target.closest && e.target.closest("#tab-tagger, [data-panel='tagger'], .tagger-dropzone, #taggerDropZone")) {
        return;
      }
      const files = e.dataTransfer && e.dataTransfer.files;
      if (!files || !files.length) return;
      const f = files[0];
      if (!f.name.toLowerCase().endsWith(".png")) return;
      e.preventDefault();
      e.stopImmediatePropagation();

      try {
        const buf = await f.arrayBuffer();
        const r = await fetch("/api/workflows/from-png", { method: "POST", body: buf });
        const d = await r.json();
        if (d.ok) {
          const pos = document.getElementById("genPos");
          const neg = document.getElementById("genNeg");
          const seedEl = document.getElementById("genSeed");
          const stepsEl = document.getElementById("genSteps");
          const cfgEl = document.getElementById("genCfg");
          const snap = {
            pos: pos ? pos.value : "",
            neg: neg ? neg.value : "",
            seed: seedEl ? seedEl.value : "",
            steps: stepsEl ? stepsEl.value : "",
            cfg: cfgEl ? cfgEl.value : "",
          };
          pushUndo(t("拖图复现参数", "PNG Reproduce"), () => {
            if (pos) pos.value = snap.pos;
            if (neg) neg.value = snap.neg;
            if (seedEl) seedEl.value = snap.seed;
            if (stepsEl) stepsEl.value = snap.steps;
            if (cfgEl) cfgEl.value = snap.cfg;
          });
          if (pos && typeof d.positive === "string") pos.value = d.positive;
          if (neg && typeof d.negative === "string") neg.value = d.negative;
          if (d.seed != null && seedEl) seedEl.value = d.seed;
          if (d.steps != null && stepsEl) stepsEl.value = d.steps;
          if (d.cfg != null && cfgEl) cfgEl.value = d.cfg;
          if (typeof window.switchTab === "function") window.switchTab("generate");
          toast(t(`已提取工作流 ${d.saved_workflow} 并填好参数！`, `Extracted ${d.saved_workflow} & filled params!`), "success");
          runWorkflowHealthCheck(d.saved_workflow);
        } else if (d.no_metadata) {
          const m = createModal(
            t("未检测到 ComfyUI 工作流信息", "No ComfyUI Metadata Found"),
            `<p>${t("这张图片可能经过压缩或不包含 ComfyUI 工作流元数据。是否改用「图像反推」提取提示词？", "This PNG has no ComfyUI workflow metadata. Switch to Image Tagger to extract prompts?")}</p>`,
            [
              { label: t("取消", "Cancel"), onClick: () => m.remove() },
              {
                label: t("前往图像反推", "Open Image Tagger"),
                primary: true,
                onClick: () => {
                  m.remove();
                  if (typeof window.switchTab === "function") window.switchTab("tagger");
                  checkUnconfiguredTab("tagger");
                },
              },
            ]
          );
        }
      } catch (err) {
        toast(t("读取 PNG 失败", "Failed to read PNG"), "error");
      }
    }, true);
  }

  async function runWorkflowHealthCheck(filename) {
    if (!filename) return;
    try {
      const r = await fetch("/api/workflows/health-check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filename }),
      });
      const d = await r.json();
      if (d.checked && !d.ok) {
        const missNodes = (d.missing_nodes || []).join(", ");
        const missModels = (d.missing_models || []).map((m) => m.model).join(", ");
        toast(
          `${t("工作流缺啥体检", "Workflow Check")}: ${missNodes ? t("缺节点 ", "Missing nodes ") + missNodes : ""} ${missModels ? t("缺模型 ", "Missing models ") + missModels : ""}`,
          "warning"
        );
      }
    } catch (_) {}
  }

  // -------------------------------------------------------------------------
  // 7. Friendly Prompt when Entering Unconfigured Tagger / LLM Polish
  // -------------------------------------------------------------------------
  function bindUnconfiguredTabGuards() {
    document.querySelectorAll(".nav-item[data-tab='tagger'], .nav-item[data-tab='polish']").forEach((btn) => {
      btn.addEventListener("click", () => {
        const tab = btn.getAttribute("data-tab");
        setTimeout(() => checkUnconfiguredTab(tab), 120);
      });
    });
  }

  function checkUnconfiguredTab(tab) {
    if (tab === "tagger" && !(NB.taggerReady && NB.taggerReady.ready)) {
      const m = createModal(
        t("尚未部署反推模型", "No Image Tagger Configured"),
        `<p>${t("目前尚未部署反推模型或配置视觉 API。是否进入【设置 > 图像反推】选择推荐模型（如 WD14 轻量离线包）或填写视觉 API？", "No local tagger model or Vision API is configured yet. Open Settings > Image Tagger to download a recommended model (e.g. WD14) or set up a Vision API?")}</p>`,
        [
          { label: t("暂不（仅看历史）", "Not Now"), onClick: () => m.remove() },
          {
            label: t("进入设置选择推荐模型", "Open Tagger Settings"),
            primary: true,
            onClick: () => { m.remove(); openSettingsModal("tagger"); },
          },
        ]
      );
    }
    if (tab === "polish" && !NB.llmReady) {
      const m = createModal(
        t("尚未配置提示词润色引擎", "No Prompt Polish Engine Configured"),
        `<p>${t("目前尚未配置提示词润色 API 或本地大模型。是否进入【设置 > 翻译与润色】配置 OpenAI 兼容 API（如 DeepSeek / 硅基流动 / Ollama）？", "No LLM API or local model is configured for Prompt Polish. Open Settings > Translate & Polish to configure one?")}</p>`,
        [
          { label: t("暂不", "Not Now"), onClick: () => m.remove() },
          {
            label: t("前往设置", "Open Settings"),
            primary: true,
            onClick: () => { m.remove(); openSettingsModal("translate"); },
          },
        ]
      );
    }
  }

  // -------------------------------------------------------------------------
  // 8. Reorganized 5-Tab Settings Modal
  // -------------------------------------------------------------------------
  function createModal(title, bodyHtml, buttons) {
    const mask = document.createElement("div");
    mask.className = "nb-modal-mask";
    mask.innerHTML = `
      <div class="nb-modal">
        <div class="nb-modal-hd"><span>${title}</span><button type="button" class="nb-btn nb-close-x">✕</button></div>
        <div class="nb-modal-bd">${bodyHtml}</div>
        <div class="nb-modal-ft"></div>
      </div>
    `;
    mask.querySelector(".nb-close-x").addEventListener("click", () => mask.remove());
    const ft = mask.querySelector(".nb-modal-ft");
    (buttons || []).forEach((b) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `nb-btn ${b.primary ? "nb-btn-primary" : ""}`;
      btn.textContent = b.label;
      btn.addEventListener("click", b.onClick);
      ft.appendChild(btn);
    });
    document.body.appendChild(mask);
    return mask;
  }

  function openSettingsModal(initialTab = "conn") {
    const cfg = JSON.parse(JSON.stringify(NB.cfg || {}));
    if (!cfg.backends || !cfg.backends.length) {
      cfg.backends = [{ id: "local_default", name: "本机 ComfyUI", url: "http://127.0.0.1:8188", is_remote: false }];
    }
    const getCurBackend = () => cfg.backends.find((x) => x.id === cfg.active_backend_id) || cfg.backends[0];
    let activeTab = initialTab;

    const mask = createModal(t("NoodleBox 设置中心", "NoodleBox Settings"), "", [
      { label: t("取消", "Cancel"), onClick: () => mask.remove() },
      {
        label: t("保存设置", "Save Settings"),
        primary: true,
        onClick: async () => {
          collectCurrentTabValues();
          const saved = await saveNBConfig(cfg);
          if (saved && saved.ok) {
            toast(t("设置已保存", "Settings saved"), "success");
            mask.remove();
            loadNBConfig();
          } else {
            toast(t("保存失败，请检查参数", "Save failed"), "error");
          }
        },
      },
    ]);

    const modal = mask.querySelector(".nb-modal");
    const tabsBar = document.createElement("div");
    tabsBar.className = "nb-tabs";
    modal.insertBefore(tabsBar, modal.querySelector(".nb-modal-bd"));

    const tabs = [
      { id: "conn", zh: "1. 连接与目录", en: "1. Connections" },
      { id: "ui", zh: "2. 界面与习惯", en: "2. UI & Habits" },
      { id: "translate", zh: "3. 翻译与润色", en: "3. Translate & LLM" },
      { id: "tagger", zh: "4. 图像反推", en: "4. Image Tagger" },
      { id: "wizard", zh: "5. 向导与更新", en: "5. Wizard & Updates" },
    ];

    const bd = mask.querySelector(".nb-modal-bd");

    function collectCurrentTabValues() {
      const v = (id) => document.getElementById(id)?.value;
      const ck = (id) => !!document.getElementById(id)?.checked;
      const b = getCurBackend();
      if (activeTab === "conn") {
        b.name = v("nbSetBName") || b.name;
        b.url = v("nbSetUrl") || b.url;
        b.comfy_root = v("nbSetRoot") ?? b.comfy_root;
        b.output_dir = v("nbSetOut") ?? b.output_dir;
        b.workflows_dir = v("nbSetWf") ?? b.workflows_dir;
        b.is_remote = ck("nbSetRemote");
        cfg.ui_habits.auto_classify_outputs = ck("nbSetAutoClassify");
        cfg.ui_habits.default_save_prefix = v("nbSetPrefix") || "noodlebox";
      } else if (activeTab === "ui") {
        cfg.language = v("nbSetLang") || "zh";
        cfg.ui_habits.show_appearance_box = ck("nbHabApp");
        cfg.ui_habits.show_lora_box = ck("nbHabLora");
        cfg.ui_habits.show_seedvr2_upscale = ck("nbHabSeedvr");
        cfg.ui_habits.show_field_hints = ck("nbHabHints");
        const hidden = [];
        ["tagger", "polish", "savedprompts"].forEach((tid) => {
          if (!ck("nbShowTab_" + tid)) hidden.push(tid);
        });
        cfg.ui_habits.hidden_tabs = hidden;
      } else if (activeTab === "translate") {
        cfg.translator.online_provider = v("nbTrProv") || "google";
        cfg.translator.baidu_appid = v("nbTrBaiduId") || "";
        cfg.translator.baidu_key = v("nbTrBaiduKey") || "";
        cfg.translator.openai_base_url = v("nbTrOaiUrl") || "";
        cfg.translator.openai_api_key = v("nbTrOaiKey") || "";
        cfg.translator.openai_model = v("nbTrOaiModel") || "gpt-4o-mini";
        cfg.llm_polish.api_base_url = v("nbLlmUrl") || "";
        cfg.llm_polish.api_key = v("nbLlmKey") || "";
        cfg.llm_polish.model = v("nbLlmModel") || "";
      } else if (activeTab === "tagger") {
        cfg.tagger.vision_api_url = v("nbTagApiUrl") || "";
        cfg.tagger.vision_api_key = v("nbTagApiKey") || "";
        cfg.tagger.vision_api_model = v("nbTagApiModel") || "";
        cfg.tagger.custom_models_dir = v("nbTagCustomDir") || "";
      } else if (activeTab === "wizard") {
        cfg.updates.github_repo = v("nbUpdRepo") || cfg.updates.github_repo;
        cfg.updates.auto_check = ck("nbUpdAuto");
        cfg.updates.use_mirror = ck("nbUpdMirror");
      }
    }

    function renderTab() {
      tabsBar.innerHTML = tabs
        .map((x) => `<div class="nb-tab ${x.id === activeTab ? "active" : ""}" data-t="${x.id}">${t(x.zh, x.en)}</div>`)
        .join("");
      tabsBar.querySelectorAll(".nb-tab").forEach((el) =>
        el.addEventListener("click", () => {
          collectCurrentTabValues();
          activeTab = el.dataset.t;
          renderTab();
        })
      );

      if (activeTab === "conn") {
        const b = getCurBackend();
        bd.innerHTML = `
          <div class="nb-row" style="padding-top:0;">
            <select id="nbSetBackendPick" class="nb-select" style="max-width:260px;">
              ${cfg.backends.map((x) => `<option value="${esc(x.id)}" ${x.id === b.id ? "selected" : ""}>${esc(x.name || x.url)}</option>`).join("")}
            </select>
            <div style="display:flex;gap:6px;">
              <button type="button" id="nbAddBackendBtn" class="nb-btn">+ ${t("新增后端", "Add Backend")}</button>
              <button type="button" id="nbDelBackendBtn" class="nb-btn" ${cfg.backends.length <= 1 ? "disabled" : ""}>${t("删除", "Delete")}</button>
            </div>
          </div>
          <div class="nb-field"><label>${t("后端名称", "Backend Name")}</label><input id="nbSetBName" class="nb-input" value="${esc(b.name || "")}"></div>
          <div class="nb-field"><label>ComfyUI URL</label><input id="nbSetUrl" class="nb-input" value="${esc(b.url || "http://127.0.0.1:8188")}"></div>
          <div class="nb-field"><label>${t("本地 ComfyUI 根目录（选填，留空则纯连 URL）", "Local ComfyUI Root (optional)")}</label>
            <div style="display:flex;gap:6px;"><input id="nbSetRoot" class="nb-input" value="${esc(b.comfy_root || "")}"><button type="button" id="nbDetectBtn" class="nb-btn">${t("自动识别子目录", "Auto Detect")}</button></div>
          </div>
          <div class="nb-field"><label>${t("工作流目录", "Workflows Folder")}</label><input id="nbSetWf" class="nb-input" value="${esc(b.workflows_dir || "")}"></div>
          <div class="nb-field"><label>${t("输出目录", "Output Folder")}</label><input id="nbSetOut" class="nb-input" value="${esc(b.output_dir || "")}"></div>
          <div class="nb-field"><label>${t("默认保存前缀", "Default Save Prefix")}</label><input id="nbSetPrefix" class="nb-input" value="${esc(cfg.ui_habits.default_save_prefix || "noodlebox")}"></div>
          <div class="nb-row"><span>${t("远程 ComfyUI 模式（隐藏本地目录）", "Remote Backend Mode")}</span><input type="checkbox" id="nbSetRemote" ${b.is_remote ? "checked" : ""}></div>
          <div class="nb-row"><span>${t("成图自动按分类移动归档（默认关闭，不打乱原输出目录）", "Auto-classify & move outputs (off by default)")}</span><input type="checkbox" id="nbSetAutoClassify" ${cfg.ui_habits.auto_classify_outputs ? "checked" : ""}></div>
        `;
        document.getElementById("nbSetBackendPick").addEventListener("change", (e) => {
          collectCurrentTabValues();
          cfg.active_backend_id = e.target.value;
          renderTab();
        });
        document.getElementById("nbAddBackendBtn").addEventListener("click", () => {
          collectCurrentTabValues();
          const nid = "backend_" + Date.now();
          cfg.backends.push({ id: nid, name: t("远程/新后端", "New Backend"), url: "http://127.0.0.1:8188", is_remote: true, comfy_root: "", workflows_dir: "", output_dir: "" });
          cfg.active_backend_id = nid;
          renderTab();
        });
        document.getElementById("nbDelBackendBtn").addEventListener("click", () => {
          if (cfg.backends.length <= 1) return;
          cfg.backends = cfg.backends.filter((x) => x.id !== b.id);
          cfg.active_backend_id = cfg.backends[0].id;
          renderTab();
        });
        document.getElementById("nbDetectBtn").addEventListener("click", async () => {
          const p = document.getElementById("nbSetRoot").value.trim();
          if (!p) { toast(t("请先填写目录路径", "Enter a folder path first"), "warning"); return; }
          const r = await fetch("/api/noodlebox/detect-comfy", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path: p }) });
          const d = await r.json();
          if (d.ok && d.detected && (d.detected.comfy_main || d.detected.workflows_dir)) {
            document.getElementById("nbSetWf").value = d.detected.workflows_dir || "";
            document.getElementById("nbSetOut").value = d.detected.output_dir || "";
            toast(t("已自动识别 ComfyUI 目录结构", "ComfyUI layout detected"), "success");
          } else {
            toast(t("未在该目录识别到 ComfyUI 结构，请检查路径", "No ComfyUI layout found at path"), "warning");
          }
        });
      } else if (activeTab === "ui") {
        const hidden = new Set(cfg.ui_habits.hidden_tabs || []);
        bd.innerHTML = `
          <div class="nb-field"><label>${t("界面语言 / Language", "Language / 界面语言")}</label>
            <select id="nbSetLang" class="nb-input"><option value="zh" ${cfg.language !== "en" ? "selected" : ""}>简体中文</option><option value="en" ${cfg.language === "en" ? "selected" : ""}>English</option></select>
          </div>
          <div class="nb-row"><span>${t("显示「人物外观描写」输入框（默认关闭）", "Show Character Appearance Box (off by default)")}</span><input type="checkbox" id="nbHabApp" ${cfg.ui_habits.show_appearance_box ? "checked" : ""}></div>
          <div class="nb-row"><span>${t("显示独立「LoRA 触发词」输入框", "Show Dedicated LoRA Trigger Box")}</span><input type="checkbox" id="nbHabLora" ${cfg.ui_habits.show_lora_box !== false ? "checked" : ""}></div>
          <div class="nb-row"><span>${t("显示 SeedVR2 2K/4K 高清放大选项", "Show SeedVR2 2K/4K Upscale")}</span><input type="checkbox" id="nbHabSeedvr" ${cfg.ui_habits.show_seedvr2_upscale ? "checked" : ""}></div>
          <div class="nb-row"><span>${t("显示输入框标题括号帮助提示语", "Show Field Helper Hints in Labels")}</span><input type="checkbox" id="nbHabHints" ${cfg.ui_habits.show_field_hints !== false ? "checked" : ""}></div>
          <div class="nb-row"><span>${t("侧边栏显示：图像反推", "Show Sidebar Tab: Image Tagger")}</span><input type="checkbox" id="nbShowTab_tagger" ${!hidden.has("tagger") ? "checked" : ""}></div>
          <div class="nb-row"><span>${t("侧边栏显示：提示词润色", "Show Sidebar Tab: Prompt Polish")}</span><input type="checkbox" id="nbShowTab_polish" ${!hidden.has("polish") ? "checked" : ""}></div>
          <div class="nb-row"><span>${t("侧边栏显示：常用词库", "Show Sidebar Tab: Saved Prompts")}</span><input type="checkbox" id="nbShowTab_savedprompts" ${!hidden.has("savedprompts") ? "checked" : ""}></div>
        `;
      } else if (activeTab === "translate") {
        const prov = cfg.translator.online_provider || "google";
        bd.innerHTML = `
          <div class="nb-card">
            <div style="font-weight:600;margin-bottom:8px;">${t("在线提示词翻译接口（叠在内置 14KB 词典之上）", "Online Prompt Translator (on top of built-in 14KB lexicon)")}</div>
            <div class="nb-field"><label>${t("在线渠道", "Online Provider")}</label>
              <select id="nbTrProv" class="nb-input">
                <option value="google" ${prov === "google" ? "selected" : ""}>${t("谷歌翻译（默认，免 Key）", "Google Translate (Default, No Key)")}</option>
                <option value="free_direct" ${prov === "free_direct" ? "selected" : ""}>${t("免 Key 免费翻译（国内直连）", "Free Direct API (No Key)")}</option>
                <option value="baidu" ${prov === "baidu" ? "selected" : ""}>${t("百度翻译官方 API（填免费 Key）", "Baidu Official API (Free Quota)")}</option>
                <option value="openai" ${prov === "openai" ? "selected" : ""}>${t("自定义 OpenAI 兼容 API", "Custom OpenAI-Compatible API")}</option>
                <option value="none" ${prov === "none" ? "selected" : ""}>${t("仅本地词典 / 离线模型", "Local Only")}</option>
              </select>
            </div>
            <div class="nb-field"><label>Baidu App ID / Key (${t("仅选百度时填写", "Baidu only")})</label>
              <div style="display:flex;gap:6px;"><input id="nbTrBaiduId" class="nb-input" placeholder="App ID" value="${esc(cfg.translator.baidu_appid || "")}"><input id="nbTrBaiduKey" class="nb-input" type="password" placeholder="${cfg.translator.has_baidu_key ? t("已保存密钥（留空保持不变）", "Saved (leave blank to keep)") : "Secret Key"}" value=""></div>
            </div>
            <div class="nb-field"><label>OpenAI API (${t("仅选 OpenAI 翻译时填写", "OpenAI translator only")})</label>
              <div style="display:flex;gap:6px;"><input id="nbTrOaiUrl" class="nb-input" placeholder="https://api.deepseek.com/v1" value="${esc(cfg.translator.openai_base_url || "")}"><input id="nbTrOaiKey" class="nb-input" type="password" placeholder="${cfg.translator.has_openai_api_key ? t("已保存密钥（留空保持不变）", "Saved (leave blank to keep)") : "API Key"}" value=""><input id="nbTrOaiModel" class="nb-input" placeholder="Model" value="${esc(cfg.translator.openai_model || "gpt-4o-mini")}"></div>
            </div>
            <button type="button" class="nb-btn" id="nbDlTransBtn">⬇ ${t("一键下载 CPU 离线翻译模型 (Qwen2.5-1.5B, ~1GB, 0 显存)", "Download Offline CPU Translator (Qwen2.5-1.5B, ~1GB)")}</button>
          </div>
          <div class="nb-card">
            <div style="font-weight:600;margin-bottom:8px;">${t("LLM 提示词润色 API（支持 DeepSeek / 硅基流动 / Ollama）", "LLM Prompt Polish API (OpenAI-Compatible)")}</div>
            <div class="nb-field"><input id="nbLlmUrl" class="nb-input" placeholder="API Base URL (e.g. https://api.siliconflow.cn/v1)" value="${esc(cfg.llm_polish.api_base_url || "")}"></div>
            <div style="display:flex;gap:6px;"><input id="nbLlmKey" class="nb-input" type="password" placeholder="${cfg.llm_polish.has_api_key ? t("已保存密钥（留空保持不变）", "Saved (leave blank to keep)") : "API Key"}" value=""><input id="nbLlmModel" class="nb-input" placeholder="Model (e.g. deepseek-chat)" value="${esc(cfg.llm_polish.model || "")}"></div>
          </div>
        `;
        document.getElementById("nbDlTransBtn").addEventListener("click", () => triggerCatalogDownload("translator_qwen"));
      } else if (activeTab === "tagger") {
        bd.innerHTML = `
          <div class="nb-card">
            <div style="font-weight:600;margin-bottom:6px;">${t("方式 0：一键导入本地已有反推模型目录", "Option 0: Import Existing Local Tagger Folder")}</div>
            <div style="font-size:12px;opacity:.8;margin-bottom:8px;">${t("已有 WD14 / Qwen2.5-VL / JoyCaption 模型目录？直接选择目录即可复用，无需重复下载。", "Already have WD14 / Qwen2.5-VL / JoyCaption locally? Pick the folder to reuse without re-downloading.")}</div>
            <div style="display:flex;gap:6px;">
              <input id="nbTagCustomDir" class="nb-input" placeholder="${t("留空使用默认 ./data/models/tagger", "Default: ./data/models/tagger")}" value="${esc(cfg.tagger.custom_models_dir || "")}">
              <button type="button" class="nb-btn nb-btn-primary" id="nbPickTagDirBtn">📁 ${t("一键选择目录", "Browse")}</button>
            </div>
          </div>
          <div class="nb-card">
            <div style="font-weight:600;margin-bottom:6px;">${t("方式 1：轻量离线模型（推荐）", "Option 1: Lightweight Offline Model (Recommended)")}</div>
            <div style="font-size:12px;opacity:.8;margin-bottom:8px;">${t("WD14 ViT v2（~350 MB），走 hf-mirror 镜像下载到 ./data/models/tagger/，低配电脑也能秒跑。", "WD14 ViT v2 (~350 MB), downloaded to ./data/models/tagger/ for fast offline tagging.")}</div>
            <button type="button" class="nb-btn nb-btn-primary" id="nbDlWd14Btn">⬇ ${t("一键下载 WD14 反推模型 (~350 MB)", "Download WD14 Tagger (~350 MB)")}</button>
            <span style="margin-left:8px;font-size:12px;">${NB.taggerReady.wd14_ready ? "✅ " + t("已安装", "Installed") : ""}</span>
          </div>
          <div class="nb-card">
            <div style="font-weight:600;margin-bottom:6px;">${t("方式 2：多模态视觉 API（零下载）", "Option 2: Vision API (Zero Download)")}</div>
            <div class="nb-field"><input id="nbTagApiUrl" class="nb-input" placeholder="API Base URL (Gemini / SiliconFlow / Ollama)" value="${esc(cfg.tagger.vision_api_url || "")}"></div>
            <div style="display:flex;gap:6px;"><input id="nbTagApiKey" class="nb-input" type="password" placeholder="${cfg.tagger.has_vision_api_key ? t("已保存密钥（留空保持不变）", "Saved (leave blank to keep)") : "API Key"}" value=""><input id="nbTagApiModel" class="nb-input" placeholder="Vision Model (e.g. Qwen/Qwen2.5-VL-7B)" value="${esc(cfg.tagger.vision_api_model || "")}"></div>
          </div>
          <div class="nb-card">
            <div style="font-weight:600;margin-bottom:6px;">${t("方式 3：高精离线视觉大模型（~2–4 GB）", "Option 3: High-Precision Offline Vision LLM (~2–4 GB)")}</div>
            <div style="font-size:12px;opacity:.8;margin-bottom:8px;">${t("适合 Qwen2.5-VL / JoyCaption，可一键导出交接文件让你的 AI Agent 自动帮装。", "For Qwen2.5-VL / JoyCaption — export an Agent Setup file so your AI Agent installs it for you.")}</div>
            <button type="button" class="nb-btn" id="nbTagExportAgentBtn">📄 ${t("导出 Agent 部署文件", "Export Agent Setup File")}</button>
          </div>
          <div id="nbDlStatusBox" style="font-size:12px;margin-top:6px;"></div>
        `;
        document.getElementById("nbPickTagDirBtn").addEventListener("click", async () => {
          try {
            const r = await fetch("/api/pick-folder", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({}) });
            const d = await r.json();
            if (d.ok && d.path) {
              document.getElementById("nbTagCustomDir").value = d.path;
              toast(t("已选择反推模型目录，点击「保存设置」生效", "Folder selected, click Save Settings"), "success");
            }
          } catch (_) {
            toast(t("打开目录选择器失败，可直接粘贴路径", "Folder picker failed, paste path directly"), "warning");
          }
        });
        document.getElementById("nbDlWd14Btn").addEventListener("click", () => triggerCatalogDownload("wd14_tagger"));
        document.getElementById("nbTagExportAgentBtn").addEventListener("click", () => exportAgentFile("setup"));
      } else if (activeTab === "wizard") {
        bd.innerHTML = `
          <div class="nb-card">
            <div style="font-weight:600;margin-bottom:8px;">${t("新手/老手向导 & AI Agent 交接文件", "Setup Wizard & AI Agent Handoff Files")}</div>
            <div style="display:flex;flex-wrap:wrap;gap:8px;">
              <button type="button" class="nb-btn nb-btn-primary" id="nbRerunWizBtn">🧭 ${t("重新运行开局硬件问卷", "Run Onboarding Wizard")}</button>
              <button type="button" class="nb-btn" id="nbExpVetBtn">📘 ${t("复制/查看老手 AI 导览 (NOODLEBOX_AGENT_GUIDE.md)", "View/Copy Veteran AI Guide")}</button>
              <button type="button" class="nb-btn" id="nbExpSetupBtn">📄 ${t("生成新手 Agent 部署交接文件", "Generate Beginner Agent Setup")}</button>
            </div>
          </div>
          <div class="nb-card">
            <div style="font-weight:600;margin-bottom:8px;">${t("免安装绿色版软件内更新", "Portable In-App Update Check")}</div>
            <div class="nb-field"><label>GitHub Repo</label><input id="nbUpdRepo" class="nb-input" value="${esc(cfg.updates.github_repo || "")}"></div>
            <div class="nb-row"><span>${t("启动时后台自动检查更新", "Auto-check updates on startup")}</span><input type="checkbox" id="nbUpdAuto" ${cfg.updates.auto_check !== false ? "checked" : ""}></div>
            <div class="nb-row"><span>${t("优先使用国内镜像源 (hf-mirror)", "Prefer mirror (hf-mirror)")}</span><input type="checkbox" id="nbUpdMirror" ${cfg.updates.use_mirror !== false ? "checked" : ""}></div>
            <div style="margin-top:10px;"><button type="button" class="nb-btn" id="nbCheckUpdBtn">🔄 ${t("立即检查更新", "Check for Updates Now")}</button> <span id="nbUpdResult" style="margin-left:8px;font-size:12px;"></span></div>
          </div>
        `;
        document.getElementById("nbRerunWizBtn").addEventListener("click", () => { mask.remove(); openOnboardingWizard(); });
        document.getElementById("nbExpVetBtn").addEventListener("click", () => exportAgentFile("veteran_guide"));
        document.getElementById("nbExpSetupBtn").addEventListener("click", () => exportAgentFile("setup"));
        document.getElementById("nbCheckUpdBtn").addEventListener("click", async () => {
          const sp = document.getElementById("nbUpdResult");
          sp.textContent = t("检查中...", "Checking...");
          const r = await fetch("/api/update/check");
          const d = await r.json();
          if (d.has_update) {
            sp.innerHTML = `<span class="nb-badge nb-badge-warn">${esc(t("发现新版本", "Update available"))}: ${esc(d.latest_version)}</span>`;
          } else if (d.ok) {
            sp.innerHTML = `<span class="nb-badge nb-badge-ok">${esc(t("已是最新版", "Up to date"))} (v${esc(d.current_version)})</span>`;
          } else {
            sp.textContent = t("检查失败（请检查网络或仓库名）", "Check failed");
          }
        });
      }
    }

    renderTab();
  }

  async function triggerCatalogDownload(itemId) {
    const useMirror = !!(NB.cfg && NB.cfg.updates && NB.cfg.updates.use_mirror);
    const r = await fetch("/api/downloads/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ item_id: itemId, use_mirror: useMirror }),
    });
    const d = await r.json();
    if (d.ok) {
      toast(t("已开始后台下载，请留意进度", "Background download started"), "success");
      pollDownloads();
    } else {
      toast(d.error || "Download error", "error");
    }
  }

  function pollDownloads() {
    clearInterval(NB.dlTimer);
    NB.dlTimer = setInterval(async () => {
      try {
        const r = await fetch("/api/downloads/status");
        const d = await r.json();
        const box = document.getElementById("nbDlStatusBox");
        if (box && d.jobs) {
          box.innerHTML = d.jobs
            .map((j) => `<div>${esc(j.name)}: <b>${esc(j.status)}</b> (${esc(j.progress)}% · ${esc(j.downloaded_mb)}/${esc(j.total_mb)} MB) ${j.error ? "⚠️ " + esc(j.error) : ""}</div>`)
            .join("");
        }
        if (!d.jobs || !d.jobs.some((j) => j.status === "downloading")) {
          clearInterval(NB.dlTimer);
          if (d.jobs && d.jobs.some((j) => j.status === "done")) {
            loadNBConfig();
          }
        }
      } catch (_) { clearInterval(NB.dlTimer); }
    }, 1500);
  }

  async function exportAgentFile(kind, extra = {}) {
    const r = await fetch("/api/onboarding/agent-handoff", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ kind, ...extra }),
    });
    const d = await r.json();
    if (!d.ok) return;
    await navigator.clipboard.writeText(d.content || "");
    const m = createModal(
      `${d.filename} (${t("已自动复制到剪贴板", "Copied to Clipboard")})`,
      `<p style="font-size:12px;opacity:.85;">${t("已保存至：", "Saved to: ")}<code>${d.path}</code><br>${t("直接把此文件或剪贴板内容发给你的 AI Agent（Antigravity / Claude / Cursor 等）即可自动搞定。", "Drop this file or paste it to your AI Agent to automate setup.")}</p><textarea class="nb-input" rows="12" readonly>${(d.content || "").replace(/</g, "&lt;")}</textarea>`,
      [{ label: t("关闭", "Close"), primary: true, onClick: () => m.remove() }]
    );
  }

  async function checkUpdatesSilent() {
    try {
      const r = await fetch("/api/update/check");
      const d = await r.json();
      if (d.has_update) {
        toast(t(`发现 NoodleBox 新版本 ${d.latest_version}，可到「设置 > 向导与更新」查看`, `NoodleBox ${d.latest_version} is available!`), "info");
      }
    } catch (_) {}
  }

  // -------------------------------------------------------------------------
  // 9. First-Run Veteran / Beginner Hardware Onboarding Wizard
  // -------------------------------------------------------------------------
  async function openOnboardingWizard() {
    let hw = null;
    let rec = null;
    try {
      const r = await fetch("/api/hardware/probe");
      const d = await r.json();
      hw = d.hardware;
      rec = d.recommendation;
    } catch (_) {}

    const markOnboardingDone = () => {
      if (NB.cfg) NB.cfg.onboarding_completed = true;
      try { localStorage.setItem("nb_onboarding_done", "1"); } catch (_) {}
      saveNBConfig({ onboarding_completed: true }).catch(() => {});
    };
    const dismissWizard = () => {
      markOnboardingDone();
      mask.remove();
    };
    const mask = createModal(
      t("欢迎使用 面条盒 · NoodleBox — 开局配置向导", "Welcome to NoodleBox — Setup Wizard"),
      "",
      [{ label: t("稍后设置", "Skip for Now"), onClick: dismissWizard }]
    );
    const closeX = mask.querySelector(".nb-close-x");
    if (closeX) {
      closeX.addEventListener("click", markOnboardingDone);
    }
    const bd = mask.querySelector(".nb-modal-bd");

    function renderRolePick() {
      bd.innerHTML = `
        <p style="margin-top:0;">${t("请选择你当前的使用状态，我们为你匹配最顺手的起步方式：", "Pick your setup path:")}</p>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;">
          <div class="nb-card" style="cursor:pointer;" id="nbWizVet">
            <div style="font-size:15px;font-weight:700;margin-bottom:6px;">⚡ ${t("我是老手（已有 ComfyUI / 模型）", "Veteran (Existing ComfyUI)")}</div>
            <div style="font-size:12px;opacity:.82;">${t("直接指向本机 ComfyUI 目录或填入远程地址，立即读取你的模型和工作流。", "Point to your existing ComfyUI folder or remote URL to use your models & workflows immediately.")}</div>
          </div>
          <div class="nb-card" style="cursor:pointer;" id="nbWizNew">
            <div style="font-size:15px;font-weight:700;margin-bottom:6px;">🌱 ${t("我是新手（需要硬件推荐与模型引导）", "Beginner (Hardware Check & Model Guide)")}</div>
            <div style="font-size:12px;opacity:.82;">${t("自动体检显卡/内存/CPU/硬盘，推荐 SDXL + Flux 最佳版本，并支持导出给 AI Agent 一键代装。", "Auto-detect GPU/RAM/CPU/Disk, recommend SDXL + Flux models, or export an AI Agent setup file.")}</div>
          </div>
        </div>
      `;
      document.getElementById("nbWizVet").addEventListener("click", renderVeteranStep);
      document.getElementById("nbWizNew").addEventListener("click", renderBeginnerStep);
    }

    function renderVeteranStep() {
      const list = (NB.cfg && NB.cfg.backends) || [];
      const activeIdx = Math.max(0, list.findIndex((x) => x.id === (NB.cfg && NB.cfg.active_backend_id)));
      const b = list[activeIdx] || {};
      bd.innerHTML = `
        <div class="nb-field"><label>ComfyUI URL</label><input id="nbWvUrl" class="nb-input" value="${esc(b.url || "http://127.0.0.1:8188")}"></div>
        <div class="nb-field"><label>${t("本机 ComfyUI 根目录（可选，兼容官方便携包/秋叶包）", "Local ComfyUI Folder (optional)")}</label><input id="nbWvRoot" class="nb-input" placeholder="e.g. D:\\ComfyUI_windows_portable" value="${esc(b.comfy_root || "")}"></div>
        <div style="display:flex;gap:8px;margin-top:12px;">
          <button type="button" class="nb-btn nb-btn-primary" id="nbWvSave">${t("保存并进入工作台", "Save & Start")}</button>
          <button type="button" class="nb-btn" id="nbWvGuide">📘 ${t("查看/复制老手 AI 导览文件", "Copy Veteran AI Guide")}</button>
          <button type="button" class="nb-btn" id="nbWvBack">${t("返回", "Back")}</button>
        </div>
      `;
      document.getElementById("nbWvBack").addEventListener("click", renderRolePick);
      document.getElementById("nbWvGuide").addEventListener("click", () => exportAgentFile("veteran_guide"));
      document.getElementById("nbWvSave").addEventListener("click", async () => {
        const url = document.getElementById("nbWvUrl").value.trim() || "http://127.0.0.1:8188";
        const root = document.getElementById("nbWvRoot").value.trim();
        const isLoopback = /^https?:\/\/(127\.0\.0\.1|localhost|\[::1\])(?::\d+)?(\/|$)/i.test(url);
        const backends = JSON.parse(JSON.stringify(NB.cfg.backends || []));
        const target = backends[activeIdx] || backends[0];
        target.url = url;
        target.comfy_root = root;
        // P0-03: Sync is_remote automatically when URL is non-loopback and no local root is given
        target.is_remote = !isLoopback && !root;
        await saveNBConfig({ onboarding_completed: true, backends });
        toast(t("配置完成，欢迎使用面条盒！", "Ready! Welcome to NoodleBox!"), "success");
        mask.remove();
      });
    }

    function renderBeginnerStep() {
      const h = hw || { gpu_name: "Unknown", vram_gb: 8, ram_gb: 16, cpu_cores: 8, disk_free_gb: 60 };
      const r = rec || { title_zh: "甜点轻量档", title_en: "Mid Tier", summary_zh: "", summary_en: "", models: [], warnings_zh: [], warnings_en: [] };
      const warns = (window.NoodleI18n && window.NoodleI18n.getLang() === "en") ? r.warnings_en : r.warnings_zh;

      bd.innerHTML = `
        <div class="nb-card">
          <div style="font-weight:600;margin-bottom:6px;">🖥️ ${t("自动体检硬件画像（可按需手动微调）", "Detected Hardware (Editable)")}</div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
            <div><label style="font-size:11.5px;">GPU / VRAM (GB)</label><input id="nbHwVram" class="nb-input" type="number" value="${h.vram_gb}"></div>
            <div><label style="font-size:11.5px;">RAM (GB)</label><input id="nbHwRam" class="nb-input" type="number" value="${h.ram_gb}"></div>
            <div><label style="font-size:11.5px;">CPU Threads</label><input id="nbHwCpu" class="nb-input" type="number" value="${h.cpu_cores}"></div>
            <div><label style="font-size:11.5px;">${t("目标盘剩余空间 (GB)", "Free Disk (GB)")}</label><input id="nbHwDisk" class="nb-input" type="number" value="${h.disk_free_gb}"></div>
          </div>
          <div style="font-size:11.5px;opacity:.75;margin-top:6px;">GPU: ${esc(h.gpu_name)}</div>
          <button type="button" class="nb-btn" style="margin-top:8px;" id="nbReCalcBtn">🔄 ${t("按上方数值重新判定推荐模型", "Re-evaluate Recommendation")}</button>
        </div>
        <div class="nb-card">
          <div style="font-weight:700;color:#818cf8;margin-bottom:4px;">${t(r.title_zh, r.title_en)}</div>
          <div style="font-size:12.5px;margin-bottom:8px;">${t(r.summary_zh, r.summary_en)}</div>
          ${(warns || []).map((w) => `<div style="font-size:12px;color:#fbbf24;margin-bottom:4px;">⚠️ ${w}</div>`).join("")}
          <div style="margin-top:8px;">
            ${(r.models || []).map((m) => `<label style="display:flex;align-items:center;gap:8px;padding:4px 0;"><input type="checkbox" class="nbRecModelCk" value="${m.id}" checked> <b>${t(m.name, m.name_en)}</b> (~${m.size_gb} GB)</label>`).join("")}
          </div>
        </div>
        <div class="nb-field"><label>${t("目标部署目录（留空默认放程序旁）", "Target ComfyUI Install Folder")}</label><input id="nbInstallDir" class="nb-input" placeholder="e.g. E:\\ComfyUI_Portable"></div>
        <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:10px;">
          <button type="button" class="nb-btn nb-btn-primary" id="nbActAgent">🤖 ${t("导出交接文件丢给 AI Agent 帮我装", "Export NOODLEBOX_AGENT_SETUP.md for AI Agent")}</button>
          <button type="button" class="nb-btn" id="nbActAutoDl">⬇ ${t("软件内直接下载已选模型", "Download Selected Models In-App")}</button>
          <button type="button" class="nb-btn" id="nbActDone">${t("完成并进入工作台", "Finish & Enter")}</button>
        </div>
      `;

      document.getElementById("nbReCalcBtn").addEventListener("click", async () => {
        const rawVram = parseFloat(document.getElementById("nbHwVram").value);
        const rawRam = parseFloat(document.getElementById("nbHwRam").value);
        const rawCpu = parseInt(document.getElementById("nbHwCpu").value, 10);
        const rawDisk = parseFloat(document.getElementById("nbHwDisk").value);
        hw = {
          ...h,
          vram_gb: Number.isFinite(rawVram) ? rawVram : 0,
          ram_gb: Number.isFinite(rawRam) ? rawRam : 16,
          cpu_cores: Number.isFinite(rawCpu) ? rawCpu : 4,
          disk_free_gb: Number.isFinite(rawDisk) ? rawDisk : null,
          gpu_vendor: (Number.isFinite(rawVram) && rawVram > 0) ? "nvidia" : "other",
        };
        const resp = await fetch("/api/onboarding/recommend", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ hardware: hw }),
        });
        const d = await resp.json();
        if (d.ok) { rec = d.recommendation; renderBeginnerStep(); }
      });

      document.getElementById("nbActAgent").addEventListener("click", () => {
        const selected = Array.from(document.querySelectorAll(".nbRecModelCk:checked")).map((c) => c.value);
        const dir = document.getElementById("nbInstallDir").value.trim();
        exportAgentFile("setup", { hardware: hw, selected_model_ids: selected, install_dir: dir, need_comfyui: true, use_mirror: true });
      });

      document.getElementById("nbActAutoDl").addEventListener("click", async () => {
        const selected = Array.from(document.querySelectorAll(".nbRecModelCk:checked")).map((c) => c.value);
        const dir = document.getElementById("nbInstallDir").value.trim();
        for (const id of selected) {
          await fetch("/api/downloads/start", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ item_id: id, target_root: dir || null, use_mirror: true }),
          });
        }
        toast(t(`已加入 ${selected.length} 个后台下载任务`, `Started ${selected.length} background downloads`), "success");
      });

      document.getElementById("nbActDone").addEventListener("click", async () => {
        await saveNBConfig({ onboarding_completed: true });
        mask.remove();
      });
    }

    renderRolePick();
  }

  // -------------------------------------------------------------------------
  // Boot
  // -------------------------------------------------------------------------
  function boot() {
    injectStyles();
    setupTopbarControls();
    enhancePromptBoxes();
    bindGlobalUndoTrackers();
    bindHistoryContextMenu();
    bindPngDragDrop();
    bindUnconfiguredTabGuards();
    window.addEventListener("noodlebox:lang-changed", () => {
      updateQuickFolderDisplay();
      renderBackendSwitcher();
      updateUndoBtn();
    });
    loadNBConfig();
  }

  window.addEventListener("noodlebox:lang-changed", () => {
    updateQuickFolderDisplay();
    updateUndoBtn();
  });

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }

  window.NoodleBox = {
    openSettings: openSettingsModal,
    openWizard: openOnboardingWizard,
    undo: performUndo,
    pushUndo,
    freeVram,
  };
})();
