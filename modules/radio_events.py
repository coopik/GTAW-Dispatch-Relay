from __future__ import annotations

import re
from typing import Any

from modules import agency as _agency

EVENT_STATION_DEPARTURE = "station_departure"
EVENT_UNIT_CLEAR = "unit_clear"
EVENT_UNIT_ON_SCENE = "unit_on_scene"
EVENT_UNIT_UNAVAILABLE = "unit_unavailable"
EVENT_UNIT_OUT_STATUS = "unit_out_status"
EVENT_UNIT_RESPONDING = "unit_responding"
EVENT_WATCH_END = "watch_end"
EVENT_TOW_REQUEST = "tow_request"
EVENT_CAD_UPDATE = "cad_update"
EVENT_MDC_LOOKUP = "mdc_lookup"
EVENT_CHANNEL_REQUEST = "channel_request"
EVENT_PANIC = "panic_distress"
EVENT_ALARM = "alarm"
EVENT_CALL = "call"
EVENT_RADIO = "radio"
EVENT_UNIT_ACK = "unit_ack"

_LEGACY_TO_EVENT_KIND = {
    "clear": EVENT_UNIT_CLEAR,
    "code6": EVENT_UNIT_ON_SCENE,
    "code7": EVENT_UNIT_UNAVAILABLE,
    "out_status": EVENT_UNIT_OUT_STATUS,
    "responding": EVENT_UNIT_RESPONDING,
    "eow": EVENT_WATCH_END,
    "opg": EVENT_TOW_REQUEST,
    "cad": EVENT_CAD_UPDATE,
    "mdc": EVENT_MDC_LOOKUP,
    "channel_request": EVENT_CHANNEL_REQUEST,
    "panic": EVENT_PANIC,
    "alarm": EVENT_ALARM,
    "call": EVENT_CALL,
    "radio": EVENT_RADIO,
    "unit_ack": EVENT_UNIT_ACK,
}

_NUMBER_WORDS = {
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
}

_CHANNEL_EXPR = (
    r"(?P<fam>simplex|l[- ]?tac|a[- ]?tac|s[- ]?tac|tac)[- ]*"
    r"(?P<num>\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)\b"
)

_SELF_SWITCH_RE = re.compile(
    r"\b(?:i(?:'m| am|'ll| will)?|we(?:'re| are|'ll| will)?|unit)?\s*"
    r"(?:am|are|now|currently)?\s*"
    r"(?:switching|going|moving|heading|swapping|en\s*route|responding)\s+"
    r"(?:over\s+)?(?:to|on|in)\s+(?:simplex|l[- ]?tac|a[- ]?tac|s[- ]?tac|tac)\b|"
    r"\b(?:refer|responding|backup|additional\s+unit|assistance|help|all\s+units)\b[^.?!]*"
    r"\b(?:to|in|on)\s+(?:simplex|l[- ]?tac|a[- ]?tac|s[- ]?tac|tac)\b",
    re.I,
)

_STATION_TAIL_STRIP_RE = re.compile(
    r"(?i)\s*,?\s*(?:and\s+)?(?:i'?m\s+|showing\s+(?:me|us)\s+)?"
    r"(?:back\s+in\s+service|in\s+service|available(?:\s+for\s+(?:calls?|calls\s+for\s+service|service))?|"
    r"clear|10[- ]?8|ready\s+for\s+calls?)\s*$"
)


def make_event(
    event_kind: str,
    legacy_type: str,
    agency_id: str | None = None,
    **fields: Any,
) -> dict[str, Any]:
    aid = _agency.normalize_agency_id(agency_id) if agency_id is not None else _agency.active_agency_id()
    ev: dict[str, Any] = {
        "event_kind": str(event_kind or "").strip() or legacy_type,
        "type": legacy_type,
        "agency_id": aid,
    }
    ev.update(fields)
    return ev


def canonical_kind(flag: dict[str, Any] | None) -> str:
    if not isinstance(flag, dict):
        return EVENT_CALL
    if flag.get("event_kind"):
        return str(flag["event_kind"])
    lt = str(flag.get("type") or "call").lower().strip()
    if lt == "clear" and flag.get("start_of_watch"):
        return EVENT_STATION_DEPARTURE
    return _LEGACY_TO_EVENT_KIND.get(lt, lt)


def match_station_departure(body: str, agency_id: str | None = None) -> str | None:
    if not body:
        return None
    rec = _agency.agency_recognition(agency_id)
    triggers = rec.get("station_departure_triggers") or ()
    for pat in triggers:
        rx = re.compile(pat + r"\s*(?P<where>.*)$", re.I)
        m = rx.search(body)
        if not m:
            continue
        where = (m.group("where") or "").strip(" .,-;:")
        where = _STATION_TAIL_STRIP_RE.sub("", where).strip(" .,-;:")
        if not where:
            return "station"
        low = where.lower()
        if low in ("the station", "station"):
            return "station"
        if re.search(r"\b(?:mrs|mrpd|pab|station|substation|bureau|hq|headquarters|senora|davis|paleto|east|west|north|vinewood|sss|dss|pbss|ebs)\b", low):
            return where
        if 2 <= len(re.sub(r"[^A-Za-z0-9]", "", where)) <= 40:
            return where
        return "station"
    return None


def expand_station_name(text: str | None, agency_id: str | None = None) -> str | None:
    if not text:
        return text
    rec = _agency.agency_recognition(agency_id)
    aliases = dict(rec.get("station_aliases") or {})
    if not aliases:
        aliases = dict(_agency.agency_recognition("lspd").get("station_aliases") or {})
    out = str(text)
    for abbr, full in aliases.items():
        up = abbr.upper()
        if up in ("SENORA", "DAVIS", "PALETO"):
            guard = r"(?!\s+(?:bay\b|sheriff'?s?\s+station\b|station\b|ave(?:nue)?\b|blvd\b|boulevard\b|rd\b|road\b|fwy\b|freeway\b|hwy\b|highway\b|desert\b|way\b|st\b|street\b))"
        elif full.lower().endswith("station"):
            guard = r"(?!\s+(?:police\s+|sheriff'?s?\s+)?station\b)"
        else:
            guard = ""
        out = re.sub(r"\b" + re.escape(abbr) + r"\b" + guard, full, out, flags=re.I)
    out = re.sub(r"\b(station|bay|bureau|center|garage)\s+\1\b", r"\1", out, flags=re.I)
    return out


def normalize_channel_name(raw_family: str, raw_num: str) -> str:
    fam_key = re.sub(r"[^a-z]", "", str(raw_family or "").lower())
    num_raw = str(raw_num or "").strip().lower()
    num = _NUMBER_WORDS.get(num_raw, num_raw)
    if fam_key == "simplex":
        return f"Simplex {num}"
    if fam_key == "ltac":
        return f"L-TAC {num}"
    if fam_key == "atac":
        return f"A-TAC {num}"
    if fam_key == "stac":
        return f"S-TAC {num}"
    return f"TAC-{num}"


def _norm_cs_key(token: str | None) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", str(token or "")).upper()


def _valid_target_token(token: str | None) -> bool:
    s = str(token or "").strip()
    if not s:
        return False
    if re.match(r"^(?:simplex|l[- ]?tac|a[- ]?tac|s[- ]?tac|tac|10[- ]?\d+|code\s*\d+|pc\s*\d+)$", s, re.I):
        return False
    if s in ("111", "113", "117", "282", "283", "285"):
        return True
    return bool(re.search(r"[A-Za-z]", s) and re.search(r"\d", s)) or bool(re.match(r"^(?:K[- ]?9|CANINE|AIR\d*)$", s, re.I))


def parse_channel_request(
    body: str,
    agency_id: str | None,
    callsign_core: str,
) -> dict[str, Any] | None:
    if not body or not callsign_core:
        return None
    aid = _agency.normalize_agency_id(agency_id) if agency_id is not None else _agency.active_agency_id()
    text = str(body).strip()
    if not re.search(_CHANNEL_EXPR, text, re.I):
        return None
    if aid != "lssd" and re.search(r"\b10[- ]?31\b", text):
        return None
    if _SELF_SWITCH_RE.search(text):
        return None
    if "?" in text and not re.search(r"\b(?:can\s+you|could\s+you|get\s+me|requesting)\b", text, re.I):
        return None

    cs_pat = r"(?:" + callsign_core + r")"
    pat_a1 = re.compile(
        rf"^\s*(?P<req>{cs_pat})[,:\s]+(?:is\s+)?"
        rf"(?:requesting|asking\s+for|calling|paging|need(?:s|ing)?|get(?:\s+me|\s+us)?|send(?:\s+me|\s+us)?|have|tell)\s+"
        rf"(?P<tgt>{cs_pat})\b(?:\s+(?:over|to\s+meet\s+me|meet\s+me|with\s+me))?"
        rf"\s*(?:to|on|in|over\s+to|over\s+on)\s+{_CHANNEL_EXPR}",
        re.I,
    )
    pat_a2 = re.compile(
        rf"^\s*(?P<req>{cs_pat})\s+to\s+(?P<tgt>{cs_pat})[,:\s]+"
        rf"(?:please\s+)?(?:switch|go|move|head|hop|swap|meet(?:\s+me)?|10[- ]?31)\s+"
        rf"(?:over\s+)?(?:to|on|in)?\s*{_CHANNEL_EXPR}",
        re.I,
    )
    pat_b = re.compile(
        rf"(?:requesting|asking\s+for|get(?:\s+me|\s+us)?|send(?:\s+me|\s+us)?|have|tell|put|move|switch|transfer|page|call)\s+"
        rf"(?P<tgt>{cs_pat})\b(?:\s+(?:over|to\s+meet\s+me|meet\s+me))?"
        rf"\s*(?:to|on|in|over\s+to|over\s+on)\s+{_CHANNEL_EXPR}",
        re.I,
    )
    pat_c = re.compile(
        rf"^\s*(?P<tgt>{cs_pat})[,:\s]+(?:please\s+)?(?:can\s+you\s+|could\s+you\s+)?"
        rf"(?:switch|go|move|head|hop|swap|meet(?:\s+me)?|10[- ]?31)\s+"
        rf"(?:over\s+)?(?:to|on|in)\s+{_CHANNEL_EXPR}",
        re.I,
    )

    req_cs: str | None = None
    tgt_cs: str | None = None
    fam: str | None = None
    num: str | None = None

    for rx in (pat_a1, pat_a2, pat_b, pat_c):
        m = rx.search(text)
        if not m:
            continue
        gd = m.groupdict()
        cand_tgt = (gd.get("tgt") or "").strip(" .,-:")
        if not _valid_target_token(cand_tgt):
            continue
        cand_req = (gd.get("req") or "").strip(" .,-:") or None
        if cand_req and _norm_cs_key(cand_req) == _norm_cs_key(cand_tgt):
            continue
        req_cs = cand_req
        tgt_cs = cand_tgt
        fam = gd.get("fam")
        num = gd.get("num")
        break

    if not tgt_cs or not fam or not num:
        return None

    channel = normalize_channel_name(fam, num)
    subcode = "10-31" if (aid == "lssd" and re.search(r"\b10[- ]?31\b", text)) else "channel_request"
    return {
        "target_callsign": tgt_cs,
        "requester_callsign": req_cs,
        "channel": channel,
        "subcode": subcode,
    }


_ABBR_TEN_CODE_RE = re.compile(
    r"(?<![A-Za-z0-9])['\u2019](?P<tc>97|98|0?4|0?6|0?7|0?8|15|19|20|22|23|28|31|33)\b(?!\s*(?:am|pm|s\b))",
    re.I,
)
_DISPATCH_ADDR_RE = re.compile(
    r"\b(?:scc|sheriff'?s?\s+control|sheriff'?s?\s+communications?\s+center)\b\s*,?\s*",
    re.I,
)
_LAST_CALL_RE = re.compile(
    r"\b(?:the\s+|that\s+|most\s+recent\s+)?(?:last|latest|recent|previous)\s+"
    r"(?:call(?:\s+for\s+service)?|calls\s+for\s+service|incident|911(?:\s+call)?)\b",
    re.I,
)
_RESPONDING_BLOCKLIST_RE = re.compile(
    r"\b(?:10[- ]?(?:6|7|8|15|19|22|28|31|33|97|98)|"
    r"code\s*(?:4|5|6|7|14|20|77)|"
    r"shots?\s+fired|in\s+pursuit|foot\s+pursuit|vehicle\s+pursuit|"
    r"997|998|999|11[- ]?99|request(?:ing)?\s+(?:backup|assistance|additional|tow|flatbed|opg|public\s+works)|"
    r"end\s+of\s+(?:watch|shift|tour)|off\s+duty|out\s+(?:to|at))\b",
    re.I,
)
_RESPONDING_VERB_RE = re.compile(
    r"(?:show(?:ing)?\s+(?:me|us)\s+(?:as\s+)?(?:responding|en\s*route|routine|code\s*(?:2|3))|"
    r"(?:mark|put)\s+(?:me|us)\s+(?:as\s+)?(?:responding|en\s*route|routine|code\s*(?:2|3))|"
    r"\b(?:responding|en\s*route)\s+(?:routine|code\s*(?:2|3))\b|"
    r"\b(?:responding|en\s*route)\s+(?:to\s+)?(?:the\s+)?(?:last|latest|recent|previous)\s+(?:call(?:\s+for\s+service)?|incident)\b|"
    r"\b(?:responding|en\s*route)\s+to\s+\S+|"
    r"\b(?:i'?m|im|we'?re|were)\s+(?:routine|responding|en\s*route)\b|"
    r"\broutine\s+to\b)",
    re.I,
)
_RESPONDING_LOC_RE = re.compile(
    r"\b(?:to|for|toward|towards)\s+(?P<loc>[A-Za-z0-9][A-Za-z0-9 .'\-/&]{2,64}?)(?=[.!?;]|$)",
    re.I,
)
_UNSUPPORTED_LSSD_SERVICE_CODE_RE = re.compile(
    r"\bcode\s*(?P<code>(?:[0-9]{1,2}[A-Za-z]{0,2}|one|two|four\s*[an]?|six\s*(?:adam|charles|george|mary)|seven|eight|nine|ten|robert[- ]?(?:rifle|slug)|tom))\b|\b(?P<e11>11[- ]?99)\b",
    re.I,
)


def expand_abbreviated_ten_codes(text: str, agency_id: str | None = None) -> str:
    aid = _agency.normalize_agency_id(agency_id) if agency_id is not None else _agency.active_agency_id()
    if aid != "lssd" or not text:
        return text

    def _repl(m: re.Match) -> str:
        tc = str(m.group("tc") or "").lstrip("0") or "0"
        return f"10-{tc}"

    return _ABBR_TEN_CODE_RE.sub(_repl, str(text))


def parse_unit_responding(
    body: str,
    agency_id: str | None,
    callsign_core: str,
) -> dict[str, Any] | None:
    if not body or not callsign_core:
        return None
    aid = _agency.normalize_agency_id(agency_id) if agency_id is not None else _agency.active_agency_id()
    raw = str(body).strip()
    if "?" in raw:
        return None
    expanded = expand_abbreviated_ten_codes(raw, aid) if aid == "lssd" else raw
    if _RESPONDING_BLOCKLIST_RE.search(expanded):
        return None
    if not _RESPONDING_VERB_RE.search(expanded):
        return None

    cs_rx = re.compile(r"^\s*(" + callsign_core + r")\b", re.I)
    m_cs = cs_rx.match(expanded)
    if not m_cs:
        m_any = re.search(r"\b(" + callsign_core + r")\b", expanded, re.I)
        if not m_any:
            return None
        callsign = m_any.group(1).strip()
    else:
        callsign = m_cs.group(1).strip()

    addressed_scc = bool(_DISPATCH_ADDR_RE.search(expanded))
    cleaned = _DISPATCH_ADDR_RE.sub(" ", expanded)

    has_c3 = bool(re.search(r"\bcode\s*(?:3|three)\b", cleaned, re.I))
    has_c2 = bool(re.search(r"\bcode\s*(?:2|two)\b", cleaned, re.I))
    if has_c3:
        response_mode = "code3"
    elif has_c2 and aid != "lssd":
        response_mode = "code2"
    else:
        response_mode = "routine" if aid == "lssd" else "code2"

    refers_to = "last_call" if _LAST_CALL_RE.search(cleaned) else None
    location = None
    if not refers_to:
        ml = _RESPONDING_LOC_RE.search(cleaned)
        if ml:
            cand = re.sub(r"(?i)^the\s+", "", ml.group("loc").strip(" .,-;:"))
            if cand and not re.match(r"^(?:it|that|this|call|calls|scene|call for service)$", cand, re.I):
                if len(re.sub(r"[^A-Za-z0-9]", "", cand)) >= 3:
                    location = cand

    return {
        "callsign": callsign,
        "response_mode": response_mode,
        "refers_to": refers_to,
        "location": location,
        "addressed_scc": addressed_scc,
    }


def _normalize_service_code_token(raw_code: str) -> str:
    s = re.sub(r"\s+", "", str(raw_code or "").upper())
    word_map = {
        "ONE": "1",
        "TWO": "2",
        "THREE": "3",
        "FOUR": "4",
        "FOURA": "4A",
        "FOURN": "4N",
        "FIVE": "5",
        "SIX": "6",
        "SIXADAM": "6A",
        "SIXCHARLES": "6C",
        "SIXGEORGE": "6G",
        "SIXMARY": "6M",
        "SEVEN": "7",
        "EIGHT": "8",
        "NINE": "9",
        "TEN": "10",
    }
    return word_map.get(s, s)


def find_unsupported_lssd_codes(text: str) -> list[str]:
    if not text:
        return []
    allowed = _agency.LSSD_ALLOWED_SERVICE_CODES
    bad: list[str] = []
    for m in _UNSUPPORTED_LSSD_SERVICE_CODE_RE.finditer(text):
        if m.group("e11"):
            bad.append("11-99")
            continue
        norm = _normalize_service_code_token(m.group("code"))
        if norm not in allowed:
            bad.append(f"Code {norm}")
    return bad


def enforce_agency_vocabulary(text: str, agency_id: str | None = None) -> str:
    if not text:
        return text
    aid = _agency.normalize_agency_id(agency_id) if agency_id is not None else _agency.active_agency_id()
    if aid != "lssd":
        return text
    out = str(text)
    out = re.sub(r"\b(respond(?:ing)?)\s+code\s*(?:2|two)\b", r"\1 routine", out, flags=re.I)
    out = re.sub(r"\b(handle)\s+code\s*(?:2|two)\b", r"\1 routine", out, flags=re.I)
    out = re.sub(r",\s*code\s*(?:2|two)\b", ", routine", out, flags=re.I)
    out = re.sub(r"\bcode\s*(?:2|two)\b", "routine", out, flags=re.I)
    out = re.sub(r"\bcode\s*(?:6|six)\s*(?:adam|charles|george|mary|[acgm])\b", "Code 6", out, flags=re.I)
    out = re.sub(r"\bcode\s*(?:7|seven)\b(?!7)", "10-7", out, flags=re.I)
    out = re.sub(r"\bcode\s*(?:10|ten)\b", "10-28", out, flags=re.I)
    out = re.sub(r"\bcode\s*(?:1|one)\b(?!4)", "10-4", out, flags=re.I)
    out = re.sub(r"\bcode\s*30\b", "burglar alarm", out, flags=re.I)
    out = re.sub(r"\bcode\s*37\b", "306 stolen vehicle", out, flags=re.I)
    out = re.sub(r"\bcode\s*(?:8|9|eight|nine)\b", "", out, flags=re.I)
    out = re.sub(r"\bcode\s+(?:robert[- ]?(?:rifle|slug)|tom)\b", "", out, flags=re.I)
    out = re.sub(r"\b11[- ]?99\b", "999", out, flags=re.I)
    out = re.sub(r"(?<!aided )\bdispatch\b(?!\s+(?:relay|queue|log|error|ai))", "SCC", out, flags=re.I)
    out = re.sub(r",\s*,+", ",", out)
    out = re.sub(r"\s+([,.;:!?])", r"\1", out)
    out = re.sub(r"\s{2,}", " ", out).strip()
    return out

