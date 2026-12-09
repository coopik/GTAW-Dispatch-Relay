from __future__ import annotations

import re
from html import escape as _xml_escape
from typing import Any

from modules import agency as _agency
from modules import radio_events as _rev

DELIVERY_PROFILES: dict[str, dict[str, Any]] = {
    "routine": {
        "rank": 3,
        "edge_rate_delta": 4,
        "edge_pitch_delta": 0,
        "el_v4_stab": 0.68,
        "el_v3_stab": 0.5,
        "el_v2_stab": 0.70,
        "el_v2_style": 0.0,
        "el_v2_speed": 1.03,
        "wsola_pace": 1.00,
        "google_rate": 1.03,
        "google_pitch": 0.0,
        "pyttsx3_delta": 8,
        "max_pause_ms": 260.0,
        "edge_ms": 25.0,
        "ssml_break_ms": 220,
        "flow_mode": "normal",
    },
    "elevated": {
        "rank": 2,
        "edge_rate_delta": 8,
        "edge_pitch_delta": 0,
        "el_v4_stab": 0.60,
        "el_v3_stab": 0.5,
        "el_v2_stab": 0.60,
        "el_v2_style": 0.10,
        "el_v2_speed": 1.07,
        "wsola_pace": 1.04,
        "google_rate": 1.08,
        "google_pitch": 0.2,
        "pyttsx3_delta": 18,
        "max_pause_ms": 210.0,
        "edge_ms": 20.0,
        "ssml_break_ms": 150,
        "flow_mode": "tight",
    },
    "priority": {
        "rank": 1,
        "edge_rate_delta": 12,
        "edge_pitch_delta": 1,
        "el_v4_stab": 0.52,
        "el_v3_stab": 0.0,
        "el_v2_stab": 0.50,
        "el_v2_style": 0.22,
        "el_v2_speed": 1.12,
        "wsola_pace": 1.08,
        "google_rate": 1.12,
        "google_pitch": 0.5,
        "pyttsx3_delta": 26,
        "max_pause_ms": 170.0,
        "edge_ms": 16.0,
        "ssml_break_ms": 95,
        "flow_mode": "continuous",
    },
    "emergency": {
        "rank": 0,
        "edge_rate_delta": 16,
        "edge_pitch_delta": 2,
        "el_v4_stab": 0.46,
        "el_v3_stab": 0.0,
        "el_v2_stab": 0.44,
        "el_v2_style": 0.30,
        "el_v2_speed": 1.15,
        "wsola_pace": 1.11,
        "google_rate": 1.15,
        "google_pitch": 0.8,
        "pyttsx3_delta": 34,
        "max_pause_ms": 145.0,
        "edge_ms": 14.0,
        "ssml_break_ms": 70,
        "flow_mode": "emergency",
    },
}

_ONES = (
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
    "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
    "seventeen", "eighteen", "nineteen",
)
_TENS = (
    "", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety",
)

_DIGIT_WORDS = {
    "0": "oh", "1": "one", "2": "two", "3": "three", "4": "four",
    "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "nine",
}

_PHONETIC_WORDS_LOWER = {
    "adam", "alpha", "boy", "bravo", "charles", "charlie", "david", "delta",
    "edward", "echo", "frank", "foxtrot", "george", "golf", "henry", "hotel",
    "ida", "india", "john", "juliet", "juliett", "king", "kilo", "lincoln",
    "lima", "mary", "mike", "nora", "november", "ocean", "oscar", "paul",
    "papa", "queen", "quebec", "robert", "romeo", "sam", "sierra", "tom",
    "tango", "union", "uniform", "victor", "william", "whiskey", "xray",
    "young", "yankee", "zebra", "zulu",
}

_PENAL_CODE_OVERRIDES: dict[str, str] = {
    "10851": "ten eight fifty-one",
    "23152": "twenty-three one fifty-two",
    "23153": "twenty-three one fifty-three",
    "2800": "twenty-eight hundred",
    "5150": "fifty-one fifty",
    "12020": "twelve oh twenty",
    "12025": "twelve oh twenty-five",
    "246": "two forty-six",
}

_KNOWN_PENAL_CODES = {
    "148", "187", "201", "202", "203", "204", "205", "206", "207", "208",
    "209", "210", "211", "214", "215", "216", "219", "221", "222", "240",
    "242", "243", "245", "246", "261", "273", "288", "301", "302", "304",
    "305", "306", "307", "310", "311", "415", "417", "419", "422", "430",
    "432", "451", "459", "470", "484", "487", "503", "505", "594", "602",
    "606", "647", "664", "706", "707", "708", "709", "10851", "23152", "5150",
}

_STREET_SUFFIX_LOOKAHEAD = (
    r"(?!\s+(?:street|st\b|avenue|ave\b|boulevard|blvd\b|road|rd\b|drive|dr\b|"
    r"lane|ln\b|way\b|court|ct\b|place|pl\b|highway|hwy\b|freeway|fwy\b|"
    r"parkway|pkwy\b|plaza\b|circle\b|block\b|north\b|south\b|east\b|west\b|"
    r"n\b|s\b|e\b|w\b))"
)


def urgency_rank(urgency: str | None) -> int:
    key = str(urgency or "routine").strip().lower()
    prof = DELIVERY_PROFILES.get(key) or DELIVERY_PROFILES["routine"]
    return int(prof["rank"])


def get_delivery_profile(urgency: str | None) -> dict[str, Any]:
    key = str(urgency or "routine").strip().lower()
    return dict(DELIVERY_PROFILES.get(key) or DELIVERY_PROFILES["routine"])


def _speak_two_digits(n: int, oh_zero: bool = True) -> str:
    n = int(n) % 100
    if n == 0:
        return "hundred"
    if n < 10:
        return ("oh " if oh_zero else "") + _ONES[n]
    if n < 20:
        return _ONES[n]
    t, u = divmod(n, 10)
    return f"{_TENS[t]}-{_ONES[u]}" if u else _TENS[t]


def _speak_three_digits(n_str: str) -> str:
    n = int(n_str)
    if n < 100:
        return _speak_two_digits(n, oh_zero=len(n_str) == 2 and n_str.startswith("0"))
    h, rem = divmod(n, 100)
    if rem == 0:
        return f"{_ONES[h]} hundred"
    return f"{_ONES[h]} {_speak_two_digits(rem, oh_zero=True)}"


def _speak_number_group(digits: str) -> str:
    s = re.sub(r"\D", "", str(digits or ""))
    if not s:
        return ""
    if len(s) == 1:
        return "oh" if s == "0" else _ONES[int(s)]
    if len(s) == 2:
        return _speak_two_digits(int(s), oh_zero=s.startswith("0"))
    if len(s) == 3:
        return _speak_three_digits(s)
    if len(s) == 4:
        hi = int(s[:2])
        lo = int(s[2:])
        if lo == 0 and hi >= 10:
            return f"{_speak_two_digits(hi, oh_zero=False)} hundred"
        return f"{_speak_two_digits(hi, oh_zero=s[:2].startswith('0'))} {_speak_two_digits(lo, oh_zero=True)}"
    return " ".join(_DIGIT_WORDS[c] for c in s)


def speak_penal_code(code: str) -> str:
    s = re.sub(r"[^0-9]", "", str(code or ""))
    if not s:
        return str(code or "")
    if s in _PENAL_CODE_OVERRIDES:
        return _PENAL_CODE_OVERRIDES[s]
    if len(s) == 3:
        return _speak_three_digits(s)
    if len(s) == 4:
        return _speak_number_group(s)
    if len(s) == 5:
        head = _speak_two_digits(int(s[:2]), oh_zero=s[:2].startswith("0"))
        tail = _speak_three_digits(s[2:])
        return f"{head} {tail}"
    return _speak_number_group(s)


def speak_rd(rd_str: str) -> str:
    s = re.sub(r"\D", "", str(rd_str or ""))
    if len(s) == 4:
        p1 = _speak_two_digits(int(s[:2]), oh_zero=s[:2].startswith("0"))
        p2 = _speak_two_digits(int(s[2:]), oh_zero=s[2:].startswith("0"))
        return f"{p1} {p2}"
    if len(s) == 3:
        return _speak_three_digits(s)
    return " ".join(_DIGIT_WORDS[d] for d in s)


def _expand_letters(
    letters: str,
    agency_id: str | None = None,
    custom_phonetics: dict[str, str] | None = None,
) -> str:
    up = str(letters or "").upper()
    if not up:
        return ""
    if "/" in up:
        parts = [p for p in up.split("/") if p]
        return " ".join(_expand_letters(p, agency_id, custom_phonetics) for p in parts)
    if up.lower() in _PHONETIC_WORDS_LOWER:
        return up.capitalize()
    ag = _agency.get_agency(agency_id)
    keep = set(ag.get("keep_letter_tokens") or ())
    if up in keep:
        return "K nine" if up == "K9" else " ".join(up)
    phon = dict(ag.get("phonetic_expand") or {})
    if custom_phonetics:
        for k, v in custom_phonetics.items():
            phon[str(k).upper()] = str(v)
    if len(up) == 1:
        return phon.get(up, up)
    if len(up) == 2 and ag["id"] == "lssd":
        return " ".join(phon.get(ch, ch) for ch in up)
    return " ".join(up)


def speak_callsign(
    token: str,
    agency_id: str | None = None,
    custom_phonetics: dict[str, str] | None = None,
) -> str:
    raw = str(token or "").strip()
    if not raw:
        return ""
    aid = _agency.normalize_agency_id(agency_id) if agency_id is not None else _agency.active_agency_id()
    compact = re.sub(r"\s+", "", raw)

    m_slash = re.match(r"^(\d{2,3})([A-Za-z]+)/([A-Za-z]+)(\d{1,2})$", compact)
    if m_slash:
        head = _speak_number_group(m_slash.group(1))
        l1 = _expand_letters(m_slash.group(2), aid, custom_phonetics)
        l2 = _expand_letters(m_slash.group(3), aid, custom_phonetics)
        tail = _speak_number_group(m_slash.group(4))
        return f"{head} {l1} {l2} {tail}".strip()

    m_std = re.match(r"^(\d{1,3})[- ]?([A-Za-z]{1,8})[- ]?(\d{1,3})$", compact)
    if m_std:
        lead_num, letters, tail_num = m_std.group(1), m_std.group(2), m_std.group(3)
        head = _speak_number_group(lead_num)
        mid = _expand_letters(letters, aid, custom_phonetics)
        tail = _speak_number_group(tail_num)
        return f"{head} {mid} {tail}".strip()

    m_lssd_suf = re.match(r"^(\d{2,3})[- ]?([A-Za-z]{1,4})$", compact)
    if m_lssd_suf:
        lead_num, letters = m_lssd_suf.group(1), m_lssd_suf.group(2)
        head = _speak_number_group(lead_num)
        mid = _expand_letters(letters, aid, custom_phonetics)
        return f"{head} {mid}".strip()

    m_pref_num = re.match(r"^([A-Za-z]{1,4})[- ]?(\d{1,3})$", compact)
    if m_pref_num:
        letters, num = m_pref_num.group(1).upper(), m_pref_num.group(2)
        if letters in ("K", "CANINE") and num == "9":
            return "K nine"
        mid = _expand_letters(letters, aid, custom_phonetics) if letters not in ("D", "OSS", "MCB") else (
            " ".join(letters) if letters != "OSS" else "O S S"
        )
        tail = _speak_number_group(num)
        return f"{mid} {tail}".strip()

    if compact.isdigit() and 2 <= len(compact) <= 3:
        return _speak_number_group(compact)

    return raw


def speak_ten_code(code: str) -> str:
    raw = str(code or "").strip().upper()
    m = re.match(r"^10[- ]?(\d{1,2})([A-Z]{0,2})$", raw)
    if not m:
        return raw
    num_s, suf = m.group(1), m.group(2)
    second = _speak_two_digits(int(num_s), oh_zero=num_s.startswith("0"))
    if not suf:
        return f"ten {second}"
    ag = _agency.get_agency("lssd")
    phon = ag.get("phonetic_expand") or {}
    suf_words = " ".join(phon.get(ch, ch) for ch in suf)
    return f"ten {second} {suf_words}"


_EXPLICIT_PC_RE = re.compile(
    r"\b(?:penal\s*code|p\.?\s*c\.?)\s*(?:section\s*)?(\d{3,5})\b",
    re.I,
)
_ARTICLE_PC_RE = re.compile(
    r"\b(a|an|possible|suspect\s+for)\s+(\d{3,5})\b" + _STREET_SUFFIX_LOOKAHEAD,
    re.I,
)
_IN_PROGRESS_PC_RE = re.compile(
    r"\b(\d{3,5})\s+(?=(?:in progress|homicide|murder|assault|battery|kidnapping|"
    r"robbery|burglary|arson|theft|trespassing|vandalism|shots fired|brandishing|pursuit))",
    re.I,
)
_TEN_CODE_RE = re.compile(r"\b10[- ](\d{1,2}[A-Za-z]{0,2})\b")
_RD_TOKEN_RE = re.compile(r"\bR\.?\s*D\.?[,]?\s*(\d{3,4})\b")
_TAC_PREF_RE = re.compile(r"\b([LA])[- ]?TAC[- ]?(\d{1,2})\b", re.I)
_TAC_RE = re.compile(r"\bTAC[- ]?(\d{1,2})\b", re.I)
_SIMPLEX_RE = re.compile(r"\bSIMPLEX[- ]?(\d{1,2})\b", re.I)
_CODE_NAMED_RE = re.compile(
    r"\bCode\s+(?:(Robert)[- ]?(Rifle|Slug)|(Tom))\b",
    re.I,
)
_CODE_LETTER_RE = re.compile(
    r"\bCode\s*(1|2|3|4|5|6|7|8|9|10|14|20|30|37|77)(?:[- ]?([A-Za-z]{1,2}))?\b",
    re.I,
)
_ELEVEN_99_RE = re.compile(r"\b11[- ]?99\b")
_NINE_HUNDRED_RE = re.compile(
    r"\b(999|998|997|927C|927D|923|902R|901|911|912|916|918|919|920|925|706B|125G)\b",
    re.I,
)
_INCIDENT_NUM_RE = re.compile(r"\b(incident|log|call)\s+(\d{2,5})\b", re.I)
_CALLSIGN_IN_TEXT_RE = re.compile(
    r"\b("
    r"\d{1,3}[A-Za-z]+/\d?[A-Za-z]+\d{1,2}|"
    r"\d{1,2}[- ]?(?:Adam|Boy|Charles|David|Edward|Frank|George|Henry|King|Lincoln|Mary|Sam|Tom|William)[- ]?\d{1,3}|"
    r"\d{1,3}[- ]?[A-Za-z]{1,4}[- ]?\d{1,3}|"
    r"(?:11[0-9]|28[0-9])[A-Za-z]{1,3}|"
    r"(?:D[457]\d?|OSS\d*|MCB\d*)"
    r")\b",
    re.I,
)
_BARE_LSSD_UNIT_RE = re.compile(
    r"(?:(?<=All units, )|(?<=^)|(?<=10-4 )|(?<=Copy )|(?<=Roger ))(111|113|117|282|283|285)\b"
)
_DIGIT_WORD_RE = re.compile(r"(?<![\w.])\d+(?!(?:\.\d|\w))")


def normalize_for_speech(
    display_text: str,
    urgency: str = "routine",
    agency_id: str | None = None,
    custom_phonetics: dict[str, str] | None = None,
) -> str:
    if not display_text:
        return ""
    aid = _agency.normalize_agency_id(agency_id) if agency_id is not None else _agency.active_agency_id()
    prof = get_delivery_profile(urgency)
    flow = prof.get("flow_mode", "normal")

    src_text = _rev.enforce_agency_vocabulary(display_text, aid) if aid == "lssd" else display_text
    t = re.sub(r"[|\\/\[\]{}<>~^_=+*#@]+", " ", src_text)
    t = re.sub(r"\s*&\s*", " and ", t)
    t = re.sub(r"\s*--+\s*", ", ", t)
    t = re.sub(r"!+", "!", t)
    t = re.sub(r"\?{2,}", "?", t)
    t = re.sub(r"\.{2,}", ".", t)

    t = _ELEVEN_99_RE.sub("eleven ninety-nine", t)

    t = _EXPLICIT_PC_RE.sub(lambda m: speak_penal_code(m.group(1)), t)

    t = _TEN_CODE_RE.sub(lambda m: speak_ten_code("10-" + m.group(1)), t)

    def _art_pc(m: re.Match) -> str:
        code = m.group(2)
        if code in _KNOWN_PENAL_CODES or code in _PENAL_CODE_OVERRIDES:
            return f"{m.group(1)} {speak_penal_code(code)}"
        return m.group(0)

    t = _ARTICLE_PC_RE.sub(_art_pc, t)

    def _prog_pc(m: re.Match) -> str:
        code = m.group(1)
        if code in _KNOWN_PENAL_CODES or code in _PENAL_CODE_OVERRIDES:
            return f"{speak_penal_code(code)} "
        return m.group(0)

    t = _IN_PROGRESS_PC_RE.sub(_prog_pc, t)

    t = _RD_TOKEN_RE.sub(lambda m: f"R D {speak_rd(m.group(1))}", t)
    t = re.sub(r"\bR\s+D\s*,\s*(\d{3,4})\b", lambda m: f"R D {speak_rd(m.group(1))}", t)
    t = re.sub(r"\bR\s+D\s*,\s*(?=[a-z])", "R D ", t, flags=re.I)

    t = _TAC_PREF_RE.sub(lambda m: f"{m.group(1).upper()} Tac {_speak_number_group(m.group(2))}", t)
    t = _TAC_RE.sub(lambda m: f"Tac {_speak_number_group(m.group(1))}", t)
    t = _SIMPLEX_RE.sub(lambda m: f"Simplex {_speak_number_group(m.group(1))}", t)
    t = _CODE_NAMED_RE.sub(
        lambda m: (
            f"code {m.group(1).capitalize()} {m.group(2).lower()}"
            if m.group(1)
            else "code Tom"
        ),
        t,
    )

    def _code_sub(m: re.Match) -> str:
        num = _speak_number_group(m.group(1))
        suf = (m.group(2) or "").upper()
        if not suf:
            return f"code {num}"
        phon = _agency.APCO_PHONETIC_ALPHABET
        if len(suf) == 1:
            return f"code {num} {phon.get(suf, suf)}"
        return f"code {num} " + " ".join(phon.get(c, c) for c in suf)

    t = _CODE_LETTER_RE.sub(_code_sub, t)

    def _nine_sub(m: re.Match) -> str:
        tok = m.group(1).upper()
        if tok == "911":
            return "nine one one"
        if tok == "999":
            return "nine nine nine"
        if tok == "998":
            return "nine nine eight"
        if tok == "997":
            return "nine nine seven"
        if tok.startswith("927"):
            phon = _agency.APCO_PHONETIC_ALPHABET
            return f"nine twenty-seven {phon.get(tok[-1], tok[-1])}"
        if tok[-1].isalpha():
            phon = _agency.APCO_PHONETIC_ALPHABET
            return f"{_speak_three_digits(tok[:-1])} {phon.get(tok[-1], tok[-1])}"
        return speak_penal_code(tok)

    t = _NINE_HUNDRED_RE.sub(_nine_sub, t)

    t = _CALLSIGN_IN_TEXT_RE.sub(
        lambda m: speak_callsign(m.group(1), agency_id=aid, custom_phonetics=custom_phonetics),
        t,
    )
    if aid == "lssd":
        t = _BARE_LSSD_UNIT_RE.sub(lambda m: speak_callsign(m.group(1), agency_id="lssd"), t)
        t = re.sub(r"\bSCC\b", "S C C", t)

    def _inc_sub(m: re.Match) -> str:
        return f"{m.group(1)} " + " ".join(_DIGIT_WORDS[c] for c in m.group(2))

    t = _INCIDENT_NUM_RE.sub(_inc_sub, t)

    t = _DIGIT_WORD_RE.sub(
        lambda m: (
            "oh " * (len(m.group(0)) - len(m.group(0).lstrip("0")))
            + _speak_number_group(m.group(0).lstrip("0") or "0")
        ).strip()
        if m.group(0).startswith("0") and len(m.group(0)) > 1
        else (" ".join(_DIGIT_WORDS[c] for c in m.group(0)) if len(m.group(0)) >= 5 else _speak_number_group(m.group(0))),
        t,
    )

    def _join_clause_lower(m: re.Match) -> str:
        tok = m.group(1)
        if re.match(r"^(?:R\s+D|S\s+C\s+C)$", tok, re.I):
            return ", " + tok
        if tok.lower().startswith("l tac") or tok.lower().startswith("a tac") or tok.lower().startswith("s tac"):
            return ", " + tok
        return ", " + tok[0].lower() + tok[1:]

    _META_TAIL_STOP_RE = re.compile(
        r"[.!]\s+(R\s+D|Incident|Code|Respond|Refer\s+to|Units|All\s+units|Clear|Additional|Handling|Any\s+unit|Confirm)\b",
        re.I,
    )
    if flow in ("continuous", "emergency"):
        t = re.sub(r"\bAll units,\s*all units[!.,]*", "All units all units,", t, flags=re.I)
        t = re.sub(r"\bis in distress\b", "in distress", t, flags=re.I)
        t = re.sub(r"\band requires immediate response\b", "", t, flags=re.I)
        t = _META_TAIL_STOP_RE.sub(_join_clause_lower, t)
        t = re.sub(r"[!]\s*(?=[A-Za-z0-9])", ", ", t)
        t = re.sub(r",\s+identify\b", " identify", t, flags=re.I)
    elif flow == "tight":
        t = _META_TAIL_STOP_RE.sub(_join_clause_lower, t)
        t = re.sub(r"!\s*(?=[A-Za-z0-9])", ", ", t)
    else:
        t = re.sub(
            r"[.!]\s+(R\s+D|Code\s+(?:two|three)|Refer\s+to)\b",
            _join_clause_lower,
            t,
            flags=re.I,
        )

    t = re.sub(r"\s+([,.;:!?])", r"\1", t)
    t = re.sub(r",\s*,+", ",", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def build_google_ssml(speech_text: str, urgency: str = "routine") -> str:
    prof = get_delivery_profile(urgency)
    rate_pct = int(round((float(prof.get("google_rate", 1.0)) - 1.0) * 100.0))
    pitch_st = float(prof.get("google_pitch", 0.0))
    brk_ms = int(prof.get("ssml_break_ms", 160))

    escaped = _xml_escape(speech_text or "")
    escaped = re.sub(r",\s+", f', <break time="{brk_ms}ms"/>', escaped)
    escaped = re.sub(r"!\s+", f' <break time="{max(45, brk_ms + 25)}ms"/>', escaped)

    rate_attr = f"{100 + rate_pct}%"
    pitch_attr = f"{pitch_st:+.1f}st"
    return f'<speak><prosody rate="{rate_attr}" pitch="{pitch_attr}">{escaped}</prosody></speak>'
