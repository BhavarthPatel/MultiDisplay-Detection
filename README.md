# Advanced Physical Display Detection POC for Online Proctoring

A standalone research & feasibility POC comparing **Browser-Based Display Detection** (Chrome Window Management API) against **Native Windows Display APIs** (`QueryDisplayConfig`, `DisplayConfigGetDeviceInfo`, `EnumDisplayDevicesW`, and monitor EDID) to evaluate whether physical monitors—especially in **Windows Duplicate (Mirror) mode**—can be reliably distinguished.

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
