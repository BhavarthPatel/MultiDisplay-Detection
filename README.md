# MultiDisplay Detection

An open-source research proof-of-concept (POC) exploring physical monitor detection for online proctoring systems.

## Overview

### The Problem with Browser-Only Detection
Modern browsers expose multi-screen information through Chrome's **Window Management API** (`window.getScreenDetails()`), which is designed around **logical desktop surfaces** rather than physical display hardware. When two monitors are configured in **Windows Duplicate (Mirror) mode**, or when a second monitor is physically connected but disabled ("Show only on 1"), the browser typically reports only **1 logical display**.

### Browser vs. Native Windows Approach
This POC compares two independent modules side by side:
- **Browser Detection (Module A):** Uses `window.getScreenDetails()`, `navigator.permissions.query({ name: "window-management" })`, `screenDetails.screens`, and `screenschange` events.
- **Native Windows Detection (Module B):** Uses Windows Display Config and device APIs (`QueryDisplayConfig`, `DisplayConfigGetDeviceInfo`, `EnumDisplayDevicesW`, and monitor-only EDID lookups) to inspect physical display paths and targets independently of the logical desktop layout.

### Key Capabilities Investigated
- **Duplicate (Mirror) Mode Detection:** Uses `QueryDisplayConfig` (`QDC_ONLY_ACTIVE_PATHS`) to inspect source-to-target mappings. When multiple distinct `targetId`s share the same `(adapterId, sourceId)`, Windows is driving multiple physical monitors from a single desktop source.
- **Attached but Inactive Displays:** Uses `QueryDisplayConfig` (`QDC_ALL_PATHS`) to identify physically connected monitors that are currently disabled in Windows (`targetAvailable: true, isActive: false`).
- **EDID Identification:** Reads monitor manufacturer codes and model names from Windows EDID registry entries (without collecting serial numbers or unrelated USB/Bluetooth devices).
- **Real-Time Monitoring:** Combines browser `screenschange` events with a background Win32 message window listening for `WM_DISPLAYCHANGE` and `WM_DEVICECHANGE` (`GUID_DEVINTERFACE_MONITOR`), streamed to the dashboard via Server-Sent Events (`/api/events`).

### Objectives, Verification Scope & Limitations
- **Objective:** Evaluate the feasibility and limits of browser-based display detection versus native Windows APIs for display environment verification.
- **Verified vs. Untested Results:** On the test host, **Scenario 1** (1 active internal panel `NCP004D` + 1 physically attached inactive HDMI target `Google TV`), `EnumDisplayDevicesW` false-positive behavior, and live Win32 event registration have been **experimentally verified**. Multi-monitor physical hot-plug and Duplicate/Extend switching (**Scenarios 2–7**) are implemented at the API level and documented below, and are ready for interactive hardware verification.
- **Limitations:** Neither browser nor native OS APIs can detect a second monitor connected behind an external hardware HDMI/DisplayPort splitter (which duplicates the signal outside the GPU). Native detection also requires explicit user consent and a local Windows helper, and topology differences alone must never be used to automatically label a candidate as cheating.

## Architecture

- **Frontend (`index.html`, `styles.css`, `app.js`)**: Side-by-side comparison dashboard with an explicit user consent gate, live SSE + browser event log, and confirmed vs. inferred topology assessment.
- **Module A — Browser Detection (`browser-detector.js`)**: Uses `window.getScreenDetails()`, `navigator.permissions.query({ name: "window-management" })`, `screenDetails.screens`, `window.screen.isExtended`, and `screenschange`.
- **Module B — Native Windows Detection (`native_detector.py`)**: Pure Python `ctypes` (`user32.dll` + `winreg`) implementation with zero external packages:
  - `QueryDisplayConfig` (`QDC_ONLY_ACTIVE_PATHS` and `QDC_ALL_PATHS`)
  - `DisplayConfigGetDeviceInfo` (`GET_SOURCE_NAME` and `GET_TARGET_NAME`)
  - `EnumDisplayDevicesW` (adapter and monitor enumeration)
  - Monitor EDID registry lookup (`HKLM\SYSTEM\CurrentControlSet\Enum\DISPLAY\...\Device Parameters\EDID`) for manufacturer code and model name only (no serial numbers or unrelated USB/Bluetooth devices).
- **Win32 Live Monitor (`native_monitor.py`)**: Hidden top-level Win32 message window on a background thread listening for `WM_DISPLAYCHANGE` and `WM_DEVICECHANGE` (`GUID_DEVINTERFACE_MONITOR`) without polling, pushed to the dashboard via Server-Sent Events (`/api/events`).
- **Local Server (`server.py`)**: `ThreadingHTTPServer` on `http://127.0.0.1:8080` serving static files and `/api/health`, `/api/native-displays` (requires `X-User-Consent: granted`), and `/api/events`.

## Running Locally

1. Open a terminal in `c:\display check` and run:
   ```powershell
   python server.py
   ```
2. Open **http://localhost:8080** in Google Chrome.
3. Click **I Consent — Enable Detection** and allow Chrome's `window-management` permission prompt.

## Technical Findings: Which Windows APIs Worked

1. **`QueryDisplayConfig` (`QDC_ONLY_ACTIVE_PATHS`) — Most Reliable for Duplicate Mode**:
   - Returns each active `DISPLAYCONFIG_PATH_INFO` linking a `sourceInfo (adapterId, id)` to a `targetInfo (adapterId, id)`.
   - In **Duplicate (Mirror) mode**, Windows maps **multiple distinct `targetId`s to the same `(adapterId, sourceId)`**. Counting distinct `targetKey`s vs. distinct `sourceKey`s directly distinguishes Single, Extended, and Duplicate topologies.
2. **`QueryDisplayConfig` (`QDC_ALL_PATHS`) — Detects Physically Attached Inactive Monitors**:
   - Verified on this test host: even when Windows is set to "Show only on 1", `QDC_ALL_PATHS` reported `targetAvailable: true, isActive: false` for a physically connected HDMI target (`Google TV`) alongside the active internal panel (`NCP004D`).
3. **`DisplayConfigGetDeviceInfo` + EDID (`winreg`) — Reliable Identification**:
   - `GET_TARGET_NAME` provides `monitorFriendlyDeviceName`, `edidManufactureId`, `edidProductCodeId`, and `monitorDevicePath`.
   - Reading the matching `DISPLAY\<Model>\<Instance>\Device Parameters\EDID` key yields the 3-letter PNP manufacturer code and EDID monitor name.
4. **`EnumDisplayDevicesW` — Prone to False Positives if Used Alone**:
   - Verified on this test host: `DISPLAY2`, `DISPLAY3`, and `DISPLAY4` all returned `Generic PnP Monitor` with `StateFlags = 0x00000002` (`attached: true, active: false`) even when only 1 display was active. Callers must check `DISPLAY_DEVICE_ACTIVE` (`0x1`) and `DISPLAY_DEVICE_ATTACHED_TO_DESKTOP` (`0x1`), and `QueryDisplayConfig` is strictly superior for Clone/Duplicate topology.

## Known Limitations & False-Negative Scenarios

- **Hardware HDMI/DP Splitters**: A passive/active external HDMI splitter duplicates one video signal *outside* the GPU. Windows sees only **1** `targetId` and **1** EDID, so neither browser nor native Windows APIs can detect a second monitor behind an external splitter.
- **Browser-Only Limitation**: In Windows Duplicate mode, Chrome's `window.getScreenDetails().screens` reports **1** logical display because the OS desktop has only 1 virtual screen surface.
- **Docking Stations / MST Hubs**: DisplayPort MST hubs expose distinct `targetId`s to `QueryDisplayConfig`, whereas some USB-C/DisplayLink virtual adapters register as separate WDDM adapters (`adapterId`) or mirroring drivers.
- **Privacy & Proctoring Ethics**: Native detection requires explicit user consent and a local native helper; it cannot run purely inside a sandboxed web page. Topology differences alone must never be used to automatically label a candidate as cheating.

## Testing Scenarios Matrix (Scenarios 1–7)

> Note: On this test machine, the current live environment was verified with **1 active internal display (`NCP004D`, `1920×1080`) + 1 physically attached inactive HDMI target (`Google TV`)**. Multi-monitor physical hot-plug scenarios (Scenarios 2–7) should be executed interactively on your hardware using the running dashboard at `http://localhost:8080`.

| Scenario | Browser API (`getScreenDetails`) | Native API (`QueryDisplayConfig`) | Distinguishable? | Notes / Limitations |
| :--- | :--- | :--- | :--- | :--- |
| **1. One physical monitor** | 1 logical display | 1 active path, 1 distinct target | Yes | Verified on host (`NCP004D`). `QDC_ALL_PATHS` also surfaces attached-but-inactive HDMI targets (`Google TV`). |
| **2. Two monitors (Extended)** | 2 logical displays with distinct coordinates | 2 active paths, 2 distinct sources, 2 distinct targets | Yes | Both Browser and Native agree. |
| **3. Two monitors (Duplicate)** | **1 logical display** (False Negative) | **2 active paths, 1 shared source, 2 distinct targets** | **Yes (Native only)** | Critical test: `QueryDisplayConfig` detects 2 targets sharing 1 `sourceKey`; Browser cannot see the second target. |
| **4. Second monitor connected live** | `screenschange` fires (Extended only; silent in Duplicate) | `WM_DEVICECHANGE` + `WM_DISPLAYCHANGE` push SSE refresh | Yes (Native) | Win32 message window catches hot-plug even if Windows defaults to Duplicate or Show-Only-1. |
| **5. Second monitor disconnected live** | `screenschange` fires (Extended only) | `WM_DEVICECHANGE` (`DBT_DEVICEREMOVECOMPLETE`) + `WM_DISPLAYCHANGE` | Yes (Native) | Native updates active & inactive target counts immediately. |
| **6. Laptop + external HDMI** | 1 (Duplicate) or 2 (Extended) | `Internal (Embedded)` + `HDMI` targets with distinct EDIDs | Yes (Native) | `outputTechnology` distinguishes internal eDP/LVDS from external HDMI. |
| **7. Docking station monitor** | 1 (Duplicate) or 2 (Extended) | Distinct `targetId` (DP MST) or separate `adapterId` (DisplayLink) | Partial / Hardware-dependent | DisplayPort MST works natively; passive splitters cannot be detected. |
