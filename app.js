(() => {
  "use strict";

  const el = {
    browserCompatBadge: document.getElementById("browser-compat-badge"),
    browserCompatText: document.getElementById("browser-compat-text"),
    nativeCompatBadge: document.getElementById("native-compat-badge"),
    nativeCompatText: document.getElementById("native-compat-text"),
    consentCard: document.getElementById("consent-card"),
    consentStatusPill: document.getElementById("consent-status-pill"),
    grantConsentBtn: document.getElementById("grant-consent-btn"),
    runBothBtn: document.getElementById("run-both-btn"),
    runBrowserBtn: document.getElementById("run-browser-btn"),
    runNativeBtn: document.getElementById("run-native-btn"),
    liveToggle: document.getElementById("live-monitoring-toggle"),
    liveStatusText: document.getElementById("live-status-text"),
    comparisonConfidence: document.getElementById("comparison-confidence"),
    compareBrowserVal: document.getElementById("compare-browser-value"),
    compareBrowserSub: document.getElementById("compare-browser-sub"),
    compareNativeVal: document.getElementById("compare-native-value"),
    compareNativeSub: document.getElementById("compare-native-sub"),
    compareConfigBox: document.getElementById("compare-config-box"),
    compareConfigVal: document.getElementById("compare-config-value"),
    compareConfigSub: document.getElementById("compare-config-sub"),
    browserPermPill: document.getElementById("browser-perm-pill"),
    browserCount: document.getElementById("browser-count"),
    browserPermText: document.getElementById("browser-perm-text"),
    browserExtended: document.getElementById("browser-extended"),
    browserDisplaysList: document.getElementById("browser-displays-list"),
    nativeTopologyPill: document.getElementById("native-topology-pill"),
    nativeActivePaths: document.getElementById("native-active-paths"),
    nativeDistinctTargets: document.getElementById("native-distinct-targets"),
    nativeDistinctSources: document.getElementById("native-distinct-sources"),
    nativePathsList: document.getElementById("native-paths-list"),
    nativeInactiveList: document.getElementById("native-inactive-list"),
    nativeEnumList: document.getElementById("native-enum-list"),
    activityLog: document.getElementById("activity-log"),
    clearLogBtn: document.getElementById("clear-log-btn")
  };

  const state = {
    consentGranted: false,
    nativeAvailable: false,
    browserResult: null,
    nativeResult: null,
    eventSource: null
  };

  function timestamp() {
    return new Date().toLocaleTimeString([], { hour12: false, hour: "2-digit", minute: "2-digit", second: "2-digit" });
  }

  function addLog(message, type = "info") {
    const li = document.createElement("li");
    li.className = `log-item log-${type}`;
    li.innerHTML = `<span class="log-time">[${timestamp()}]</span><span></span>`;
    li.querySelector("span:last-child").textContent = message;
    el.activityLog.prepend(li);
  }

  function esc(text) {
    const d = document.createElement("div");
    d.textContent = text == null ? "" : String(text);
    return d.innerHTML;
  }

  async function checkNativeHealth() {
    try {
      const res = await fetch("/api/health", { cache: "no-store" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      state.nativeAvailable = Boolean(data.nativeAvailable);
      el.nativeCompatBadge.className = "badge badge-supported";
      el.nativeCompatText.textContent = data.win32LiveMonitorActive
        ? "Native Windows API: Available (Win32 Events Active)"
        : "Native Windows API: Available";
    } catch (err) {
      state.nativeAvailable = false;
      el.nativeCompatBadge.className = "badge badge-unsupported";
      el.nativeCompatText.textContent = "Native Windows API: Unavailable (run server.py)";
    }
  }

  async function initBrowserCheck() {
    const support = window.BrowserDetector.checkSupport();
    if (!support.getScreenDetails) {
      el.browserCompatBadge.className = "badge badge-unsupported";
      el.browserCompatText.textContent = "Browser API: Not Supported";
    } else if (!support.isSecureContext) {
      el.browserCompatBadge.className = "badge badge-warning";
      el.browserCompatText.textContent = "Browser API: Requires localhost/HTTPS";
    } else {
      el.browserCompatBadge.className = "badge badge-supported";
      el.browserCompatText.textContent = "Browser API: Supported";
    }

    const perm = await window.BrowserDetector.queryPermission((newState) => {
      updateBrowserPermUI(newState);
      addLog(`Browser window-management permission changed to "${newState}".`, newState === "denied" ? "error" : "info");
    });
    updateBrowserPermUI(perm.state);
  }

  function updateBrowserPermUI(permState) {
    const pillClass = permState === "granted" ? "pill-granted" : permState === "denied" || permState === "unsupported" ? "pill-denied" : "pill-prompt";
    el.browserPermPill.className = `pill ${pillClass}`;
    el.browserPermPill.textContent = permState;
    el.browserPermText.textContent = permState;
  }

  function renderBrowserDisplays(res) {
    state.browserResult = res;
    if (!res.ok) {
      el.browserCount.textContent = res.reason === "denied" ? "Denied" : "N/A";
      el.browserExtended.textContent = "—";
      if (res.permissionState) updateBrowserPermUI(res.permissionState);
      el.browserDisplaysList.innerHTML = `<div class="empty-state">${esc(res.error)}</div>`;
      updateComparison();
      return;
    }

    updateBrowserPermUI("granted");
    el.browserCount.textContent = String(res.logicalDisplayCount);
    el.browserExtended.textContent = res.screenIsExtended === null ? "N/A" : String(res.screenIsExtended);

    el.browserDisplaysList.innerHTML = res.screens
      .map(
        (s) => `
      <article class="item-card">
        <div class="item-card-header">
          <span>Display ${s.index}${s.label ? ` — ${esc(s.label)}` : ""}</span>
          <span class="pill ${s.isPrimary ? "pill-info" : ""}">${s.isPrimary ? "Primary" : "Secondary"}</span>
        </div>
        <div class="kv-grid">
          <span>Resolution</span><span>${s.width} × ${s.height} px</span>
          <span>Available</span><span>${s.availWidth} × ${s.availHeight} px</span>
          <span>Coordinates (X, Y)</span><span>(${s.left}, ${s.top})</span>
          <span>Device Pixel Ratio</span><span>${s.devicePixelRatio}</span>
        </div>
      </article>
    `
      )
      .join("");

    if (el.liveToggle.checked) {
      window.BrowserDetector.attachLiveListener((updated) => {
        renderBrowserDisplays({ ok: true, permissionState: "granted", ...updated });
        addLog(`Browser screenschange: ${updated.logicalDisplayCount} logical display(s).`, "change");
      });
    }

    updateComparison();
  }

  function renderNativeDisplays(data) {
    state.nativeResult = data;
    el.nativeActivePaths.textContent = String(data.activePathCount);
    el.nativeDistinctTargets.textContent = String(data.distinctTargetCount);
    el.nativeDistinctSources.textContent = String(data.distinctSourceCount);

    const pillClass = data.hasClonedTargets ? "pill-warn" : data.distinctTargetCount > 1 ? "pill-granted" : "pill-info";
    el.nativeTopologyPill.className = `pill ${pillClass}`;
    el.nativeTopologyPill.textContent = data.topology;

    if (!data.activePaths || data.activePaths.length === 0) {
      el.nativePathsList.innerHTML = `<div class="empty-state">No active display paths returned.</div>`;
    } else {
      el.nativePathsList.innerHTML = data.activePaths
        .map((p) => {
          const name = p.targetInfo?.friendlyName || p.edid?.edidMonitorName || (p.isInternal ? "Internal Panel" : "External Monitor");
          const manuf = p.edid?.manufacturerCode || p.targetInfo?.edidManufacturerCode || "—";
          const prod = p.edid?.productCode || p.targetInfo?.edidProductCode || "—";
          const resStr = p.sourceMode ? `${p.sourceMode.width} × ${p.sourceMode.height} @ (${p.sourceMode.x}, ${p.sourceMode.y})` : "N/A";
          return `
          <article class="item-card">
            <div class="item-card-header">
              <span>Path #${p.pathIndex}: ${esc(name)}</span>
              <span class="pill pill-granted">${p.isInternal ? "Internal" : "External"}</span>
            </div>
            <div class="kv-grid">
              <span>Source → Target</span><span>${esc(p.sourceGdiName || p.sourceKey)} → Target ${p.targetId}</span>
              <span>Connector</span><span>${esc(p.outputTechnology)}</span>
              <span>Manufacturer / Product</span><span>${esc(manuf)} / ${esc(prod)}</span>
              <span>Desktop Source Mode</span><span>${esc(resStr)}</span>
              <span>Target Available</span><span>${p.targetAvailable ? "Yes (Connected)" : "No"}</span>
            </div>
          </article>
        `;
        })
        .join("");
    }

    if (!data.availableInactiveTargets || data.availableInactiveTargets.length === 0) {
      el.nativeInactiveList.innerHTML = `<div class="empty-state">None detected.</div>`;
    } else {
      el.nativeInactiveList.innerHTML = data.availableInactiveTargets
        .map(
          (t) => `
        <article class="item-card">
          <div class="item-card-header">
            <span>${esc(t.friendlyName)}</span>
            <span class="pill pill-warn">Attached / Inactive</span>
          </div>
          <div class="kv-grid">
            <span>Connector</span><span>${esc(t.outputTechnology)}</span>
            <span>Target Key</span><span>${esc(t.targetKey)}</span>
          </div>
        </article>
      `
        )
        .join("");
    }

    el.nativeEnumList.innerHTML = (data.enumDisplayDevices || [])
      .map(
        (d) => `
      <div class="item-card">
        <div class="item-card-header">
          <span>${esc(d.deviceName)} (${esc(d.deviceString)})</span>
          <span class="pill ${d.attachedToDesktop ? "pill-granted" : ""}">${d.attachedToDesktop ? "Attached" : "Not Attached"}</span>
        </div>
        <div class="kv-grid">
          <span>Primary / Flags</span><span>${d.isPrimary ? "Primary" : "Secondary"} (${esc(d.stateFlagsHex)})</span>
          <span>Monitors</span><span>${d.monitors.map((m) => `${esc(m.deviceString)} [${m.active ? "Active" : "Inactive"}]`).join(", ") || "None"}</span>
        </div>
      </div>
    `
      )
      .join("");

    updateComparison();
  }

  function updateComparison() {
    const b = state.browserResult;
    const n = state.nativeResult;

    if (b) {
      if (b.ok) {
        el.compareBrowserVal.textContent = `${b.logicalDisplayCount} logical display${b.logicalDisplayCount === 1 ? "" : "s"}`;
        el.compareBrowserSub.textContent = "Confirmed via Window Management API";
      } else {
        el.compareBrowserVal.textContent = b.reason === "denied" ? "Permission Denied" : "Unavailable";
        el.compareBrowserSub.textContent = b.error;
      }
    }

    if (n) {
      el.compareNativeVal.textContent = `${n.distinctTargetCount} active physical target${n.distinctTargetCount === 1 ? "" : "s"}`;
      const inactiveNote = n.availableInactiveTargets?.length
        ? ` (+${n.availableInactiveTargets.length} attached inactive)`
        : "";
      el.compareNativeSub.textContent = `${n.activePathCount} active path(s), ${n.distinctSourceCount} source(s)${inactiveNote}`;
    }

    el.compareConfigBox.className = "compare-box compare-box-highlight";
    if (!n && !b) return;

    if (n && n.hasClonedTargets) {
      el.compareConfigBox.classList.add("state-duplicate");
      el.comparisonConfidence.className = "pill pill-warn";
      el.comparisonConfidence.textContent = "Confirmed (Native Topology)";
      el.compareConfigVal.textContent = n.topology;
      el.compareConfigSub.textContent =
        b && b.ok && b.logicalDisplayCount === 1
          ? "Confirmed: Multiple physical targets share 1 desktop source while Browser reports 1 logical display."
          : "Confirmed: Multiple physical targets share a single desktop source.";
    } else if (n && n.distinctTargetCount > 1) {
      el.compareConfigBox.classList.add("state-extended");
      el.comparisonConfidence.className = "pill pill-granted";
      el.comparisonConfidence.textContent = "Confirmed";
      el.compareConfigVal.textContent = n.topology;
      el.compareConfigSub.textContent = "Confirmed: Multiple active physical targets on distinct desktop sources.";
    } else if (n && n.distinctTargetCount === 1 && n.availableInactiveTargets?.length > 0) {
      el.compareConfigBox.classList.add("state-single");
      el.comparisonConfidence.className = "pill pill-info";
      el.comparisonConfidence.textContent = "Confirmed + Inactive Attached";
      el.compareConfigVal.textContent = "Single Active + Attached Inactive Target";
      el.compareConfigSub.textContent = `1 active display; ${n.availableInactiveTargets.length} additional monitor physically connected but disabled in Windows.`;
    } else if (n && n.distinctTargetCount === 1) {
      el.compareConfigBox.classList.add("state-single");
      el.comparisonConfidence.className = "pill pill-info";
      el.comparisonConfidence.textContent = "Confirmed";
      el.compareConfigVal.textContent = "Single Physical Display";
      el.compareConfigSub.textContent = "Both Browser and Native Windows APIs report 1 active display.";
    }
  }

  async function runBrowserDetection() {
    if (!state.consentGranted) return;
    const res = await window.BrowserDetector.detect();
    renderBrowserDisplays(res);
    addLog(
      res.ok
        ? `Browser detection: ${res.logicalDisplayCount} logical display(s).`
        : `Browser detection failed: ${res.error}`,
      res.ok ? "info" : "error"
    );
  }

  async function runNativeDetection() {
    if (!state.consentGranted) return;
    if (!state.nativeAvailable) {
      addLog("Native detection unavailable. Start server.py on localhost:8080.", "error");
      return;
    }
    try {
      const res = await fetch("/api/native-displays", {
        cache: "no-store",
        headers: { "X-User-Consent": "granted" }
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
      renderNativeDisplays(data);
      addLog(
        `Native detection: ${data.distinctTargetCount} active target(s), topology = ${data.topology}.`,
        data.hasClonedTargets || data.distinctTargetCount > 1 ? "success" : "info"
      );
    } catch (err) {
      addLog(`Native detection error: ${err.message}`, "error");
    }
  }

  function connectSSE() {
    if (state.eventSource || !el.liveToggle.checked) return;
    const es = new EventSource("/api/events");
    state.eventSource = es;

    es.onmessage = (msg) => {
      try {
        const evt = JSON.parse(msg.data);
        if (evt.event === "CONNECTED") {
          el.liveStatusText.textContent = evt.win32LiveMonitorActive
            ? "Live events: Win32 WM_DISPLAYCHANGE / WM_DEVICECHANGE Active"
            : "Live events: SSE connected (Win32 listener inactive)";
          return;
        }
        addLog(`Native ${evt.event}: ${evt.detail}`, "change");
        if (state.consentGranted && el.liveToggle.checked) {
          runNativeDetection();
        }
      } catch (_) {}
    };

    es.onerror = () => {
      el.liveStatusText.textContent = "Live events: Reconnecting to local server...";
    };
  }

  function disconnectSSE() {
    if (state.eventSource) {
      state.eventSource.close();
      state.eventSource = null;
    }
    el.liveStatusText.textContent = "Live events: Paused";
  }

  el.grantConsentBtn.addEventListener("click", async () => {
    state.consentGranted = true;
    el.consentCard.classList.add("consent-granted");
    el.consentStatusPill.className = "pill pill-granted";
    el.consentStatusPill.textContent = "Consent Granted";
    el.grantConsentBtn.disabled = true;
    el.grantConsentBtn.textContent = "Consent Granted";
    el.runBothBtn.disabled = false;
    el.runBrowserBtn.disabled = false;
    el.runNativeBtn.disabled = false;
    addLog("User granted explicit consent for display detection.", "success");
    await Promise.all([runBrowserDetection(), runNativeDetection()]);
  });

  el.runBothBtn.addEventListener("click", () => Promise.all([runBrowserDetection(), runNativeDetection()]));
  el.runBrowserBtn.addEventListener("click", runBrowserDetection);
  el.runNativeBtn.addEventListener("click", runNativeDetection);

  el.liveToggle.addEventListener("change", () => {
    if (el.liveToggle.checked) {
      connectSSE();
      addLog("Live monitoring enabled.", "info");
    } else {
      disconnectSSE();
      window.BrowserDetector.detachLiveListener();
      addLog("Live monitoring paused.", "info");
    }
  });

  el.clearLogBtn.addEventListener("click", () => {
    el.activityLog.innerHTML = "";
  });

  async function init() {
    await Promise.all([checkNativeHealth(), initBrowserCheck()]);
    if (state.nativeAvailable && el.liveToggle.checked) {
      connectSSE();
    }
    addLog("Dashboard initialized. Awaiting explicit user consent.", "info");
  }

  init();
})();
