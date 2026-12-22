(function () {
  "use strict";

  // Theme toggle
  const root = document.documentElement;
  const themeBtn = document.getElementById("theme-toggle");
  const saved = localStorage.getItem("mindport-theme");
  if (saved === "dark") {
    root.setAttribute("data-theme", "dark");
    themeBtn.textContent = "Light mode";
  }

  themeBtn.addEventListener("click", () => {
    const isDark = root.getAttribute("data-theme") === "dark";
    if (isDark) {
      root.removeAttribute("data-theme");
      themeBtn.textContent = "Dark mode";
      localStorage.setItem("mindport-theme", "light");
    } else {
      root.setAttribute("data-theme", "dark");
      themeBtn.textContent = "Light mode";
      localStorage.setItem("mindport-theme", "dark");
    }
  });

  // Copy buttons
  document.querySelectorAll(".copy-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const text = btn.getAttribute("data-copy") || "";
      try {
        await navigator.clipboard.writeText(text);
        const orig = btn.textContent;
        btn.textContent = "Copied!";
        setTimeout(() => (btn.textContent = orig), 1500);
      } catch {
        btn.textContent = "Select & copy";
      }
    });
  });

  // Interactive simulated demo
  const nodes = [
    {
      path: "service/auth.py",
      language: "python",
      symbols: ["validate_session", "SessionExpired"],
      imports: ["service/tokens.py", "service/clock.py"],
      dependents: ["api/routes.py"],
      provenance: "observed (static Python AST)",
      freshness: "fresh"
    },
    {
      path: "service/tokens.py",
      language: "python",
      symbols: ["decode_token", "verify_signature"],
      imports: [],
      dependents: ["service/auth.py"],
      provenance: "observed (static Python AST)",
      freshness: "fresh"
    },
    {
      path: "service/clock.py",
      language: "python",
      symbols: ["utc_now"],
      imports: [],
      dependents: ["service/auth.py"],
      provenance: "observed (static Python AST)",
      freshness: "fresh"
    },
    {
      path: "api/routes.py",
      language: "python",
      symbols: ["protected_endpoint"],
      imports: ["service/auth.py"],
      dependents: [],
      provenance: "observed (static Python AST)",
      freshness: "fresh"
    }
  ];

  let selectedPath = nodes[0].path;
  let sessionName = "Session A";
  const checkpoints = [
    {
      session: "Session A",
      summary: "Added expiry validation before route dispatch",
      provenance: "user-reported"
    }
  ];

  const nodeList = document.getElementById("node-list");
  const nodeDetail = document.getElementById("node-detail");
  const handoffPreview = document.getElementById("handoff-preview");
  const sessionBadge = document.getElementById("session-badge");
  const switchBtn = document.getElementById("switch-session");
  const budgetRange = document.getElementById("budget-range");
  const budgetValue = document.getElementById("budget-value");
  const checkpointInput = document.getElementById("checkpoint-input");
  const addCheckpointBtn = document.getElementById("add-checkpoint");
  const checkpointStatus = document.getElementById("checkpoint-status");

  function renderNodes() {
    nodeList.innerHTML = "";
    nodes.forEach((node) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "node-btn";
      btn.textContent = `${node.path} (${node.language})`;
      btn.setAttribute("aria-pressed", String(node.path === selectedPath));
      btn.addEventListener("click", () => {
        selectedPath = node.path;
        renderNodes();
        renderDetail();
        renderHandoff();
      });
      nodeList.appendChild(btn);
    });
  }

  function renderDetail() {
    const node = nodes.find((n) => n.path === selectedPath);
    if (!node) return;
    nodeDetail.innerHTML = `
      <h4 style="margin:0 0 0.4rem;">${node.path}</h4>
      <p style="font-size:0.9rem;"><strong>Symbols:</strong> ${node.symbols.join(", ")}</p>
      <p style="font-size:0.9rem;"><strong>Imports:</strong> ${node.imports.length ? node.imports.join(", ") : "None"}</p>
      <p style="font-size:0.9rem;"><strong>Dependents:</strong> ${node.dependents.length ? node.dependents.join(", ") : "None"}</p>
      <p style="font-size:0.85rem; margin-top:0.5rem;"><strong>Provenance:</strong> ${node.provenance} · <strong>Freshness:</strong> ${node.freshness}</p>
    `;
  }

  function renderHandoff() {
    const budget = Number(budgetRange.value);
    budgetValue.textContent = String(budget);
    const node = nodes.find((n) => n.path === selectedPath);
    const payload = {
      schema_version: 2,
      simulated: true,
      active_session: sessionName,
      task: {
        title: "Handle session expiry",
        goal: "Reject expired sessions before routing",
        decision: "Enforce expiry in service/auth.py"
      },
      focus_file: node,
      checkpoints: checkpoints.slice()
    };
    let json = JSON.stringify(payload, null, 2);
    const enc = new TextEncoder();
    if (enc.encode(json).length > budget) {
      payload.checkpoints = payload.checkpoints.slice(-1);
      payload.truncated = true;
      payload.omitted_reason = "UTF-8 byte budget exceeded";
      json = JSON.stringify(payload, null, 2);
    }
    handoffPreview.textContent = json;
  }

  switchBtn.addEventListener("click", () => {
    sessionName = sessionName === "Session A" ? "Session B" : "Session A";
    sessionBadge.textContent = `Active session: ${sessionName}`;
    switchBtn.textContent = sessionName === "Session A" ? "Switch to Session B" : "Switch to Session A";
    checkpointStatus.textContent = `Switched to ${sessionName}. Previous checkpoints remain available.`;
    renderHandoff();
  });

  addCheckpointBtn.addEventListener("click", () => {
    const summary = checkpointInput.value.trim();
    if (!summary) {
      checkpointStatus.textContent = "Enter a short checkpoint summary first.";
      return;
    }
    checkpoints.push({
      session: sessionName,
      summary,
      provenance: "user-reported (simulated)"
    });
    checkpointInput.value = "";
    checkpointStatus.textContent = `Recorded in ${sessionName}. Switch sessions to see it persist.`;
    renderHandoff();
  });

  budgetRange.addEventListener("input", renderHandoff);

  renderNodes();
  renderDetail();
  renderHandoff();
})();
