"""
Module B: Native Windows Display Detection
Evaluates QueryDisplayConfig, DisplayConfigGetDeviceInfo, EnumDisplayDevicesW,
and monitor EDID (manufacturer/model only, no serial/unrelated device collection).
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import re
import time
import winreg
from typing import Any

user32 = ctypes.windll.user32

# --- QueryDisplayConfig Constants ---
QDC_ALL_PATHS = 0x00000001
QDC_ONLY_ACTIVE_PATHS = 0x00000002
QDC_DATABASE_CURRENT = 0x00000004

DISPLAYCONFIG_PATH_ACTIVE = 0x00000001

DISPLAYCONFIG_MODE_INFO_TYPE_SOURCE = 1
DISPLAYCONFIG_MODE_INFO_TYPE_TARGET = 2
DISPLAYCONFIG_MODE_INFO_TYPE_DESKTOP_IMAGE = 3

DISPLAYCONFIG_DEVICE_INFO_GET_SOURCE_NAME = 1
DISPLAYCONFIG_DEVICE_INFO_GET_TARGET_NAME = 2

# --- EnumDisplayDevicesW Constants ---
EDD_GET_DEVICE_INTERFACE_NAME = 0x00000001
DISPLAY_DEVICE_ATTACHED_TO_DESKTOP = 0x00000001
DISPLAY_DEVICE_MULTI_DRIVER = 0x00000002
DISPLAY_DEVICE_PRIMARY_DEVICE = 0x00000004
DISPLAY_DEVICE_MIRRORING_DRIVER = 0x00000008
DISPLAY_DEVICE_VGA_COMPATIBLE = 0x00000010
DISPLAY_DEVICE_REMOVABLE = 0x00000020
DISPLAY_DEVICE_MODESPRUNED = 0x08000000

OUTPUT_TECHNOLOGY_NAMES = {
    -1: "Other",
    0: "HD15 (VGA)",
    1: "S-Video",
    2: "Composite Video",
    3: "Component Video",
    4: "DVI",
    5: "HDMI",
    6: "LVDS",
    8: "D-Jpn",
    9: "SDI",
    10: "DisplayPort (External)",
    11: "DisplayPort (Embedded / eDP)",
    12: "UDI (External)",
    13: "UDI (Embedded)",
    14: "SDTV Dongle",
    15: "Miracast / Indirect",
    16: "Indirect Wired",
    -2147483648: "Internal (Embedded)",
    0x80000000: "Internal (Embedded)",
}


# --- Win32 Structures ---
class LUID(ctypes.Structure):
    _fields_ = [
        ("LowPart", wintypes.DWORD),
        ("HighPart", wintypes.LONG),
    ]

    def key(self) -> str:
        return f"{self.HighPart:08x}:{self.LowPart:08x}"


class DISPLAYCONFIG_RATIONAL(ctypes.Structure):
    _fields_ = [
        ("Numerator", wintypes.UINT),
        ("Denominator", wintypes.UINT),
    ]


class DISPLAYCONFIG_PATH_SOURCE_INFO(ctypes.Structure):
    _fields_ = [
        ("adapterId", LUID),
        ("id", wintypes.UINT),
        ("modeInfoIdx", wintypes.UINT),
        ("statusFlags", wintypes.UINT),
    ]


class DISPLAYCONFIG_PATH_TARGET_INFO(ctypes.Structure):
    _fields_ = [
        ("adapterId", LUID),
        ("id", wintypes.UINT),
        ("modeInfoIdx", wintypes.UINT),
        ("outputTechnology", ctypes.c_int32),
        ("rotation", ctypes.c_int32),
        ("scaling", ctypes.c_int32),
        ("refreshRate", DISPLAYCONFIG_RATIONAL),
        ("scanLineOrdering", ctypes.c_int32),
        ("targetAvailable", wintypes.BOOL),
        ("statusFlags", wintypes.UINT),
    ]


class DISPLAYCONFIG_PATH_INFO(ctypes.Structure):
    _fields_ = [
        ("sourceInfo", DISPLAYCONFIG_PATH_SOURCE_INFO),
        ("targetInfo", DISPLAYCONFIG_PATH_TARGET_INFO),
        ("flags", wintypes.UINT),
    ]


class DISPLAYCONFIG_2DREGION(ctypes.Structure):
    _fields_ = [
        ("cx", wintypes.UINT),
        ("cy", wintypes.UINT),
    ]


class DISPLAYCONFIG_VIDEO_SIGNAL_INFO(ctypes.Structure):
    _fields_ = [
        ("pixelRate", ctypes.c_uint64),
        ("hSyncFreq", DISPLAYCONFIG_RATIONAL),
        ("vSyncFreq", DISPLAYCONFIG_RATIONAL),
        ("activeSize", DISPLAYCONFIG_2DREGION),
        ("totalSize", DISPLAYCONFIG_2DREGION),
        ("videoStandard", wintypes.UINT),
        ("scanLineOrdering", ctypes.c_int32),
    ]


class DISPLAYCONFIG_TARGET_MODE(ctypes.Structure):
    _fields_ = [
        ("targetVideoSignalInfo", DISPLAYCONFIG_VIDEO_SIGNAL_INFO),
    ]


class POINTL(ctypes.Structure):
    _fields_ = [
        ("x", wintypes.LONG),
        ("y", wintypes.LONG),
    ]


class DISPLAYCONFIG_SOURCE_MODE(ctypes.Structure):
    _fields_ = [
        ("width", wintypes.UINT),
        ("height", wintypes.UINT),
        ("pixelFormat", ctypes.c_int32),
        ("position", POINTL),
    ]


class DISPLAYCONFIG_DESKTOP_IMAGE_INFO(ctypes.Structure):
    _fields_ = [
        ("PathSourceSize", POINTL),
        ("DesktopImageRegion", wintypes.RECT),
        ("DesktopImageClip", wintypes.RECT),
    ]


class _MODE_INFO_UNION(ctypes.Union):
    _fields_ = [
        ("targetMode", DISPLAYCONFIG_TARGET_MODE),
        ("sourceMode", DISPLAYCONFIG_SOURCE_MODE),
        ("desktopImageInfo", DISPLAYCONFIG_DESKTOP_IMAGE_INFO),
    ]


class DISPLAYCONFIG_MODE_INFO(ctypes.Structure):
    _fields_ = [
        ("infoType", ctypes.c_int32),
        ("id", wintypes.UINT),
        ("adapterId", LUID),
        ("u", _MODE_INFO_UNION),
    ]


class DISPLAYCONFIG_DEVICE_INFO_HEADER(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int32),
        ("size", wintypes.UINT),
        ("adapterId", LUID),
        ("id", wintypes.UINT),
    ]


class DISPLAYCONFIG_SOURCE_DEVICE_NAME(ctypes.Structure):
    _fields_ = [
        ("header", DISPLAYCONFIG_DEVICE_INFO_HEADER),
        ("viewGdiDeviceName", wintypes.WCHAR * 32),
    ]


class DISPLAYCONFIG_TARGET_DEVICE_NAME(ctypes.Structure):
    _fields_ = [
        ("header", DISPLAYCONFIG_DEVICE_INFO_HEADER),
        ("flags", wintypes.UINT),
        ("outputTechnology", ctypes.c_int32),
        ("edidManufactureId", wintypes.USHORT),
        ("edidProductCodeId", wintypes.USHORT),
        ("connectorInstance", wintypes.UINT),
        ("monitorFriendlyDeviceName", wintypes.WCHAR * 64),
        ("monitorDevicePath", wintypes.WCHAR * 128),
    ]


class DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("DeviceName", wintypes.WCHAR * 32),
        ("DeviceString", wintypes.WCHAR * 128),
        ("StateFlags", wintypes.DWORD),
        ("DeviceID", wintypes.WCHAR * 128),
        ("DeviceKey", wintypes.WCHAR * 128),
    ]


def _decode_pnp_manufacturer(manuf_id: int) -> str:
    """Decode big-endian or little-endian 16-bit PNP ID into 3-letter code."""
    if not manuf_id:
        return ""
    # In DISPLAYCONFIG_TARGET_DEVICE_NAME, edidManufactureId is stored in big-endian EDID order
    # or little-endian depending on byte swap; EDID bytes 8-9 are big-endian.
    swapped = ((manuf_id & 0xFF) << 8) | ((manuf_id >> 8) & 0xFF)
    c1 = ((swapped >> 10) & 0x1F) + 64
    c2 = ((swapped >> 5) & 0x1F) + 64
    c3 = (swapped & 0x1F) + 64
    code = "".join(chr(c) if 65 <= c <= 90 else "?" for c in (c1, c2, c3))
    if "?" in code:
        # Fallback without byte swap
        c1 = ((manuf_id >> 10) & 0x1F) + 64
        c2 = ((manuf_id >> 5) & 0x1F) + 64
        c3 = (manuf_id & 0x1F) + 64
        code2 = "".join(chr(c) if 65 <= c <= 90 else "?" for c in (c1, c2, c3))
        if "?" not in code2:
            return code2
    return code


def _get_source_name(adapter_id: LUID, source_id: int) -> str:
    info = DISPLAYCONFIG_SOURCE_DEVICE_NAME()
    info.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_SOURCE_NAME
    info.header.size = ctypes.sizeof(info)
    info.header.adapterId = adapter_id
    info.header.id = source_id
    rc = user32.DisplayConfigGetDeviceInfo(ctypes.byref(info))
    if rc == 0:
        return info.viewGdiDeviceName
    return ""


def _get_target_name(adapter_id: LUID, target_id: int) -> dict[str, Any]:
    info = DISPLAYCONFIG_TARGET_DEVICE_NAME()
    info.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_TARGET_NAME
    info.header.size = ctypes.sizeof(info)
    info.header.adapterId = adapter_id
    info.header.id = target_id
    rc = user32.DisplayConfigGetDeviceInfo(ctypes.byref(info))
    if rc != 0:
        return {"error": f"DisplayConfigGetDeviceInfo failed with code {rc}"}

    friendly_from_edid = bool(info.flags & 0x1)
    friendly_from_isc = bool(info.flags & 0x2)
    return {
        "friendlyName": info.monitorFriendlyDeviceName.strip(),
        "friendlyNameFromEdid": friendly_from_edid,
        "friendlyNameForced": friendly_from_isc,
        "edidManufacturerCode": _decode_pnp_manufacturer(info.edidManufactureId),
        "edidProductCode": f"0x{info.edidProductCodeId:04X}" if info.edidProductCodeId else "",
        "connectorInstance": info.connectorInstance,
        "monitorDevicePath": info.monitorDevicePath.strip(),
    }


def _read_monitor_edid_summary(monitor_device_path: str) -> dict[str, Any]:
    """
    Read only monitor manufacturer and model name from Windows EDID registry entry
    associated with monitorDevicePath (no serial numbers or unrelated devices).
    Example path: \\\\?\\DISPLAY#DELA123#5&12345678&0&UID4352#{e6f07b5f-...}
    """
    if not monitor_device_path:
        return {"available": False, "reason": "No monitor device path"}

    match = re.search(r"DISPLAY#([^#]+)#([^#]+)#", monitor_device_path, re.IGNORECASE)
    if not match:
        return {"available": False, "reason": "Unrecognized monitor device path format"}

    model_key, instance_key = match.group(1), match.group(2)
    reg_path = rf"SYSTEM\CurrentControlSet\Enum\DISPLAY\{model_key}\{instance_key}\Device Parameters"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, reg_path, 0, winreg.KEY_READ) as key:
            edid_bytes, _ = winreg.QueryValueEx(key, "EDID")
    except OSError as exc:
        return {"available": False, "reason": f"EDID registry unavailable: {exc}"}

    if not isinstance(edid_bytes, (bytes, bytearray)) or len(edid_bytes) < 128:
        return {"available": False, "reason": "EDID payload shorter than 128 bytes"}

    # Bytes 8-9: 3-letter PNP ID (big-endian)
    raw_manuf = (edid_bytes[8] << 8) | edid_bytes[9]
    manuf = "".join(
        chr(((raw_manuf >> shift) & 0x1F) + 64)
        for shift in (10, 5, 0)
    )
    prod_code = edid_bytes[10] | (edid_bytes[11] << 8)

    # Parse 18-byte descriptor blocks (offsets 54, 72, 90, 108) for 0xFC (Monitor Name)
    monitor_name = ""
    for offset in (54, 72, 90, 108):
        block = edid_bytes[offset : offset + 18]
        if block[0:3] == b"\x00\x00\x00" and block[3] == 0xFC:
            monitor_name = block[5:18].decode("ascii", errors="ignore").strip("\x00\r\n ")
            break

    return {
        "available": True,
        "pnpModelId": model_key,
        "manufacturerCode": manuf,
        "productCode": f"0x{prod_code:04X}",
        "edidMonitorName": monitor_name or None,
    }


def query_display_config(flags: int = QDC_ONLY_ACTIVE_PATHS) -> dict[str, Any]:
    """Run GetDisplayConfigBufferSizes + QueryDisplayConfig and enrich each path."""
    num_paths = wintypes.UINT(0)
    num_modes = wintypes.UINT(0)

    rc = user32.GetDisplayConfigBufferSizes(flags, ctypes.byref(num_paths), ctypes.byref(num_modes))
    if rc != 0:
        return {"ok": False, "error": f"GetDisplayConfigBufferSizes failed with code {rc}", "paths": []}

    if num_paths.value == 0:
        return {"ok": True, "paths": []}

    paths_arr = (DISPLAYCONFIG_PATH_INFO * num_paths.value)()
    modes_arr = (DISPLAYCONFIG_MODE_INFO * num_modes.value)()

    rc = user32.QueryDisplayConfig(
        flags,
        ctypes.byref(num_paths),
        paths_arr,
        ctypes.byref(num_modes),
        modes_arr,
        None,
    )
    if rc != 0:
        return {"ok": False, "error": f"QueryDisplayConfig failed with code {rc}", "paths": []}

    # Index mode info by (infoType, adapterKey, id) and list index
    modes_list = list(modes_arr[: num_modes.value])

    results = []
    for idx, p in enumerate(paths_arr[: num_paths.value]):
        src_adapter = p.sourceInfo.adapterId
        tgt_adapter = p.targetInfo.adapterId
        src_key = f"{src_adapter.key()}#{p.sourceInfo.id}"
        tgt_key = f"{tgt_adapter.key()}#{p.targetInfo.id}"

        source_mode_info = None
        if p.sourceInfo.modeInfoIdx != 0xFFFFFFFF and p.sourceInfo.modeInfoIdx < len(modes_list):
            m = modes_list[p.sourceInfo.modeInfoIdx]
            if m.infoType == DISPLAYCONFIG_MODE_INFO_TYPE_SOURCE:
                sm = m.u.sourceMode
                source_mode_info = {
                    "width": sm.width,
                    "height": sm.height,
                    "x": sm.position.x,
                    "y": sm.position.y,
                }

        target_mode_info = None
        if p.targetInfo.modeInfoIdx != 0xFFFFFFFF and p.targetInfo.modeInfoIdx < len(modes_list):
            m = modes_list[p.targetInfo.modeInfoIdx]
            if m.infoType == DISPLAYCONFIG_MODE_INFO_TYPE_TARGET:
                sig = m.u.targetMode.targetVideoSignalInfo
                target_mode_info = {
                    "activeWidth": sig.activeSize.cx,
                    "activeHeight": sig.activeSize.cy,
                }

        tech_code = p.targetInfo.outputTechnology
        tech_name = OUTPUT_TECHNOLOGY_NAMES.get(tech_code, f"Unknown ({tech_code})")
        is_internal = tech_code in (6, 11, 13) or (tech_code == -2147483648)

        source_gdi_name = _get_source_name(src_adapter, p.sourceInfo.id)
        target_details = _get_target_name(tgt_adapter, p.targetInfo.id)
        edid_summary = _read_monitor_edid_summary(target_details.get("monitorDevicePath", ""))

        results.append(
            {
                "pathIndex": idx + 1,
                "isActive": bool(p.flags & DISPLAYCONFIG_PATH_ACTIVE),
                "sourceKey": src_key,
                "sourceId": p.sourceInfo.id,
                "sourceGdiName": source_gdi_name,
                "targetKey": tgt_key,
                "targetId": p.targetInfo.id,
                "targetAvailable": bool(p.targetInfo.targetAvailable),
                "outputTechnology": tech_name,
                "isInternal": is_internal,
                "sourceMode": source_mode_info,
                "targetMode": target_mode_info,
                "targetInfo": target_details,
                "edid": edid_summary,
            }
        )

    return {"ok": True, "paths": results}


def enumerate_display_devices() -> list[dict[str, Any]]:
    """Enumerate display adapters and attached monitor devices via EnumDisplayDevicesW."""
    adapters = []
    adapter_idx = 0

    while True:
        adapter = DISPLAY_DEVICEW()
        adapter.cb = ctypes.sizeof(adapter)
        if not user32.EnumDisplayDevicesW(None, adapter_idx, ctypes.byref(adapter), 0):
            break

        flags = adapter.StateFlags
        is_attached = bool(flags & DISPLAY_DEVICE_ATTACHED_TO_DESKTOP)
        is_primary = bool(flags & DISPLAY_DEVICE_PRIMARY_DEVICE)
        is_mirroring = bool(flags & DISPLAY_DEVICE_MIRRORING_DRIVER)

        monitors = []
        mon_idx = 0
        while True:
            mon = DISPLAY_DEVICEW()
            mon.cb = ctypes.sizeof(mon)
            if not user32.EnumDisplayDevicesW(adapter.DeviceName, mon_idx, ctypes.byref(mon), EDD_GET_DEVICE_INTERFACE_NAME):
                break
            mflags = mon.StateFlags
            monitors.append(
                {
                    "deviceName": mon.DeviceName,
                    "deviceString": mon.DeviceString,
                    "active": bool(mflags & 0x1),
                    "attached": bool(mflags & 0x2),
                    "stateFlagsHex": f"0x{mflags:08X}",
                }
            )
            mon_idx += 1

        if is_attached or monitors:
            adapters.append(
                {
                    "deviceName": adapter.DeviceName,
                    "deviceString": adapter.DeviceString,
                    "attachedToDesktop": is_attached,
                    "isPrimary": is_primary,
                    "isMirroringDriver": is_mirroring,
                    "stateFlagsHex": f"0x{flags:08X}",
                    "monitors": monitors,
                }
            )
        adapter_idx += 1

    return adapters


def analyze_native_displays() -> dict[str, Any]:
    """
    Collect full native display snapshot and classify configuration
    (Single, Extended, Duplicate/Mirror, or Mixed) from QueryDisplayConfig topology.
    """
    active_res = query_display_config(QDC_ONLY_ACTIVE_PATHS)
    all_res = query_display_config(QDC_ALL_PATHS)
    enum_devices = enumerate_display_devices()

    active_paths = active_res.get("paths", [])
    distinct_targets = {p["targetKey"] for p in active_paths}
    distinct_sources = {p["sourceKey"] for p in active_paths}

    # Group active paths by sourceKey to detect Duplicate (Clone) mode
    source_groups: dict[str, list[dict[str, Any]]] = {}
    for p in active_paths:
        source_groups.setdefault(p["sourceKey"], []).append(p)

    cloned_sources = {k: v for k, v in source_groups.items() if len({x["targetKey"] for x in v}) > 1}

    if len(active_paths) == 0:
        topology = "No Active Paths"
        topology_confidence = "Confirmed"
    elif len(distinct_targets) == 1:
        topology = "Single Active Display"
        topology_confidence = "Confirmed"
    elif cloned_sources and len(distinct_sources) == 1:
        topology = "Duplicate (Mirror) Mode"
        topology_confidence = "Confirmed"
    elif cloned_sources and len(distinct_sources) > 1:
        topology = "Mixed (Extended + Duplicate)"
        topology_confidence = "Confirmed"
    else:
        topology = "Extended Mode"
        topology_confidence = "Confirmed"

    # Count inactive but physically available targets from QDC_ALL_PATHS
    available_inactive_targets = []
    seen_inactive = set()
    for p in all_res.get("paths", []):
        tkey = p["targetKey"]
        if not p["isActive"] and p["targetAvailable"] and tkey not in distinct_targets and tkey not in seen_inactive:
            seen_inactive.add(tkey)
            available_inactive_targets.append(
                {
                    "targetKey": tkey,
                    "friendlyName": p["targetInfo"].get("friendlyName") or "Unknown Monitor",
                    "outputTechnology": p["outputTechnology"],
                }
            )

    return {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "available": True,
        "queryDisplayConfigOk": active_res.get("ok", False),
        "queryDisplayConfigError": active_res.get("error"),
        "activePathCount": len(active_paths),
        "distinctSourceCount": len(distinct_sources),
        "distinctTargetCount": len(distinct_targets),
        "topology": topology,
        "topologyConfidence": topology_confidence,
        "hasClonedTargets": bool(cloned_sources),
        "activePaths": active_paths,
        "availableInactiveTargets": available_inactive_targets,
        "enumDisplayDevices": enum_devices,
    }


if __name__ == "__main__":
    import json

    print(json.dumps(analyze_native_displays(), indent=2))
