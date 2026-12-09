from __future__ import annotations

import copy
import io
import os
import platform
import re
import threading
import tkinter as tk
import webbrowser
from collections import deque
from datetime import datetime

import customtkinter as ctk
import numpy as np

try:
    from PIL import Image, ImageTk
    _PIL = True
except Exception:
    _PIL = False

try:
    import yaml
except Exception:
    yaml = None

try:
    from modules import agency, app_paths, divisions, icons, usage
except Exception:
    agency = None
    app_paths = None
    divisions = None
    icons = None
    usage = None

try:
    from modules.tts import (
        EDGE_VOICES as _TTS_EDGE_VOICES,
        ELEVENLABS_MODELS as _TTS_EL_MODELS,
        GOOGLE_VOICES as _TTS_GOOGLE_VOICES,
        fetch_elevenlabs_models,
    )
except Exception:
    _TTS_EDGE_VOICES = None
    _TTS_EL_MODELS = None
    _TTS_GOOGLE_VOICES = None
    fetch_elevenlabs_models = None

try:
    from modules.app_paths import APP_VERSION
except Exception:
    APP_VERSION = "2.2.0"

try:
    from modules.reporter import VALID_CATEGORIES, VALID_SEVERITIES
except Exception:
    VALID_CATEGORIES = ("Bug Report", "Alarm / Chat Parsing", "Voice / Audio", "FiveM Capture", "Updater / Install", "Feature Request")
    VALID_SEVERITIES = ("Low", "Normal", "High")


PALETTE = dict(agency.LSPD_PALETTE) if agency is not None else {
    "page": ("#f1f5f9", "#060911"),
    "sidebar": ("#ffffff", "#070b14"),
    "card": ("#ffffff", "#0b1221"),
    "card_alt": ("#f8fafc", "#101a2e"),
    "card_hover": ("#eef2f7", "#14223a"),
    "border": ("#dce4ef", "#1b2b46"),
    "border_glow": ("#93c5fd", "#2d4f85"),

    "text": ("#0f172a", "#f8fafc"),
    "text_soft": ("#334155", "#cbd5e1"),
    "muted": ("#64748b", "#8295b0"),

    "primary": ("#1d4ed8", "#2563eb"),
    "primary_hover": ("#1e40af", "#1d4ed8"),
    "primary_soft": ("#dbeafe", "#132545"),
    "cyan": ("#0284c7", "#38bdf8"),

    "start": ("#059669", "#10b981"),
    "start_hover": ("#047857", "#059669"),
    "start_soft": ("#d1fae5", "#0b2921"),

    "stop": ("#dc2626", "#ef4444"),
    "stop_hover": ("#b91c1c", "#dc2626"),
    "stop_soft": ("#fee2e2", "#33141c"),

    "neutral": ("#e2e8f0", "#16233a"),
    "neutral_hover": ("#cbd5e1", "#1e3050"),

    "idle": ("#94a3b8", "#64748b"),
    "live": ("#059669", "#10b981"),
    "speak": ("#d97706", "#f59e0b"),
    "accent": ("#d97706", "#fbbf24"),
    "priority": ("#dc2626", "#f43f5e"),
    "routine": ("#1d4ed8", "#60a5fa"),
    "suppressed": ("#94a3b8", "#475569"),
    "ok": ("#059669", "#10b981"),
    "warn": ("#d97706", "#f59e0b"),
    "mono_bg": ("#0f172a", "#050810"),
    "mono_fg": ("#86efac", "#86efac"),
}

IC_MUTED = "#64748b"
IC_MUTED_ON = "#8da2c0"
IC_CYAN = "#0284c7"
IC_CYAN_ON = "#38bdf8"
IC_WHITE = "#ffffff"

SIMULATOR_SAMPLES: list[tuple[str, str]] = (
    list(agency.LSPD_SIMULATOR_SAMPLES) if agency is not None else []
)


def apply_agency_palette(agency_id: str | None = None) -> None:
    global IC_MUTED, IC_MUTED_ON, IC_CYAN, IC_CYAN_ON
    if agency is None:
        return
    ag = agency.get_agency(agency_id)
    PALETTE.clear()
    PALETTE.update(ag["palette"])
    ic = ag.get("icon_colors") or {}
    IC_MUTED = ic.get("muted", IC_MUTED)
    IC_MUTED_ON = ic.get("muted_on", IC_MUTED_ON)
    IC_CYAN = ic.get("cyan", IC_CYAN)
    IC_CYAN_ON = ic.get("cyan_on", IC_CYAN_ON)
    SIMULATOR_SAMPLES[:] = list(ag.get("simulator_samples") or [])
    if icons is not None and hasattr(icons, "clear_cache"):
        icons.clear_cache()


def _get(cfg, path, default=None):
    cur = cfg
    for key in path:
        if not isinstance(cur, dict) or key not in cur:
            return default
        cur = cur[key]
    return default if cur is None else cur


def _set(cfg, path, value):
    cur = cfg
    for key in path[:-1]:
        nxt = cur.get(key)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[key] = nxt
        cur = nxt
    cur[path[-1]] = value


_KEYSYM_MAP = {
    "Return": "enter", "Escape": "esc", "space": "space", "Tab": "tab",
    "BackSpace": "backspace", "Delete": "delete", "Prior": "page up",
    "Next": "page down", "Home": "home", "End": "end", "Up": "up",
    "Down": "down", "Left": "left", "Right": "right", "Insert": "insert",
    "Control_L": "ctrl", "Control_R": "ctrl", "Alt_L": "alt", "Alt_R": "alt",
    "Shift_L": "shift", "Shift_R": "shift",
}


def _normalize_key(keysym):
    if not keysym:
        return ""
    if keysym in _KEYSYM_MAP:
        return _KEYSYM_MAP[keysym]
    return keysym.lower()


EDGE_VOICES = list(_TTS_EDGE_VOICES) if _TTS_EDGE_VOICES else [
    "en-US-AriaNeural",
    "en-US-JennyNeural",
    "en-US-MichelleNeural",
    "en-US-AvaNeural",
    "en-US-GuyNeural",
    "en-US-AndrewNeural",
    "en-US-ChristopherNeural",
    "en-US-EricNeural",
    "en-GB-SoniaNeural",
    "en-GB-RyanNeural",
]

ELEVENLABS_MODELS = list(_TTS_EL_MODELS) if _TTS_EL_MODELS else [
    "eleven_v4",
    "eleven_v3",
    "eleven_flash_v2_5",
    "eleven_turbo_v2_5",
    "eleven_multilingual_v2",
    "eleven_turbo_v2",
    "eleven_monolingual_v1",
]

GOOGLE_VOICES = list(_TTS_GOOGLE_VOICES) if _TTS_GOOGLE_VOICES else [
    "en-US-Neural2-F",
    "en-US-Neural2-C",
    "en-US-Neural2-E",
    "en-US-Neural2-G",
    "en-US-Neural2-H",
    "en-US-Neural2-D",
    "en-US-Neural2-A",
    "en-US-Wavenet-F",
    "en-US-Wavenet-D",
    "en-US-Studio-O",
    "en-US-Studio-Q",
]

def _build_settings_categories(agency_id: str | None = None) -> list:
    aid = agency.normalize_agency_id(agency_id) if (agency is not None and agency_id is not None) else (
        agency.active_agency_id() if agency is not None else "lspd"
    )
    ag = agency.get_agency(aid) if agency is not None else {"short": "LSPD"}
    short = ag.get("short", "LSPD")

    if aid == "lssd":
        div_desc = (
            "Configurable LSSD Senora Station (111 East County, 113 West County, 117 North Los Santos, "
            "110T Traffic) and Davis Station (282 West Davis, 283 East Davis, 285 East Los Santos, 289 Davis SPT) "
            "callsign and Reporting District routing."
        )
        div_choices = ["auto", "all", "east_county", "west_county", "north_ls", "west_davis", "east_davis", "east_ls"]
        div_fields = [
            {"path": ["divisions", "enabled"], "label": "Enable Station / Area routing", "kind": "bool",
             "hint": "Maps LSSD unit identifiers and locations to sheriff stations and 4-digit RDs."},
            {"path": ["divisions", "patrol_filter"], "label": "Station patrol dispatch filter", "kind": "choice",
             "choices": ["all", "assigned_plus_priority", "assigned_only"],
             "hint": "all = hear every station area; assigned_plus_priority = routine calls for service in your area + Code 3 countywide; assigned_only = your area only."},
            {"path": ["divisions", "active_division"], "label": "Active patrol station area", "kind": "choice",
             "choices": div_choices,
             "hint": "auto infers your area from your sheriff callsign (e.g. 113A -> West County, 282T1 -> West Davis)."},
            {"path": ["divisions", "announce_division"], "label": "Announce station area in call-outs", "kind": "bool"},
            {"path": ["divisions", "supervisor_callsigns"], "label": "Supervisor & watch command callsigns", "kind": "list",
             "hint": "e.g. 110L, 119L, 110S, 111S, 113S, 117S, 281S, 282S, 283S, 289S."},
            {"path": ["divisions", "stations", "east_county", "explicit_callsigns"], "label": "111 East County — Units", "kind": "list"},
            {"path": ["divisions", "stations", "east_county", "districts"], "label": "111 East County — Districts", "kind": "list"},
            {"path": ["divisions", "stations", "west_county", "explicit_callsigns"], "label": "113 West County — Units", "kind": "list"},
            {"path": ["divisions", "stations", "west_county", "districts"], "label": "113 West County — Districts", "kind": "list"},
            {"path": ["divisions", "stations", "north_ls", "explicit_callsigns"], "label": "117 North Los Santos — Units", "kind": "list"},
            {"path": ["divisions", "stations", "north_ls", "districts"], "label": "117 North Los Santos — Districts", "kind": "list"},
            {"path": ["divisions", "stations", "west_davis", "explicit_callsigns"], "label": "282 West Davis — Units", "kind": "list"},
            {"path": ["divisions", "stations", "west_davis", "districts"], "label": "282 West Davis — Districts", "kind": "list"},
            {"path": ["divisions", "stations", "east_davis", "explicit_callsigns"], "label": "283 East Davis — Units", "kind": "list"},
            {"path": ["divisions", "stations", "east_davis", "districts"], "label": "283 East Davis — Districts", "kind": "list"},
            {"path": ["divisions", "stations", "east_ls", "explicit_callsigns"], "label": "285 East Los Santos — Units", "kind": "list"},
            {"path": ["divisions", "stations", "east_ls", "districts"], "label": "285 East Los Santos — Districts", "kind": "list"},
        ]
        unit_hint = "Comma-separated, e.g. 113A, 117K1, 282T1, 285, 289F1, 110D, 110S."
        units_desc = (
            "Set your LSSD unit callsigns (station and beat routing automatically maps your patrol area). "
            "Features set to 'own' answer only your callsigns."
        )
        agency_fields = [
            {"kind": "agency_cards", "label": "Active department template"},
            {"path": ["ui", "wallpaper"], "label": "LSSD dashboard wallpaper", "kind": "wallpaper_choice",
             "hint": "Saved independently for LSSD. 'Auto (Rotate All)' fades through assets/wallpapers/lssd/."},
            {"path": ["dispatch_ai", "enabled"], "label": "Stateful Sheriff's Control Dispatch AI", "kind": "bool",
             "hint": "Tracks 10-8 / 10-97 / 10-15 / 10-7 unit statuses, incidents, and assignments."},
            {"path": ["dispatch_ai", "proactive_checks"], "label": "Proactive deputy status checks", "kind": "bool",
             "hint": "Checks on Code 6 / 10-97 / Code 5 units automatically (deferred during 10-33 emergencies)."},
            {"path": ["dispatch_ai", "code6_check_sec"], "label": "Code 6 / 10-97 status check interval (sec)", "kind": "int"},
            {"path": ["dispatch_ai", "status_followup_sec"], "label": "Follow-up reminder interval (sec)", "kind": "int"},
            {"path": ["dispatch_ai", "max_status_checks"], "label": "Checks before supervisor alert", "kind": "int"},
            {"path": ["dispatch_ai", "unacked_call_sec"], "label": "Unacknowledged assignment timer (sec)", "kind": "int"},
            {"path": ["dispatch_ai", "emergency_defer_sec"], "label": "Defer non-urgent checks in 10-33 (sec)", "kind": "int"},
            {"path": ["dispatch_ai", "direct_assign_enabled"], "label": "Smart station unit assignment", "kind": "bool",
             "hint": "Assigns 10-8 deputies in the district directly before falling back to area broadcasts."},
        ]
        ai_tac_label = "Refer priority calls to L-TAC / A-TAC"
        ai_prompt_hint = "Saved independently per department. Edit freely without affecting other agency templates."
        geo_call_card_label = "Parse Calls for Service / MDC call cards"
        geo_panic_label = "React to 997 / 998 / 999 & panic buttons (Code 3)"
        unit_fields = [
            {"path": ["location", "callsigns"], "label": "Your LSSD callsigns", "kind": "list",
             "hint": unit_hint},
            {"path": ["flagging", "require_callsigns"], "label": "Strict callsign ownership", "kind": "bool"},
            {"path": ["flagging", "skip_own_names"], "label": "Skip character names", "kind": "list"},
            {"path": ["flagging", "radio_traffic"], "label": "Read base-channel deputy radio traffic", "kind": "bool"},
            {"path": ["flagging", "ignore_channels"], "label": "Ignored chat channels", "kind": "list"},
            {"path": ["flagging", "code_six", "enabled"], "label": "Acknowledge 10-97 / Code 6 / Code 5 / 77", "kind": "bool",
             "hint": "Acknowledges deputy arrivals (10-97), investigations (Code 6), stakeouts (Code 5), and ambush cautions (Code 77)."},
            {"path": ["flagging", "code_six", "scope"], "label": "10-97 / Code 6 applies to", "kind": "choice", "choices": ["own", "all"]},
            {"path": ["flagging", "code_six", "detail"], "label": "10-97 / Code 6 detail level", "kind": "choice", "choices": ["detailed", "simple"]},
            {"path": ["flagging", "code_seven", "enabled"], "label": "Acknowledge 10-7 / 10-6 (Out of Service / Busy)", "kind": "bool",
             "hint": "Tracks deputies marking 10-7 (Out of Service) or 10-6 (Busy)."},
            {"path": ["flagging", "code_seven", "scope"], "label": "10-7 / 10-6 applies to", "kind": "choice", "choices": ["own", "all"]},
            {"path": ["flagging", "clear_ack", "enabled"], "label": "Acknowledge 10-8 / 10-98 / Code 4 / Code 14", "kind": "bool",
             "hint": "Tracks 10-8 (In Service), 10-98 (Finished assignment), Code 4/4A/4N, and Code 14 scene closure."},
            {"path": ["flagging", "clear_ack", "scope"], "label": "10-8 / Clear applies to", "kind": "choice", "choices": ["own", "all"]},
            {"path": ["flagging", "cad_updates", "enabled"], "label": "Acknowledge CAD updates", "kind": "bool"},
            {"path": ["flagging", "cad_updates", "scope"], "label": "CAD updates apply to", "kind": "choice", "choices": ["own", "all"]},
            {"path": ["flagging", "opg", "enabled"], "label": "Acknowledge Tow / Public Works requests", "kind": "bool"},
            {"path": ["flagging", "opg", "scope"], "label": "Tow requests apply to", "kind": "choice", "choices": ["own", "all"]},
            {"path": ["flagging", "end_of_watch", "enabled"], "label": "Acknowledge End of Watch (10-7 Off Duty)", "kind": "bool"},
            {"path": ["flagging", "end_of_watch", "scope"], "label": "End of Watch applies to", "kind": "choice", "choices": ["own", "all"]},
            {"path": ["flagging", "out_status", "enabled"], "label": "Acknowledge 10-15 / 10-19 / Out Status", "kind": "bool",
             "hint": "Tracks 10-15 (Prisoner in Custody), 10-19 (Returning to Location), and out to/at updates."},
            {"path": ["flagging", "out_status", "scope"], "label": "10-15 / 10-19 / Out applies to", "kind": "choice", "choices": ["own", "all"]},
            {"path": ["flagging", "responding", "enabled"], "label": "Acknowledge Routine / Code 3 responses", "kind": "bool",
             "hint": "Acknowledges 'show me routine to last Call for service', 'en route routine', and Code 3 responses via SCC."},
            {"path": ["flagging", "responding", "scope"], "label": "Responses apply to", "kind": "choice", "choices": ["own", "all"]},
            {"path": ["flagging", "channel_request", "enabled"], "label": "Notify on L-TAC / A-TAC / Simplex requests (10-31)", "kind": "bool",
             "hint": "Alerts your unit when another deputy requests you on a channel (e.g. '117A requesting 113A to L-TAC 1')."},
            {"path": ["flagging", "channel_request", "scope"], "label": "Channel requests apply to", "kind": "choice", "choices": ["own", "all"]},
        ]
        mdc_desc = (
            "OPTIONAL and OFF by default. Reads 10-28 (wants and warrants check) and plate runs in radio chat and queries "
            "GTA World's Web MDC read-only using your own browser login session (DPAPI encrypted)."
        )
        mdc_standby_label = "Speak '10-4, standby' immediately"
        calls_word = "Calls for Service"
    else:
        div_desc = (
            "Configurable LSPD station, beat range, callsign, and Reporting District (RD) routing for "
            "South Central, West Valley, and Vinewood. Division supervisors (2A/L60-80) cover all divisions."
        )
        div_choices = ["auto", "all", "south_central", "west_valley", "vinewood"]
        div_fields = [
            {"path": ["divisions", "enabled"], "label": "Enable Station / Division routing", "kind": "bool",
             "hint": "Maps callsigns, beat series, and locations to areas and builds station-prefixed 4-digit RDs."},
            {"path": ["divisions", "patrol_filter"], "label": "Patrol area dispatch filter", "kind": "choice",
             "choices": ["all", "assigned_plus_priority", "assigned_only"],
             "hint": "all = hear every division; assigned_plus_priority = routine calls in your division + Code 3 citywide; assigned_only = your division only (panic always bypasses)."},
            {"path": ["divisions", "active_division"], "label": "Active patrol division", "kind": "choice",
             "choices": div_choices,
             "hint": "auto infers your division from your callsign's beat range or explicit mapping."},
            {"path": ["divisions", "announce_division"], "label": "Announce division in call-outs", "kind": "bool",
             "hint": "Opens dispatches with 'All West Valley units...' when the call's division is known."},
            {"path": ["divisions", "supervisor_station_id"], "label": "Division Supervisor station ID", "kind": "text",
             "hint": "Station digit for division-wide supervisor callsigns (e.g. 2 for 2A/L60, 2A/L70, 2A/L80)."},
            {"path": ["divisions", "supervisor_beats"], "label": "Division Supervisor beat numbers", "kind": "int_list",
             "hint": "Comma-separated beat numbers that oversee all patrol areas (e.g. 60, 70, 80)."},
            {"path": ["divisions", "stations", "south_central", "station_id"], "label": "South Central — Station ID", "kind": "text"},
            {"path": ["divisions", "stations", "south_central", "rd_prefix"], "label": "South Central — RD prefix", "kind": "text"},
            {"path": ["divisions", "stations", "south_central", "beat_range"], "label": "South Central — Beat range", "kind": "beat_range",
             "hint": "e.g. 30 - 39 (2A/L30..37, 2S/SL31..32)."},
            {"path": ["divisions", "stations", "south_central", "explicit_callsigns"], "label": "South Central — Explicit callsigns", "kind": "list"},
            {"path": ["divisions", "stations", "south_central", "districts"], "label": "South Central — Districts", "kind": "list"},
            {"path": ["divisions", "stations", "west_valley", "station_id"], "label": "West Valley — Station ID", "kind": "text"},
            {"path": ["divisions", "stations", "west_valley", "rd_prefix"], "label": "West Valley — RD prefix", "kind": "text"},
            {"path": ["divisions", "stations", "west_valley", "beat_range"], "label": "West Valley — Beat range", "kind": "beat_range",
             "hint": "e.g. 40 - 49 (2A/L40..47, 2S/SL41..42)."},
            {"path": ["divisions", "stations", "west_valley", "explicit_callsigns"], "label": "West Valley — Explicit callsigns", "kind": "list",
             "hint": "e.g. 2Q21, 2Q23."},
            {"path": ["divisions", "stations", "west_valley", "districts"], "label": "West Valley — Districts", "kind": "list"},
            {"path": ["divisions", "stations", "vinewood", "station_id"], "label": "Vinewood — Station ID", "kind": "text"},
            {"path": ["divisions", "stations", "vinewood", "rd_prefix"], "label": "Vinewood — RD prefix", "kind": "text"},
            {"path": ["divisions", "stations", "vinewood", "beat_range"], "label": "Vinewood — Beat range", "kind": "beat_range",
             "hint": "e.g. 50 - 59 (2A/L50..57, 2S/SL51..52)."},
            {"path": ["divisions", "stations", "vinewood", "explicit_callsigns"], "label": "Vinewood — Explicit callsigns", "kind": "list"},
            {"path": ["divisions", "stations", "vinewood", "districts"], "label": "Vinewood — Districts", "kind": "list"},
        ]
        unit_hint = "Comma-separated, e.g. 2L41, 2A31, 2SL42, 2W14, 2Q21."
        units_desc = (
            f"Set your {short} unit callsigns (station/beat routing automatically maps your patrol division). "
            "Features set to 'own' answer only your callsigns."
        )
        agency_fields = [
            {"kind": "agency_cards", "label": "Active department template"},
            {"path": ["ui", "wallpaper"], "label": "LSPD dashboard wallpaper", "kind": "wallpaper_choice",
             "hint": "Saved independently for LSPD. 'Auto (Rotate All)' fades through assets/wallpapers/lspd/."},
            {"path": ["dispatch_ai", "enabled"], "label": "Stateful operational Dispatch AI", "kind": "bool",
             "hint": "Tracks active units, patrol availability, incidents, and assignments."},
            {"path": ["dispatch_ai", "proactive_checks"], "label": "Proactive unit status checks", "kind": "bool",
             "hint": "Checks on Code 6 units automatically after the timer expires (deferred during emergencies)."},
            {"path": ["dispatch_ai", "code6_check_sec"], "label": "Code 6 status check interval (sec)", "kind": "int"},
            {"path": ["dispatch_ai", "status_followup_sec"], "label": "Follow-up reminder interval (sec)", "kind": "int"},
            {"path": ["dispatch_ai", "max_status_checks"], "label": "Checks before supervisor alert", "kind": "int"},
            {"path": ["dispatch_ai", "unacked_call_sec"], "label": "Unacknowledged assignment timer (sec)", "kind": "int"},
            {"path": ["dispatch_ai", "emergency_defer_sec"], "label": "Defer non-urgent checks in emergency (sec)", "kind": "int"},
            {"path": ["dispatch_ai", "direct_assign_enabled"], "label": "Smart district unit assignment", "kind": "bool",
             "hint": "Assigns available units in the district directly before falling back to open broadcasts."},
        ]
        ai_tac_label = "Refer priority calls to L-TAC 1"
        ai_prompt_hint = "Saved independently per department. Edit freely without affecting other agency templates."
        geo_call_card_label = "Parse 911 / MDC call cards"
        geo_panic_label = "React to 11-99 / panic buttons (Code 3)"
        unit_fields = [
            {"path": ["location", "callsigns"], "label": "Your LSPD callsigns", "kind": "list",
             "hint": unit_hint},
            {"path": ["flagging", "require_callsigns"], "label": "Strict callsign ownership", "kind": "bool"},
            {"path": ["flagging", "skip_own_names"], "label": "Skip character names", "kind": "list"},
            {"path": ["flagging", "radio_traffic"], "label": "Read unit base-channel radio traffic", "kind": "bool"},
            {"path": ["flagging", "ignore_channels"], "label": "Ignored chat channels", "kind": "list"},
            {"path": ["flagging", "code_six", "enabled"], "label": "Acknowledge Code 6 (6 / 6A / 6C / 6G / 6M)", "kind": "bool",
             "hint": "Handles Code 6 investigations plus 6A (additional), 6C (felony/high risk), 6G (gang), and 6M."},
            {"path": ["flagging", "code_six", "scope"], "label": "Code 6 applies to", "kind": "choice", "choices": ["own", "all"]},
            {"path": ["flagging", "code_six", "detail"], "label": "Code 6 detail level", "kind": "choice", "choices": ["detailed", "simple"]},
            {"path": ["flagging", "code_seven", "enabled"], "label": "Acknowledge Code 7 (Break)", "kind": "bool"},
            {"path": ["flagging", "code_seven", "scope"], "label": "Code 7 applies to", "kind": "choice", "choices": ["own", "all"]},
            {"path": ["flagging", "clear_ack", "enabled"], "label": "Acknowledge Clear / In Service", "kind": "bool"},
            {"path": ["flagging", "clear_ack", "scope"], "label": "Clear applies to", "kind": "choice", "choices": ["own", "all"]},
            {"path": ["flagging", "cad_updates", "enabled"], "label": "Acknowledge CAD updates", "kind": "bool"},
            {"path": ["flagging", "cad_updates", "scope"], "label": "CAD updates apply to", "kind": "choice", "choices": ["own", "all"]},
            {"path": ["flagging", "opg", "enabled"], "label": "Acknowledge OPG (Official Police Garage tow)", "kind": "bool"},
            {"path": ["flagging", "opg", "scope"], "label": "OPG applies to", "kind": "choice", "choices": ["own", "all"]},
            {"path": ["flagging", "end_of_watch", "enabled"], "label": "Acknowledge End of Watch (EOW)", "kind": "bool"},
            {"path": ["flagging", "end_of_watch", "scope"], "label": "EOW applies to", "kind": "choice", "choices": ["own", "all"]},
            {"path": ["flagging", "out_status", "enabled"], "label": "Acknowledge Out to / Out at", "kind": "bool"},
            {"path": ["flagging", "out_status", "scope"], "label": "Out status applies to", "kind": "choice", "choices": ["own", "all"]},
            {"path": ["flagging", "responding", "enabled"], "label": "Acknowledge En Route / Responding (Code 2 / Code 3)", "kind": "bool",
             "hint": "Acknowledges unit en route Code 2 and Code 3 responses."},
            {"path": ["flagging", "responding", "scope"], "label": "Responses apply to", "kind": "choice", "choices": ["own", "all"]},
            {"path": ["flagging", "channel_request", "enabled"], "label": "Notify on Simplex / TAC channel requests", "kind": "bool",
             "hint": "Alerts your unit when another unit requests you on Simplex or L-TAC (e.g. '2A44 requesting 25T15 to SIMPLEX-1')."},
            {"path": ["flagging", "channel_request", "scope"], "label": "Simplex / TAC requests apply to", "kind": "choice", "choices": ["own", "all"]},
        ]
        mdc_desc = (
            "OPTIONAL and OFF by default. Reads Code 10 (wants/name) and plate runs in radio chat and queries "
            "GTA World's Web MDC read-only using your own browser login session (DPAPI encrypted)."
        )
        mdc_standby_label = "Speak 'Copy, standby' immediately"
        calls_word = "911 calls"

    return [
        (
            "agency",
            "Agency & Dispatch AI",
            "shield",
            "Switch department template (LSPD vs LSSD) for independent callsigns, wallpapers, "
            "radio codes, station routing, branding, theme, and proactive status checks.",
            agency_fields,
        ),
        (
            "input",
            "Input & Capture",
            "scan",
            "Connects read-only to FiveM's local NUI debug port or watches the Chat Log Assistant / "
            "RAGE MP .storage file. Never touches game memory or writes back to GTA V.",
            [
                {"kind": "action_input", "label": "Chat source"},
                {"path": ["input_source", "capture"], "label": "FiveM direct live capture", "kind": "choice",
                 "choices": ["auto", "off"],
                 "hint": "auto reads FiveM chat directly with zero extra software. Set to off to read only a log file."},
                {"path": ["input_source", "source"], "label": "Fallback log type", "kind": "choice",
                 "choices": ["auto", "fivem", "ragemp"]},
                {"path": ["input_source", "path"], "label": "Custom log file path", "kind": "text",
                 "hint": r"Leave blank to auto-detect (%LOCALAPPDATA%\GTAW-Log-Parser-FiveM\current-session.txt)."},
                {"path": ["input_source", "auto_detect"], "label": "Auto-detect file on start", "kind": "bool"},
                {"path": ["input_source", "use_watchdog"], "label": "Instant file notifications", "kind": "bool"},
                {"path": ["input_source", "poll_interval"], "label": "Poll interval (seconds)", "kind": "float"},
                {"path": ["input_source", "debounce_ms"], "label": "Settle delay (ms)", "kind": "int"},
                {"path": ["input_source", "retry_attempts"], "label": "Read retries", "kind": "int"},
                {"path": ["ui", "open_monitor"], "label": "Open app window on", "kind": "monitor"},
            ],
        ),
        (
            "divisions",
            "Stations & Patrol Areas",
            "pin",
            div_desc,
            div_fields,
        ),
        (
            "voice",
            "Voice & TTS",
            "mic",
            "Neural dispatcher voice provider, ElevenLabs v4 model selection with live API model fetch, "
            "alert tones, and natural callsign / penal-code pronunciation. Radio DSP lives in Radio Audio.",
            [
                {"path": ["tts", "provider"], "label": "Voice provider", "kind": "choice",
                 "choices": ["edge", "elevenlabs", "pyttsx3", "google"]},
                {"path": ["tts", "edge", "voice"], "label": "Edge neural voice", "kind": "choice",
                 "choices": EDGE_VOICES},
                {"path": ["tts", "edge", "rate"], "label": "Edge speaking rate", "kind": "text",
                 "hint": "Examples: +0%, +8%, -5%."},
                {"path": ["tts", "speak_digits"], "label": "Natural radio & penal code speech", "kind": "bool"},
                {"path": ["tts", "normalize_audio"], "label": "Normalize audio loudness", "kind": "bool"},
                {"path": ["tts", "allow_fallback"], "label": "Allow voice fallback on error", "kind": "bool"},
                {"path": ["tts", "elevenlabs", "api_key"], "label": "ElevenLabs API key", "kind": "secret"},
                {"path": ["tts", "elevenlabs", "voice_id"], "label": "ElevenLabs voice ID", "kind": "text"},
                {"path": ["tts", "elevenlabs", "model_id"], "label": "ElevenLabs model", "kind": "elevenlabs_model",
                 "hint": "Default: eleven_v4. Click Fetch Models to pull all TTS models enabled on your account."},
                {"path": ["tts", "elevenlabs", "stability"], "label": "ElevenLabs stability", "kind": "slider", "from": 0.0, "to": 1.0},
                {"path": ["tts", "elevenlabs", "similarity_boost"], "label": "ElevenLabs similarity", "kind": "slider", "from": 0.0, "to": 1.0},
                {"path": ["tts", "google", "voice_name"], "label": "Google Cloud voice", "kind": "choice",
                 "choices": GOOGLE_VOICES},
                {"path": ["alert", "enabled"], "label": "Play alert tone before call-outs", "kind": "bool"},
                {"path": ["alert", "scope"], "label": "Alert tone triggers on", "kind": "choice",
                 "choices": ["all", "priorities"]},
                {"path": ["alert", "volume"], "label": "Alert tone volume", "kind": "slider", "from": 0.0, "to": 1.0},
                {"path": ["alert", "gap_ms"], "label": "Gap after alert (ms)", "kind": "int"},
                {"path": ["alert", "path"], "label": "Custom alert audio file", "kind": "file",
                 "filetypes": [("Audio", ".wav .mp3 .ogg .flac"), ("All files", "*.*")]},
            ],
        ),
        (
            "radio_audio",
            "Radio Audio",
            "radio",
            "Local police radio DSP filtering, speaker presence EQ, AGC compression, and PTT key-up tone.",
            [
                {"kind": "radio_preview_bar", "label": "Live preview"},
                {"path": ["radiofx", "enabled"], "label": "Enable radio DSP processing", "kind": "bool"},
                {"path": ["radiofx", "key_click"], "label": "PTT key-up tone", "kind": "bool",
                 "hint": "Plays the radio key-up tone before each broadcast (alert beeps remain clean)."},
                {"path": ["radiofx", "filter_strength"], "label": "Filter & speaker strength", "kind": "slider", "from": 0.0, "to": 1.0},
                {"path": ["radiofx", "compression"], "label": "AGC compression", "kind": "slider", "from": 0.0, "to": 1.0},
                {"path": ["radiofx", "ptt_intensity"], "label": "PTT key-up volume", "kind": "slider", "from": 0.0, "to": 1.0},
                {"path": ["radiofx", "interference"], "label": "Interference / channel noise", "kind": "slider", "from": 0.0, "to": 1.0},
                {"path": ["radiofx", "volume"], "label": "Radio output gain", "kind": "slider", "from": 0.2, "to": 1.4},
                {"path": ["playback", "volume"], "label": "Master playback volume", "kind": "slider", "from": 0.0, "to": 1.2},
                {"path": ["playback", "device"], "label": "Audio output device", "kind": "audio_device"},
                {"path": ["playback", "max_queue"], "label": "Max queued broadcasts", "kind": "int"},
            ],
        ),
        (
            "ai_brain",
            "Brain & Language Model",
            "chip",
            "The deterministic offline Brain filters OOC chatter, pranks, and duplicates, tracks active "
            "units, and promotes escalating updates. Dispatch AI optionally rewrites calls via OpenAI or Groq.",
            [
                {"path": ["brain", "enabled"], "label": "Enable smart Brain filter", "kind": "bool"},
                {"path": ["brain", "threshold"], "label": "Broadcast score threshold", "kind": "int"},
                {"path": ["brain", "priority_threshold"], "label": "Priority (Code 3) threshold", "kind": "int"},
                {"path": ["brain", "repeat_window_sec"], "label": "Duplicate cooldown (sec)", "kind": "int"},
                {"path": ["brain", "require_location"], "label": "Require usable location", "kind": "bool"},
                {"path": ["brain", "log_decisions"], "label": "Log Brain suppressions", "kind": "bool"},
                {"path": ["llm", "enabled"], "label": f"Enable {short} dispatch builder / AI", "kind": "bool"},
                {"path": ["llm", "emergency_only"], "label": f"Emergencies only (skip non-urgent {calls_word})", "kind": "bool"},
                {"path": ["llm", "tac_referral"], "label": ai_tac_label, "kind": "bool"},
                {"path": ["llm", "repeat_location"], "label": f"{short} double-call location", "kind": "bool"},
                {"path": ["llm", "base_url"], "label": "AI API Base URL", "kind": "text",
                 "hint": "OpenAI: https://api.openai.com/v1  |  Groq (free): https://api.groq.com/openai/v1"},
                {"path": ["llm", "model"], "label": "AI model", "kind": "text"},
                {"path": ["llm", "api_key"], "label": "AI API key (blank = free offline)", "kind": "secret"},
                {"path": ["llm", "reasoning_effort"], "label": "Reasoning effort", "kind": "choice",
                 "choices": ["low", "medium", "high"]},
                {"path": ["llm", "timeout"], "label": "AI timeout (seconds)", "kind": "int"},
                {"path": ["llm", "system_prompt"], "label": f"{short} Dispatch AI system prompt", "kind": "multiline",
                 "hint": ai_prompt_hint},
            ],
        ),
        (
            "geo_alarms",
            "Geography & Alarms",
            "bell",
            "San Andreas street/district typo correction, 4-digit RD speech, and Security Firm "
            "property / vehicle alarm parsing (maps GTA V spawn codes cleanly).",
            [
                {"path": ["geo", "enabled"], "label": "Enable San Andreas gazetteer", "kind": "bool"},
                {"path": ["geo", "correct_typos"], "label": "Auto-fix caller street typos", "kind": "bool"},
                {"path": ["geo", "threshold"], "label": "Typo match confidence", "kind": "slider", "from": 0.65, "to": 0.95},
                {"path": ["geo", "speak_rd"], "label": "Announce 4-digit Reporting District (RD)", "kind": "bool"},
                {"path": ["flagging", "alarms", "enabled"], "label": "Flag property & hold-up alarms", "kind": "bool"},
                {"path": ["flagging", "alarms", "vehicle"], "label": "Flag Security Firm vehicle alarms", "kind": "bool"},
                {"path": ["flagging", "call_block", "enabled"], "label": geo_call_card_label, "kind": "bool"},
                {"path": ["flagging", "panic_button"], "label": geo_panic_label, "kind": "bool"},
            ],
        ),
        (
            "units",
            "Unit Traffic & Call Signs",
            "shield",
            units_desc,
            unit_fields,
        ),
        (
            "mdc",
            "MDC Lookup",
            "search",
            mdc_desc,
            [
                {"kind": "action_mdc", "label": "Web MDC session"},
                {"kind": "action_mdc_toggle", "label": "MDC lookup master switch"},
                {"path": ["mdc_lookup", "scope"], "label": "Lookups apply to", "kind": "choice", "choices": ["own", "all"]},
                {"path": ["mdc_lookup", "standby_ack"], "label": mdc_standby_label, "kind": "bool"},
                {"path": ["mdc_lookup", "ai_read_page"], "label": "AI direct page reader", "kind": "bool"},
                {"path": ["mdc_lookup", "cooldown_sec"], "label": "Cooldown between lookups (sec)", "kind": "int"},
                {"path": ["mdc_lookup", "response_channel"], "label": "Response channel label", "kind": "text"},
                {"path": ["mdc_lookup", "name_patterns"], "label": "Name lookup regex patterns", "kind": "lines"},
                {"path": ["mdc_lookup", "plate_patterns"], "label": "Plate lookup regex patterns", "kind": "lines"},
            ],
        ),
        (
            "app",
            "Hotkeys & System",
            "settings",
            "Global Start/Stop hotkeys while GTA V is focused, appearance theme, tray mode, secure bug "
            "report relay endpoint, and update check settings.",
            [
                {"path": ["hotkeys", "enabled"], "label": "Enable global hotkeys", "kind": "bool"},
                {"path": ["hotkeys", "start"], "label": "Start relay hotkey", "kind": "hotkey"},
                {"path": ["hotkeys", "stop"], "label": "Stop relay hotkey", "kind": "hotkey"},
                {"path": ["ui", "theme"], "label": "Appearance theme", "kind": "choice", "choices": ["dark", "light"]},
                {"path": ["ui", "minimize_to_tray"], "label": "Minimize to system tray", "kind": "bool"},
                {"path": ["ui", "recent_limit"], "label": "Max recent calls shown", "kind": "int"},
                {"path": ["ui", "debug"], "label": "Debug mode (verbose diagnostics)", "kind": "bool"},
                {"path": ["reporting", "endpoint_url"], "label": "Secure report relay URL (optional)", "kind": "text",
                 "hint": "Your deployed Cloudflare Worker URL (server/bug_report_worker.js). Never enter a Discord webhook here."},
                {"path": ["updates", "enabled"], "label": "Allow GitHub update checks", "kind": "bool"},
                {"path": ["updates", "check_on_start"], "label": "Check for updates on launch", "kind": "bool"},
            ],
        ),
    ]


SETTINGS_CATEGORIES = _build_settings_categories()


class WallpaperHeroBanner(tk.Canvas):
    HOLD_MS = 8500
    FADE_STEPS = 14
    FADE_STEP_MS = 40
    _WALLPAPER_FOCAL_Y = {
        "wallpaper_1.jpg": 0.72,
        "wallpaper_2.jpg": 0.58,
        "wallpaper_3.jpg": 0.56,
        "wallpaper_4.jpg": 0.0,
        "wallpaper_5.jpg": 0.02,
        "sd_wallpaper_1.png": 0.36,
        "sd_wallpaper_2.png": 0.36,
        "sd_wallpaper_3.png": 0.36,
        "sd_wallpaper_4.png": 0.36,
    }

    def __init__(self, parent, height: int = 440, on_quick_start=None, agency_id: str | None = None, selected_wallpaper: str = "auto", **kwargs):
        super().__init__(
            parent,
            height=height,
            bg="#060911",
            highlightthickness=0,
            bd=0,
            **kwargs,
        )
        self._ch = height
        self._cw = 950
        self._on_quick_start = on_quick_start
        self._agency_id = str(agency_id or (agency.active_agency_id() if agency is not None else "lspd")).lower().strip()
        self._selected_wallpaper = str(selected_wallpaper or "auto").strip() or "auto"
        self._raw_images: list["Image.Image"] = []
        self._raw_names: list[str] = []
        self._raw_orig_names: list[str] = []
        self._scaled_cache: dict[tuple[int, int, int], "Image.Image"] = {}
        self._idx = 0
        self._next_idx = 0
        self._fade_step = 0
        self._photo = None
        self._active = True
        self._hold_job = None
        self._fade_job = None
        self._resize_job = None
        self._status_running = False
        self._status_speaking = False

        self._load_wallpapers()
        self.bind("<Configure>", self._on_configure)
        self.bind("<Button-1>", self._on_click)
        self._render_current()
        if self._selected_wallpaper.lower() == "auto" and len(self._raw_images) > 1:
            self._schedule_hold()

    def _wallpaper_dir(self) -> str:
        if agency is not None and hasattr(agency, "agency_wallpaper_dir"):
            return agency.agency_wallpaper_dir(self._agency_id)
        if app_paths is not None:
            return app_paths.resource_path("assets", "wallpapers", self._agency_id)
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        return os.path.join(base, "assets", "wallpapers", self._agency_id)

    def _load_wallpapers(self) -> None:
        if not _PIL:
            return
        folder = self._wallpaper_dir()
        if not os.path.isdir(folder):
            return
        exts = (".jpg", ".jpeg", ".png", ".webp")
        files = sorted(
            os.path.join(folder, f)
            for f in os.listdir(folder)
            if os.path.isfile(os.path.join(folder, f)) and f.lower().endswith(exts)
        )
        for path in files:
            try:
                im = Image.open(path).convert("RGB")
                bname = os.path.basename(path)
                self._raw_images.append(im)
                self._raw_names.append(bname.lower())
                self._raw_orig_names.append(bname)
            except Exception:
                continue
        sel_low = self._selected_wallpaper.lower()
        if sel_low != "auto" and sel_low in self._raw_names:
            self._idx = self._raw_names.index(sel_low)

    def set_wallpaper_selection(self, choice: str | None) -> None:
        self._selected_wallpaper = str(choice or "auto").strip() or "auto"
        sel_low = self._selected_wallpaper.lower()
        if sel_low == "auto":
            if self._active and len(self._raw_images) > 1 and self._hold_job is None and self._fade_job is None:
                self._schedule_hold()
            return
        if sel_low in self._raw_names:
            self._cancel_timers()
            self._idx = self._raw_names.index(sel_low)
            self._next_idx = self._idx
            self._render_current()

    def set_active(self, active: bool) -> None:
        self._active = bool(active)
        if not self._active:
            self._cancel_timers()
        elif self._selected_wallpaper.lower() == "auto" and len(self._raw_images) > 1 and self._hold_job is None and self._fade_job is None:
            self._schedule_hold()

    def set_status(self, running: bool, speaking: bool) -> None:
        if running != self._status_running or speaking != self._status_speaking:
            self._status_running = running
            self._status_speaking = speaking
            self._draw_overlay_text()

    def _cancel_timers(self) -> None:
        for attr in ("_hold_job", "_fade_job"):
            job = getattr(self, attr, None)
            if job:
                try:
                    self.after_cancel(job)
                except Exception:
                    pass
                setattr(self, attr, None)

    def _schedule_hold(self) -> None:
        self._cancel_timers()
        if self._active and self._selected_wallpaper.lower() == "auto" and len(self._raw_images) > 1:
            self._hold_job = self.after(self.HOLD_MS, self._begin_fade)

    def _begin_fade(self, target_idx: int | None = None) -> None:
        self._hold_job = None
        if not self._active or len(self._raw_images) < 2:
            return
        self._next_idx = (
            target_idx % len(self._raw_images)
            if target_idx is not None
            else (self._idx + 1) % len(self._raw_images)
        )
        if self._next_idx == self._idx:
            self._schedule_hold()
            return
        self._fade_step = 0
        self._step_fade()

    def _step_fade(self) -> None:
        if not self._active:
            self._fade_job = None
            return
        self._fade_step += 1
        alpha = min(1.0, self._fade_step / float(self.FADE_STEPS))
        eased = alpha * alpha * (3.0 - 2.0 * alpha)
        self._render_blended(self._idx, self._next_idx, eased)
        if self._fade_step < self.FADE_STEPS:
            self._fade_job = self.after(self.FADE_STEP_MS, self._step_fade)
        else:
            self._fade_job = None
            self._idx = self._next_idx
            self._draw_dots()
            self._schedule_hold()

    def _on_configure(self, event) -> None:
        w = max(360, int(event.width))
        h = max(200, int(event.height))
        if abs(w - self._cw) < 4 and abs(h - self._ch) < 4:
            return
        self._cw, self._ch = w, h
        if self._resize_job:
            try:
                self.after_cancel(self._resize_job)
            except Exception:
                pass
        self._resize_job = self.after(80, self._handle_resize)

    def _handle_resize(self) -> None:
        self._resize_job = None
        self._scaled_cache.clear()
        self._render_current()
        self._draw_dots()

    def _get_framed(self, idx: int) -> "Image.Image":
        key = (idx, self._cw, self._ch)
        if key in self._scaled_cache:
            return self._scaled_cache[key]
        cw, ch = self._cw, self._ch
        im = self._raw_images[idx]
        iw, ih = im.size

        scale = max(cw / float(iw), ch / float(ih))
        nw = max(cw, int(round(iw * scale)))
        nh = max(ch, int(round(ih * scale)))
        resized = im.resize((nw, nh), Image.LANCZOS)

        fname = self._raw_names[idx] if idx < len(self._raw_names) else ""
        fy = self._WALLPAPER_FOCAL_Y.get(fname, 0.40)
        left = max(0, (nw - cw) // 2)
        top = int(round(max(0, nh - ch) * fy))
        cropped = resized.crop((left, top, left + cw, top + ch))
        arr = np.asarray(cropped, dtype=np.float32).copy()

        ag = agency.active_agency() if agency is not None else {}
        ic = ag.get("icon_colors") or {}
        obs_rgb = ic.get("hero_obs", (6.0, 9.0, 17.0))
        obs = np.array(obs_rgb, dtype=np.float32)

        scrim_w = min(cw, max(1, int(cw * 0.56)))
        sx = np.linspace(1.0, 0.0, scrim_w, dtype=np.float32)
        scrim_a = (0.46 * (sx ** 1.5))[None, :, None]
        arr[:, :scrim_w, :] = obs[None, None, :] * scrim_a + arr[:, :scrim_w, :] * (1.0 - scrim_a)

        bot_h = min(ch, max(1, int(ch * 0.16)))
        by = np.linspace(0.0, 1.0, bot_h, dtype=np.float32)
        bot_a = (0.88 * (by ** 1.4))[:, None, None]
        arr[-bot_h:, :, :] = obs[None, None, :] * bot_a + arr[-bot_h:, :, :] * (1.0 - bot_a)

        out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
        self._scaled_cache[key] = out
        return out

    def _render_current(self) -> None:
        if not _PIL or not self._raw_images:
            self.delete("all")
            self._draw_overlay_text()
            return
        frame = self._get_framed(self._idx)
        self._display_pil(frame)

    def _render_blended(self, idx_a: int, idx_b: int, alpha: float) -> None:
        if not _PIL or not self._raw_images:
            return
        a = self._get_framed(idx_a)
        b = self._get_framed(idx_b)
        blended = Image.blend(a, b, alpha)
        self._display_pil(blended)

    def _display_pil(self, pil_img: "Image.Image") -> None:
        self._photo = ImageTk.PhotoImage(pil_img)
        if not self.find_withtag("bg"):
            self.create_image(0, 0, anchor="nw", image=self._photo, tags="bg")
            self._draw_overlay_text()
            self._draw_dots()
        else:
            self.itemconfigure("bg", image=self._photo)
            self.tag_lower("bg")

    def _draw_overlay_text(self) -> None:
        self.delete("overlay")
        ag = agency.active_agency() if agency is not None else {}
        ic = ag.get("icon_colors") or {}
        accent_c = ic.get("hero_accent", "#38bdf8")
        ver_c = ic.get("hero_version", "#3b82f6")
        sub_txt = ag.get("subtitle", "Local LSPD radio dispatch companion for GTA World FiveM.")
        cta_bg = ic.get("hero_cta_bg", "#0d1b33")
        cta_border = ic.get("hero_cta_border", "#24406b")

        x0 = 32
        self.create_rectangle(x0, 128, x0 + 44, 132, fill=accent_c, outline="", tags="overlay")

        self.create_text(
            x0 + 2, 152, anchor="nw", text="911 Dispatch Relay",
            fill="#04070d", font=("Segoe UI", 28, "bold"), tags="overlay",
        )
        t1 = self.create_text(
            x0, 150, anchor="nw", text="911 Dispatch Relay",
            fill="#f8fafc", font=("Segoe UI", 28, "bold"), tags="overlay",
        )
        bb = self.bbox(t1)
        vx = (bb[2] + 12) if bb else (x0 + 340)
        self.create_text(
            vx + 2, 152, anchor="nw", text=f"v{APP_VERSION}",
            fill="#04070d", font=("Segoe UI", 28, "bold"), tags="overlay",
        )
        self.create_text(
            vx, 150, anchor="nw", text=f"v{APP_VERSION}",
            fill=ver_c, font=("Segoe UI", 28, "bold"), tags="overlay",
        )
        self.create_text(
            x0 + 2, 206, anchor="nw", text=sub_txt,
            fill="#04070d", font=("Segoe UI", 12), tags="overlay",
        )
        self.create_text(
            x0, 204, anchor="nw", text=sub_txt,
            fill="#e2e8f0", font=("Segoe UI", 12), tags="overlay",
        )

        if self._status_speaking:
            dot, lbl, bg_c = "#f59e0b", "ON AIR  •  SPEAKING", "#2a1f0a"
        elif self._status_running:
            dot, lbl, bg_c = "#10b981", "RELAY ACTIVE  •  LISTENING", "#0b2921"
        else:
            dot, lbl, bg_c = accent_c, "STANDBY  •  CLICK TO START RELAY", cta_bg
        py0, py1 = 248, 284
        px1 = x0 + 266
        self.create_rectangle(x0, py0, px1, py1, fill=bg_c, outline=cta_border, width=1, tags=("overlay", "cta"))
        self.create_oval(x0 + 12, py0 + 13, x0 + 22, py0 + 23, fill=dot, outline="", tags=("overlay", "cta"))
        self.create_text(
            x0 + 31, (py0 + py1) // 2, anchor="w", text=lbl,
            fill="#e2e8f0", font=("Segoe UI", 9, "bold"), tags=("overlay", "cta"),
        )

    def _draw_dots(self) -> None:
        self.delete("dots")
        n = len(self._raw_images)
        if n <= 1:
            return
        ag = agency.active_agency() if agency is not None else {"banner_accent": "#38bdf8"}
        accent_c = ag.get("banner_accent", "#38bdf8")
        r = 4
        gap = 14
        total = n * gap
        start_x = self._cw - total - 18
        y = self._ch - 18
        for i in range(n):
            cx = start_x + i * gap
            active = i == self._idx
            col = accent_c if active else "#475569"
            rx = r + 3 if active else r
            self.create_oval(
                cx - rx, y - r, cx + rx, y + r,
                fill=col, outline="", tags=("dots", f"dot_{i}"),
            )

    def _on_click(self, event) -> None:
        for item in self.find_overlapping(event.x - 4, event.y - 4, event.x + 4, event.y + 4):
            tags = self.gettags(item)
            for t in tags:
                if t.startswith("dot_"):
                    try:
                        self._begin_fade(int(t.split("_", 1)[1]))
                        return
                    except Exception:
                        pass
            if "cta" in tags and callable(self._on_quick_start):
                self._on_quick_start()
                return

    def shutdown(self) -> None:
        self._active = False
        self._cancel_timers()


class DispatchApp(ctk.CTk):
    def __init__(self, relay, save_config):
        super().__init__()
        self.relay = relay
        self.save_config = save_config

        aid = str(_get(relay.cfg, ["agency", "active"], "lspd")).lower()
        apply_agency_palette(aid)

        self._closing = False
        self._ui_gen = 0
        self._log_lines: deque = deque(maxlen=400)
        self._log_rendered_count = 0
        self._log_version = 0
        self._recent_sig = None
        self._preview_sig = None
        self._last_debug_sig = None
        self._tray_icon = None
        self._last_open_monitor = None
        self._current_page = "home"
        self._shown_page_key = None
        self._shown_settings_frame = None
        self._active_drawer_tab = "log"
        self._active_settings_cat = "agency"
        self._active_tutorial_tab = "quickstart"
        self._upd_found = None
        self._upd_busy = False

        self._staged_cfg = copy.deepcopy(relay.cfg)
        self._settings_dirty = False
        self._cat_frames = {}
        self._cat_getters = {}
        self._search_frame = None
        self._search_getters = []
        self._tut_tab_frames = {}
        self._radio_vars = {}
        self._radio_desc_lbl = None
        self._radio_include_alert = None
        self._el_api_entry = None
        self._el_model_menu = None
        self._el_model_var = None
        self._el_fetch_lbl = None
        self._nav_icons = {}
        self._cat_btns = {}
        self._div_label_to_key = {}
        self._div_key_to_label = {}
        self._sidebar = None
        self._right_panel = None

        theme = str(_get(relay.cfg, ["ui", "theme"], "dark")).lower()
        if theme not in ("light", "dark"):
            theme = "dark"
        self._theme_mode = theme
        ctk.set_appearance_mode(theme)

        ag = agency.active_agency() if agency is not None else {"short": "LSPD"}
        self.title(f"{ag.get('short', 'LSPD')} Dispatch Relay v{APP_VERSION}")
        self.geometry("1200x800")
        self.minsize(1020, 680)
        self.configure(fg_color=PALETTE["page"])
        self._apply_window_icon()

        self.f_hero = ctk.CTkFont(family="Segoe UI", size=24, weight="bold")
        self.f_title = ctk.CTkFont(family="Segoe UI", size=18, weight="bold")
        self.f_h = ctk.CTkFont(family="Segoe UI", size=14, weight="bold")
        self.f_b = ctk.CTkFont(family="Segoe UI", size=13)
        self.f_bb = ctk.CTkFont(family="Segoe UI", size=13, weight="bold")
        self.f_s = ctk.CTkFont(family="Segoe UI", size=11)
        self.f_sb = ctk.CTkFont(family="Segoe UI", size=11, weight="bold")
        self.f_kpi = ctk.CTkFont(family="Segoe UI", size=22, weight="bold")
        self.f_mono = ctk.CTkFont(family="Consolas", size=11)

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._build_ui_shell(initial_page="home")

        self.relay.set_log_callback(self._on_relay_log)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<Unmap>", self._on_unmap)
        g0 = self._ui_gen
        self.after(220, lambda: self._prewarm_settings(0, g0))
        self.after(350, self._tick)
        self.after(180, lambda: self._apply_open_monitor(force=True))

    def _build_ui_shell(self, initial_page: str = "home"):
        self._build_sidebar()

        right = ctk.CTkFrame(self, fg_color=PALETTE["page"])
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_rowconfigure(0, weight=1)
        right.grid_columnconfigure(0, weight=1)
        self._right_panel = right

        self._container = ctk.CTkFrame(right, fg_color=PALETTE["page"])
        self._container.grid(row=0, column=0, sticky="nsew")

        self._build_footer(right)

        self._pages = {}
        self._pages["home"] = self._build_home_dashboard()
        self._pages["command"] = self._build_command_center()
        self._pages["tutorial"] = self._build_tutorial()
        self._pages["settings"] = self._build_settings()
        self._pages["bugs"] = self._build_diagnostics()
        self._pages["about"] = self._build_about()

        for p in self._pages.values():
            p.place(relx=0.0, rely=0.0, relwidth=1.0, relheight=1.0)

        self._show(initial_page)
        self._refresh_target()
        self._refresh_readiness_checklist()

    def _switch_agency_live(self, new_agency_id: str):
        aid = str(new_agency_id or "lspd").lower().strip()
        if aid not in ("lspd", "lssd"):
            aid = "lspd"
        if agency is not None and aid == agency.active_agency_id():
            return

        if hasattr(self.relay, "switch_agency"):
            self.relay.switch_agency(aid)
        else:
            _set(self.relay.cfg, ["agency", "active"], aid)
            apply_agency_palette(aid)

        try:
            self.save_config(self.relay.cfg, self.relay.config_path)
        except Exception:
            pass

        self._staged_cfg = copy.deepcopy(self.relay.cfg)
        self._settings_dirty = False
        apply_agency_palette(aid)
        if icons is not None and hasattr(icons, "clear_cache"):
            icons.clear_cache()

        try:
            if hasattr(self, "_hero_banner") and self._hero_banner is not None:
                self._hero_banner.shutdown()
        except Exception:
            pass

        prev_page = self._current_page if self._current_page in ("home", "command", "tutorial", "settings", "bugs", "about") else "settings"
        self._ui_gen += 1
        self._cat_frames = {}
        self._cat_getters = {}
        self._cat_btns = {}
        self._nav_icons = {}
        self._tut_tab_frames = {}
        self._search_frame = None
        self._search_getters = []
        self._shown_page_key = None
        self._shown_settings_frame = None
        self._recent_sig = None
        self._preview_sig = None
        self._last_debug_sig = None
        self._log_rendered_count = 0
        self._radio_vars = {}
        self._radio_sliders = {}
        self._radio_desc_lbl = None
        self._radio_include_alert = None
        self._el_api_entry = None
        self._el_model_menu = None
        self._el_model_var = None
        self._el_fetch_lbl = None
        self._input_status_lbl = None
        self._mdc_status_lbl = None

        for w in (self._sidebar, self._right_panel):
            if w is not None:
                try:
                    w.destroy()
                except Exception:
                    pass
        self._sidebar = None
        self._right_panel = None

        ag = agency.active_agency() if agency is not None else {"short": "LSPD"}
        self.configure(fg_color=PALETTE["page"])
        self.title(f"{ag.get('short', 'LSPD')} Dispatch Relay v{APP_VERSION}")
        self._apply_window_icon()
        self._build_ui_shell(initial_page=prev_page)
        self._flash_hint(f"Switched active agency to {ag.get('short', aid.upper())} \u2713", ok=True)
        g_now = self._ui_gen
        self.after(220, lambda: self._prewarm_settings(0, g_now))

    def _apply_window_icon(self):
        try:
            if agency is not None:
                ico = agency.agency_ico_path()
            else:
                ico = (
                    app_paths.resource_path("assets", "app.ico")
                    if app_paths is not None
                    else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "app.ico")
                )
            if os.path.exists(ico):
                self.iconbitmap(ico)
        except Exception:
            pass

    def _safe_after(self, fn):
        if self._closing:
            return
        try:
            self.after(0, fn)
        except Exception:
            pass

    def _on_relay_log(self, line: str):
        self._log_lines.append(line)
        self._log_version += 1

    def _icon(self, name, size=17, color=None):
        if icons is None:
            return None
        if color is None:
            color = IC_MUTED
        dark = {IC_MUTED: IC_MUTED_ON, IC_CYAN: IC_CYAN_ON, IC_WHITE: IC_WHITE}.get(color, color)
        try:
            return icons.get_ctk_image(name, size, color, dark)
        except Exception:
            return None

    def _card(self, parent, alt: bool = False, radius: int = 12):
        return ctk.CTkFrame(
            parent,
            corner_radius=radius,
            fg_color=PALETTE["card_alt"] if alt else PALETTE["card"],
            border_width=1,
            border_color=PALETTE["border"],
        )

    def _make_beta_badge(self, parent, badge_text: str = "BETA"):
        st = getattr(agency, "BETA_BADGE_STYLE", None) if agency is not None else None
        st = st or {"bg": "#3A301A", "fg": "#D4AF5A", "border": "#6F5A2B"}
        return ctk.CTkLabel(
            parent,
            text=f" {badge_text} ",
            font=self.f_s,
            fg_color=st.get("bg", "#3A301A"),
            text_color=st.get("fg", "#D4AF5A"),
            corner_radius=5,
            height=18,
        )


    def _build_sidebar(self):
        bar = ctk.CTkFrame(self, width=228, corner_radius=0, fg_color=PALETTE["sidebar"])
        bar.grid(row=0, column=0, sticky="nsew")
        bar.grid_propagate(False)
        bar.grid_rowconfigure(8, weight=1)
        bar.grid_columnconfigure(0, weight=1)
        self._sidebar = bar

        brand = ctk.CTkFrame(bar, fg_color="transparent")
        brand.grid(row=0, column=0, sticky="ew", padx=16, pady=(20, 18))
        brand.grid_columnconfigure(1, weight=1)

        ag = agency.active_agency() if agency is not None else {"short": "LSPD"}
        logo = icons.get_app_logo(44) if icons is not None else None
        ctk.CTkLabel(
            brand, text="" if logo else ag.get("short", "911"), image=logo, font=self.f_h, text_color=PALETTE["text"]
        ).grid(row=0, column=0, rowspan=2, padx=(0, 12), sticky="w")
        ctk.CTkLabel(
            brand, text="Dispatch Relay", font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            text_color=PALETTE["text"], anchor="w",
        ).grid(row=0, column=1, sticky="sw")
        sub_row = ctk.CTkFrame(brand, fg_color="transparent")
        sub_row.grid(row=1, column=1, sticky="nw")
        ctk.CTkLabel(
            sub_row, text=f"{ag.get('short', 'LSPD')}  •  v{APP_VERSION}", font=self.f_s,
            text_color=PALETTE["muted"], anchor="w",
        ).pack(side="left")
        badge_txt = agency.agency_badge() if agency is not None else None
        if badge_txt:
            self._make_beta_badge(sub_row, badge_txt).pack(side="left", padx=(6, 0))

        self._nav_btns = {}
        nav_items = [
            ("home", "Dashboard", "home"),
            ("command", "Command Center", "radio"),
            ("tutorial", "Tutorial & Guide", "book"),
            ("settings", "Settings", "settings"),
            ("bugs", "Diagnostics", "pulse"),
            ("about", "About & Updates", "info"),
        ]
        for idx, (key, label, ic) in enumerate(nav_items):
            self._nav_icons[key] = (
                self._icon(ic, 16, IC_MUTED),
                self._icon(ic, 16, IC_WHITE),
            )
            b = ctk.CTkButton(
                bar,
                text=f"  {label}",
                anchor="w",
                height=40,
                corner_radius=9,
                font=self.f_bb,
                fg_color="transparent",
                text_color=PALETTE["text_soft"],
                hover_color=PALETTE["card_alt"],
                image=self._nav_icons[key][0],
                compound="left",
                command=lambda k=key: self._show(k),
            )
            b.grid(row=1 + idx, column=0, padx=14, pady=3, sticky="ew")
            self._nav_btns[key] = b

        foot = ctk.CTkFrame(
            bar, corner_radius=10, fg_color=PALETTE["card"],
            border_width=1, border_color=PALETTE["border"],
        )
        foot.grid(row=9, column=0, padx=14, pady=(8, 16), sticky="ew")
        foot.grid_columnconfigure(0, weight=1)

        self._side_status = ctk.CTkLabel(
            foot, text="\u25cf  Idle", font=self.f_bb, text_color=PALETTE["idle"], anchor="w"
        )
        self._side_status.grid(row=0, column=0, padx=12, pady=(10, 2), sticky="w")
        init_cs = _get(self.relay.cfg, ["location", "callsigns"], []) or []
        init_cs_lbl = ", ".join(init_cs[:2]) if init_cs else "All units"
        self._side_unit = ctk.CTkLabel(
            foot, text=f"Callsign: {init_cs_lbl}", font=self.f_s, text_color=PALETTE["muted"], anchor="w"
        )
        self._side_unit.grid(row=1, column=0, padx=12, pady=0, sticky="w")
        self._side_queue = ctk.CTkLabel(
            foot, text="Queue: 0  |  Local only", font=self.f_s, text_color=PALETTE["muted"], anchor="w"
        )
        self._side_queue.grid(row=2, column=0, padx=12, pady=(0, 10), sticky="w")

        ctk.CTkFrame(bar, width=1, fg_color=PALETTE["border"]).place(
            relx=1.0, rely=0.0, relheight=1.0, anchor="ne"
        )

    def _build_footer(self, parent):
        foot = ctk.CTkFrame(parent, height=34, corner_radius=0, fg_color=PALETTE["sidebar"])
        foot.grid(row=1, column=0, sticky="ew")
        foot.grid_columnconfigure(0, weight=1)
        ctk.CTkFrame(foot, height=1, fg_color=PALETTE["border"]).place(relx=0.0, rely=0.0, relwidth=1.0)

        ctk.CTkLabel(
            foot,
            text=f"911 Dispatch Relay  v{APP_VERSION}   |   \u00a9 2026 _covxx_",
            font=self.f_s,
            text_color=PALETTE["muted"],
        ).grid(row=0, column=0, sticky="w", padx=22, pady=6)

        links = ctk.CTkFrame(foot, fg_color="transparent")
        links.grid(row=0, column=1, sticky="e", padx=18, pady=4)
        ctk.CTkButton(
            links, text="GitHub", width=64, height=24, corner_radius=6, font=self.f_s,
            fg_color="transparent", text_color=PALETTE["muted"], hover_color=PALETTE["card_alt"],
            command=lambda: webbrowser.open("https://github.com/coopik/GTAW-Dispatch-Relay"),
        ).pack(side="left", padx=4)
        ctk.CTkButton(
            links, text="Discord: _covxx_", width=116, height=24, corner_radius=6, font=self.f_s,
            fg_color="transparent", text_color=PALETTE["muted"], hover_color=PALETTE["card_alt"],
            command=lambda: self._show("bugs"),
        ).pack(side="left", padx=2)

    def _show(self, key: str):
        page = self._pages.get(key)
        self._current_page = key
        if page is not None:
            page.lift()
        self._shown_page_key = key
        self._highlight_nav(key)
        if hasattr(self, "_hero_banner"):
            self._hero_banner.set_active(key == "home")
        if key == "tutorial":
            self._refresh_readiness_checklist()
        elif key == "bugs":
            self._render_debug(force=True)
        elif key == "command":
            self._render_recent()
            self._render_drawer(force=True)

    def _jump_to_settings(self, cat_id: str):
        try:
            if getattr(self, "_search_var", None) is not None and self._search_var.get():
                self._search_var.set("")
        except Exception:
            pass
        self._select_settings_category(cat_id, commit_current=True)
        self._show("settings")

    def _highlight_nav(self, key: str):
        for k, b in self._nav_btns.items():
            active = k == key
            muted_ic, white_ic = self._nav_icons.get(k, (None, None))
            b.configure(
                fg_color=PALETTE["primary"] if active else "transparent",
                text_color="#ffffff" if active else PALETTE["text_soft"],
                hover_color=PALETTE["primary_hover"] if active else PALETTE["card_alt"],
                image=white_ic if active else muted_ic,
            )


    def _build_home_dashboard(self):
        page = ctk.CTkScrollableFrame(self._container, fg_color=PALETTE["page"])
        page.grid_columnconfigure(0, weight=1)

        cur_aid = agency.active_agency_id() if agency is not None else "lspd"
        cur_wp = str(_get(self.relay.cfg, ["ui", "wallpaper"], "auto") or "auto")
        self._hero_banner = WallpaperHeroBanner(
            page, height=440, on_quick_start=self._toggle_relay_quick,
            agency_id=cur_aid, selected_wallpaper=cur_wp,
        )
        self._hero_banner.grid(row=0, column=0, sticky="ew")

        quick_row = ctk.CTkFrame(page, fg_color="transparent")
        quick_row.grid(row=1, column=0, sticky="ew", padx=24, pady=(14, 10))
        for col in range(3):
            quick_row.grid_columnconfigure(col, weight=1, uniform="qnav")

        self._make_quick_tile(
            quick_row, 0, "walkie", "Command Center", "Manage units, channels and calls",
            lambda: self._show("command"),
        )
        self._make_quick_tile(
            quick_row, 1, "book", "Tutorial & Guide", "Learn features and setup",
            lambda: self._show("tutorial"),
        )
        self._make_quick_tile(
            quick_row, 2, "pulse", "Diagnostics", "Run system checks and troubleshoot",
            lambda: self._show("bugs"),
        )

        bento = ctk.CTkFrame(page, fg_color="transparent")
        bento.grid(row=2, column=0, sticky="ew", padx=24, pady=6)
        bento.grid_columnconfigure(0, weight=3)
        bento.grid_columnconfigure(1, weight=2)

        about_card = self._card(bento)
        about_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        about_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            about_card, text=f"  About v{APP_VERSION}", font=self.f_title, text_color=PALETTE["text"],
            image=self._icon("info", 18, IC_CYAN), compound="left",
        ).grid(row=0, column=0, sticky="w", padx=20, pady=(18, 8))

        ag = agency.active_agency() if agency is not None else {
            "subtitle": "Local LSPD radio dispatch companion for GTA World FiveM.",
        }
        div_lbl = divisions.manager().active_label() if divisions is not None else "All Patrol Areas"
        ctk.CTkLabel(
            about_card,
            text=f"{ag.get('subtitle', 'Local radio dispatch companion for GTA World FiveM.')}\n"
                 "Reads chat read-only, filters with the Brain, tracks unit statuses and\n"
                 "station patrol areas, and plays realistic local DSP radio call-outs.",
            font=self.f_b, text_color=PALETTE["text_soft"], anchor="w", justify="left", wraplength=480,
        ).grid(row=1, column=0, sticky="w", padx=20, pady=(0, 12))

        self._home_patrol_pill = ctk.CTkLabel(
            about_card,
            text=f"  Patrol: {div_lbl}  •  Voice: Edge Neural  ",
            font=self.f_sb,
            fg_color=PALETTE["card_alt"],
            text_color=PALETTE["cyan"],
            corner_radius=7,
            height=26,
        )
        self._home_patrol_pill.grid(row=2, column=0, sticky="w", padx=20, pady=(0, 18))

        upd_card = self._card(bento)
        upd_card.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        upd_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            upd_card, text="  Software Updates", font=self.f_title, text_color=PALETTE["text"],
            image=self._icon("download", 18, IC_CYAN), compound="left",
        ).grid(row=0, column=0, sticky="w", padx=20, pady=(18, 8))

        self._home_upd_status = ctk.CTkLabel(
            upd_card,
            text=f"Running v{APP_VERSION}. Click below to check GitHub for updates.",
            font=self.f_b, text_color=PALETTE["text_soft"], anchor="w", justify="left", wraplength=310,
        )
        self._home_upd_status.grid(row=1, column=0, sticky="w", padx=20, pady=(0, 14))

        upd_btns = ctk.CTkFrame(upd_card, fg_color="transparent")
        upd_btns.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 18))
        self._home_upd_btn = ctk.CTkButton(
            upd_btns, text="  Check for Updates", height=38, corner_radius=9, font=self.f_bb,
            fg_color=PALETTE["primary"], hover_color=PALETTE["primary_hover"], text_color="#ffffff",
            image=self._icon("reload", 15, IC_WHITE), compound="left",
            command=lambda: self._check_updates(manual=True, popup=False),
        )
        self._home_upd_btn.pack(side="left")

        self._home_upd_install = ctk.CTkButton(
            upd_btns, text="Install", width=96, height=38, corner_radius=9, font=self.f_bb,
            fg_color=PALETTE["start"], hover_color=PALETTE["start_hover"], text_color="#ffffff",
            command=self._do_install_update,
        )

        priv = self._card(page)
        priv.grid(row=3, column=0, sticky="ew", padx=24, pady=(8, 20))
        priv.grid_columnconfigure(0, weight=1)

        left_p = ctk.CTkFrame(priv, fg_color="transparent")
        left_p.grid(row=0, column=0, sticky="nsew", padx=(20, 12), pady=16)
        ctk.CTkLabel(
            left_p, text="  Privacy & Support", font=self.f_title, text_color=PALETTE["text"],
            image=self._icon("shield", 18, IC_CYAN), compound="left",
        ).grid(row=0, column=0, sticky="w", pady=(0, 6))
        ctk.CTkLabel(
            left_p,
            text="100% read-only local operation: never reads game memory, never writes to GTA V or FiveM, and never transmits anything in-game.\n"
                 "Found a bug or have a suggestion? DM _covxx_ on Discord or submit a validated report from Diagnostics.",
            font=self.f_b, text_color=PALETTE["text_soft"], anchor="w", justify="left", wraplength=640,
        ).grid(row=1, column=0, sticky="w")

        badge_box = ctk.CTkFrame(
            priv, corner_radius=9, fg_color=PALETTE["card_alt"],
            border_width=1, border_color=PALETTE["border"],
        )
        badge_box.grid(row=0, column=1, sticky="e", padx=(8, 20), pady=16)
        ctk.CTkLabel(
            badge_box, text="  LOCAL DSP AUDIO", font=self.f_sb, text_color=PALETTE["cyan"],
            image=self._icon("radio", 14, IC_CYAN), compound="left",
        ).grid(row=0, column=0, padx=14, pady=(10, 2), sticky="w")
        ctk.CTkLabel(
            badge_box, text="Read-Only  •  Zero Memory Access", font=self.f_s, text_color=PALETTE["muted"],
        ).grid(row=1, column=0, padx=14, pady=(0, 10), sticky="w")

        return page

    def _make_quick_tile(self, parent, col: int, icon_name: str, title: str, subtitle: str, cmd):
        tile = self._card(parent, radius=11)
        tile.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 7, 0 if col == 2 else 7))
        tile.grid_columnconfigure(1, weight=1)

        ic_lbl = ctk.CTkLabel(tile, text="", image=self._icon(icon_name, 26, IC_CYAN))
        ic_lbl.grid(row=0, column=0, rowspan=2, padx=(16, 12), pady=16)

        t_lbl = ctk.CTkLabel(tile, text=title, font=self.f_h, text_color=PALETTE["text"], anchor="w")
        t_lbl.grid(row=0, column=1, sticky="sw", pady=(14, 0))

        s_lbl = ctk.CTkLabel(tile, text=subtitle, font=self.f_s, text_color=PALETTE["muted"], anchor="w")
        s_lbl.grid(row=1, column=1, sticky="nw", pady=(0, 14))

        chev = ctk.CTkLabel(tile, text="\u203a", font=ctk.CTkFont(size=20), text_color=PALETTE["muted"])
        chev.grid(row=0, column=2, rowspan=2, padx=(8, 16))

        def _enter(_e):
            tile.configure(border_color=PALETTE["border_glow"], fg_color=PALETTE["card_alt"])
            chev.configure(text_color=PALETTE["cyan"])

        def _leave(_e):
            tile.configure(border_color=PALETTE["border"], fg_color=PALETTE["card"])
            chev.configure(text_color=PALETTE["muted"])

        def _click(_e):
            cmd()

        for w in (tile, ic_lbl, t_lbl, s_lbl, chev):
            w.configure(cursor="hand2")
            w.bind("<Enter>", _enter)
            w.bind("<Leave>", _leave)
            w.bind("<Button-1>", _click)

    def _toggle_relay_quick(self):
        if self.relay.is_running():
            self.relay.stop()
        else:
            self._do_start()


    def _build_command_center(self):
        page = ctk.CTkScrollableFrame(self._container, fg_color=PALETTE["page"])
        page.grid_columnconfigure(0, weight=1)

        head = ctk.CTkFrame(page, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 8))
        head.grid_columnconfigure(0, weight=1)

        tw = ctk.CTkFrame(head, fg_color="transparent")
        tw.grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(tw, text="Command Center", font=self.f_hero, text_color=PALETTE["text"]).pack(side="left")
        self._capture_badge = ctk.CTkLabel(
            tw, text="  STANDBY  ", font=self.f_sb,
            fg_color=PALETTE["card"], text_color=PALETTE["muted"], corner_radius=7, height=24,
        )
        self._capture_badge.pack(side="left", padx=(12, 0))

        div_ctl = ctk.CTkFrame(head, fg_color="transparent")
        div_ctl.grid(row=0, column=1, sticky="e")
        ctk.CTkLabel(div_ctl, text="Patrol:", font=self.f_sb, text_color=PALETTE["muted"]).pack(side="left", padx=(0, 6))
        self._rebuild_division_map()
        div_values = list(self._div_label_to_key.keys())
        self._quick_div_var = tk.StringVar(value=self._quick_div_label())
        self._quick_div_menu = ctk.CTkOptionMenu(
            div_ctl,
            values=div_values,
            variable=self._quick_div_var,
            width=168,
            height=30,
            font=self.f_s,
            fg_color=PALETTE["card"],
            button_color=PALETTE["primary"],
            button_hover_color=PALETTE["primary_hover"],
            text_color=PALETTE["text"],
            command=self._on_quick_division_change,
        )
        self._quick_div_menu.pack(side="left", padx=(0, 6))

        self._quick_filter_var = tk.StringVar(value=self._quick_filter_label())
        self._quick_filter_menu = ctk.CTkOptionMenu(
            div_ctl,
            values=["Hear All", "Div + Code 3", "Div Only"],
            variable=self._quick_filter_var,
            width=120,
            height=30,
            font=self.f_s,
            fg_color=PALETTE["card"],
            button_color=PALETTE["neutral"],
            button_hover_color=PALETTE["neutral_hover"],
            text_color=PALETTE["text"],
            command=self._on_quick_filter_change,
        )
        self._quick_filter_menu.pack(side="left")

        hero = self._card(page)
        hero.grid(row=1, column=0, sticky="ew", padx=24, pady=6)
        hero.grid_columnconfigure(1, weight=1)

        self._status_beacon = ctk.CTkFrame(hero, width=6, height=48, corner_radius=3, fg_color=PALETTE["idle"])
        self._status_beacon.grid(row=0, column=0, rowspan=2, padx=(16, 14), pady=14)

        self._status_text = ctk.CTkLabel(hero, text="IDLE", font=self.f_title, text_color=PALETTE["text"])
        self._status_text.grid(row=0, column=1, sticky="sw", pady=(14, 0))
        self._status_sub = ctk.CTkLabel(
            hero, text="Press Start Relay to monitor GTA World chat", font=self.f_b, text_color=PALETTE["muted"]
        )
        self._status_sub.grid(row=1, column=1, sticky="nw", pady=(0, 14))

        ctl = ctk.CTkFrame(hero, fg_color="transparent")
        ctl.grid(row=0, column=2, rowspan=2, padx=(10, 16), pady=12, sticky="e")

        self._start_btn = ctk.CTkButton(
            ctl, text="  Start Relay", width=132, height=40, corner_radius=9, font=self.f_h,
            fg_color=PALETTE["start"], hover_color=PALETTE["start_hover"], text_color="#ffffff",
            image=self._icon("play", 15, IC_WHITE), compound="left", command=self._do_start,
        )
        self._start_btn.grid(row=0, column=0, padx=3)

        self._stop_btn = ctk.CTkButton(
            ctl, text="  Stop", width=96, height=40, corner_radius=9, font=self.f_h,
            fg_color=PALETTE["stop"], hover_color=PALETTE["stop_hover"], text_color="#ffffff",
            image=self._icon("stop", 15, IC_WHITE), compound="left", command=self.relay.stop,
        )
        self._stop_btn.grid(row=0, column=1, padx=3)

        ctk.CTkButton(
            ctl, text="  Silence", width=98, height=40, corner_radius=9, font=self.f_bb,
            fg_color=PALETTE["neutral"], hover_color=PALETTE["neutral_hover"], text_color=PALETTE["text"],
            image=self._icon("mute", 15, IC_MUTED), compound="left", command=self.relay.flush_audio,
        ).grid(row=0, column=2, padx=3)

        ctk.CTkButton(
            ctl, text="  Test Voice", width=112, height=40, corner_radius=9, font=self.f_bb,
            fg_color=PALETTE["primary_soft"], hover_color=PALETTE["neutral_hover"], text_color=PALETTE["cyan"],
            image=self._icon("mic", 15, IC_CYAN), compound="left", command=self._do_test,
        ).grid(row=0, column=3, padx=(3, 0))

        kpi_row = ctk.CTkFrame(page, fg_color="transparent")
        kpi_row.grid(row=2, column=0, sticky="ew", padx=24, pady=4)
        for col in range(4):
            kpi_row.grid_columnconfigure(col, weight=1, uniform="kpi")

        self._kpi_broadcast = self._make_kpi(kpi_row, 0, "BROADCASTS", "0", "Dispatched audio", PALETTE["cyan"])
        self._kpi_priority = self._make_kpi(kpi_row, 1, "CODE 3 PRIORITY", "0", "Emergencies", PALETTE["priority"])
        self._kpi_filtered = self._make_kpi(kpi_row, 2, "BRAIN FILTERED", "0", "Noise / out-of-area", PALETTE["ok"])
        self._kpi_units = self._make_kpi(kpi_row, 3, "ACTIVE PATROL", "All", "No units tracked yet", PALETTE["accent"])

        io_card = self._card(page)
        io_card.grid(row=3, column=0, sticky="ew", padx=24, pady=6)
        io_card.grid_columnconfigure(0, weight=1)

        src = ctk.CTkFrame(io_card, fg_color="transparent")
        src.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 6))
        src.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(
            src, text="  Source", font=self.f_bb, text_color=PALETTE["text"],
            image=self._icon("radio", 15, IC_CYAN), compound="left",
        ).grid(row=0, column=0, sticky="w")
        self._target_lbl = ctk.CTkLabel(src, text="", font=self.f_mono, text_color=PALETTE["muted"], anchor="w")
        self._target_lbl.grid(row=0, column=1, sticky="ew", padx=12)

        sb = ctk.CTkFrame(src, fg_color="transparent")
        sb.grid(row=0, column=2, sticky="e")
        for lbl, cmd, prim in (("Detect", self._do_detect, True), ("Browse...", self._do_browse, False), ("Clear Log", self._do_clear_chat, False)):
            ctk.CTkButton(
                sb, text=lbl, width=76 if lbl == "Detect" else 84, height=28, corner_radius=7, font=self.f_sb,
                fg_color=PALETTE["primary"] if prim else PALETTE["neutral"],
                hover_color=PALETTE["primary_hover"] if prim else PALETTE["neutral_hover"],
                text_color="#ffffff" if prim else PALETTE["text"], command=cmd,
            ).pack(side="left", padx=3)

        ctk.CTkFrame(io_card, height=1, fg_color=PALETTE["border"]).grid(row=1, column=0, sticky="ew", padx=16, pady=4)

        sim = ctk.CTkFrame(io_card, fg_color="transparent")
        sim.grid(row=2, column=0, sticky="ew", padx=16, pady=(4, 12))
        sim.grid_columnconfigure(2, weight=1)
        ctk.CTkLabel(
            sim, text="  Simulate", font=self.f_bb, text_color=PALETTE["text_soft"],
            image=self._icon("bolt", 14, IC_CYAN), compound="left",
        ).grid(row=0, column=0, padx=(0, 10))
        sample_names = [n for n, _ in SIMULATOR_SAMPLES]
        self._sim_choice = tk.StringVar(value=sample_names[0])
        ctk.CTkOptionMenu(
            sim, values=sample_names, variable=self._sim_choice, width=250, height=32, font=self.f_s,
            fg_color=PALETTE["card_alt"], button_color=PALETTE["primary"],
            button_hover_color=PALETTE["primary_hover"], text_color=PALETTE["text"],
            command=self._on_sim_preset_pick,
        ).grid(row=0, column=1, padx=(0, 8))
        self._sim_entry = ctk.CTkEntry(
            sim, height=32, corner_radius=8, font=self.f_mono,
            fg_color=PALETTE["card_alt"], border_color=PALETTE["border"], text_color=PALETTE["text"],
        )
        self._sim_entry.insert(0, SIMULATOR_SAMPLES[0][1].replace("\n", " "))
        self._sim_entry.grid(row=0, column=2, sticky="ew", padx=(0, 8))
        ctk.CTkButton(
            sim, text="  Run & Speak", width=118, height=32, corner_radius=8, font=self.f_bb,
            fg_color=PALETTE["primary"], hover_color=PALETTE["primary_hover"], text_color="#ffffff",
            image=self._icon("play", 13, IC_WHITE), compound="left", command=self._do_simulate,
        ).grid(row=0, column=3)

        fhead = ctk.CTkFrame(page, fg_color="transparent")
        fhead.grid(row=4, column=0, sticky="ew", padx=24, pady=(8, 4))
        fhead.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(fhead, text="Live Dispatch Feed", font=self.f_h, text_color=PALETTE["text"]).grid(row=0, column=0, sticky="w")
        ctk.CTkButton(
            fhead, text="Clear Feed", width=86, height=26, corner_radius=7, font=self.f_sb,
            fg_color=PALETTE["neutral"], text_color=PALETTE["text"],
            hover_color=PALETTE["neutral_hover"], command=self._clear_recent,
        ).grid(row=0, column=1, sticky="e")

        self._recent_frame = ctk.CTkScrollableFrame(
            page, height=240, fg_color=PALETTE["card"], corner_radius=12,
            border_width=1, border_color=PALETTE["border"],
        )
        self._recent_frame.grid(row=5, column=0, sticky="ew", padx=24, pady=4)
        self._recent_frame.grid_columnconfigure(0, weight=1)

        drawer = self._card(page)
        drawer.grid(row=6, column=0, sticky="ew", padx=24, pady=(8, 20))
        drawer.grid_columnconfigure(0, weight=1)

        dh = ctk.CTkFrame(drawer, fg_color="transparent")
        dh.grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 6))
        dh.grid_columnconfigure(3, weight=1)
        self._drawer_tabs = {}
        for i, (tk_id, tlbl) in enumerate([("log", "Activity Log"), ("chat", "Live Chat Stream"), ("credits", "API Credits")]):
            b = ctk.CTkButton(
                dh, text=tlbl, width=122, height=28, corner_radius=7, font=self.f_sb,
                command=lambda k=tk_id: self._select_drawer_tab(k),
            )
            b.grid(row=0, column=i, padx=(0, 6))
            self._drawer_tabs[tk_id] = b

        self._drawer_action = ctk.CTkButton(
            dh, text="Clear", width=78, height=26, corner_radius=7, font=self.f_sb,
            fg_color=PALETTE["neutral"], text_color=PALETTE["text"],
            hover_color=PALETTE["neutral_hover"], command=self._drawer_action_click,
        )
        self._drawer_action.grid(row=0, column=4, sticky="e")

        self._drawer_body = ctk.CTkFrame(drawer, fg_color="transparent")
        self._drawer_body.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 12))
        self._drawer_body.grid_columnconfigure(0, weight=1)

        self._log_box = ctk.CTkTextbox(
            self._drawer_body, height=136, font=self.f_mono, corner_radius=8,
            fg_color=PALETTE["mono_bg"], text_color=PALETTE["mono_fg"], border_width=0, wrap="word",
        )
        self._make_readonly(self._log_box)

        self._preview_box = ctk.CTkTextbox(
            self._drawer_body, height=136, font=self.f_mono, corner_radius=8,
            fg_color=PALETTE["card_alt"], text_color=PALETTE["text"],
            border_width=1, border_color=PALETTE["border"], wrap="none",
        )
        self._make_readonly(self._preview_box)

        self._credits_panel = self._build_credits_panel(self._drawer_body)
        self._select_drawer_tab("log")
        return page

    def _rebuild_division_map(self):
        ag = agency.active_agency() if agency is not None else {"area_plural": "Divisions"}
        all_lbl = f"All {ag.get('area_plural', 'Divisions')}"
        k2l = {"auto": "Auto (Callsign)", "all": all_lbl}
        if divisions is not None:
            for item in divisions.list_divisions():
                key = str(item.get("key") or "").strip().lower()
                name = str(item.get("name") or key).strip()
                if key:
                    k2l[key] = name
        self._div_key_to_label = k2l
        self._div_label_to_key = {v: k for k, v in k2l.items()}

    def _quick_div_label(self) -> str:
        if not self._div_key_to_label:
            self._rebuild_division_map()
        cur = str(_get(self.relay.cfg, ["divisions", "active_division"], "auto")).lower()
        return self._div_key_to_label.get(cur, "Auto (Callsign)")

    def _quick_filter_label(self) -> str:
        cur = str(_get(self.relay.cfg, ["divisions", "patrol_filter"], "all")).lower()
        return {
            "all": "Hear All",
            "assigned_plus_priority": "Div + Code 3",
            "assigned_only": "Div Only",
        }.get(cur, "Hear All")

    def _on_quick_division_change(self, label: str):
        val = self._div_label_to_key.get(label, "auto")
        _set(self.relay.cfg, ["divisions", "active_division"], val)
        _set(self._staged_cfg, ["divisions", "active_division"], val)
        self._apply_live_division_change()

    def _on_quick_filter_change(self, label: str):
        val = {
            "Hear All": "all",
            "Div + Code 3": "assigned_plus_priority",
            "Div Only": "assigned_only",
        }.get(label, "all")
        _set(self.relay.cfg, ["divisions", "patrol_filter"], val)
        _set(self._staged_cfg, ["divisions", "patrol_filter"], val)
        self._apply_live_division_change()

    def _apply_live_division_change(self):
        try:
            self.save_config(self.relay.cfg, self.relay.config_path)
            self.relay.apply_config()
        except Exception:
            pass

    def _make_kpi(self, parent, col: int, title: str, value: str, sub: str, accent):
        card = self._card(parent, radius=10)
        card.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 5, 0 if col == 3 else 5))
        card.grid_columnconfigure(0, weight=1)
        top = ctk.CTkFrame(card, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 2))
        ctk.CTkFrame(top, width=7, height=7, corner_radius=4, fg_color=accent).pack(side="left", padx=(0, 6))
        ctk.CTkLabel(top, text=title, font=self.f_sb, text_color=PALETTE["muted"]).pack(side="left")
        val_lbl = ctk.CTkLabel(card, text=value, font=self.f_kpi, text_color=PALETTE["text"], anchor="w")
        val_lbl.grid(row=1, column=0, sticky="w", padx=14)
        sub_lbl = ctk.CTkLabel(card, text=sub, font=self.f_s, text_color=PALETTE["muted"], anchor="w")
        sub_lbl.grid(row=2, column=0, sticky="w", padx=14, pady=(0, 10))
        return val_lbl, sub_lbl


    def _build_tutorial(self):
        page = ctk.CTkScrollableFrame(self._container, fg_color=PALETTE["page"])
        page.grid_columnconfigure(0, weight=1)

        ag = agency.active_agency() if agency is not None else {"short": "LSPD"}
        short = ag.get("short", "LSPD")
        ctk.CTkLabel(page, text="Tutorial & Operator Guide", font=self.f_hero, text_color=PALETTE["text"]).grid(
            row=0, column=0, sticky="w", padx=24, pady=(18, 2)
        )
        ctk.CTkLabel(
            page,
            text=f"Live setup readiness, {short} station patrol guide, and interactive radio command examples.",
            font=self.f_b, text_color=PALETTE["muted"],
        ).grid(row=1, column=0, sticky="w", padx=24, pady=(0, 10))

        ready = self._card(page)
        ready.grid(row=2, column=0, sticky="ew", padx=24, pady=6)
        ready.grid_columnconfigure(0, weight=1)
        rh = ctk.CTkFrame(ready, fg_color="transparent")
        rh.grid(row=0, column=0, sticky="ew", padx=18, pady=(14, 8))
        rh.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            rh, text="  System Readiness Check", font=self.f_h, text_color=PALETTE["text"],
            image=self._icon("check", 16, IC_CYAN), compound="left",
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkButton(
            rh, text="Refresh", width=76, height=26, corner_radius=7, font=self.f_sb,
            fg_color=PALETTE["neutral"], text_color=PALETTE["text"],
            hover_color=PALETTE["neutral_hover"], command=self._refresh_readiness_checklist,
        ).grid(row=0, column=1, sticky="e")

        self._readiness_body = ctk.CTkFrame(ready, fg_color="transparent")
        self._readiness_body.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 14))
        self._readiness_body.grid_columnconfigure((0, 1), weight=1)

        tab_bar = ctk.CTkFrame(page, fg_color="transparent")
        tab_bar.grid(row=3, column=0, sticky="ew", padx=24, pady=(8, 6))
        self._tut_tab_btns = {}
        for i, (tk_id, tk_lbl) in enumerate([
            ("quickstart", "Quick Start"),
            ("commands", "Radio Commands (Try Live)"),
            ("divisions", "Stations & Divisions"),
            ("voice_ai", "Voice, AI & VS Code"),
        ]):
            b = ctk.CTkButton(
                tab_bar, text=tk_lbl, height=34, corner_radius=8, font=self.f_bb,
                command=lambda k=tk_id: self._select_tutorial_tab(k),
            )
            b.grid(row=0, column=i, padx=(0, 8))
            self._tut_tab_btns[tk_id] = b

        self._tut_content = ctk.CTkFrame(page, fg_color=PALETTE["page"])
        self._tut_content.grid(row=4, column=0, sticky="ew", padx=24, pady=(4, 22))
        self._tut_content.grid_columnconfigure(0, weight=1)
        self._tut_tab_frames = {}
        self._select_tutorial_tab("quickstart")
        return page

    def _refresh_readiness_checklist(self):
        if not hasattr(self, "_readiness_body"):
            return
        for child in self._readiness_body.winfo_children():
            child.destroy()

        cfg = self.relay.cfg
        has_cap = str(_get(cfg, ["input_source", "capture"], "auto")).lower() != "off"
        has_file = bool(self.relay.chat_log_path() and os.path.isfile(self.relay.chat_log_path()))
        callsigns = _get(cfg, ["location", "callsigns"], []) or []
        tts_prov = str(_get(cfg, ["tts", "provider"], "edge"))
        div_lbl = divisions.manager().active_label() if divisions is not None else "All Divisions"
        rx_on = bool(_get(cfg, ["radiofx", "enabled"], True))
        brain_on = bool(_get(cfg, ["brain", "enabled"], True))
        hk_start = str(_get(cfg, ["hotkeys", "start"], "") or "")

        checks = [
            (has_cap or has_file, "Chat Input Source", "FiveM Direct Live Capture ON" if has_cap else "Log file ready", "input"),
            (bool(callsigns), "Unit Call Signs", ", ".join(callsigns[:3]) if callsigns else "Empty (answers all units)", "units"),
            (True, "Station & Patrol Division", div_lbl, "divisions"),
            (True, f"Voice ({tts_prov}) & Radio DSP", "Radio DSP filter active" if rx_on else "Direct clean audio", "radio_audio"),
            (brain_on, "Smart Dispatcher Brain", "Active (filters OOC/dupes + patrol area)" if brain_on else "Disabled", "ai_brain"),
            (bool(hk_start), "Global Hotkeys", f"Start: {hk_start.upper()}" if hk_start else "Optional — not bound", "app"),
        ]
        for idx, (ok, title, detail, cat_id) in enumerate(checks):
            r, c = divmod(idx, 2)
            pill = self._card(self._readiness_body, alt=True, radius=9)
            pill.grid(row=r, column=c, sticky="ew", padx=(0 if c == 0 else 6, 0 if c == 1 else 6), pady=4)
            pill.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(
                pill, text="\u2713" if ok else "!", font=self.f_bb, text_color="#ffffff",
                fg_color=PALETTE["ok"] if ok else PALETTE["warn"], width=22, height=22, corner_radius=11,
            ).grid(row=0, column=0, rowspan=2, padx=(10, 10), pady=9)
            ctk.CTkLabel(pill, text=title, font=self.f_bb, text_color=PALETTE["text"], anchor="w").grid(row=0, column=1, sticky="sw", pady=(7, 0))
            ctk.CTkLabel(pill, text=detail, font=self.f_s, text_color=PALETTE["muted"], anchor="w").grid(row=1, column=1, sticky="nw", pady=(0, 7))
            ctk.CTkButton(
                pill, text="Configure", width=74, height=26, corner_radius=7, font=self.f_sb,
                fg_color=PALETTE["neutral"], text_color=PALETTE["text"],
                hover_color=PALETTE["neutral_hover"], command=lambda cid=cat_id: self._jump_to_settings(cid),
            ).grid(row=0, column=2, rowspan=2, padx=(6, 10))

    def _select_tutorial_tab(self, key: str):
        self._active_tutorial_tab = key
        for k, btn in self._tut_tab_btns.items():
            active = k == key
            btn.configure(
                fg_color=PALETTE["primary"] if active else PALETTE["card"],
                text_color="#ffffff" if active else PALETTE["text_soft"],
                hover_color=PALETTE["primary_hover"] if active else PALETTE["card_alt"],
                border_width=0 if active else 1,
                border_color=PALETTE["border"],
            )
        frame = self._tut_tab_frames.get(key)
        if frame is None:
            frame = ctk.CTkFrame(self._tut_content, fg_color=PALETTE["page"])
            frame.grid_columnconfigure(0, weight=1)
            if key == "quickstart":
                self._render_tut_quickstart(frame)
            elif key == "commands":
                self._render_tut_commands(frame)
            elif key == "divisions":
                self._render_tut_divisions(frame)
            else:
                self._render_tut_voice_ai(frame)
            self._tut_tab_frames[key] = frame
        frame.grid(row=0, column=0, sticky="ew")
        frame.lift()
        for k, fr in self._tut_tab_frames.items():
            if k != key:
                fr.grid_remove()

    def _add_tut_card(self, parent, row: int, icon: str, title: str, body: str, btn_text=None, btn_cmd=None):
        card = self._card(parent)
        card.grid(row=row, column=0, sticky="ew", pady=5)
        card.grid_columnconfigure(0, weight=1)
        h = ctk.CTkFrame(card, fg_color="transparent")
        h.grid(row=0, column=0, sticky="ew", padx=18, pady=(13, 4))
        h.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            h, text=f"  {title}", font=self.f_h, text_color=PALETTE["text"],
            image=self._icon(icon, 16, IC_CYAN), compound="left",
        ).grid(row=0, column=0, sticky="w")
        if btn_text and btn_cmd:
            ctk.CTkButton(
                h, text=btn_text, width=124, height=26, corner_radius=7, font=self.f_sb,
                fg_color=PALETTE["primary_soft"], text_color=PALETTE["cyan"],
                hover_color=PALETTE["neutral_hover"], command=btn_cmd,
            ).grid(row=0, column=1, sticky="e")
        ctk.CTkLabel(
            card, text=body, font=self.f_b, text_color=PALETTE["text_soft"],
            anchor="w", justify="left", wraplength=780,
        ).grid(row=1, column=0, sticky="w", padx=18, pady=(0, 14))

    def _render_tut_quickstart(self, parent):
        aid = agency.active_agency_id() if agency is not None else "lspd"
        if aid == "lssd":
            unit_title = "2. Set Your LSSD Unit Identifier & Patrol Station"
            unit_desc = (
                "Enter your unit identifiers (e.g. 113A, 117K1, 282T1, 285, 289F1, 110S, 110D) in Settings > Unit Traffic & Call Signs. "
                "Sheriff channels (111, 113, 117, 282, 283, 285, 289) automatically map your patrol area and RD."
            )
        else:
            unit_title = "2. Set Your LSPD Call Sign & Patrol Division"
            unit_desc = (
                "Enter your unit call signs (e.g. 2L41, 2A31, 2SL42, 2Q21) in Settings > Unit Traffic & Call Signs. "
                "Station 2 beat series automatically map your patrol division (South Central, West Valley, or Vinewood)."
            )
        items = [
            ("radio", "1. Direct FiveM Live Capture (No Extra Tools Required)",
             "Start FiveM and press Start Relay on the Dashboard or Command Center. The app attaches read-only "
             "to FiveM's local debug endpoint (127.0.0.1:13172) and reads GTA World chat automatically. "
             "If you also run the GTAW Chat Log Assistant, press Detect to read its file instead.",
             "Input Settings", lambda: self._jump_to_settings("input")),
            ("shield", unit_title, unit_desc,
             "Set Call Signs", lambda: self._jump_to_settings("units")),
            ("mic", "3. Pick Your Agency Template, Voice & Radio Audio",
             "Switch LSPD or LSSD anytime in Settings > Agency & Dispatch AI, pick Edge or ElevenLabs in Voice & TTS, "
             "and tune filter strength, compression, and PTT clicks in Settings > Radio Audio.",
             "Agency Settings", lambda: self._jump_to_settings("agency")),
        ]
        for idx, args in enumerate(items):
            self._add_tut_card(parent, idx, *args)

    def _render_tut_commands(self, parent):
        aid = agency.active_agency_id() if agency is not None else "lspd"
        if aid == "lssd":
            examples = [
                ("Security Firm Vehicle Alarm — West County (113)",
                 "Maps GTA V spawn codes (sentinel5 -> Sentinel GTS) and reads Closest Street with Senora RD 13xx.",
                 "[15:14:39] 911 | Security Firm | A customer's vehicle alarm was set off. Model: sentinel5 Closest Street: Paleto Boulevard"),
                ("10-97 + Emergency Backup — East Davis (Code 3)",
                 "Marks 283B on scene and escalates immediately to an emergency sheriff backup broadcast (LASD 10-33/998 style).",
                 "** [S: 1 | CH: BASE] R. Collins says: 113A, show me 10-97 on Carson Avenue, active fight in progress, roll 998 backup!"),
                ("10-97 Traffic Stop — North Los Santos (117)",
                 "Reads back vehicle model and phonetic license plate on deputy traffic stops without LSPD Code 6 leakage.",
                 "** [S: 1 | CH: BASE] M. Turner says: 282T1, 10-97 on Boulevard Del Perro with a black Sultan, index GJS 895."),
                ("10-22 / Unit 10-8 Clear — East Los Santos (285)",
                 "Marks the deputy clear and available on Davis / Senora patrol tracking.",
                 "** [S: 1 | CH: BASE] R. Coblentz says: 285, show me 10-8 clear."),
                ("Station Departure 10-8 — Senora Station (113A)",
                 "10-8 from Senora/Davis Station opens a sheriff's station start-of-watch broadcast.",
                 "** [S: 1 | CH: BASE] R. Collins says: 113A, 10-8 from Senora Station."),
                ("Responding Routine — Last Call for Service (111D / SCC)",
                 "SCC tracks the active incident and logs you en route routine without ever using Code 2.",
                 "** [S: 1 | CH: BASE] Dep. Miller says: 111D, SCC, show me routine to last Call for service."),
                ("Arrived '97 — Abbreviated Ten-Code (111D)",
                 "Expands '97 cleanly to 10-97 on scene across Davis and Senora.",
                 "** [S: 1 | CH: BASE] Dep. Miller says: 111D, '97."),
                ("Tactical Channel Request 10-31 — Senora (117A -> 113A)",
                 "Audibly alerts the requested deputy when their callsign matches your active unit.",
                 "** [S: 1 | CH: BASE] J. Hayes says: 117A requesting 113A to L-TAC 1."),
                ("999 Deputy Distress / Panic",
                 "Triggers immediate high-urgency sheriff distress broadcast with priority queue preemption.",
                 "[18:19:02] Deputy R. Coblentz (117A) has activated their panic button at West Vinewood, Eclipse Boulevard."),
            ]
        else:
            examples = [
                ("Security Firm Vehicle Alarm",
                 "Maps GTA V spawn codes (sentinel5 -> Sentinel GTS) and reads Closest Street cleanly with West Valley RD 24xx.",
                 "[15:14:39] 911 | Security Firm | A customer's vehicle alarm was set off. Model: sentinel5 Closest Street: Del Perro Freeway"),
                ("Code 6 + Backup Request — Vinewood (Code 3)",
                 "Marks 2A51 Code 6 and escalates immediately to an all-units Code 3 backup broadcast.",
                 "** [S: 1 | CH: BASE] Connor Myer says: 2A51, show me code six on Hawick Avenue, active fight in progress, roll backup!"),
                ("Code 6 Traffic Stop — West Valley (Detailed)",
                 "Reads back vehicle model and phonetic license plate on traffic stops.",
                 "** [S: 1 | CH: BASE] M. Parker says: 2L41, code six on Boulevard Del Perro with a black Sultan, index GJS 895."),
                ("OPG Tow / Flatbed Request — South Central",
                 "Dispatches Official Police Garage equipment to your location.",
                 "** [S: 1 | CH: BASE] Connor Myer says: 2SL31, roll me an OPG flatbed to Carson Avenue."),
                ("Start of Watch / Clear",
                 "'Clear from MRS' gets a start-of-watch reply; 'show me clear' marks you available.",
                 "** [S: 1 | CH: BASE] M. Costa says: 2L45, show me clear from MRS."),
                ("Simplex Channel Request (2A44 -> 25T15)",
                 "Audibly alerts the requested unit when their callsign matches your active unit.",
                 "** [S: 1 | CH: BASE] J. Miller says: 2A44 requesting 25T15 to SIMPLEX-1."),
            ]
        for idx, (title, desc, sample) in enumerate(examples):
            card = self._card(parent)
            card.grid(row=idx, column=0, sticky="ew", pady=5)
            card.grid_columnconfigure(0, weight=1)
            top = ctk.CTkFrame(card, fg_color="transparent")
            top.grid(row=0, column=0, sticky="ew", padx=18, pady=(12, 2))
            top.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(top, text=title, font=self.f_h, text_color=PALETTE["text"]).grid(row=0, column=0, sticky="w")
            ctk.CTkButton(
                top, text="  Try Live", width=94, height=26, corner_radius=7, font=self.f_sb,
                fg_color=PALETTE["primary"], hover_color=PALETTE["primary_hover"], text_color="#ffffff",
                image=self._icon("play", 11, IC_WHITE), compound="left",
                command=lambda s=sample: threading.Thread(target=lambda: self.relay.simulate_line(s, speak=True), daemon=True).start(),
            ).grid(row=0, column=1, sticky="e")
            ctk.CTkLabel(card, text=desc, font=self.f_s, text_color=PALETTE["muted"], anchor="w").grid(row=1, column=0, sticky="w", padx=18, pady=(0, 6))
            ctk.CTkLabel(
                card, text=sample, font=self.f_mono, text_color=PALETTE["cyan"],
                fg_color=PALETTE["card_alt"], corner_radius=7, anchor="w", justify="left", padx=12, pady=7, wraplength=760,
            ).grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 12))

    def _render_tut_divisions(self, parent):
        aid = agency.active_agency_id() if agency is not None else "lspd"
        if aid == "lssd":
            title = "Configurable LSSD Senora, Davis, Traffic & SPT Station Routing"
            body = (
                "All TeamSpeak channel identifiers, RD prefixes, explicit units, and districts load from config.yaml "
                "(Settings > Stations & Divisions) and are never hardcoded:\n\n"
                "  • Command / Watch Supervisors — 110L, 119L, 110S, 111S–117S, 281S–283S, 289S\n"
                "  • 111 East County (Senora) — Sandy Shores, Grapeseed, Grand Senora Desert, Harmony — RD 11xx\n"
                "  • 113 West County (Senora) — Paleto Bay, Chiliad, Zancudo, Banham Canyon, Chumash — RD 13xx\n"
                "  • 117 North Los Santos — West of LS River canal, north of Adam's Apple Blvd — RD 17xx\n"
                "  • Traffic & Detectives — 110TL, 110TS, 110T1, 110T2, 110D, D4/D5/D7, OSS, MCB\n"
                "  • 282 West Davis / 283 East Davis / 285 East Los Santos / 289 SPT — Davis Bureau — RD 28xx\n\n"
                "LSSD dispatches use authentic LASD ten-codes (10-4, 10-8, 10-23, 10-97, 10-98, 999) strictly isolated from LSPD."
            )
        else:
            title = "Configurable LSPD Station 2, Division & RD Routing"
            body = (
                "Every station ID, beat range, explicit callsign, RD prefix, and patrol district list is loaded from config.yaml "
                "under divisions (Settings > Stations & Divisions). Nothing is hardcoded:\n\n"
                "  • Division Supervisors — Station 2 Beats 60, 70, 80 (2A/L60, 2A/L70, 2A/L80) — Oversee All Areas\n"
                "  • South Central — Station 2 Beats 30-39 (2A/L30-37, 2S/SL31-32) — RD 23xx\n"
                "  • West Valley   — Station 2 Beats 40-49 + 2Q21, 2Q23 (2A/L40-47, 2S/SL41-42) — RD 24xx\n"
                "  • Vinewood      — Station 2 Beats 50-59 (2A/L50-57, 2S/SL51-52) — RD 25xx\n\n"
                "LSPD uses authentic LAPD-style Codes (Code 2/3/4/6/6A/6C/6G/6M/7/30) and never mixes ten-codes."
            )
        self._add_tut_card(
            parent, 0, "pin", title, body,
            "Edit Divisions", lambda: self._jump_to_settings("divisions"),
        )

    def _render_tut_voice_ai(self, parent):
        ag = agency.active_agency() if agency is not None else {"short": "LSPD"}
        short = ag.get("short", "LSPD")
        self._add_tut_card(
            parent, 0, "terminal", "VS Code Terminal Commands",
            "Open this folder in VS Code and press Ctrl+`:\n"
            "  • Launch GUI:          py main.py\n"
            "  • Offline flag tester: py tools\\test_flag.py --all \"<chat line>\"\n"
            "  • Build Windows EXE:   .\\build.bat",
        )
        self._add_tut_card(
            parent, 1, "chip", "Voice, Radio DSP, TTS Normalization & AI Providers",
            "• Speech Normalization: Callsigns ('2SL42' -> 'two S L forty-two', '113A' -> 'one thirteen Adam'),\n"
            "  Penal Codes ('PC 211' -> 'two eleven' without saying Penal Code), and RDs normalize only for speech.\n"
            "• Delivery Profiles: Routine, Elevated, Priority, and Officer Emergency adapt pacing and emphasis.\n"
            "• Edge TTS (Default) / Google / ElevenLabs (eleven_v4 default): Keep Stability at 0.85 for clean RTO tone.\n"
            f"• Dispatch AI: Leave API key blank for the built-in {short} generator, or connect Groq / OpenAI.",
            "AI & Brain Settings", lambda: self._jump_to_settings("ai_brain"),
        )


    def _build_settings(self):
        page = ctk.CTkFrame(self._container, fg_color=PALETTE["page"])
        page.grid_rowconfigure(2, weight=1)
        page.grid_columnconfigure(0, weight=1)

        head = ctk.CTkFrame(page, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 8))
        head.grid_columnconfigure(0, weight=1)

        lh = ctk.CTkFrame(head, fg_color="transparent")
        lh.grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(lh, text="Settings", font=self.f_hero, text_color=PALETTE["text"]).pack(side="left")
        self._save_hint = ctk.CTkLabel(lh, text="", font=self.f_bb, text_color=PALETTE["start"])
        self._save_hint.pack(side="left", padx=(14, 0))

        ctk.CTkButton(
            head, text="  Reload", width=94, height=34, corner_radius=8, font=self.f_bb,
            fg_color=PALETTE["neutral"], text_color=PALETTE["text"],
            hover_color=PALETTE["neutral_hover"], image=self._icon("reload", 14, IC_MUTED),
            compound="left", command=self._reload_settings,
        ).grid(row=0, column=1, padx=(0, 6))
        ctk.CTkButton(
            head, text="  Save & Apply", width=134, height=34, corner_radius=8, font=self.f_bb,
            fg_color=PALETTE["primary"], hover_color=PALETTE["primary_hover"], text_color="#ffffff",
            image=self._icon("save", 14, IC_WHITE), compound="left", command=self._save_settings,
        ).grid(row=0, column=2)

        bar = self._card(page, radius=10)
        bar.grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 8))
        bar.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(bar, text="", image=self._icon("search", 15, IC_CYAN)).grid(row=0, column=0, padx=(14, 6), pady=9)
        self._search_var = tk.StringVar(value="")
        ctk.CTkEntry(
            bar, textvariable=self._search_var, height=30, corner_radius=7, font=self.f_b,
            fg_color=PALETTE["card_alt"], border_color=PALETTE["border"],
            text_color=PALETTE["text"], placeholder_text="Search any setting...",
        ).grid(row=0, column=1, sticky="ew", padx=(0, 12), pady=9)
        self._search_var.trace_add("write", lambda *a: self._search_changed())

        ctk.CTkLabel(bar, text="Preset:", font=self.f_sb, text_color=PALETTE["muted"]).grid(row=0, column=2, padx=(4, 6))
        self._preset_var = tk.StringVar(value="")
        self._preset_menu = ctk.CTkOptionMenu(
            bar, values=self._list_presets() or ["(none)"], variable=self._preset_var,
            width=148, height=30, font=self.f_s, fg_color=PALETTE["card_alt"],
            button_color=PALETTE["primary"], button_hover_color=PALETTE["primary_hover"], text_color=PALETTE["text"],
        )
        self._preset_menu.grid(row=0, column=3, padx=(0, 4), pady=9)
        self._refresh_preset_menu()
        ctk.CTkButton(bar, text="Load", width=58, height=30, corner_radius=7, font=self.f_sb,
                      fg_color=PALETTE["neutral"], text_color=PALETTE["text"], hover_color=PALETTE["neutral_hover"],
                      command=self._load_preset).grid(row=0, column=4, padx=2)
        ctk.CTkButton(bar, text="Save As", width=70, height=30, corner_radius=7, font=self.f_sb,
                      fg_color=PALETTE["primary_soft"], text_color=PALETTE["cyan"], hover_color=PALETTE["neutral_hover"],
                      command=self._save_preset_as).grid(row=0, column=5, padx=2)
        ctk.CTkButton(bar, text="Del", width=48, height=30, corner_radius=7, font=self.f_sb,
                      fg_color=PALETTE["neutral"], text_color=PALETTE["text"], hover_color=PALETTE["neutral_hover"],
                      command=self._delete_preset).grid(row=0, column=6, padx=(2, 12))

        split = ctk.CTkFrame(page, fg_color="transparent")
        split.grid(row=2, column=0, sticky="nsew", padx=24, pady=(0, 16))
        split.grid_rowconfigure(0, weight=1)
        split.grid_columnconfigure(1, weight=1)

        cat_rail = self._card(split, radius=11)
        cat_rail.grid(row=0, column=0, sticky="ns", padx=(0, 12))
        cat_rail.grid_columnconfigure(0, weight=1)

        self._cat_btns = {}
        for idx, (cid, title, ic, _desc, _fields) in enumerate(SETTINGS_CATEGORIES):
            b = ctk.CTkButton(
                cat_rail, text=f"  {title}", width=198, height=38, anchor="w", corner_radius=8,
                font=self.f_bb, fg_color="transparent", text_color=PALETTE["text_soft"],
                hover_color=PALETTE["card_alt"], image=self._icon(ic, 15, IC_MUTED), compound="left",
                command=lambda k=cid: self._select_settings_category(k),
            )
            b.grid(row=idx, column=0, padx=8, pady=(8 if idx == 0 else 2, 8 if idx == len(SETTINGS_CATEGORIES) - 1 else 2), sticky="ew")
            self._cat_btns[cid] = (b, ic)

        self._settings_stack = ctk.CTkFrame(
            split, fg_color=PALETTE["card"], corner_radius=12,
            border_width=1, border_color=PALETTE["border"],
        )
        self._settings_stack.grid(row=0, column=1, sticky="nsew")

        self._input_status_lbl = None
        self._mdc_status_lbl = None
        valid_cids = {c[0] for c in SETTINGS_CATEGORIES}
        start_cid = self._active_settings_cat if self._active_settings_cat in valid_cids else SETTINGS_CATEGORIES[0][0]
        self._select_settings_category(start_cid, commit_current=False)
        return page

    def _prewarm_settings(self, idx: int = 0, gen: int | None = None):
        if gen is None:
            gen = self._ui_gen
        if self._closing or gen != self._ui_gen or idx >= len(SETTINGS_CATEGORIES):
            return
        cid = SETTINGS_CATEGORIES[idx][0]
        if cid not in self._cat_frames:
            fr = self._ensure_settings_cat_frame(cid)
            if fr is not self._shown_settings_frame:
                getattr(fr, "_parent_frame", fr).lower()
                if self._shown_settings_frame is not None:
                    self._shown_settings_frame.lift()
        self.after(30, lambda: self._prewarm_settings(idx + 1, gen))

    def _display_settings_frame(self, frame):
        old_frame = self._shown_settings_frame
        if frame is old_frame:
            frame.lift()
            return
        frame.lift()
        if old_frame is not None and old_frame is self._search_frame:
            try:
                getattr(old_frame, "_parent_frame", old_frame).lower()
            except Exception:
                pass
        self._shown_settings_frame = frame

    def _rebuild_settings_cache(self):
        old_frames = list(self._cat_frames.values())
        old_search = self._search_frame
        self._cat_frames = {}
        self._cat_getters = {}
        self._search_frame = None
        self._search_getters = []
        self._radio_vars = {}
        self._radio_sliders = {}
        self._input_status_lbl = None
        self._mdc_status_lbl = None
        self._el_api_entry = None
        self._el_model_menu = None
        self._el_model_var = None
        self._el_fetch_lbl = None
        self._select_settings_category(self._active_settings_cat, commit_current=False)
        for fr in old_frames:
            if fr is not self._shown_settings_frame:
                try:
                    fr.destroy()
                except Exception:
                    pass
        if old_search is not None and old_search is not self._shown_settings_frame:
            try:
                old_search.destroy()
            except Exception:
                pass
        self.after(60, lambda g=self._ui_gen: self._prewarm_settings(0, g))

    def _ensure_settings_cat_frame(self, cid: str):
        if cid in self._cat_frames:
            return self._cat_frames[cid]
        body = ctk.CTkScrollableFrame(self._settings_stack, fg_color=PALETTE["card"], corner_radius=10)
        body.grid_columnconfigure(0, weight=1)
        body.place(relx=0.0, rely=0.0, relwidth=1.0, relheight=1.0)
        getters: list = []
        for cat_id, title, ic, desc, fields in SETTINGS_CATEGORIES:
            if cat_id != cid:
                continue
            head_row = ctk.CTkFrame(body, fg_color="transparent")
            head_row.grid(row=0, column=0, sticky="w", padx=20, pady=(16, 4))
            ctk.CTkLabel(
                head_row, text=f"  {title}", font=self.f_title, text_color=PALETTE["text"],
                image=self._icon(ic, 18, IC_CYAN), compound="left",
            ).pack(side="left")
            if cat_id in ("agency", "divisions", "units", "ai_brain"):
                ag_badge = agency.agency_badge() if agency is not None else None
                if ag_badge:
                    self._make_beta_badge(head_row, ag_badge).pack(side="left", padx=(10, 4))
            if cat_id == "mdc":
                ctk.CTkLabel(
                    head_row, text=" BETA ", font=self.f_sb,
                    fg_color=PALETTE["primary_soft"], text_color=PALETTE["cyan"],
                    corner_radius=5, height=20,
                ).pack(side="left", padx=(10, 4))
                ctk.CTkLabel(
                    head_row, text=" RISK ", font=self.f_sb,
                    fg_color=PALETTE["stop_soft"], text_color=PALETTE["priority"],
                    corner_radius=5, height=20,
                ).pack(side="left", padx=(0, 4))
            if desc:
                ctk.CTkLabel(
                    body, text=desc, font=self.f_s, text_color=PALETTE["muted"],
                    anchor="w", justify="left", wraplength=640,
                ).grid(row=1, column=0, sticky="w", padx=20, pady=(0, 10))
            ctk.CTkFrame(body, height=1, fg_color=PALETTE["border"]).grid(
                row=2, column=0, sticky="ew", padx=20, pady=(0, 10)
            )
            grid = ctk.CTkFrame(body, fg_color="transparent")
            grid.grid(row=3, column=0, sticky="ew", padx=6, pady=(0, 16))
            grid.grid_columnconfigure(1, weight=1)
            rr = 0
            for f in fields:
                rr = self._add_field(grid, rr, f, getters_target=getters)
            break
        self._cat_frames[cid] = body
        self._cat_getters[cid] = getters
        return body

    @staticmethod
    def _values_equal(a, b) -> bool:
        if a == b:
            return True
        if (a is None and b == "") or (b is None and a == ""):
            return True
        if (
            isinstance(a, (int, float))
            and isinstance(b, (int, float))
            and not isinstance(a, bool)
            and not isinstance(b, bool)
        ):
            return abs(float(a) - float(b)) <= 1e-3
        return False

    def _commit_visible_to_staged(self):
        groups = list(self._cat_getters.values())
        if self._search_getters:
            groups.append(self._search_getters)
        for grp in groups:
            for idx, entry in enumerate(grp):
                try:
                    if isinstance(entry, list) and len(entry) >= 3:
                        path, getter, baseline = entry[0], entry[1], entry[2]
                    else:
                        path, getter = entry[0], entry[1]
                        baseline = _get(self._staged_cfg, path)
                    new = getter()
                    if self._values_equal(new, baseline):
                        continue
                    old = _get(self._staged_cfg, path)
                    if isinstance(entry, list) and len(entry) >= 3:
                        entry[2] = new
                    if not self._values_equal(new, old):
                        _set(self._staged_cfg, path, new)
                        self._settings_dirty = True
                except Exception:
                    pass
        if self._settings_dirty:
            try:
                self._save_hint.configure(text="Unsaved changes", text_color=PALETTE["warn"])
            except Exception:
                pass

    def _select_settings_category(self, cid: str, commit_current: bool = True):
        if commit_current:
            self._commit_visible_to_staged()
        valid_cids = {c[0] for c in SETTINGS_CATEGORIES}
        if cid not in valid_cids and SETTINGS_CATEGORIES:
            cid = SETTINGS_CATEGORIES[0][0]
        self._active_settings_cat = cid
        for k, (btn, ic) in self._cat_btns.items():
            active = k == cid
            btn.configure(
                fg_color=PALETTE["primary"] if active else "transparent",
                text_color="#ffffff" if active else PALETTE["text_soft"],
                hover_color=PALETTE["primary_hover"] if active else PALETTE["card_alt"],
                image=self._icon(ic, 15, IC_WHITE if active else IC_MUTED),
            )
        self._render_settings(commit_current=False)

    def _render_settings(self, commit_current: bool = False):
        if commit_current:
            self._commit_visible_to_staged()

        try:
            query = (self._search_var.get() or "").strip().lower()
        except Exception:
            query = ""

        if query:
            old_search = self._search_frame
            new_getters: list = []
            sframe = ctk.CTkScrollableFrame(self._settings_stack, fg_color=PALETTE["card"], corner_radius=10)
            sframe.grid_columnconfigure(0, weight=1)
            sframe.place(relx=0.0, rely=0.0, relwidth=1.0, relheight=1.0)
            r_out = 0
            for _cid, title, ic, _desc, fields in SETTINGS_CATEGORIES:
                matches = [
                    f for f in fields
                    if query in title.lower()
                    or query in str(f.get("label", "")).lower()
                    or query in str(f.get("hint", "")).lower()
                ]
                if not matches:
                    continue
                ctk.CTkLabel(
                    sframe, text=f"  {title}", font=self.f_h, text_color=PALETTE["cyan"],
                    image=self._icon(ic, 15, IC_CYAN), compound="left",
                ).grid(row=r_out, column=0, sticky="w", padx=18, pady=(14, 4))
                r_out += 1
                grid = ctk.CTkFrame(sframe, fg_color="transparent")
                grid.grid(row=r_out, column=0, sticky="ew", padx=6, pady=(0, 8))
                grid.grid_columnconfigure(1, weight=1)
                rr = 0
                for f in matches:
                    rr = self._add_field(grid, rr, f, getters_target=new_getters)
                r_out += 1
            if r_out == 0:
                ctk.CTkLabel(
                    sframe, text=f"No settings match '{query}'.", font=self.f_b, text_color=PALETTE["muted"]
                ).grid(row=0, column=0, sticky="w", padx=20, pady=24)
            self._search_frame = sframe
            self._search_getters = new_getters
            self._display_settings_frame(sframe)
            if old_search is not None and old_search is not sframe:
                try:
                    old_search.destroy()
                except Exception:
                    pass
            return

        frame = self._ensure_settings_cat_frame(self._active_settings_cat)
        self._display_settings_frame(frame)
        if self._search_frame is not None:
            try:
                self._search_frame.destroy()
            except Exception:
                pass
            self._search_frame = None
            self._search_getters = []

    def _search_changed(self):
        job = getattr(self, "_search_job", None)
        if job:
            try:
                self.after_cancel(job)
            except Exception:
                pass
        self._search_job = self.after(180, lambda: self._render_settings(commit_current=True))

    def _add_field(self, parent, row: int, field: dict, getters_target=None) -> int:
        getters = self._search_getters if getters_target is None else getters_target
        before_getters_len = len(getters)
        kind = field["kind"]
        label = field["label"]
        hint = field.get("hint")

        if kind == "action_input":
            ctk.CTkLabel(parent, text=label, font=self.f_bb, text_color=PALETTE["text"], anchor="w").grid(
                row=row, column=0, sticky="w", padx=(16, 12), pady=6
            )
            box = ctk.CTkFrame(parent, fg_color="transparent")
            box.grid(row=row, column=1, columnspan=2, sticky="ew", padx=10, pady=6)
            ctk.CTkButton(
                box, text="  Detect file", width=122, height=32, corner_radius=8, font=self.f_bb,
                fg_color=PALETTE["primary"], hover_color=PALETTE["primary_hover"], text_color="#ffffff",
                image=self._icon("target", 14, IC_WHITE), compound="left", command=self._do_detect,
            ).pack(side="left", padx=(0, 6))
            ctk.CTkButton(
                box, text="Browse...", width=96, height=32, corner_radius=8, font=self.f_bb,
                fg_color=PALETTE["neutral"], text_color=PALETTE["text"],
                hover_color=PALETTE["neutral_hover"], command=self._do_browse,
            ).pack(side="left")
            row += 1
            self._input_status_lbl = ctk.CTkLabel(
                parent, text=self._input_status_text(), font=self.f_mono,
                text_color=PALETTE["muted"], anchor="w", justify="left", wraplength=520,
            )
            self._input_status_lbl.grid(row=row, column=1, columnspan=2, sticky="w", padx=12, pady=(0, 8))
            return row + 1

        if kind == "action_mdc":
            ctk.CTkLabel(parent, text=label, font=self.f_bb, text_color=PALETTE["text"], anchor="w").grid(
                row=row, column=0, sticky="w", padx=(16, 12), pady=6
            )
            box = ctk.CTkFrame(parent, fg_color="transparent")
            box.grid(row=row, column=1, columnspan=2, sticky="w", padx=10, pady=6)
            ctk.CTkButton(
                box, text="Log in (browser)", width=142, height=32, corner_radius=8, font=self.f_bb,
                fg_color=PALETTE["primary"], hover_color=PALETTE["primary_hover"], text_color="#ffffff",
                command=self._do_mdc_login,
            ).pack(side="left", padx=(0, 6))
            ctk.CTkButton(
                box, text="Log out", width=92, height=32, corner_radius=8, font=self.f_bb,
                fg_color=PALETTE["neutral"], text_color=PALETTE["text"],
                hover_color=PALETTE["neutral_hover"], command=self._do_mdc_logout,
            ).pack(side="left")
            row += 1
            self._mdc_status_lbl = ctk.CTkLabel(
                parent, text=self._mdc_status_text(), font=self.f_s, text_color=PALETTE["muted"], anchor="w"
            )
            self._mdc_status_lbl.grid(row=row, column=1, columnspan=2, sticky="w", padx=12, pady=(0, 8))
            return row + 1

        if kind == "action_mdc_toggle":
            enabled = bool(_get(self._staged_cfg, ["mdc_lookup", "enabled"], False))
            lbl_box = ctk.CTkFrame(parent, fg_color="transparent")
            lbl_box.grid(row=row, column=0, sticky="w", padx=(16, 12), pady=6)
            ctk.CTkLabel(lbl_box, text=label, font=self.f_bb, text_color=PALETTE["text"], anchor="w").pack(side="left")
            ctk.CTkLabel(
                lbl_box, text=" BETA ", font=self.f_sb,
                fg_color=PALETTE["primary_soft"], text_color=PALETTE["cyan"],
                corner_radius=4, height=18,
            ).pack(side="left", padx=(6, 3))
            ctk.CTkLabel(
                lbl_box, text=" RISK ", font=self.f_sb,
                fg_color=PALETTE["stop_soft"], text_color=PALETTE["priority"],
                corner_radius=4, height=18,
            ).pack(side="left")
            ctk.CTkButton(
                parent,
                text="Disable MDC lookups" if enabled else "Enable MDC lookups...",
                width=184, height=32, corner_radius=8, font=self.f_bb,
                fg_color=PALETTE["stop"] if enabled else PALETTE["primary"],
                hover_color=PALETTE["stop_hover"] if enabled else PALETTE["primary_hover"],
                text_color="#ffffff", command=self._do_mdc_toggle,
            ).grid(row=row, column=1, columnspan=2, sticky="w", padx=12, pady=6)
            return row + 1

        if kind == "agency_cards":
            cur_aid = agency.active_agency_id() if agency is not None else "lspd"
            cards_wrap = ctk.CTkFrame(parent, fg_color="transparent")
            cards_wrap.grid(row=row, column=0, columnspan=3, sticky="ew", padx=12, pady=(4, 12))
            cards_wrap.grid_columnconfigure(0, weight=1, uniform="ag")
            cards_wrap.grid_columnconfigure(1, weight=1, uniform="ag")
            for col_i, aid_opt in enumerate(("lspd", "lssd")):
                ag_opt = agency.get_agency(aid_opt) if agency is not None else {"short": aid_opt.upper(), "name": aid_opt.upper()}
                is_active = aid_opt == cur_aid
                card = ctk.CTkFrame(
                    cards_wrap,
                    corner_radius=12,
                    fg_color=PALETTE["card_alt"],
                    border_width=2 if is_active else 1,
                    border_color=PALETTE["cyan"] if is_active else PALETTE["border"],
                )
                card.grid(row=0, column=col_i, sticky="nsew", padx=(0 if col_i == 0 else 6, 6 if col_i == 0 else 0))
                card.grid_columnconfigure(1, weight=1)
                seal = icons.get_app_logo(58, agency_id=aid_opt) if icons is not None else None
                ctk.CTkLabel(
                    card, text="" if seal else ag_opt.get("short", aid_opt.upper()),
                    image=seal, font=self.f_h, text_color=PALETTE["text"],
                ).grid(row=0, column=0, rowspan=3, padx=(14, 12), pady=14, sticky="n")
                top_r = ctk.CTkFrame(card, fg_color="transparent")
                top_r.grid(row=0, column=1, sticky="ew", padx=(0, 14), pady=(14, 2))
                ctk.CTkLabel(
                    top_r, text=ag_opt.get("short", aid_opt.upper()),
                    font=self.f_title, text_color=PALETTE["text"],
                ).pack(side="left")
                opt_badge = agency.agency_badge(aid_opt) if agency is not None else None
                if opt_badge:
                    self._make_beta_badge(top_r, opt_badge).pack(side="left", padx=(8, 0))
                if is_active:
                    ctk.CTkLabel(
                        top_r, text=" ACTIVE ", font=self.f_sb,
                        fg_color=PALETTE["start_soft"], text_color=PALETTE["start"],
                        corner_radius=5, height=20,
                    ).pack(side="right")
                ctk.CTkLabel(
                    card, text=ag_opt.get("name", ""),
                    font=self.f_bb, text_color=PALETTE["cyan"], anchor="w", justify="left",
                ).grid(row=1, column=1, sticky="w", padx=(0, 14))
                ctk.CTkLabel(
                    card,
                    text=ag_opt.get("code_system_summary", ""),
                    font=self.f_s, text_color=PALETTE["muted"], anchor="w", justify="left", wraplength=260,
                ).grid(row=2, column=1, sticky="w", padx=(0, 14), pady=(2, 10))
                btn_txt = f"Active: {ag_opt.get('short', aid_opt.upper())}" if is_active else f"Switch to {ag_opt.get('short', aid_opt.upper())}"
                ctk.CTkButton(
                    card,
                    text=btn_txt,
                    height=32,
                    corner_radius=8,
                    font=self.f_bb,
                    state="disabled" if is_active else "normal",
                    fg_color=PALETTE["neutral"] if is_active else PALETTE["primary"],
                    hover_color=PALETTE["primary_hover"],
                    text_color=PALETTE["muted"] if is_active else "#ffffff",
                    command=lambda target_aid=aid_opt: self._switch_agency_live(target_aid),
                ).grid(row=3, column=0, columnspan=2, sticky="ew", padx=14, pady=(0, 14))
            return row + 1

        if kind == "radio_preview_bar":
            card = self._card(parent, alt=True, radius=10)
            card.grid(row=row, column=0, columnspan=3, sticky="ew", padx=12, pady=(4, 10))
            card.grid_columnconfigure(1, weight=1)
            ctk.CTkButton(
                card, text="  Live Preview", width=130, height=34, corner_radius=8, font=self.f_bb,
                fg_color=PALETTE["start"], hover_color=PALETTE["start_hover"], text_color="#ffffff",
                image=self._icon("play", 13, IC_WHITE), compound="left",
                command=self._do_radio_preview,
            ).grid(row=0, column=0, padx=(14, 12), pady=12, sticky="w")
            self._radio_include_alert = tk.BooleanVar(value=True)
            ctk.CTkCheckBox(
                card, text="Include dispatch alert tone before live preview",
                variable=self._radio_include_alert, font=self.f_b,
                text_color=PALETTE["text_soft"], fg_color=PALETTE["primary"],
            ).grid(row=0, column=1, sticky="w", padx=(0, 14), pady=12)
            return row + 1

        path = field["path"]
        val = _get(self._staged_cfg, path)
        path_t = tuple(path)

        ctk.CTkLabel(
            parent, text=label, font=self.f_b, text_color=PALETTE["text"], anchor="w", justify="left"
        ).grid(row=row, column=0, sticky="w", padx=(16, 14), pady=6)

        if kind == "bool":
            var = tk.BooleanVar(value=bool(val))
            ctk.CTkSwitch(
                parent, text="", variable=var, onvalue=True, offvalue=False, progress_color=PALETTE["primary"]
            ).grid(row=row, column=1, columnspan=2, sticky="w", padx=12, pady=6)
            getter = lambda v=var: bool(v.get())
            getters.append((path, getter))
            if path_t[0] in ("radiofx", "playback"):
                self._radio_vars[path_t] = getter
        elif kind == "wallpaper_choice":
            cur_aid = agency.active_agency_id() if agency is not None else "lspd"
            wp_files = agency.list_agency_wallpapers(cur_aid) if agency is not None else []
            opts = [("auto", "Auto (Rotate All)")] + [(fn, fn) for fn in wp_files]
            labels = [lbl for _, lbl in opts]
            val_to_lbl = {k: lbl for k, lbl in opts}
            lbl_to_val = {lbl: k for k, lbl in opts}
            cur_raw = str(val or "auto").strip() or "auto"
            if cur_raw not in val_to_lbl:
                cur_raw = "auto"
            var = tk.StringVar(value=val_to_lbl.get(cur_raw, labels[0]))
            ctk.CTkOptionMenu(
                parent, values=labels, variable=var, width=260, height=32, font=self.f_b,
                fg_color=PALETTE["card_alt"], button_color=PALETTE["primary"],
                button_hover_color=PALETTE["primary_hover"], text_color=PALETTE["text"],
                command=lambda lbl, m=lbl_to_val: self._apply_live_wallpaper(m.get(lbl, "auto")),
            ).grid(row=row, column=1, columnspan=2, sticky="w", padx=12, pady=6)
            getters.append((path, lambda v=var, m=lbl_to_val: m.get(v.get(), "auto")))
        elif kind == "choice":
            choices = list(field["choices"])
            cur_s = str(val) if val is not None else choices[0]
            if cur_s not in choices:
                choices = [cur_s] + choices
            var = tk.StringVar(value=cur_s)
            ctk.CTkOptionMenu(
                parent, values=choices, variable=var, width=230, height=32, font=self.f_b,
                fg_color=PALETTE["card_alt"], button_color=PALETTE["primary"],
                button_hover_color=PALETTE["primary_hover"], text_color=PALETTE["text"],
            ).grid(row=row, column=1, columnspan=2, sticky="w", padx=12, pady=6)
            getters.append((path, lambda v=var: v.get()))
        elif kind == "elevenlabs_model":
            models = list(ELEVENLABS_MODELS)
            cur_s = str(val) if val else models[0]
            if cur_s not in models:
                models = [cur_s] + models
            var = tk.StringVar(value=cur_s)
            box = ctk.CTkFrame(parent, fg_color="transparent")
            box.grid(row=row, column=1, columnspan=2, sticky="ew", padx=12, pady=6)
            menu = ctk.CTkOptionMenu(
                box, values=models, variable=var, width=230, height=32, font=self.f_b,
                fg_color=PALETTE["card_alt"], button_color=PALETTE["primary"],
                button_hover_color=PALETTE["primary_hover"], text_color=PALETTE["text"],
            )
            menu.pack(side="left", padx=(0, 8))
            ctk.CTkButton(
                box, text="Fetch Models", width=112, height=32, corner_radius=8, font=self.f_sb,
                fg_color=PALETTE["primary_soft"], text_color=PALETTE["cyan"],
                hover_color=PALETTE["neutral_hover"], command=self._do_fetch_el_models,
            ).pack(side="left")
            self._el_model_menu = menu
            self._el_model_var = var
            row += 1
            self._el_fetch_lbl = ctk.CTkLabel(
                parent, text="Default: eleven_v4", font=self.f_s, text_color=PALETTE["muted"], anchor="w"
            )
            self._el_fetch_lbl.grid(row=row, column=1, columnspan=2, sticky="w", padx=12, pady=(0, 4))
            getters.append((path, lambda v=var: v.get()))
        elif kind == "audio_device":
            opts = self._audio_device_options()
            labels = [lbl for _, lbl in opts]
            idx_to_lbl = {idx: lbl for idx, lbl in opts}
            lbl_to_idx = {lbl: idx for idx, lbl in opts}
            cur_dev = val if val not in ("", "default") else None
            var = tk.StringVar(value=idx_to_lbl.get(cur_dev, labels[0]))
            ctk.CTkOptionMenu(
                parent, values=labels, variable=var, width=280, height=32, font=self.f_b,
                fg_color=PALETTE["card_alt"], button_color=PALETTE["primary"],
                button_hover_color=PALETTE["primary_hover"], text_color=PALETTE["text"],
            ).grid(row=row, column=1, columnspan=2, sticky="w", padx=12, pady=6)
            getter = lambda v=var, m=lbl_to_idx: m.get(v.get(), None)
            getters.append((path, getter))
            if path_t[0] == "playback":
                self._radio_vars[path_t] = getter
        elif kind == "monitor":
            opts = self._monitor_options()
            labels = [lbl for _, lbl in opts]
            idx_to_lbl = {idx: lbl for idx, lbl in opts}
            lbl_to_idx = {lbl: idx for idx, lbl in opts}
            cur = int(val) if isinstance(val, (int, float)) else 0
            var = tk.StringVar(value=idx_to_lbl.get(cur, labels[0]))
            ctk.CTkOptionMenu(
                parent, values=labels, variable=var, width=250, height=32, font=self.f_b,
                fg_color=PALETTE["card_alt"], button_color=PALETTE["primary"],
                button_hover_color=PALETTE["primary_hover"], text_color=PALETTE["text"],
            ).grid(row=row, column=1, columnspan=2, sticky="w", padx=12, pady=6)
            getters.append((path, lambda v=var, m=lbl_to_idx: m.get(v.get(), 0)))
        elif kind == "slider":
            lo, hi = float(field.get("from", 0.0)), float(field.get("to", 1.0))
            cur_v = max(lo, min(hi, float(val) if val is not None else lo))
            var = tk.DoubleVar(value=cur_v)
            vlbl = ctk.CTkLabel(parent, text=f"{cur_v:.2f}", font=self.f_bb, text_color=PALETTE["cyan"], width=46)
            vlbl.grid(row=row, column=2, sticky="e", padx=(6, 16), pady=6)
            ctk.CTkSlider(
                parent, from_=lo, to=hi, variable=var,
                number_of_steps=max(10, int(round((hi - lo) * 100))),
                progress_color=PALETTE["primary"], button_color=PALETTE["cyan"],
                button_hover_color=PALETTE["primary_hover"],
                command=lambda x, l=vlbl: l.configure(text=f"{float(x):.2f}"),
            ).grid(row=row, column=1, sticky="ew", padx=12, pady=6)
            getter = lambda v=var: round(float(v.get()), 3)
            getters.append((path, getter))
            if path_t[0] in ("radiofx", "playback"):
                self._radio_vars[path_t] = getter
                if not hasattr(self, "_radio_sliders"):
                    self._radio_sliders = {}
                self._radio_sliders[path_t] = (var, vlbl)
        elif kind == "beat_range":
            cur = f"{val[0]} - {val[1]}" if isinstance(val, (list, tuple)) and len(val) >= 2 else str(val or "")
            ent = ctk.CTkEntry(
                parent, width=220, height=32, font=self.f_b,
                fg_color=PALETTE["card_alt"], border_color=PALETTE["border"], text_color=PALETTE["text"],
            )
            if cur:
                ent.insert(0, cur)
            ent.grid(row=row, column=1, columnspan=2, sticky="w", padx=12, pady=6)

            def _get_br(e=ent):
                nums = [int(n) for n in re.findall(r"\d+", e.get())]
                return [min(nums[0], nums[1]), max(nums[0], nums[1])] if len(nums) >= 2 else []

            getters.append((path, _get_br))
        elif kind == "int_list":
            cur = ", ".join(str(x) for x in val) if isinstance(val, list) else str(val or "")
            ent = ctk.CTkEntry(
                parent, width=280, height=32, font=self.f_b,
                fg_color=PALETTE["card_alt"], border_color=PALETTE["border"], text_color=PALETTE["text"],
            )
            if cur:
                ent.insert(0, cur)
            ent.grid(row=row, column=1, columnspan=2, sticky="w", padx=12, pady=6)
            getters.append(
                (path, lambda e=ent: [int(n) for n in re.findall(r"\d+", e.get())])
            )
        elif kind == "list":
            cur = ", ".join(str(x) for x in val) if isinstance(val, list) else str(val or "")
            ent = ctk.CTkEntry(
                parent, width=320, height=32, font=self.f_b,
                fg_color=PALETTE["card_alt"], border_color=PALETTE["border"], text_color=PALETTE["text"],
            )
            if cur:
                ent.insert(0, cur)
            ent.grid(row=row, column=1, columnspan=2, sticky="ew", padx=12, pady=6)
            getters.append(
                (path, lambda e=ent: [s.strip() for s in e.get().replace("\n", ",").split(",") if s.strip()])
            )
        elif kind == "multiline":
            cur = str(val or "")
            box = ctk.CTkTextbox(
                parent, width=380, height=150, font=self.f_mono,
                fg_color=PALETTE["card_alt"], border_width=1,
                border_color=PALETTE["border"], text_color=PALETTE["text"], wrap="word",
            )
            if cur:
                box.insert("1.0", cur)
            box.grid(row=row, column=1, columnspan=2, sticky="ew", padx=12, pady=6)
            getters.append((path, lambda b=box: b.get("1.0", "end").strip()))
        elif kind == "lines":
            cur = "\n".join(str(x) for x in val) if isinstance(val, list) else str(val or "")
            box = ctk.CTkTextbox(
                parent, width=320, height=84, font=self.f_mono,
                fg_color=PALETTE["card_alt"], border_width=1,
                border_color=PALETTE["border"], text_color=PALETTE["text"], wrap="none",
            )
            if cur:
                box.insert("1.0", cur)
            box.grid(row=row, column=1, columnspan=2, sticky="ew", padx=12, pady=6)
            getters.append(
                (path, lambda b=box: [ln.strip() for ln in b.get("1.0", "end").splitlines() if ln.strip()])
            )
        elif kind == "file":
            ent = ctk.CTkEntry(
                parent, width=250, height=32, font=self.f_b,
                fg_color=PALETTE["card_alt"], border_color=PALETTE["border"], text_color=PALETTE["text"],
            )
            if val:
                ent.insert(0, str(val))
            ent.grid(row=row, column=1, sticky="ew", padx=12, pady=6)
            ctk.CTkButton(
                parent, text="Browse...", width=88, height=32, corner_radius=7, font=self.f_sb,
                fg_color=PALETTE["neutral"], text_color=PALETTE["text"],
                hover_color=PALETTE["neutral_hover"],
                command=lambda e=ent, f=field: self._do_browse_file(e, f),
            ).grid(row=row, column=2, sticky="e", padx=(6, 16), pady=6)
            getters.append((path, lambda e=ent: e.get().strip()))
        elif kind == "hotkey":
            var = tk.StringVar(value=str(val) if val else "")
            box = ctk.CTkFrame(parent, fg_color="transparent")
            box.grid(row=row, column=1, columnspan=2, sticky="w", padx=12, pady=6)
            ctk.CTkLabel(
                box, textvariable=var, font=self.f_bb, text_color=PALETTE["cyan"],
                fg_color=PALETTE["card_alt"], corner_radius=7, width=104, height=28,
            ).pack(side="left", padx=(0, 8))
            rec = ctk.CTkButton(
                box, text="Record", width=80, height=28, corner_radius=7, font=self.f_sb,
                fg_color=PALETTE["primary"], hover_color=PALETTE["primary_hover"], text_color="#ffffff",
            )
            rec.configure(command=lambda v=var, b=rec: self._record_hotkey(v, b))
            rec.pack(side="left", padx=3)
            ctk.CTkButton(
                box, text="Clear", width=60, height=28, corner_radius=7, font=self.f_sb,
                fg_color=PALETTE["neutral"], text_color=PALETTE["text"],
                hover_color=PALETTE["neutral_hover"], command=lambda v=var: v.set(""),
            ).pack(side="left", padx=3)
            getters.append((path, lambda v=var: v.get().strip()))
        else:
            show = "\u2022" if kind == "secret" else ""
            ent = ctk.CTkEntry(
                parent, width=320, height=32, font=self.f_b, show=show,
                fg_color=PALETTE["card_alt"], border_color=PALETTE["border"], text_color=PALETTE["text"],
            )
            if val is not None:
                ent.insert(0, str(val))
            ent.grid(row=row, column=1, columnspan=2, sticky="ew", padx=12, pady=6)
            if path_t == ("tts", "elevenlabs", "api_key"):
                self._el_api_entry = ent
            getter = lambda e=ent, k=kind: self._coerce(e.get(), k)
            getters.append((path, getter))
            if path_t[0] in ("radiofx", "playback"):
                self._radio_vars[path_t] = getter

        for gi in range(before_getters_len, len(getters)):
            entry = getters[gi]
            if isinstance(entry, tuple) and len(entry) == 2:
                g_path, g_fn = entry
                try:
                    base_val = g_fn()
                except Exception:
                    base_val = _get(self._staged_cfg, g_path)
                getters[gi] = [g_path, g_fn, base_val]

        row += 1
        if hint:
            ctk.CTkLabel(
                parent, text=hint, font=self.f_s, text_color=PALETTE["muted"],
                anchor="w", justify="left", wraplength=520,
            ).grid(row=row, column=1, columnspan=2, sticky="w", padx=12, pady=(0, 5))
            row += 1
        return row

    def _do_radio_preview(self):
        self._commit_visible_to_staged()
        rx_cfg = copy.deepcopy(self._staged_cfg.get("radiofx") or {})
        pb_cfg = copy.deepcopy(self._staged_cfg.get("playback") or {})
        tts_cfg = copy.deepcopy(self._staged_cfg.get("tts") or {})
        for path_t, getter in self._radio_vars.items():
            try:
                val = getter()
                if path_t[0] == "radiofx":
                    rx_cfg[path_t[1]] = val
                elif path_t[0] == "playback":
                    pb_cfg[path_t[1]] = val
            except Exception:
                pass
        inc_alert = bool(self._radio_include_alert.get()) if self._radio_include_alert is not None else True
        self._flash_hint("Playing live radio preview...", ok=True)
        threading.Thread(
            target=lambda: self.relay.preview_radio_profile(
                rx_cfg, pb_cfg, include_alert=inc_alert, tts_cfg=tts_cfg
            ),
            daemon=True,
        ).start()

    def _do_fetch_el_models(self):
        if fetch_elevenlabs_models is None:
            return
        api_key = ""
        if self._el_api_entry is not None:
            try:
                api_key = self._el_api_entry.get().strip()
            except Exception:
                pass
        if not api_key:
            api_key = str(_get(self._staged_cfg, ["tts", "elevenlabs", "api_key"], "") or "").strip()
        if self._el_fetch_lbl is not None:
            self._el_fetch_lbl.configure(text="Fetching TTS models from ElevenLabs...", text_color=PALETTE["cyan"])

        def _work():
            ok, ids, msg = fetch_elevenlabs_models(api_key)
            def _apply():
                if self._el_model_menu is not None and ids:
                    cur = self._el_model_var.get() if self._el_model_var is not None else ""
                    vals = list(ids)
                    if ok:
                        if cur not in vals and self._el_model_var is not None:
                            self._el_model_var.set(vals[0])
                    elif cur and cur not in vals:
                        vals.append(cur)
                    self._el_model_menu.configure(values=vals)
                if self._el_fetch_lbl is not None:
                    self._el_fetch_lbl.configure(
                        text=msg,
                        text_color=PALETTE["start"] if ok else PALETTE["warn"],
                    )
            self._safe_after(_apply)

        threading.Thread(target=_work, daemon=True).start()


    def _build_diagnostics(self):
        page = ctk.CTkScrollableFrame(self._container, fg_color=PALETTE["page"])
        page.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(page, text="Diagnostics & Secure Bug Report", font=self.f_hero, text_color=PALETTE["text"]).grid(
            row=0, column=0, sticky="w", padx=24, pady=(18, 2)
        )
        ctk.CTkLabel(
            page,
            text="Validated, rate-limited reporting with zero exposed credentials — plus live console telemetry.",
            font=self.f_b, text_color=PALETTE["muted"],
        ).grid(row=1, column=0, sticky="w", padx=24, pady=(0, 10))

        form = self._card(page)
        form.grid(row=2, column=0, sticky="ew", padx=24, pady=6)
        form.grid_columnconfigure(0, weight=1)

        meta_row = ctk.CTkFrame(form, fg_color="transparent")
        meta_row.grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 8))
        ctk.CTkLabel(meta_row, text="Category:", font=self.f_bb, text_color=PALETTE["text"]).pack(side="left", padx=(0, 8))
        self._bug_cat = tk.StringVar(value=VALID_CATEGORIES[0])
        ctk.CTkOptionMenu(
            meta_row, values=list(VALID_CATEGORIES), variable=self._bug_cat, width=180, height=32, font=self.f_s,
            fg_color=PALETTE["card_alt"], button_color=PALETTE["primary"],
            button_hover_color=PALETTE["primary_hover"], text_color=PALETTE["text"],
        ).pack(side="left", padx=(0, 18))

        ctk.CTkLabel(meta_row, text="Severity:", font=self.f_bb, text_color=PALETTE["text"]).pack(side="left", padx=(0, 8))
        self._bug_sev = tk.StringVar(value="Normal")
        ctk.CTkOptionMenu(
            meta_row, values=list(VALID_SEVERITIES), variable=self._bug_sev, width=116, height=32, font=self.f_s,
            fg_color=PALETTE["card_alt"], button_color=PALETTE["neutral"],
            button_hover_color=PALETTE["neutral_hover"], text_color=PALETTE["text"],
        ).pack(side="left")

        ctk.CTkLabel(form, text="What went wrong? (min. 12 characters)", font=self.f_s, text_color=PALETTE["muted"]).grid(
            row=1, column=0, sticky="w", padx=18, pady=(2, 2)
        )
        self._bug_entry = ctk.CTkTextbox(
            form, height=104, font=self.f_b, corner_radius=9,
            fg_color=PALETTE["card_alt"], text_color=PALETTE["text"],
            border_width=1, border_color=PALETTE["border"], wrap="word",
        )
        self._bug_entry.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 8))

        bot_row = ctk.CTkFrame(form, fg_color="transparent")
        bot_row.grid(row=3, column=0, sticky="ew", padx=18, pady=(0, 10))
        bot_row.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(bot_row, text="Contact (optional):", font=self.f_s, text_color=PALETTE["muted"]).grid(row=0, column=0, padx=(0, 8))
        self._bug_contact = ctk.CTkEntry(
            bot_row, height=32, font=self.f_b, corner_radius=8,
            fg_color=PALETTE["card_alt"], border_color=PALETTE["border"], text_color=PALETTE["text"],
            placeholder_text="Discord handle or GitHub username",
        )
        self._bug_contact.grid(row=0, column=1, sticky="ew", padx=(0, 14))

        self._bug_include_diag = tk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            bot_row, text="Attach redacted diagnostic logs", variable=self._bug_include_diag,
            font=self.f_s, text_color=PALETTE["text_soft"], fg_color=PALETTE["primary"],
        ).grid(row=0, column=2, sticky="e")

        actions = ctk.CTkFrame(form, fg_color="transparent")
        actions.grid(row=4, column=0, sticky="ew", padx=18, pady=(0, 14))
        actions.grid_columnconfigure(1, weight=1)

        ctk.CTkButton(
            actions, text="  Submit Report", image=self._icon("flag", 14, IC_WHITE), compound="left",
            font=self.f_bb, height=36, corner_radius=8, fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"], text_color="#ffffff", command=self._send_bug,
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkButton(
            actions, text="Open GitHub Issue", width=138, height=36, corner_radius=8, font=self.f_bb,
            fg_color=PALETTE["primary_soft"], text_color=PALETTE["cyan"],
            hover_color=PALETTE["neutral_hover"], command=self._open_github_issue,
        ).grid(row=0, column=2, padx=4)
        ctk.CTkButton(
            actions, text="Save File", width=90, height=36, corner_radius=8, font=self.f_sb,
            fg_color=PALETTE["neutral"], text_color=PALETTE["text"],
            hover_color=PALETTE["neutral_hover"], command=self._save_bug_report,
        ).grid(row=0, column=3, padx=3)
        ctk.CTkButton(
            actions, text="Copy", width=68, height=36, corner_radius=8, font=self.f_sb,
            fg_color=PALETTE["neutral"], text_color=PALETTE["text"],
            hover_color=PALETTE["neutral_hover"], command=self._copy_bug_report,
        ).grid(row=0, column=4, padx=(3, 0))

        self._bug_status = ctk.CTkLabel(
            actions, text="API keys, tokens, cookies, and usernames are automatically redacted.",
            font=self.f_s, text_color=PALETTE["muted"], wraplength=680, justify="left",
        )
        self._bug_status.grid(row=1, column=0, columnspan=5, sticky="w", pady=(8, 0))

        console = self._card(page)
        console.grid(row=3, column=0, sticky="ew", padx=24, pady=(8, 20))
        console.grid_columnconfigure(0, weight=1)
        ch = ctk.CTkFrame(console, fg_color="transparent")
        ch.grid(row=0, column=0, sticky="ew", padx=18, pady=(12, 6))
        ch.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            ch, text="  Live Diagnostics Console", font=self.f_h, text_color=PALETTE["text"],
            image=self._icon("terminal", 15, IC_CYAN), compound="left",
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkButton(ch, text="Copy", width=64, height=26, corner_radius=7, font=self.f_sb,
                      fg_color=PALETTE["neutral"], text_color=PALETTE["text"],
                      hover_color=PALETTE["neutral_hover"], command=self._copy_debug).grid(row=0, column=1, padx=4)
        ctk.CTkButton(ch, text="Clear", width=64, height=26, corner_radius=7, font=self.f_sb,
                      fg_color=PALETTE["neutral"], text_color=PALETTE["text"],
                      hover_color=PALETTE["neutral_hover"], command=self._clear_debug).grid(row=0, column=2)

        self._debug_box = ctk.CTkTextbox(
            console, height=240, font=self.f_mono, corner_radius=9,
            fg_color=PALETTE["mono_bg"], text_color=PALETTE["mono_fg"], border_width=0, wrap="none",
        )
        self._debug_box.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 14))
        self._debug_box.configure(state="disabled")
        return page


    def _build_about(self):
        page = ctk.CTkScrollableFrame(self._container, fg_color=PALETTE["page"])
        page.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(page, text="About & Software Updates", font=self.f_hero, text_color=PALETTE["text"]).grid(
            row=0, column=0, sticky="w", padx=24, pady=(18, 8)
        )

        hero = self._card(page)
        hero.grid(row=1, column=0, sticky="ew", padx=24, pady=6)
        hero.grid_columnconfigure(1, weight=1)
        ag = agency.active_agency() if agency is not None else {"short": "LSPD", "subtitle": "Local radio dispatch companion for GTA World FiveM."}
        short = ag.get("short", "LSPD")
        logo = icons.get_app_logo(64) if icons is not None else None
        ctk.CTkLabel(hero, text="" if logo else short, image=logo, font=self.f_hero).grid(
            row=0, column=0, rowspan=2, padx=(20, 16), pady=18
        )
        about_head = ctk.CTkFrame(hero, fg_color="transparent")
        about_head.grid(row=0, column=1, sticky="sw", pady=(18, 2))
        ctk.CTkLabel(about_head, text=f"{short} Dispatch Relay  v{APP_VERSION}", font=self.f_title, text_color=PALETTE["text"]).pack(side="left")
        about_badge = agency.agency_badge() if agency is not None else None
        if about_badge:
            self._make_beta_badge(about_head, about_badge).pack(side="left", padx=(8, 0))
        ctk.CTkLabel(
            hero,
            text=f"{ag.get('subtitle', 'Local CAD dispatch companion for GTA World FiveM.')}\n"
                 "Features FiveM live capture, stateful operational Dispatch AI, configurable\n"
                 "station & RD routing, and local radio DSP processing.",
            font=self.f_b, text_color=PALETTE["text_soft"], justify="left", anchor="w",
        ).grid(row=1, column=1, sticky="nw", pady=(0, 18), padx=(0, 20))

        upd = self._card(page)
        upd.grid(row=2, column=0, sticky="ew", padx=24, pady=6)
        upd.grid_columnconfigure(3, weight=1)
        ctk.CTkLabel(
            upd, text="  Software Updates (ETag Cached + Web Fallback)", font=self.f_h, text_color=PALETTE["text"],
            image=self._icon("download", 16, IC_CYAN), compound="left",
        ).grid(row=0, column=0, columnspan=4, sticky="w", padx=20, pady=(16, 4))

        self._upd_status = ctk.CTkLabel(
            upd, text=f"Installed version: v{APP_VERSION}", font=self.f_b, text_color=PALETTE["muted"], anchor="w"
        )
        self._upd_status.grid(row=1, column=0, columnspan=4, sticky="w", padx=20)
        self._upd_bar = ctk.CTkProgressBar(upd, height=8, corner_radius=4, progress_color=PALETTE["primary"])
        self._upd_bar.set(0)
        self._upd_bar.grid(row=2, column=0, columnspan=4, sticky="ew", padx=20, pady=(8, 0))
        self._upd_bar.grid_remove()

        self._upd_btn = ctk.CTkButton(
            upd, text="  Check for Updates", height=36, width=174, corner_radius=8, font=self.f_bb,
            fg_color=PALETTE["primary"], hover_color=PALETTE["primary_hover"], text_color="#ffffff",
            image=self._icon("reload", 14, IC_WHITE), compound="left",
            command=lambda: self._check_updates(manual=True, popup=False),
        )
        self._upd_btn.grid(row=3, column=0, sticky="w", padx=(20, 8), pady=(12, 16))

        self._upd_install = ctk.CTkButton(
            upd, text="  Update & Restart", height=36, width=180, corner_radius=8, font=self.f_bb,
            fg_color=PALETTE["start"], hover_color=PALETTE["start_hover"], text_color="#ffffff",
            image=self._icon("save", 14, IC_WHITE), compound="left", command=self._do_install_update,
        )
        self._upd_install.grid(row=3, column=1, sticky="w", padx=(0, 8), pady=(12, 16))
        self._upd_install.grid_remove()

        ctk.CTkButton(
            upd, text="Open Releases Page", height=36, width=152, corner_radius=8, font=self.f_sb,
            fg_color=PALETTE["neutral"], text_color=PALETTE["text"], hover_color=PALETTE["neutral_hover"],
            command=lambda: webbrowser.open("https://github.com/coopik/GTAW-Dispatch-Relay/releases"),
        ).grid(row=3, column=2, sticky="w", pady=(12, 16))

        try:
            if (
                _get(self.relay.cfg, ["updates", "enabled"], True)
                and _get(self.relay.cfg, ["updates", "check_on_start"], True)
                and not getattr(self, "_upd_started", False)
            ):
                self._upd_started = True
                self.after(2200, lambda: self._check_updates(manual=False, popup=True))
        except Exception:
            pass
        return page


    def _tick(self):
        if self._closing:
            return
        st = self.relay.stats()
        running = st["running"]
        playing = st["playing"]
        pending = st["queue"]
        speaking = playing or (running and pending > 0)

        if speaking:
            color, txt, sub = PALETTE["speak"], "ON AIR — SPEAKING", "Transmitting dispatch audio"
        elif running:
            if st["capture_attached"]:
                color, txt, sub = PALETTE["live"], "LISTENING (LIVE FIVEM)", f"Connected directly to FiveM ({st['capture_lines']} lines)"
            else:
                color, txt, sub = PALETTE["live"], "LISTENING", "Watching chat log for 911 & radio traffic"
        else:
            color, txt, sub = PALETTE["idle"], "IDLE", "Press Start Relay to monitor GTA World chat"

        try:
            self._side_status.configure(
                text=f"\u25cf  {'Speaking' if speaking else ('Listening' if running else 'Idle')}",
                text_color=color,
            )
            callsigns = _get(self.relay.cfg, ["location", "callsigns"], []) or []
            cs_label = ", ".join(callsigns[:2]) if callsigns else "All units"
            self._side_unit.configure(text=f"Callsign: {cs_label}")
            self._side_queue.configure(text=f"Queue: {pending}  |  Local only")
        except Exception:
            pass

        if self._current_page == "home":
            try:
                self._hero_banner.set_status(running, speaking)
                div_lbl = divisions.manager().active_label() if divisions is not None else "All Divisions"
                tts_p = str(_get(self.relay.cfg, ["tts", "provider"], "edge")).capitalize()
                self._home_patrol_pill.configure(text=f"  Patrol: {div_lbl}  •  Voice: {tts_p}  ")
            except Exception:
                pass
        elif self._current_page == "command":
            try:
                self._status_beacon.configure(fg_color=color)
                self._status_text.configure(text=txt)
                self._status_sub.configure(text=sub)
                if st["capture_attached"]:
                    self._capture_badge.configure(text="  FIVEM LIVE  ", fg_color=PALETTE["start_soft"], text_color=PALETTE["start"])
                elif running:
                    self._capture_badge.configure(text="  LOG WATCHER  ", fg_color=PALETTE["primary_soft"], text_color=PALETTE["cyan"])
                else:
                    self._capture_badge.configure(text="  STANDBY  ", fg_color=PALETTE["card"], text_color=PALETTE["muted"])

                self._kpi_broadcast[0].configure(text=str(st["broadcast"]))
                self._kpi_priority[0].configure(text=str(st["priority"]))
                self._kpi_filtered[0].configure(text=str(st["suppressed"]))
                div_lbl = divisions.manager().active_label() if divisions is not None else "All Patrol Areas"
                short_div = "All"
                if "South Central" in div_lbl:
                    short_div = "South C."
                elif "West Valley" in div_lbl:
                    short_div = "West V."
                elif "Vinewood" in div_lbl:
                    short_div = "Vinewood"
                elif "Supervisor" in div_lbl or "Watch" in div_lbl:
                    short_div = "Supv."
                elif div_lbl and not div_lbl.lower().startswith("all "):
                    short_div = div_lbl.split("(")[0].strip()[:10]
                self._kpi_units[0].configure(text=short_div)
                units = st["units"]
                if units:
                    latest = max(units.values(), key=lambda u: u.get("updated", 0))
                    loc_bit = f" @ {latest['location']}" if latest.get("location") else ""
                    self._kpi_units[1].configure(text=f"{latest['callsign']}: {latest['status']}{loc_bit}"[:36])
                else:
                    self._kpi_units[1].configure(text=div_lbl[:36])
            except Exception:
                pass
            self._render_recent()
            self._render_drawer(force=False)
        elif self._current_page == "bugs":
            self._render_debug(force=False)

        self.after(650, self._tick)

    def _render_recent(self):
        items = list(self.relay.recent)
        sig = (
            len(items),
            items[0]["time"] if items else None,
            items[0]["dispatch"] if items else None,
            self._theme_mode,
        )
        if sig == self._recent_sig:
            return
        self._recent_sig = sig

        for child in self._recent_frame.winfo_children():
            child.destroy()

        if not items:
            ctk.CTkLabel(
                self._recent_frame,
                text="No dispatch traffic yet. Press Start Relay or use Quick Simulate above.",
                font=self.f_b, text_color=PALETTE["muted"],
            ).grid(row=0, column=0, sticky="w", padx=16, pady=16)
            return

        for idx, item in enumerate(items[:25]):
            disp = item.get("dispatch") or ""
            skipped = bool(item.get("skipped")) or disp.startswith("(skipped")
            is_prio = bool(item.get("priority"))
            ftype = str(item.get("type") or "call").lower()
            is_update = bool(item.get("is_update"))
            div_name = item.get("division") or ""
            rd_code = item.get("rd") or ""

            if skipped:
                stripe, badge_txt, badge_bg, badge_fg = PALETTE["suppressed"], "SKIPPED", PALETTE["card"], PALETTE["muted"]
            elif is_prio:
                stripe = PALETTE["priority"]
                badge_txt = "UPDATE • CODE 3" if is_update else "CODE 3"
                badge_bg, badge_fg = PALETTE["stop_soft"], PALETTE["priority"]
            elif ftype == "alarm":
                stripe, badge_txt, badge_bg, badge_fg = PALETTE["accent"], "ALARM", PALETTE["card"], PALETTE["accent"]
            elif ftype == "status_check":
                stripe, badge_txt, badge_bg, badge_fg = PALETTE["warn"], "STATUS CHECK", PALETTE["card"], PALETTE["warn"]
            elif ftype in ("code6", "code7", "clear", "cad", "opg", "eow", "out_status"):
                stripe, badge_txt, badge_bg, badge_fg = PALETTE["ok"], ftype.upper(), PALETTE["start_soft"], PALETTE["ok"]
            elif ftype == "responding":
                stripe, badge_txt, badge_bg, badge_fg = PALETTE["ok"], "RESPONDING", PALETTE["start_soft"], PALETTE["ok"]
            elif ftype == "channel_request":
                stripe, badge_txt, badge_bg, badge_fg = PALETTE["cyan"], "CHANNEL", PALETTE["primary_soft"], PALETTE["cyan"]
            elif ftype == "mdc":
                stripe, badge_txt, badge_bg, badge_fg = PALETTE["cyan"], "MDC", PALETTE["primary_soft"], PALETTE["cyan"]
            else:
                stripe = PALETTE["routine"]
                is_sd = (agency.active_agency_id() == "lssd") if agency is not None else False
                routine_lbl = "ROUTINE" if is_sd else "CODE 2"
                badge_txt = f"UPDATE • {routine_lbl}" if is_update else routine_lbl
                badge_bg, badge_fg = PALETTE["primary_soft"], PALETTE["routine"]

            card = self._card(self._recent_frame, alt=True, radius=9)
            card.grid(row=idx, column=0, sticky="ew", padx=8, pady=4)
            card.grid_columnconfigure(1, weight=1)

            ctk.CTkFrame(card, width=4, height=36, corner_radius=2, fg_color=stripe).grid(
                row=0, column=0, rowspan=2, sticky="ns", padx=(8, 10), pady=8
            )

            meta = ctk.CTkFrame(card, fg_color="transparent")
            meta.grid(row=0, column=1, sticky="ew", padx=(0, 10), pady=(7, 2))
            meta.grid_columnconfigure(3, weight=1)

            ctk.CTkLabel(
                meta, text=f" {badge_txt} ", font=self.f_sb,
                fg_color=badge_bg, text_color=badge_fg, corner_radius=5, height=19,
            ).grid(row=0, column=0, padx=(0, 6))

            if div_name or rd_code:
                geo_tag = " • ".join(p for p in (div_name.upper() if div_name else "", f"RD {rd_code}" if rd_code else "") if p)
                ctk.CTkLabel(
                    meta, text=f" {geo_tag} ", font=self.f_sb,
                    fg_color=PALETTE["card"], text_color=PALETTE["cyan"], corner_radius=5, height=19,
                ).grid(row=0, column=1, padx=(0, 6))

            ctk.CTkLabel(meta, text=item.get("time", ""), font=self.f_mono, text_color=PALETTE["muted"]).grid(
                row=0, column=2, padx=(0, 8)
            )
            ctk.CTkLabel(meta, text=item.get("raw", ""), font=self.f_s, text_color=PALETTE["muted"], anchor="w").grid(
                row=0, column=3, sticky="ew"
            )

            if disp and not skipped:
                ctk.CTkButton(
                    meta, text="Replay", width=56, height=20, corner_radius=5, font=self.f_sb,
                    fg_color=PALETTE["neutral"], text_color=PALETTE["text"], hover_color=PALETTE["neutral_hover"],
                    command=lambda d=disp, p=is_prio: threading.Thread(
                        target=lambda: self.relay.replay_dispatch(d, priority=p), daemon=True
                    ).start(),
                ).grid(row=0, column=4, sticky="e", padx=(6, 0))

            if disp:
                ctk.CTkLabel(
                    card, text=disp, font=self.f_s if skipped else self.f_b,
                    text_color=PALETTE["muted"] if skipped else PALETTE["text"],
                    anchor="w", justify="left", wraplength=740,
                ).grid(row=1, column=1, sticky="ew", padx=(0, 14), pady=(0, 8))


    def _on_sim_preset_pick(self, name: str):
        for n, sample in SIMULATOR_SAMPLES:
            if n == name:
                self._sim_entry.delete(0, "end")
                self._sim_entry.insert(0, sample.replace("\n", " | "))
                return

    def _do_simulate(self):
        raw = self._sim_entry.get().strip()
        if not raw:
            return
        picked = self._sim_choice.get()
        for n, sample in SIMULATOR_SAMPLES:
            if n == picked and raw == sample.replace("\n", " | "):
                raw = sample
                break
        threading.Thread(target=lambda: self.relay.simulate_line(raw, speak=True), daemon=True).start()

    def _select_drawer_tab(self, key: str):
        self._active_drawer_tab = key
        for k, btn in self._drawer_tabs.items():
            active = k == key
            btn.configure(
                fg_color=PALETTE["primary"] if active else PALETTE["card_alt"],
                text_color="#ffffff" if active else PALETTE["text_soft"],
                hover_color=PALETTE["primary_hover"] if active else PALETTE["neutral_hover"],
            )
        self._log_box.grid_remove()
        self._preview_box.grid_remove()
        self._credits_panel.grid_remove()
        if key == "log":
            self._log_box.grid(row=0, column=0, sticky="ew")
            self._drawer_action.configure(text="Clear Log")
        elif key == "chat":
            self._preview_box.grid(row=0, column=0, sticky="ew")
            self._drawer_action.configure(text="Clear Chat")
        else:
            self._credits_panel.grid(row=0, column=0, sticky="ew")
            self._drawer_action.configure(text="Refresh")
        self._render_drawer(force=True)

    def _drawer_action_click(self):
        if self._active_drawer_tab == "log":
            self._log_lines.clear()
            self._log_rendered_count = 0
            self._log_version += 1
            self._render_log(force=True)
        elif self._active_drawer_tab == "chat":
            self._do_clear_chat()
        else:
            self._refresh_credits()

    def _render_drawer(self, force: bool = False):
        if self._active_drawer_tab == "log":
            self._render_log(force=force)
        elif self._active_drawer_tab == "chat":
            self._render_preview(force=force)

    def _render_log(self, force: bool = False):
        if not force and self._log_version == getattr(self, "_last_log_ver", -1):
            return
        self._last_log_ver = self._log_version
        lines = list(self._log_lines)
        try:
            self._log_box.configure(state="normal")
            if force or self._log_rendered_count > len(lines) or self._log_rendered_count == 0:
                self._log_box.delete("1.0", "end")
                if lines:
                    self._log_box.insert("end", "\n".join(lines) + "\n")
                self._log_rendered_count = len(lines)
            else:
                chunk = lines[self._log_rendered_count:]
                if chunk:
                    self._log_box.insert("end", "\n".join(chunk) + "\n")
                    self._log_rendered_count = len(lines)
            self._log_box.see("end")
            self._log_box.configure(state="disabled")
        except Exception:
            pass

    def _render_preview(self, force: bool = False):
        try:
            lines = list(getattr(self.relay, "input_preview", []))
        except Exception:
            lines = []
        sig = (len(lines), lines[-1] if lines else None)
        if not force and sig == self._preview_sig:
            return
        self._preview_sig = sig
        body = "\n".join(lines) if lines else "No chat lines received yet. Press Start Relay to watch live GTA World chat."
        try:
            self._preview_box.configure(state="normal")
            self._preview_box.delete("1.0", "end")
            self._preview_box.insert("end", body)
            self._preview_box.see("end")
            self._preview_box.configure(state="disabled")
        except Exception:
            pass

    def _build_credits_panel(self, parent):
        panel = ctk.CTkFrame(parent, fg_color=PALETTE["card_alt"], corner_radius=8)
        panel.grid_columnconfigure(0, weight=1)
        self._el_line = ctk.CTkLabel(panel, text="Voice: checking...", font=self.f_bb, text_color=PALETTE["text"], anchor="w")
        self._el_line.grid(row=0, column=0, sticky="w", padx=14, pady=(10, 4))
        self._el_bar = ctk.CTkProgressBar(panel, height=7, corner_radius=4, progress_color=PALETTE["primary"])
        self._el_bar.set(0)
        self._el_bar.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 4))
        self._el_sub = ctk.CTkLabel(panel, text="", font=self.f_s, text_color=PALETTE["muted"], anchor="w")
        self._el_sub.grid(row=2, column=0, sticky="w", padx=14, pady=(0, 4))
        self._llm_line = ctk.CTkLabel(panel, text="Dispatch AI: checking...", font=self.f_bb, text_color=PALETTE["text"], anchor="w")
        self._llm_line.grid(row=3, column=0, sticky="w", padx=14, pady=(2, 10))
        self.after(1600, self._refresh_credits)
        return panel

    def _refresh_credits(self):
        threading.Thread(target=self._credits_worker, daemon=True).start()

    def _credits_worker(self):
        cfg = self.relay.cfg
        el = {"ok": False, "error": "using free Edge voice"}
        llm = {"ok": False, "error": "offline generator"}
        if usage is not None:
            try:
                prov = str(_get(cfg, ["tts", "provider"], "")).lower()
                if prov == "elevenlabs":
                    el = usage.elevenlabs_credits(_get(cfg, ["tts", "elevenlabs", "api_key"], "") or "")
            except Exception as exc:
                el = {"ok": False, "error": str(exc)}
            try:
                if _get(cfg, ["llm", "enabled"], False) and _get(cfg, ["llm", "api_key"], ""):
                    llm = usage.openai_credits(_get(cfg, ["llm", "base_url"], "") or "", _get(cfg, ["llm", "api_key"], "") or "")
            except Exception as exc:
                llm = {"ok": False, "error": str(exc)}
        self._safe_after(lambda: self._apply_credits(el, llm))

    def _apply_credits(self, el, llm):
        try:
            if el.get("ok"):
                used = float(el.get("used", 0) or 0)
                limit = float(el.get("limit", 0) or 0)
                rem = max(0.0, limit - used) if el.get("remaining") is None else float(el["remaining"])
                self._el_line.configure(text=f"ElevenLabs: {int(rem):,} characters remaining")
                self._el_bar.set(max(0.0, min(1.0, 1.0 - (used / limit if limit else 0.0))))
                self._el_sub.configure(text=f"{int(used):,} / {int(limit):,} used")
            else:
                self._el_line.configure(text=f"Voice credits: {el.get('error', 'free')}")
                self._el_bar.set(0)
                self._el_sub.configure(text="")
            if llm.get("ok"):
                self._llm_line.configure(text=f"Dispatch AI: {llm.get('remaining')} {llm.get('unit', '')} remaining")
            else:
                self._llm_line.configure(
                    text="Dispatch AI: connected" if _get(self.relay.cfg, ["llm", "api_key"], "") else "Dispatch AI: built-in offline LSPD generator (free)"
                )
        except Exception:
            pass

    def _audio_device_options(self):
        try:
            from modules.player import list_output_devices
            return list_output_devices()
        except Exception:
            return [(None, "System default")]

    def _monitor_options(self):
        opts = [(0, "Default (primary display)")]
        try:
            from modules import displays
            for m in displays.list_monitors():
                idx = int(m["index"])
                opts.append((idx, f"Monitor {idx}  -  {int(m['width'])}x{int(m['height'])}"))
        except Exception:
            pass
        return opts

    def _apply_open_monitor(self, force=False):
        try:
            idx = int(_get(self.relay.cfg, ["ui", "open_monitor"], 0) or 0)
        except Exception:
            idx = 0
        if not force and idx == self._last_open_monitor:
            return
        self._last_open_monitor = idx
        if idx <= 0:
            return
        try:
            from modules import displays
            mons = displays.list_monitors()
            if idx <= len(mons):
                mon = mons[idx - 1]
                self.update_idletasks()
                w = self.winfo_width() or 1180
                h = self.winfo_height() or 760
                x = int(mon["left"]) + max(0, (int(mon["width"]) - w) // 2)
                y = int(mon["top"]) + max(0, (int(mon["height"]) - h) // 3)
                self.geometry(f"{w}x{h}+{x}+{y}")
        except Exception:
            pass

    @staticmethod
    def _coerce(text, kind):
        text = text.strip()
        if kind == "int":
            return int(float(text)) if text != "" else None
        if kind == "float":
            return float(text) if text != "" else None
        return text

    def _save_settings(self):
        self._commit_visible_to_staged()
        self.relay.cfg.clear()
        self.relay.cfg.update(copy.deepcopy(self._staged_cfg))
        try:
            self.save_config(self.relay.cfg, self.relay.config_path)
            self.relay.apply_config()
        except Exception as exc:
            self._flash_hint(f"Save failed: {exc}", ok=False)
            return
        new_theme = str(_get(self.relay.cfg, ["ui", "theme"], "dark")).lower()
        if new_theme in ("dark", "light") and new_theme != self._theme_mode:
            self._theme_mode = new_theme
            ctk.set_appearance_mode(new_theme)
        try:
            self._rebuild_division_map()
            if hasattr(self, "_quick_div_menu") and self._quick_div_menu is not None:
                self._quick_div_menu.configure(values=list(self._div_label_to_key.keys()))
            self._quick_div_var.set(self._quick_div_label())
            self._quick_filter_var.set(self._quick_filter_label())
        except Exception:
            pass
        self._staged_cfg = copy.deepcopy(self.relay.cfg)
        self._apply_live_wallpaper(_get(self.relay.cfg, ["ui", "wallpaper"], "auto"))
        self._upd_obj = None
        self._settings_dirty = False
        self._flash_hint("Saved & applied live \u2713", ok=True)
        self._refresh_target()
        self._apply_open_monitor()
        self._refresh_readiness_checklist()
        self._refresh_credits()

    def _reload_settings(self):
        self._staged_cfg = copy.deepcopy(self.relay.cfg)
        self._staged_cfg = copy.deepcopy(self.relay.cfg)
        self._apply_live_wallpaper(_get(self.relay.cfg, ["ui", "wallpaper"], "auto"))
        self._settings_dirty = False
        self._rebuild_settings_cache()
        self._flash_hint("Reloaded saved settings", ok=True)

    def _apply_live_wallpaper(self, choice: str | None):
        try:
            if hasattr(self, "_hero_banner") and self._hero_banner is not None:
                self._hero_banner.set_wallpaper_selection(choice or "auto")
        except Exception:
            pass

    def _flash_hint(self, msg, ok=True):
        try:
            self._save_hint.configure(text=msg, text_color=PALETTE["start"] if ok else PALETTE["stop"])
            self.after(2800, lambda: self._save_hint.configure(text="") if not self._settings_dirty else None)
        except Exception:
            pass

    def _record_hotkey(self, var, btn):
        old_txt = btn.cget("text")
        btn.configure(text="Press key...", fg_color=PALETTE["speak"])

        def _finish(event):
            key = _normalize_key(getattr(event, "keysym", ""))
            if key:
                var.set(key)
            try:
                self.unbind("<Key>", handler)
            except Exception:
                pass
            btn.configure(text=old_txt, fg_color=PALETTE["primary"])

        handler = self.bind("<Key>", _finish, add="+")

    def _presets_dir(self):
        d = os.path.join(os.path.dirname(os.path.abspath(self.relay.config_path)), "presets")
        try:
            os.makedirs(d, exist_ok=True)
        except Exception:
            pass
        return d

    def _list_presets(self):
        try:
            return sorted(f[:-5] for f in os.listdir(self._presets_dir()) if f.endswith(".yaml"))
        except Exception:
            return []

    def _refresh_preset_menu(self):
        names = self._list_presets() or ["(none)"]
        try:
            self._preset_menu.configure(values=names)
            if self._preset_var.get() not in names:
                self._preset_var.set(names[0])
        except Exception:
            pass

    def _save_preset_as(self):
        if yaml is None:
            return
        try:
            name = ctk.CTkInputDialog(text="Name this preset:", title="Save preset").get_input()
        except Exception:
            name = None
        if not name:
            return
        name = "".join(c for c in name if c.isalnum() or c in " -_").strip()
        if not name:
            return
        self._commit_visible_to_staged()
        try:
            with open(os.path.join(self._presets_dir(), name + ".yaml"), "w", encoding="utf-8") as f:
                yaml.safe_dump(self._staged_cfg, f, sort_keys=False, allow_unicode=True)
        except Exception as exc:
            self._flash_hint(f"Save failed: {exc}", ok=False)
            return
        self._refresh_preset_menu()
        self._preset_var.set(name)
        self._flash_hint(f"Preset '{name}' saved")

    def _load_preset(self):
        if yaml is None:
            return
        name = self._preset_var.get()
        if not name or name == "(none)":
            return
        path = os.path.join(self._presets_dir(), name + ".yaml")
        if not os.path.exists(path):
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
        except Exception as exc:
            self._flash_hint(f"Load failed: {exc}", ok=False)
            return
        self.relay.cfg.clear()
        self.relay.cfg.update(data)
        if agency is not None:
            agency.ensure_agency_profiles(self.relay.cfg)
        try:
            self.save_config(self.relay.cfg, self.relay.config_path)
            self.relay.apply_config()
        except Exception:
            pass
        self._staged_cfg = copy.deepcopy(self.relay.cfg)
        preset_aid = str(_get(self.relay.cfg, ["agency", "active"], "lspd")).lower().strip()
        if agency is not None and preset_aid in ("lspd", "lssd") and preset_aid != agency.active_agency_id():
            self._switch_agency_live(preset_aid)
        else:
            self._apply_live_wallpaper(_get(self.relay.cfg, ["ui", "wallpaper"], "auto"))
            self._settings_dirty = False
            self._rebuild_settings_cache()
        self._flash_hint(f"Preset '{name}' loaded")

    def _delete_preset(self):
        name = self._preset_var.get()
        if not name or name == "(none)":
            return
        try:
            os.remove(os.path.join(self._presets_dir(), name + ".yaml"))
        except Exception:
            pass
        self._refresh_preset_menu()
        self._flash_hint(f"Preset '{name}' deleted")

    def _input_status_text(self):
        try:
            return self.relay.input_status_text()
        except Exception:
            return "Chat input unavailable"

    def _refresh_target(self):
        text = self._input_status_text()
        for attr in ("_target_lbl", "_input_status_lbl"):
            lbl = getattr(self, attr, None)
            if lbl is not None:
                try:
                    lbl.configure(text=text)
                except Exception:
                    pass

    def _do_start(self):
        self.relay.start()
        self.after(250, self._refresh_target)

    def _do_test(self):
        threading.Thread(target=self.relay.speak_test, daemon=True).start()

    def _do_detect(self):
        def _work():
            try:
                self.relay.detect_chat_log()
                self._staged_cfg = copy.deepcopy(self.relay.cfg)
            except Exception as exc:
                self.relay._log(f"Detect failed: {exc}")
            self._safe_after(self._refresh_target)

        threading.Thread(target=_work, daemon=True).start()

    def _do_browse(self):
        from tkinter import filedialog
        initial = ""
        try:
            cur = self.relay.chat_log_path()
            initial = os.path.dirname(cur) if cur else ""
        except Exception:
            pass
        path = filedialog.askopenfilename(
            parent=self, title="Select chat log file", initialdir=initial or None,
            filetypes=[("Chat logs", "*.txt *.log"), ("RAGE MP storage", ".storage"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            self.relay.set_chat_log_path(path)
            _set(self._staged_cfg, ["input_source", "path"], path)
        except Exception as exc:
            self.relay._log(f"Could not set chat log path: {exc}")
        self._rebuild_settings_cache()
        self._refresh_target()

    def _do_browse_file(self, entry, field):
        from tkinter import filedialog
        cur = entry.get().strip()
        path = filedialog.askopenfilename(
            parent=self, title="Select " + str(field.get("label", "file")).lower(),
            initialdir=os.path.dirname(cur) if cur else None,
            filetypes=field.get("filetypes") or [("All files", "*.*")],
        )
        if path:
            entry.delete(0, "end")
            entry.insert(0, path)

    def _clear_recent(self):
        try:
            self.relay.recent.clear()
        except Exception:
            pass
        self._recent_sig = None
        self._render_recent()

    def _do_clear_chat(self):
        try:
            self.relay.clear_chat_log()
        except Exception:
            pass
        self._preview_sig = None
        self._render_preview(force=True)

    def _mdc_status_text(self):
        try:
            return self.relay.mdc_status_text()
        except Exception:
            return "Unavailable"

    def _refresh_mdc_label(self):
        lbl = getattr(self, "_mdc_status_lbl", None)
        if lbl is not None:
            try:
                lbl.configure(text=self._mdc_status_text())
            except Exception:
                pass

    def _do_mdc_login(self):
        lbl = getattr(self, "_mdc_status_lbl", None)
        if lbl is not None:
            try:
                lbl.configure(text="Opening browser — log in, then close the window...")
            except Exception:
                pass

        def _worker():
            try:
                ok, msg = self.relay.mdc_login()
            except Exception as e:
                ok, msg = False, str(e)
            self._safe_after(lambda: (self._refresh_mdc_label(), self._flash_hint("MDC: " + (msg or ("Logged in" if ok else "Failed")), ok=ok)))

        threading.Thread(target=_worker, daemon=True).start()

    def _do_mdc_logout(self):
        try:
            ok, msg = self.relay.mdc_logout()
        except Exception as e:
            ok, msg = False, str(e)
        self._refresh_mdc_label()
        self._flash_hint("MDC: " + (msg or ("Logged out" if ok else "Nothing to clear")), ok=ok)

    def _do_mdc_toggle(self):
        from tkinter import messagebox
        cfg = self._staged_cfg.setdefault("mdc_lookup", {})
        turning_on = not bool(cfg.get("enabled"))
        if turning_on:
            if not messagebox.askyesno(
                "Enable MDC lookups — use at your own risk",
                "USE AT YOUR OWN RISK.\n\nMDC lookups read GTA World's Web MDC using your own "
                "browser session (read-only). Enable MDC lookups?",
                icon="warning", parent=self,
            ):
                return
        cfg["enabled"] = turning_on
        self.relay.cfg.setdefault("mdc_lookup", {})["enabled"] = turning_on
        try:
            self.save_config(self.relay.cfg, self.relay.config_path)
            self.relay.apply_config()
        except Exception:
            pass
        self._rebuild_settings_cache()

    def _collect_diagnostics(self) -> str:
        if not self._bug_include_diag.get():
            return ""
        lines = [
            f"Version: v{APP_VERSION} | OS: {platform.platform()} | Python: {platform.python_version()}",
            f"Voice: {_get(self.relay.cfg, ['tts', 'provider'], '?')} | Running: {self.relay.is_running()}",
            f"Division: {divisions.manager().active_label() if divisions is not None else 'n/a'}",
            "--- Recent Log ---",
        ] + list(self._log_lines)[-40:]
        return "\n".join(lines)

    def _send_bug(self):
        msg = self._bug_entry.get("1.0", "end").strip()
        contact = self._bug_contact.get().strip()
        cat = self._bug_cat.get()
        sev = self._bug_sev.get()
        diag = self._collect_diagnostics()
        self._bug_status.configure(text="Submitting validated report...", text_color=PALETTE["cyan"])

        def _work():
            ok, info = self.relay.report_bug(msg, contact=contact, category=cat, severity=sev, diagnostics=diag)
            def _done():
                self._bug_status.configure(text=info, text_color=PALETTE["start"] if ok else PALETTE["stop"])
                if ok:
                    self._bug_entry.delete("1.0", "end")
            self._safe_after(_done)

        threading.Thread(target=_work, daemon=True).start()

    def _open_github_issue(self):
        msg = self._bug_entry.get("1.0", "end").strip()
        contact = self._bug_contact.get().strip()
        cat = self._bug_cat.get()
        sev = self._bug_sev.get()
        diag = self._collect_diagnostics()
        url = self.relay.reporter.github_issue_url(
            msg, category=cat, severity=sev, contact=contact, diagnostics=diag
        )
        webbrowser.open(url)
        self._bug_status.configure(
            text="Opened pre-filled GitHub Issue in your browser (all secrets redacted).",
            text_color=PALETTE["start"],
        )

    def _bug_report_text(self):
        from modules.reporter import redact
        msg = redact(self._bug_entry.get("1.0", "end").strip())
        contact = redact(self._bug_contact.get().strip())
        head = [
            f"911 Dispatch Relay v{APP_VERSION} — {self._bug_cat.get()} ({self._bug_sev.get()})",
            f"When: {datetime.now().isoformat(timespec='seconds')}",
            f"OS: {platform.platform()}  Python: {platform.python_version()}",
            f"Contact: {contact or '(none given)'}",
            "",
            "Description:",
            msg or "(nothing written)",
        ]
        diag = self._collect_diagnostics()
        if diag:
            head.extend(["", "Diagnostics (Redacted):", redact(diag)])
        return "\n".join(head)

    def _save_bug_report(self):
        try:
            base = app_paths.user_data_dir() if app_paths is not None else os.path.expanduser("~")
            folder = os.path.join(base, "bug_reports")
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, "bug-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".txt")
            with io.open(path, "w", encoding="utf-8") as fh:
                fh.write(self._bug_report_text())
            self._bug_status.configure(text=f"Saved redacted report to {path}", text_color=PALETTE["start"])
        except Exception as exc:
            self._bug_status.configure(text=f"Could not save: {exc}", text_color=PALETTE["stop"])

    def _copy_bug_report(self):
        try:
            self.clipboard_clear()
            self.clipboard_append(self._bug_report_text())
            self._bug_status.configure(text="Redacted report copied to clipboard.", text_color=PALETTE["start"])
        except Exception as exc:
            self._bug_status.configure(text=f"Could not copy: {exc}", text_color=PALETTE["stop"])

    def _clear_debug(self):
        self._log_lines.clear()
        self._log_rendered_count = 0
        self._log_version += 1
        self._render_debug(force=True)

    def _copy_debug(self):
        try:
            self.clipboard_clear()
            self.clipboard_append("\n".join(self._log_lines))
        except Exception:
            pass

    def _render_debug(self, force: bool = False):
        box = getattr(self, "_debug_box", None)
        if box is None:
            return
        debug_on = bool(_get(self.relay.cfg, ["ui", "debug"], False))
        sig = (self._log_version, debug_on)
        if not force and sig == self._last_debug_sig:
            return
        self._last_debug_sig = sig
        lines = list(self._log_lines)
        if not debug_on:
            lines = [
                ln for ln in lines
                if any(h in ln.lower() for h in ("error", "failed", "exception", "traceback", "warn", "could not", "unavailable"))
            ]
        text = "\n".join(lines) if lines else ("Waiting for activity..." if debug_on else "No errors or warnings logged.")
        try:
            box.configure(state="normal")
            box.delete("1.0", "end")
            box.insert("end", text)
            box.see("end")
            box.configure(state="disabled")
        except Exception:
            pass


    def _updater(self):
        try:
            from modules.updater import Updater
            return Updater(self.relay.cfg, APP_VERSION)
        except Exception:
            return None

    def _upd_say(self, text: str, tone: str = "muted"):
        col = PALETTE.get(tone, PALETTE["muted"])
        for attr in ("_upd_status", "_home_upd_status"):
            lbl = getattr(self, attr, None)
            if lbl is not None:
                try:
                    lbl.configure(text=text, text_color=col)
                except Exception:
                    pass

    def _check_updates(self, manual: bool = True, popup: bool = False):
        up = self._updater()
        if up is None or not up.configured():
            self._upd_say("Update checks are disabled in Settings.", "muted")
            return
        if self._upd_busy:
            return
        self._upd_busy = True
        for attr in ("_upd_btn", "_home_upd_btn"):
            btn = getattr(self, attr, None)
            if btn is not None:
                try:
                    btn.configure(state="disabled", text="  Checking...")
                except Exception:
                    pass
        self._upd_say("Checking GitHub for updates...", "cyan")
        threading.Thread(target=self._upd_check_worker, args=(up, manual, popup), daemon=True).start()

    def _upd_check_worker(self, up, manual: bool, popup: bool = False):
        try:
            found, info, msg = up.check(force=bool(manual))
        except Exception as exc:
            found, info, msg = False, None, f"Update check failed: {exc}"
        self._safe_after(lambda: self._upd_apply_check(found, info, msg, manual, popup))

    def _upd_apply_check(self, found, info, msg, manual, popup=False):
        self._upd_busy = False
        for attr in ("_upd_btn", "_home_upd_btn"):
            btn = getattr(self, attr, None)
            if btn is not None:
                try:
                    btn.configure(state="normal", text="  Check for Updates")
                except Exception:
                    pass
        self._upd_found = info if found else None
        if found and info:
            self._upd_say(msg, "cyan")
            try:
                self._upd_install.configure(text=f"  Update to {info.version}")
                self._upd_install.grid()
                self._home_upd_install.configure(text=f"Install {info.version}")
                self._home_upd_install.pack(side="left", padx=(8, 0))
            except Exception:
                pass
            if popup:
                self._show_update_popup(info)
        else:
            try:
                self._upd_install.grid_remove()
                self._home_upd_install.pack_forget()
            except Exception:
                pass
            tone = "ok" if "up to date" in msg.lower() else "warn"
            self._upd_say(msg, tone)

    def _show_update_popup(self, info):
        if getattr(self, "_upd_popup", None) is not None:
            return
        win = ctk.CTkToplevel(self)
        self._upd_popup = win
        win.title(f"Update available — {info.version}")
        win.geometry("500x360")
        win.configure(fg_color=PALETTE["page"])
        win.grid_columnconfigure(0, weight=1)
        win.grid_rowconfigure(2, weight=1)
        ctk.CTkLabel(win, text=f"Version {info.version} is available", font=self.f_title, text_color=PALETTE["text"]).grid(
            row=0, column=0, sticky="w", padx=22, pady=(20, 2)
        )
        ctk.CTkLabel(win, text=f"Currently running v{APP_VERSION}", font=self.f_s, text_color=PALETTE["muted"]).grid(
            row=1, column=0, sticky="w", padx=22, pady=(0, 10)
        )
        box = ctk.CTkTextbox(win, font=self.f_b, wrap="word", corner_radius=9, fg_color=PALETTE["card"], text_color=PALETTE["text"])
        box.grid(row=2, column=0, sticky="nsew", padx=22)
        box.insert("1.0", (info.notes or "").strip() or "No release notes provided.")
        box.configure(state="disabled")
        row = ctk.CTkFrame(win, fg_color="transparent")
        row.grid(row=3, column=0, sticky="ew", padx=22, pady=16)

        def _close():
            try:
                win.destroy()
            except Exception:
                pass
            self._upd_popup = None

        def _go():
            self._upd_found = info
            _close()
            self._show("about")
            self._do_install_update()

        ctk.CTkButton(row, text="Update & Restart", width=156, height=34, corner_radius=8, font=self.f_bb,
                      fg_color=PALETTE["primary"], hover_color=PALETTE["primary_hover"], text_color="#ffffff", command=_go).pack(side="left")
        ctk.CTkButton(row, text="Later", width=90, height=34, corner_radius=8, font=self.f_bb,
                      fg_color=PALETTE["neutral"], text_color=PALETTE["text"], hover_color=PALETTE["neutral_hover"], command=_close).pack(side="left", padx=(8, 0))
        win.protocol("WM_DELETE_WINDOW", _close)
        win.after(200, win.lift)

    def _do_install_update(self):
        from tkinter import messagebox
        info = self._upd_found
        up = self._updater()
        if not (info and up):
            return
        if not info.url:
            if info.page_url:
                webbrowser.open(info.page_url)
            return
        if not messagebox.askyesno(
            f"Update to {info.version}",
            f"Download and install version {info.version}?\nYour settings will be preserved.",
        ):
            return
        if self._upd_busy:
            return
        self._upd_busy = True
        try:
            self._upd_install.configure(state="disabled")
            self._upd_btn.configure(state="disabled")
            self._upd_bar.set(0)
            self._upd_bar.grid()
        except Exception:
            pass
        self._upd_say(f"Downloading {info.version}...", "cyan")
        threading.Thread(target=self._upd_download_worker, args=(up, info), daemon=True).start()

    def _upd_download_worker(self, up, info):
        try:
            ok, result = up.download(info, progress=lambda f: self._safe_after(lambda: self._upd_progress(f)))
        except Exception as exc:
            ok, result = False, f"Download failed: {exc}"
        self._safe_after(lambda: self._upd_downloaded(up, ok, result))

    def _upd_progress(self, frac):
        try:
            self._upd_bar.set(max(0.0, min(1.0, float(frac))))
            self._upd_say(f"Downloading update... {int(frac * 100)}%", "cyan")
        except Exception:
            pass

    def _upd_downloaded(self, up, ok, result):
        self._upd_busy = False
        try:
            self._upd_install.configure(state="normal")
            self._upd_btn.configure(state="normal")
        except Exception:
            pass
        if not ok:
            try:
                self._upd_bar.grid_remove()
            except Exception:
                pass
            self._upd_say(str(result), "stop")
            return
        self._upd_say("Installing update — restarting...", "cyan")
        started, msg = up.install(result)
        if not started:
            self._upd_say(msg, "warn")
            return
        self.after(400, self._upd_quit)

    def _upd_quit(self):
        self._closing = True
        try:
            if hasattr(self, "_hero_banner"):
                self._hero_banner.shutdown()
            self._stop_tray()
            self.relay.shutdown()
            self.destroy()
        except Exception:
            pass
        os._exit(0)


    def _make_readonly(self, textbox):
        def _block(event):
            ctrl = bool(event.state & 0x4)
            if ctrl and event.keysym.lower() in ("c", "a"):
                return None
            if event.keysym in ("Left", "Right", "Up", "Down", "Home", "End", "Prior", "Next", "Shift_L", "Shift_R", "Control_L", "Control_R"):
                return None
            return "break"
        try:
            textbox.bind("<Key>", _block)
        except Exception:
            pass

    def _min_to_tray_enabled(self):
        return bool(_get(self.relay.cfg, ["ui", "minimize_to_tray"], False))

    def _on_unmap(self, event):
        if event.widget is not self or not self._min_to_tray_enabled():
            return
        try:
            if self.state() != "iconic":
                return
        except Exception:
            return
        self._hide_to_tray()

    def _hide_to_tray(self):
        if self._tray_icon is not None:
            return
        try:
            import pystray
            from PIL import Image as _PILImage
        except Exception:
            return
        if agency is not None:
            p = agency.agency_logo_path()
        else:
            p = (
                app_paths.resource_path("assets", "app_logo_mono.png")
                if app_paths is not None
                else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "app_logo_mono.png")
            )
        img = _PILImage.open(p) if os.path.exists(p) else _PILImage.new("RGB", (64, 64), (10, 16, 29))
        menu = pystray.Menu(
            pystray.MenuItem("Show 911 Dispatch Relay", self._tray_show, default=True),
            pystray.MenuItem("Quit", self._tray_quit),
        )
        self._tray_icon = pystray.Icon("dispatch_relay", img, "911 Dispatch Relay", menu)
        self.after(0, self.withdraw)
        threading.Thread(target=self._tray_icon.run, daemon=True).start()

    def _tray_show(self, icon=None, item=None):
        self._safe_after(self._restore_from_tray)

    def _restore_from_tray(self):
        try:
            self.deiconify()
            self.state("normal")
            self.lift()
            self.focus_force()
        except Exception:
            pass
        self._stop_tray()

    def _stop_tray(self):
        ic = self._tray_icon
        self._tray_icon = None
        if ic is not None:
            try:
                ic.stop()
            except Exception:
                pass

    def _tray_quit(self, icon=None, item=None):
        self._stop_tray()
        self._safe_after(self._on_close)

    def _on_close(self):
        self._closing = True
        try:
            if hasattr(self, "_hero_banner"):
                self._hero_banner.shutdown()
        except Exception:
            pass
        self._stop_tray()
        try:
            self.relay.shutdown()
        finally:
            self.destroy()


def run_app(relay, save_config):
    app = DispatchApp(relay, save_config)
    app.mainloop()
