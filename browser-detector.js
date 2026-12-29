/**
 * Module A: Browser-Based Display Detection
 * Uses Window Management API (getScreenDetails, permissions.query, screenschange)
 * and basic window.screen properties. Does NOT use resolution heuristics.
 */
window.BrowserDetector = (() => {
  "use strict";

  let screenDetails = null;
  let screensChangeHandler = null;
  let permissionStatusObj = null;

  function checkSupport() {
    return {
      getScreenDetails: typeof window.getScreenDetails === "function",
      permissionsQuery: Boolean(navigator.permissions && typeof navigator.permissions.query === "function"),
      isSecureContext: Boolean(window.isSecureContext),
      screenIsExtended: "isExtended" in window.screen ? Boolean(window.screen.isExtended) : null
    };
  }

  async function queryPermission(onPermissionChange) {
    const support = checkSupport();
    if (!support.getScreenDetails) {
      return { state: "unsupported", detail: "window.getScreenDetails() is not supported in this browser." };
    }
    if (!support.permissionsQuery) {
      return { state: "unsupported", detail: "navigator.permissions.query() is not available." };
    }

    try {
      const status = await navigator.permissions.query({ name: "window-management" });
      permissionStatusObj = status;
      if (typeof onPermissionChange === "function") {
        status.addEventListener("change", () => onPermissionChange(status.state));
      }
      return { state: status.state, detail: `Permission state: ${status.state}` };
    } catch (err) {
      return {
        state: "unsupported",
        detail: `Permission query failed (${err.name}: ${err.message}).`
      };
    }
  }

  function mapScreens(screens) {
    return (screens || []).map((s, idx) => ({
      index: idx + 1,
      label: s.label || "",
      isPrimary: Boolean(s.isPrimary),
      isInternal: "isInternal" in s ? Boolean(s.isInternal) : null,
      width: s.width,
      height: s.height,
      availWidth: s.availWidth,
      availHeight: s.availHeight,
      left: s.left,
      top: s.top,
      devicePixelRatio: s.devicePixelRatio || window.devicePixelRatio || 1
    }));
  }

  async function detect() {
    const support = checkSupport();
    if (!support.getScreenDetails) {
      return {
        ok: false,
        reason: "unsupported",
        error: "Browser does not support window.getScreenDetails()."
      };
    }

    try {
      screenDetails = await window.getScreenDetails();
      const screens = mapScreens(screenDetails.screens);
      return {
        ok: true,
        permissionState: "granted",
        logicalDisplayCount: screens.length,
        screens,
        screenIsExtended: "isExtended" in window.screen ? Boolean(window.screen.isExtended) : null,
        capabilities: {
          canDetect: [
            "Logical desktop screens (Extended mode)",
            "Primary vs. secondary logical screen",
            "Screen resolution & available workspace",
            "Virtual desktop coordinates (left, top)",
            "screenschange events on logical topology changes"
          ],
          cannotDetect: [
            "Physical targets sharing one source in Windows Duplicate (Mirror) mode",
            "Inactive but physically connected monitors (e.g., Show only on 1)",
            "Monitor EDID manufacturer, product code, or physical connector (HDMI/DP/eDP)"
          ]
        }
      };
    } catch (err) {
      if (err.name === "NotAllowedError" || err.name === "SecurityError") {
        return {
          ok: false,
          reason: "denied",
          permissionState: "denied",
          error: `${err.name}: ${err.message}`
        };
      }
      return {
        ok: false,
        reason: "error",
        error: `${err.name}: ${err.message}`
      };
    }
  }

  function attachLiveListener(onChange) {
    if (!screenDetails || screensChangeHandler) return false;
    screensChangeHandler = () => {
      const screens = mapScreens(screenDetails.screens);
      onChange({
        logicalDisplayCount: screens.length,
        screens,
        screenIsExtended: "isExtended" in window.screen ? Boolean(window.screen.isExtended) : null
      });
    };
    screenDetails.addEventListener("screenschange", screensChangeHandler);
    return true;
  }

  function detachLiveListener() {
    if (screenDetails && screensChangeHandler) {
      screenDetails.removeEventListener("screenschange", screensChangeHandler);
      screensChangeHandler = null;
    }
  }

  return {
    checkSupport,
    queryPermission,
    detect,
    attachLiveListener,
    detachLiveListener
  };
})();
