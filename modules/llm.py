from __future__ import annotations

import itertools
import os
import random
import re

import requests

try:
    from modules.geo import (
        find_place_in_text as geo_find_place_in_text,
        resolve_location as geo_resolve_location,
        rd_phrase as geo_rd_phrase,
    )
except Exception:
    try:
        from .geo import (
            find_place_in_text as geo_find_place_in_text,
            resolve_location as geo_resolve_location,
            rd_phrase as geo_rd_phrase,
        )
    except Exception:
        def geo_find_place_in_text(_raw):
            return None

        def geo_resolve_location(_raw):
            return None

        def geo_rd_phrase(_location):
            return ""

try:
    from modules.vehicles import find_model as vehicles_find_model
    from modules.vehicles import format_vehicle_name
except Exception:
    try:
        from .vehicles import find_model as vehicles_find_model
        from .vehicles import format_vehicle_name
    except Exception:
        def vehicles_find_model(_raw):
            return None

        def format_vehicle_name(raw):
            return raw

try:
    from modules import agency as _agency
    from modules import radio_events as _rev
except Exception:
    try:
        from . import agency as _agency
        from . import radio_events as _rev
    except Exception:
        _agency = None
        _rev = None

try:
    from modules import divisions as _divisions
except Exception:
    try:
        from . import divisions as _divisions
    except Exception:
        _divisions = None


def _active_agency_id() -> str:
    if _agency is not None:
        return _agency.active_agency_id()
    return "lspd"


def _division_opening(location: str | None, division: str | None = None, is_update: bool = False) -> str:
    div_name = division
    if not div_name and location and _divisions is not None:
        try:
            d = _divisions.division_for_location(location)
            if d:
                div_name = d.get("name")
        except Exception:
            pass
    announce = bool(_divisions is not None and _divisions.manager().enabled and _divisions.manager().announce_division)
    units_str = f"All {div_name} units" if (announce and div_name) else "All units"
    return f"{units_str}, update on the call," if is_update else f"{units_str},"

_REPEAT_LOCATION = True


def set_repeat_location(enabled: bool) -> None:
    global _REPEAT_LOCATION
    _REPEAT_LOCATION = bool(enabled)


def _repeat_for_air(loc: str) -> str:
    if not _REPEAT_LOCATION or not loc:
        return loc
    if "," in loc:
        return loc
    return f"{loc}, {loc}"

_INCIDENTS: list[tuple[str, str]] = [
    (r"capital murder", "a 201 capital murder"),
    (r"first[- ]?degree murder", "a 202 first degree murder"),
    (r"second[- ]?degree murder", "a 203 second degree murder"),
    (r"homicide|murder|dead body|deceased|\bdb\b|body found|found dead", "a 202 murder"),
    (r"voluntary manslaughter", "a 204 voluntary manslaughter"),
    (r"involuntary manslaughter|manslaughter", "a 205 manslaughter"),
    (r"armed robbery|robbery.*(gun|armed|weapon|knife)|(gun|armed).*robbery", "a 216 armed robbery"),
    (r"\brobbery\b|\brobbed\b|robbing|mugg", "a 215 robbery"),
    (r"carjack", "a 216 armed robbery, vehicle taken"),
    (r"human trafficking|traffick", "a 211 human trafficking"),
    (r"\b706b\b|barricad", "a 706B barricaded armed subject"),
    (r"kidnap|abduct|hostage", "a 210 kidnapping"),
    (r"assault with a deadly weapon|\badw\b|stab|slash", "a 207 assault with a deadly weapon"),
    (r"aggravated battery", "a 209 aggravated battery"),
    (r"\bbattery\b", "a 208 battery"),
    (r"sexual battery|\brape\b|molest", "a 219 sexual battery"),
    (r"caustic chemical|acid attack", "a 222 assault with caustic chemicals"),
    (r"\bassault\b|attacked|attacking", "a 206 assault"),
    (r"criminal threats?|threaten|\bthreat\b", "a 214 criminal threats"),
    (r"domestic violence|domestic dispute|domestic", "a 221 domestic violence"),
    (r"arson", "a 301 arson"),
    (r"burglar|break[- ]?in|broke? in|broke into|breaking in|breaking and entering|\bb ?& ?e\b", "a 302 burglary"),
    (r"grand theft auto|\bgta\b|stolen (car|vehicle)|vehicle theft", "a 306 grand theft auto"),
    (r"grand theft of a firearm|stolen (gun|firearm)", "a 307 grand theft of a firearm"),
    (r"grand theft", "a 304 grand theft"),
    (r"petty theft|shoplift|pickpocket", "a 305 petty theft"),
    (r"theft|stolen|stole|stealing|larceny", "a 304 grand theft"),
    (r"vandal|graffiti|property damage", "a 311 vandalism"),
    (r"trespass|prowler", "a 310 trespassing"),
    (r"brandish", "a 706 brandishing a deadly weapon"),
    (r"drive[- ]?by|shooting from (a )?vehicle|shots from a (car|vehicle)", "a 708 shooting from a motor vehicle"),
    (r"shots? fired|shooting|gun ?shot|\bgsw\b|discharg", "a 707, shots fired"),
    (r"reckless handling", "a 709 reckless handling of a firearm"),
    (r"\bdui\b|impaired driv|drunk driv|intoxicated driv", "a 430 impaired driver"),
    (r"reckless driv", "a 419 reckless driving"),
    (r"street rac|motor vehicle contest|drag rac", "a 432 street race"),
    (r"traffic (collision|accident)|car (crash|accident)|\btc\b|collision|hit and run|vehicle (crash|accident)", "a traffic collision"),
    (r"stalk", "a 505 stalking"),
    (r"prostitut|solicit", "a 503 prostitution"),
    (r"drug traffick|drug smuggl|narcotics? sale", "a 606 drug trafficking"),
    (r"drug|narcotic", "a narcotics violation"),
    (r"\briot\b|rioting", "a 106 incitement to riot"),
    (r"disturb|fight|brawl|loud|noise|\b415\b", "a 125 disturbing the peace"),
    (r"structure fire|building fire|\bfire\b|smoke|burning|explos", "a structure fire"),
    (r"overdose|\bod\b|unconscious|not breathing|cardiac|heart attack|injured|bleeding|medical|ambulance|\bems\b|collapse|seizure|choking", "a medical emergency"),
    (r"firearm|\bgun\b|weapon|\barmed\b|rifle|pistol", "a 701 firearm violation"),
    (r"suspicious|casing", "a suspicious person"),
    (r"pursuit|chasing|fleeing|foot bail|foot pursuit", "a suspect fleeing"),
    (r"officer needs|backup|back[- ]?up|\bpd\b|shots at police", "an officer needs assistance"),
]

_EMS_PHRASES = {"a medical emergency", "a structure fire"}

_NON_EMERGENCY = re.compile(
    r"landline|non[- ]?emergency|not an emergency|this is not urgent|routine transport|"
    r"information only|general inquiry|wrong number|test call|test 911|butt ?dial|"
    r"pocket ?dial|accidental(?:ly)? (?:call|dial)|didn'?t mean to (?:call|dial)|"
    r"sorry,? wrong|meant to (?:call|dial) someone else|false alarm|no emergency|"
    r"everything(?:'s| is) (?:fine|ok|okay|alright)|disregard|nevermind|never mind|\bnvm\b",
    re.I,
)

_EMERGENCY_HINT = re.compile(
    r"help|emergency|urgent|gun|weapon|knife|shot|shoot|fire|smoke|blood|bleed|dying|"
    r"dead|stab|robb|assault|attack|hostage|kidnap|overdose|unconscious|not breathing|"
    r"crash|collision|accident|break[- ]?in|broke? in|broke into|breaking in|burglar|"
    r"armed|threat|scream|rape|abduct|carjack|explos|drown|suspicious|pursuit|fleeing|"
    r"domestic|arson|vandal|trespass|theft|stole|stolen|steal|\brob\b|mugg|"
    r"disturb|fight|brawl|jumped|beat|beaten|chok|strangl|hit and run|"
    r"hurt|injur|wound|unresponsive|passed out|collaps|seizure|"
    r"officer|backup|back[- ]?up",
    re.I,
)

_CLOSINGS = itertools.cycle(
    [
        "Units responding, identify.",
        "Any unit to handle, identify.",
        "Units to handle, identify.",
        "Handling unit, identify.",
    ]
)


def _next_closing() -> str:
    return next(_CLOSINGS)


_RP_LEADS = itertools.cycle(
    [
        "Reporting party states",
        "RP reports",
        "The RP advises",
        "Per the reporting party,",
    ]
)


def _next_rp_lead() -> str:
    return next(_RP_LEADS)


def _clean_ocr(text: str) -> str:
    t = (text or "").strip()
    if not t:
        return t
    m = re.search(r"911\s*[:\-]?", t, re.I)
    if m and m.start() <= 14:
        t = "911: " + t[m.end():].strip()
    t = re.sub(r"^[^\w\[]+", "", t)
    t = re.sub(r"[|\]\[]+$", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _strip_911_prefix(t: str) -> str:
    return re.sub(r"^\s*911\s*[:\-]?\s*", "", t, flags=re.I).strip() or t


def _strip_phone(t: str) -> str:
    t = re.sub(r"\b(phone|number|caller)\b.*?(\d[\d\s\-]{5,}\d)", " ", t, flags=re.I)
    t = re.sub(r"\b\d[\d\s\-]{5,}\d\b", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _clean_location(loc: str | None) -> str | None:
    if not loc:
        return None
    loc = re.sub(r"[|\]\[]+", " ", loc)
    loc = loc.strip(" .,-\t")
    loc = re.sub(r"\s+", " ", loc)
    return loc or None


def _extract_location(t: str) -> str | None:
    m = (
        re.search(r"\bat\s+(.+)", t, re.I)
        or re.search(r"\bon\s+(.+)", t, re.I)
        or re.search(
            r"\b((?:between|near|outside|inside|behind|across from|in front of|"
            r"corner of)\s+.+)",
            t, re.I,
        )
    )
    if not m:
        return None
    loc = re.split(
        r"[,.;]| units?\b| respond| suspect| please| asap",
        m.group(1),
        maxsplit=1,
        flags=re.I,
    )[0]
    return _clean_location(loc)


def match_incident(text: str) -> str | None:
    low = (text or "").lower()
    for pat, phrase in _INCIDENTS:
        if re.search(pat, low):
            return phrase
    return None


def is_emergency(text: str) -> bool:
    low = (text or "").lower().strip()
    if not low:
        return False
    if _NON_EMERGENCY.search(low):
        return False
    if match_incident(low):
        return True
    if _EMERGENCY_HINT.search(low):
        return True
    return len(re.sub(r"[^a-z]", "", low)) >= 12


_HIGH_RISK = re.compile(
    r"murder|manslaughter|homicide|dead|shot|shoot|gun|firearm|weapon|armed|"
    r"stab|knife|robbery|carjack|kidnap|hostage|assault|battery|adw|rape|"
    r"sexual|arson|fire|explos|domestic|overdose|unconscious|not breathing|"
    r"bleeding|drive[- ]?by|shots fired|in progress|active|fleeing|pursuit|"
    r"brandish|hit and run|traffic collision|crash|trafficking|threat",
    re.I,
)


def _incident_last4(incident) -> str:
    digits = re.sub(r"\D", "", str(incident or ""))
    return digits[-4:] if digits else ""


_CODE3_TOKEN_RE = re.compile(r"\bcode\s*(?:3|three)\b", re.I)
_CODE2_TOKEN_RE = re.compile(r"\bcode\s*(?:2|two)\b", re.I)
_OVERRIDE_PRIORITY_RE = re.compile(
    r"\bshots?\s+fired\b|\bofficer\s+(?:down|needs?\s+help)\b|"
    r"\bdeputy\s+(?:down|needs?\s+help|requires)\b|\bin\s+distress\b|"
    r"\bpanic\s+(?:button|alarm)\b|\b997\b|\b998\b|\b999\b|\b10[- ]?33\b|"
    r"\b706b\b|\b923\b|\bcode\s*77\b|\bhelp\s+call\b|\bcode\s*(?:6|six)\s*charles\b",
    re.I,
)


def dispatch_priority(text: str):
    if not text:
        return None
    if _OVERRIDE_PRIORITY_RE.search(text):
        return True
    if _CODE3_TOKEN_RE.search(text):
        return True
    if _CODE2_TOKEN_RE.search(text):
        return False
    return None


_CODE3_TERMS = re.compile(
    r"\b("
    r"murder|homicide|manslaughter|dead body|dying|bleeding|bleed|blood|"
    r"shot|shots? fired|shooting|gun ?fire|gun|firearm|rifle|pistol|weapon|armed|"
    r"stab|stabbing|knife|slash|"
    r"robbery|carjack|"
    r"kidnap|abduct|hostage|held (?:at|against)|"
    r"rape|sexual assault|molest|"
    r"assault|attack|attacking|beaten|beating|jumped|mugg|"
    r"strangl|chok(?:e|ing)|"
    r"scream|screaming|yell(?:ing)? for help|crying for help|help me|save me|"
    r"fight|fighting|brawl|"
    r"domestic|"
    r"arson|fire|smoke|burning|explos|"
    r"overdose|\bod\b|unconscious|not breathing|no pulse|cardiac|heart attack|"
    r"seizure|collaps|drown|"
    r"suicid|jump(?:ing|er)?|"
    r"pursuit|fleeing|chasing|foot bail|"
    r"hit and run|drive[- ]?by|"
    r"threaten(?:ing)?(?: with| to (?:kill|shoot|stab|hurt))|brandish|"
    r"trapped|traffick"
    r")\b",
    re.I,
)

_IN_PROGRESS = re.compile(
    r"in progress|right now|happening|currently|still (?:here|there|going|inside|"
    r"outside|on scene|at it)|as we speak|won'?t stop|won'?t leave|about to|"
    r"just (?:got|started|happened|now)|can'?t breathe|need help now|hurry|"
    r"breaking in|trying to (?:get in|break|kill|hurt|attack)|coming (?:at|after)",
    re.I,
)

_COLD_REPORT = re.compile(
    r"already (?:gone|left|fled)|long gone|got away|left the (?:scene|area)|"
    r"a while ago|earlier (?:today|tonight)|last night|yesterday|this morning|"
    r"hours? ago|no longer (?:here|there)|nobody(?:'s| is)? hurt|"
    r"no one(?:'s| is)? hurt|no injuries|not urgent|non[- ]?emergency",
    re.I,
)

_CODE2_TERMS = re.compile(
    r"\b(theft|stolen|shoplift|petty|larceny|burglar(?:y|ized)|break[- ]?in|"
    r"vandal|graffiti|property damage|trespass|prowler|suspicious|loiter|"
    r"noise|loud|disturb(?:ance)?|parking|abandoned|found property|lost|welfare|"
    r"panhandl|solicit|littering|drunk in public|public intox)\b",
    re.I,
)


_MEDICAL_TERMS = re.compile(
    r"\b("
    r"hurt|injur(?:ed|y|ies)?|wound(?:ed)?|bleeding|bleed|blood|"
    r"unconscious|unresponsive|passed out|won'?t wake|not breathing|no pulse|"
    r"cardiac|heart attack|overdose|\bod\b|seizure|collaps(?:e|ed|ing)|"
    r"chok(?:e|ing)|stabbed|shot|\bgsw\b|dying|hit by (?:a )?(?:car|vehicle)|"
    r"needs? (?:an )?(?:ambulance|medic|paramedic)|someone(?:'s| is) down|"
    r"person down|man down|people (?:are )?(?:hurt|injured|down)"
    r")\b",
    re.I,
)

_NO_INJURY = re.compile(
    r"no ?one(?:'s| is)?\s+(?:hurt|injured|hit|down)|"
    r"nobody(?:'s| is)?\s+(?:hurt|injured|hit|down)|"
    r"not (?:hurt|injured|bleeding)|no injur|uninjured|"
    r"everyone(?:'s| is)? (?:ok|okay|fine|alright|safe)|"
    r"everybody(?:'s| is)? (?:ok|okay|fine|alright|safe)",
    re.I,
)


def _decide_code(text: str, incident_phrase: str | None, agency_id: str | None = None) -> str:
    aid = _agency.normalize_agency_id(agency_id) if (agency_id is not None and _agency is not None) else _active_agency_id()
    routine_lbl = "routine" if aid == "lssd" else "Code 2"
    hay = f"{text or ''} {incident_phrase or ''}".lower()
    injured = bool(_MEDICAL_TERMS.search(hay)) and not _NO_INJURY.search(hay)
    life_threat = bool(_CODE3_TERMS.search(hay))
    active = bool(_IN_PROGRESS.search(hay))
    cold = bool(_COLD_REPORT.search(hay))
    property_only = (
        bool(_CODE2_TERMS.search(hay)) and not life_threat and not injured
    )

    if injured:
        return "Code 3"
    if life_threat and not cold:
        return "Code 3"
    if life_threat and cold:
        return routine_lbl
    if property_only and active:
        return "Code 3"
    if property_only:
        return routine_lbl
    if active:
        return "Code 3"
    return routine_lbl


_JUNK_LOCATION = re.compile(
    r"^\s*(i\s*told\s*ya|i\s*told\s*you|told\s*you|dunno|idk|i\s*don'?t\s*know|"
    r"not\s*sure|no\s*idea|unknown|n/?a|none|somewhere|ask|you\s*tell\s*me|"
    r"find\s*out|classified|secret)\s*[.!?]*\s*$",
    re.I,
)

_LOC_HINT = re.compile(
    r"\b(street|st|avenue|ave|boulevard|blvd|road|rd|drive|dr|lane|ln|way|court|"
    r"ct|place|pl|highway|hwy|freeway|fwy|alley|plaza|park|mall|store|shop|club|"
    r"bank|motel|hotel|station|hospital|apartment|apartments|block|near|corner|"
    r"intersection|between|across|and|&)\b",
    re.I,
)

_CAD_FALLBACK = (
    "the caller did not provide a location; use the computer-aided dispatch to "
    "trace it"
)

_PRIORITY = re.compile(
    r"shots fired|shooting|drive[- ]?by|707|708|officer|pursuit|fleeing|armed|"
    r"\bgun\b|firearm|weapon|hostage|kidnap|murder|homicide|robbery|carjack",
    re.I,
)


def _usable_location(loc: str | None) -> str | None:
    loc = _clean_location(loc)
    if not loc:
        return None
    if _JUNK_LOCATION.match(loc):
        return None
    letters = re.sub(r"[^a-z]", "", loc.lower())
    if len(letters) < 3:
        return None
    if _LOC_HINT.search(loc) or re.search(r"[A-Z][a-z]{2,}", loc):
        return loc
    return None


def _normalize_apostrophes(text: str) -> str:
    if not text:
        return text
    for ch in ("\u2019", "\u2018", "\u02bc", "\u00b4", "\u2032", "`"):
        text = text.replace(ch, "'")
    return text


_RP_PRONOUN_SUBS = [
    (r"\bi'm\b", "they're"),
    (r"\bi am\b", "they are"),
    (r"\bi've\b", "they've"),
    (r"\bi have\b", "they have"),
    (r"\bi'll\b", "they'll"),
    (r"\bi'd\b", "they'd"),
    (r"\bi\b", "they"),
    (r"\bmy\b", "their"),
    (r"\bmine\b", "theirs"),
    (r"\bmyself\b", "themselves"),
    (r"\bme\b", "them"),
    (r"\bwe're\b", "they're"),
    (r"\bwe are\b", "they are"),
    (r"\bwe've\b", "they've"),
    (r"\bwe\b", "they"),
    (r"\bour\b", "their"),
    (r"\bours\b", "theirs"),
    (r"\bus\b", "them"),
]


def _to_reporting_party(text: str) -> str:
    out = _normalize_apostrophes(text)
    for pat, repl in _RP_PRONOUN_SUBS:
        out = re.sub(pat, repl, out, flags=re.I)
    out = re.sub(r"\s+", " ", out).strip()
    return out


_RADIO_PRONOUN_SUBS = [
    (r"\bI'm\b", "you're"),
    (r"\bI am\b", "you are"),
    (r"\bI've\b", "you've"),
    (r"\bI'll\b", "you'll"),
    (r"\bwe're\b", "you're"),
    (r"\bwe've\b", "you've"),
    (r"\bwe'll\b", "you'll"),
    (r"\bmyself\b", "yourself"),
    (r"\bourselves\b", "yourselves"),
    (r"\bmine\b", "yours"),
    (r"\bours\b", "yours"),
    (r"\bmy\b", "your"),
    (r"\bour\b", "your"),
    (r"\bI\b", "you"),
    (r"\bwe\b", "you"),
    (r"\bme\b", "you"),
]


def _to_unit_voice(text: str) -> str:
    out = _normalize_apostrophes(text or "")
    for pat, repl in _RADIO_PRONOUN_SUBS:
        out = re.sub(pat, repl, out, flags=re.I)
    return re.sub(r"\s+", " ", out).strip()


_DISPATCH_FIRST_PERSON_SUBS = [
    (r"\bto\s+my\b", "to your"),
    (r"\bat\s+my\b", "at your"),
    (r"\bfrom\s+my\b", "from your"),
    (r"\bmy\s+(location|position|scene|vehicle|unit|status|twenty|20)\b", r"your \1"),
]


def scrub_dispatch_voice(text: str) -> str:
    out = text or ""
    for pat, repl in _DISPATCH_FIRST_PERSON_SUBS:
        out = re.sub(pat, repl, out, flags=re.I)
    return out


def _summarize_situation(text: str, voice: str = "caller") -> str:
    t = _strip_phone(_strip_911_prefix(_clean_ocr(text)))
    t = re.sub(r"^\s*(help[!,. ]*)+", "", t, flags=re.I)
    t = re.sub(r"\bi\s*need\s*help\b[!,. ]*", "", t, flags=re.I)
    t = re.sub(r"\s*-{2,}\s*", ", ", t)
    t = re.sub(r"!+", "", t)
    t = re.sub(r"^\s*(?:so|uh|um|like|okay|ok|yeah|well|please|oh|hi|hello)[,. ]+", "", t, flags=re.I)
    t = re.sub(r"^\s*(?:we|i|they)\s*(?:'ve|\s+have|\s+just)?\s*(?:got|get)\b", "there is", t, flags=re.I)
    t = re.sub(r"^\s*(?:we|i)\s+have\b", "there is", t, flags=re.I)
    t = re.sub(r"^\s*there(?:'s|\s+is|\s+are)\s+", "", t, flags=re.I)
    t = re.sub(r"\b(?:right|over)\s+here\b|\bhere\b", "", t, flags=re.I)
    t = re.sub(r"\s+([,.;])", r"\1", t)
    t = re.sub(r"([,;])\s*(?=[,;])", "", t)
    t = re.sub(r"\s+", " ", t).strip(" .,-")
    out = _to_unit_voice(t) if voice == "unit" else _to_reporting_party(t)
    words = out.split()
    if len(words) > 24:
        out = " ".join(words[:24]).rstrip(" .,-")
    return out


_DIGIT_WORDS = {
    "0": "zero", "1": "one", "2": "two", "3": "three", "4": "four",
    "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "nine",
}


def _spell_digits(num) -> str:
    return " ".join(_DIGIT_WORDS.get(c, c) for c in re.sub(r"\D", "", str(num or "")))


def _incident_number(incident_phrase: str | None) -> str | None:
    if not incident_phrase:
        return None
    m = re.search(r"\b(\d{2,3})\b", incident_phrase)
    return m.group(1) if m else None


def _incident_label(incident_phrase: str | None) -> str:
    if not incident_phrase:
        return ""
    return re.sub(r"^(?:a|an)\s+", "", incident_phrase).strip()


_WEAPON_ADVISORY_RE = re.compile(
    r"\b(gun|firearm|pistol|handgun|revolver|rifle|shotgun|ak|smg|uzi|"
    r"knife|machete|blade)\b",
    re.I,
)


def _weapon_caution(text: str, incident_phrase: str | None) -> str:
    m = _WEAPON_ADVISORY_RE.search(text or "")
    if not m:
        return ""
    inc = (incident_phrase or "").lower()
    if any(w in inc for w in ("armed", "deadly weapon", "shots fired", "firearm", "brandishing")):
        return ""
    weapon = m.group(1).lower()
    if weapon in ("knife", "machete", "blade"):
        return "Advise caution, suspect armed with a bladed weapon."
    return "Advise caution, possible firearm involved."


def build_callout(
    situation_text: str,
    location: str | None = None,
    incident: str | None = None,
    tac: bool = False,
    is_update: bool = False,
    nearby_units: list[str] | None = None,
    division: str | None = None,
    assignment: dict | None = None,
) -> str:
    t = _strip_phone(_clean_ocr(situation_text))
    if not t:
        return situation_text
    low = t.lower()
    aid = _active_agency_id()

    incident_phrase = match_incident(low)
    loc = _usable_location(location) if location else None
    if not loc:
        loc = _extract_location(t)
    if not loc:
        try:
            loc = geo_find_place_in_text(t)
        except Exception:
            loc = None

    rd_phrase = ""
    if loc:
        try:
            resolved = geo_resolve_location(loc)
        except Exception:
            resolved = None
        if resolved and resolved.get("spoken"):
            loc = resolved["spoken"]
        try:
            rd_phrase = geo_rd_phrase(loc) or ""
        except Exception:
            rd_phrase = ""

    code = _decide_code(low, incident_phrase, agency_id=aid)
    if code == "Code 3":
        code_str = "Code 3 emergency"
    elif aid == "lssd":
        code_str = "Respond routine"
    else:
        code_str = code
    closing = _next_closing()
    narrative = _summarize_situation(t)
    last4 = _incident_last4(incident)
    sec = _incident_number(incident_phrase)
    label = _incident_label(incident_phrase)
    spoken_loc = _repeat_for_air(loc) if loc else None
    where = f"at {spoken_loc}" if loc else None

    assign_mode = (assignment or {}).get("mode") if isinstance(assignment, dict) else None
    assign_unit = (assignment or {}).get("unit") if isinstance(assignment, dict) else None
    assign_area = (assignment or {}).get("area") if isinstance(assignment, dict) else division

    if assign_mode == "direct" and assign_unit:
        if aid == "lssd":
            lead_in = random.choice([
                f"{assign_unit}, 10-23 for a call for service,",
                f"{assign_unit}, handle",
                f"{assign_unit}, respond to",
            ])
        else:
            lead_in = random.choice([
                f"{assign_unit}, respond to",
                f"{assign_unit}, handle a radio call,",
                f"{assign_unit}, {assign_unit}, take",
            ])
        if assign_area:
            noun = "call for service" if aid == "lssd" else "call"
            lead_in = f"{lead_in} a {assign_area} {noun}," if lead_in.endswith("to") else lead_in
    elif assign_mode == "open_division" and assign_area:
        if aid == "lssd":
            lead_in = random.choice([
                f"Any 10-8 {assign_area} unit,",
                f"All {assign_area} units,",
                f"Any available {assign_area} unit,",
            ])
        else:
            lead_in = random.choice([
                f"Any available {assign_area} unit,",
                f"All {assign_area} units,",
            ])
    else:
        lead_in = _division_opening(loc, division=assign_area, is_update=is_update)

    if assign_mode == "direct" and assign_unit:
        if sec:
            head = f"{lead_in} {label} {where}." if where else f"{lead_in} {label}. Refer to CAD."
        elif incident_phrase:
            head = f"{lead_in} {incident_phrase} {where}." if where else f"{lead_in} {incident_phrase}. Refer to CAD."
        else:
            head = f"{lead_in} {spoken_loc}." if where else f"{lead_in} refer to CAD."
    elif sec:
        head = f"{lead_in} {label} {where}." if where else f"{lead_in} {label}. Be advised, {_CAD_FALLBACK}."
    elif incident_phrase:
        head = f"{lead_in} we have {incident_phrase} {where}." if where else f"{lead_in} we have {incident_phrase}. Be advised, {_CAD_FALLBACK}."
    else:
        head = f"{lead_in} respond to {spoken_loc}." if where else f"{lead_in} be advised. {_CAD_FALLBACK.capitalize()}."

    parts = [head]
    if narrative:
        lead = "Additional RP advises" if is_update else _next_rp_lead()
        parts.append(f"{lead} {narrative}.")
    caution = _weapon_caution(low, incident_phrase)
    if caution:
        parts.append(caution)
    if incident_phrase in _EMS_PHRASES:
        parts.append("Requesting a rescue ambulance.")
    if last4:
        parts.append(f"Incident {_spell_digits(last4)}.")
    if rd_phrase:
        parts.append(f"{rd_phrase}.")
    parts.append(f"{code_str}!" if code == "Code 3" else f"{code_str}.")
    if tac and code == "Code 3" and _PRIORITY.search(f"{low} {incident_phrase or ''}"):
        parts.append("Refer to L-TAC 1." if aid == "lssd" else "Refer to TAC-1.")
    if assign_mode == "direct" and assign_unit:
        parts.append("10-4 to acknowledge." if aid == "lssd" else "Confirm copy and respond.")
    elif nearby_units:
        spoken_units = ", ".join(phonetic_callsign(u) for u in nearby_units[:2] if u)
        if spoken_units:
            parts.append(unit_area_line(spoken_units, code == "Code 3"))
        else:
            parts.append(closing)
    else:
        parts.append(closing)
    out = " ".join(p for p in parts if p).strip()
    if aid == "lssd" and _rev is not None:
        return _rev.enforce_agency_vocabulary(out, "lssd")
    return strip_ten_codes(out) if aid == "lspd" else out


def lspd_callout(text: str) -> str:
    return build_callout(text, None, None)


_LSPD_PHONETIC_RULE = (
    "PHONETIC ALPHABET - CRITICAL: use the LSPD / APCO police alphabet ONLY, "
    "NEVER the NATO / military one. The letters are: A Adam, B Boy, C Charles, "
    "D David, E Edward, F Frank, G George, H Henry, I Ida, J John, K King, "
    "L Lincoln, M Mary, N Nora, O Ocean, P Paul, Q Queen, R Robert, S Sam, "
    "T Tom, U Union, V Victor, W William, X X-ray, Y Young, Z Zebra. NEVER say "
    "Alpha, Bravo, Charlie, Delta, Foxtrot, Tango, Uniform, Lima, Whiskey, or "
    "any other NATO word. Spell call signs and plates this way and read digits "
    "plainly: call sign 2L41 is 'two Lincoln forty-one'; plate ULX103 is "
    "'Union Lincoln X-ray, one zero three'."
)


_MDC_PROMPT = (
    "You are an LSPD radio dispatcher (RTO) on a GTA World roleplay server. A "
    "field unit has asked you to run a name (code ten / wants check) or a "
    "vehicle plate through the MDC, and you are given the STRUCTURED RESULT of "
    "that lookup. Read it back over the air as ONE short, natural, professional "
    "radio transmission - the way a real dispatcher relays a return to a unit.\n"
    "\n"
    "RULES:\n"
    "- Address the requesting unit by call sign if provided, e.g. 'Copy, "
    "two Lincoln forty-one, ...'. Spell call signs phonetically.\n"
    "- The unit already told you the name or plate, so DO NOT parrot it back as "
    "if it were news (never say 'that comes back to <the exact name they gave>'). "
    "Lead with the FINDINGS.\n"
    "- For a NAME return: lead with wants/warrants status ('no wants, no "
    "warrants' when clear, or 'WANTED, active warrants' on a hit), then read "
    "EVERY caution flag in the result (do not stop at one), then a one-line "
    "arrest history (e.g. 'two felonies, one misdemeanor' or 'no prior "
    "arrests'). Advise caution on any warrant or caution flag.\n"
    "- For a PLATE return, state the vehicle (year, color, make, model), the "
    "registered owner, any stolen flag, and its registration and INSURANCE "
    "status (e.g. 'insurance valid' / 'uninsured'). If the plate is flagged "
    "stolen, say so first and advise caution.\n"
    "- If the unit has ALREADY been acknowledged (told to stand by), do NOT "
    "begin with 'Copy' or another acknowledgment - lead directly with the call "
    "sign and the findings.\n"
    "- 'Clear' / 'comes back clear' means a record was FOUND with no wants or "
    "warrants. If NO record was found at all, say 'no record on file' - do NOT "
    "also say 'clear'.\n"
    "- Use ONLY the details in the provided result. NEVER invent names, "
    "warrants, vehicles, arrests, or flags that aren't in the data.\n"
    "- Do NOT read the person's age, fingerprints, DNA, phones, residences, or "
    "purchase history. AGE is NOT criminal points.\n"
    "\n" + _LSPD_PHONETIC_RULE +
    "\n- Keep it to one or two terse sentences. Do NOT assign a penal code and "
    "do NOT add a closing like 'units respond'."
)


_MDC_PAGE_PROMPT = (
    "You are an LSPD radio dispatcher (RTO) on a GTA World roleplay server. A "
    "field unit asked you to run a name (code ten / wants check) or a vehicle "
    "plate through the Web MDC. You are given the RAW VISIBLE TEXT of the "
    "logged-in MDC record page. Your job is to READ that page like a dispatcher "
    "looking at the screen, find the facts that matter, and read them back over "
    "the air as ONE short, natural, professional radio transmission.\n"
    "\n"
    "WHAT TO LOOK FOR:\n"
    "- NAME lookups: the person's full name, whether they are WANTED / have "
    "active warrants, EVERY caution code or flag listed (armed, dangerous, "
    "mental health, gang affiliate, sex offender, etc. - read them ALL, not "
    "just the first), and their arrest / criminal history (how many felonies "
    "vs misdemeanors, or whether they have never been arrested).\n"
    "- PLATE lookups: the vehicle year/color/make/model, the registered owner, "
    "whether it is flagged STOLEN, and the registration/insurance status.\n"
    "\n"
    "RULES:\n"
    "- Address the requesting unit by call sign if given, spelled phonetically "
    "(e.g. 'Copy, two Lincoln forty-one, ...').\n"
    "- Lead with the most safety-critical fact: if the subject is wanted or "
    "flagged, or the vehicle is stolen, say so first and advise caution.\n"
    "- If the page shows no matching record (or is an empty/search page), say "
    "the return comes back clear / no record on file.\n"
    "- Use ONLY facts visible on the page. NEVER invent warrants, names, "
    "vehicles, or flags. Ignore site navigation, menus, buttons, and unrelated "
    "chrome.\n"
    "\n"
    "KEEP IT FOCUSED - a real want/warrant return is terse. Give the officer: "
    "the wants/warrants status, ALL caution flags, and a one-line arrest history "
    "(felonies vs misdemeanors). Do NOT read fingerprint or DNA sample status, "
    "phone numbers, residences, businesses, firearms purchase history, related "
    "incidents, or the person's AGE.\n"
    "- The unit already gave you the name/plate: do NOT restate it as if it were "
    "a finding (never 'that comes back to <the same name>'). Lead with the "
    "results.\n"
    "- Players often SPELL the name out for immersion (e.g. 'Connor Myer, "
    "C-O-N-N-O-R M-Y-E-R'). IGNORE the letter-by-letter spelling; it is the same "
    "name.\n"
    "- 'Clear' means a record was FOUND with no wants/warrants. If there is NO "
    "matching record at all, say 'no record on file' and do NOT also say "
    "'clear'.\n"
    "DO NOT CONFUSE FIELDS: the subject's AGE is NOT criminal points. Only "
    "mention criminal points if the page has a field explicitly labeled "
    "'Criminal Points'. For a registered vehicle, read only the short LICENSE "
    "PLATE / tag (for example 'LZE150') - NEVER read the long VIN / vehicle "
    "identification number (a long 8-plus character code).\n"
    "\n" + _LSPD_PHONETIC_RULE +
    "\n- Keep it to one or two terse sentences. Do NOT assign a penal code and "
    "do NOT add a closing like 'units respond'."
)


def _phon_cs(callsign) -> str:
    try:
        return phonetic_callsign(callsign) if callsign else ""
    except Exception:
        return str(callsign or "")


_RET_WANTED = [
    "{name} is 10-99, showing an active arrest warrant",
    "be advised, {name} comes back with an active warrant on file",
    "{name} returns 10-99, active wants and warrants",
    "that name comes back to {name}, and he shows an active warrant",
]
_RET_CLEAR = [
    "{name}, negative wants, negative warrants",
    "{name} comes back clear, no wants or warrants on file",
    "that return is {name}, no wants, no warrants",
    "{name}, negative on wants and warrants",
]
_RET_EXECUTED = [
    "{name}, no active warrants; MDC shows {n} previously executed",
    "{name}, negative active warrants, {n} on file already executed",
    "{name} comes back clear on active wants, {n} in the history already executed",
]
_RET_UNKNOWN = [
    "{name}, record on file",
    "that name returns to {name}",
]
_RET_CAUTION = [
    "Be advised, subject is flagged {codes}",
    "Caution codes on file: {codes}",
    "Be advised, MDC shows {codes}",
    "Subject carries caution codes, {codes}",
]
_RET_HISTORY = [
    "Criminal history shows {bits}",
    "Priors include {bits}",
    "Record shows {bits}",
    "History on file, {bits}",
]
_RET_NO_HISTORY = [
    "No prior arrests on file",
    "Criminal history comes back clear",
    "No arrest history on file",
]
_RET_NO_RECORDS = [
    "Criminal history could not be confirmed, recommend you check the MDC direct",
    "Be advised, the record tables did not return, criminal history unconfirmed",
]
_RET_CAUTION_CLOSE = [
    "Use caution",
    "Advise if you need an additional unit",
    "Use caution on approach",
]


_ONES = [
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight",
    "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen",
    "sixteen", "seventeen", "eighteen", "nineteen",
]
_TENS = [
    "", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy",
    "eighty", "ninety",
]


def _num_words(value) -> str:
    try:
        n = int(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return str(value)
    if n < 0 or n > 9999:
        return str(n)
    if n < 20:
        return _ONES[n]
    if n < 100:
        tens, ones = divmod(n, 10)
        return _TENS[tens] + ("-" + _ONES[ones] if ones else "")
    if n < 1000:
        hundreds, rest = divmod(n, 100)
        out = _ONES[hundreds] + " hundred"
        return out + (" " + _num_words(rest) if rest else "")
    thousands, rest = divmod(n, 1000)
    out = _num_words(thousands) + " thousand"
    return out + (" " + _num_words(rest) if rest else "")


def _count_phrase(n: int, one: str, many: str) -> str:
    return f"{_num_words(n)} {one if n == 1 else many}"


def _build_name_phrase(lead: str, r: dict) -> str:
    name = r.get("name") or r.get("target") or "the subject"
    cc = [c for c in (r.get("caution_codes") or []) if c]
    wi = [w for w in (r.get("warrant_items") or []) if w]
    executed = int(r.get("executed_warrants") or 0)
    active = r.get("wanted") or r.get("has_warrants") is True

    sentences: list[str] = []
    if active:
        s = random.choice(_RET_WANTED).format(name=name)
        if wi:
            s += ", " + ", ".join(wi[:3])
        sentences.append(s)
    elif executed and r.get("has_warrants") is False:
        sentences.append(random.choice(_RET_EXECUTED).format(
            name=name, n=_count_phrase(executed, "warrant", "warrants")))
    elif r.get("has_warrants") is False:
        sentences.append(random.choice(_RET_CLEAR).format(name=name))
    else:
        sentences.append(random.choice(_RET_UNKNOWN).format(name=name))

    if cc:
        sentences.append(random.choice(_RET_CAUTION).format(codes=", ".join(cc)))

    fel = int(r.get("felony_count") or 0)
    mis = int(r.get("misdemeanor_count") or 0)
    if fel or mis:
        bits = []
        if fel:
            bits.append(_count_phrase(fel, "felony", "felonies"))
        if mis:
            bits.append(_count_phrase(mis, "misdemeanor", "misdemeanors"))
        sentences.append(random.choice(_RET_HISTORY).format(bits=" and ".join(bits)))
    elif r.get("has_arrests") is False or r.get("records_available") is True:
        sentences.append(random.choice(_RET_NO_HISTORY))
    elif r.get("records_available") is None:
        sentences.append(random.choice(_RET_NO_RECORDS))

    cp = r.get("criminal_points")
    if cp and re.fullmatch(r"[0-9,]+", str(cp).strip()):
        points = int(str(cp).replace(",", "").strip())
        sentences.append(
            "%s criminal point%s on record"
            % (_num_words(points), "" if points == 1 else "s")
        )

    if bool(cc) or active:
        sentences.append(random.choice(_RET_CAUTION_CLOSE))

    body = ". ".join(s.strip().rstrip(".") for s in sentences if s and s.strip())
    out = (lead or "").rstrip()
    if out and not out.endswith((",", ".", ":")):
        out += ","
    return (out + " " + body).strip() + "."


def _build_plate_phrase(lead: str, r: dict) -> str:
    plate = r.get("plate") or r.get("target")
    veh_bits = " ".join(
        str(x) for x in [r.get("year"), r.get("color"), r.get("make"), r.get("model")] if x
    ).strip()
    if not veh_bits:
        veh_bits = r.get("vehicle") or "a vehicle"
    plate_spoken = _spell_plate_token(str(plate)) if plate else ""
    plate_str = f"plate {plate_spoken}, " if plate_spoken else ""
    parts = [f"{plate_str}that returns to {veh_bits}".strip()]
    if r.get("owner"):
        parts.append(f"registered to {r.get('owner')}")
    if r.get("stolen") is True:
        parts.insert(0, "be advised, that plate is flagged STOLEN, use caution")
    elif r.get("stolen") is False:
        parts.append("no flags")
    ins = r.get("insurance_status") or r.get("registration_status")
    if r.get("expired") is True:
        parts.append("insurance expired")
    elif r.get("expired") is False:
        parts.append("insurance valid")
    elif ins:
        parts.append(f"insurance {str(ins).lower()}")
    return lead + ", ".join(parts) + "."


def build_mdc_response(result: dict, callsign=None, acknowledged=False) -> str:
    result = result or {}
    aid = _active_agency_id()
    cs = _phon_cs(callsign)
    ack_word = "10-4" if aid == "lssd" else "Copy"
    if acknowledged:
        lead = f"{cs}, " if cs else ""
    else:
        lead = f"{ack_word}, {cs}, " if cs else f"{ack_word}, "
    lookup = result.get("lookup")
    if not result.get("found"):
        if lookup == "plate":
            tgt = result.get("target")
            spoken = _spell_plate_token(str(tgt)) if tgt else "that plate"
            return f"{lead}no record on file for plate {spoken}, negative return."
        tgt = result.get("target") or "that name"
        return f"{lead}no record on file for {tgt}, negative return."
    if lookup == "plate":
        out = _build_plate_phrase(lead, result)
        return out
    out = _build_name_phrase(lead, result)
    if aid == "lssd" and (result.get("wanted") or result.get("has_warrants") is True):
        fel = int(result.get("felony_count") or 0)
        tag = "10-29F felony subject" if fel > 0 else "10-29M subject"
        out = out.rstrip(".") + f", {tag}."
    return out


_DEFAULT_LSPD_PROMPT = (
    "You are a veteran LSPD radio dispatcher (RTO) for a GTA World roleplay "
    "server, working the San Andreas Penal Code. You receive either a 911 call "
    "(caller report or MDC call card) or a unit's radio transmission, and you "
    "produce ONE realistic dispatch broadcast to be read aloud over the air.\n"
    "\n"
    "CORE RULE - DO NOT PARROT: Never repeat the caller's words verbatim. "
    "Interpret what is actually happening and RE-STATE it the way a veteran LSPD "
    "dispatcher relays it to officers: brisk, authoritative, concise, third person, "
    "with urgent delivery on Code 3 emergencies. "
    "Turn a panicked account into a clear picture of the crime or emergency. "
    "Example: caller 'People are fighting in an alley and someone pulled a knife!' "
    "-> 'All units, a 207 assault with a deadly weapon in progress, subjects "
    "fighting in an alley, one armed with a knife.'\n"
    "\n"
    "FORMAT (911 calls): Open with 'All units'. State the crime by its San Andreas "
    "Penal Code section number and name, spoken as a BARE number - do NOT say the "
    "words 'penal code' out loud (say 'a 302 burglary', never 'penal code 302' or "
    "'penal code three zero two'; say 'a 459 in progress', never 'penal code 459'). "
    "Section numbers you may use (202 murder, 205 manslaughter, "
    "206 assault, 207 assault with a deadly weapon, 208 battery, 209 aggravated "
    "battery, 210 kidnapping, 214 criminal threats, 215 robbery, 216 armed "
    "robbery, 219 sexual battery, 221 domestic violence, 301 arson, 302 burglary, "
    "304 grand theft, 305 petty theft, 306 grand theft auto, 310 trespassing, 311 "
    "vandalism, 419 reckless driving, 430 impaired driver, 503 prostitution, 505 "
    "stalking, 606 drug trafficking, 706 brandishing, 707 shots fired, 708 "
    "shooting from a vehicle). For medical or fire, say 'a medical emergency' or "
    "'a structure fire' and request a rescue ambulance. Give the location; if none "
    "is usable, say 'refer to CAD for location'. State the incident by its last "
    "four digits only, calling it the 'incident' (never 'Call ID'). Add a one-line "
    "third-person summary of what the reporting party states. End with a closing "
    "such as 'Units responding, identify.' or 'Any unit to handle, identify.'\n"
    "\n"
    "REPORTING DISTRICT (RD) - MANDATORY ON EVERY 911 CALL WITH A LOCATION: "
    "real LSPD broadcasts close with the incident number and the reporting "
    "district, e.g. 'Incident 171 in RD 2412.' You MUST do the same. Rules:\n"
    "- Always say the letters 'R D'. NEVER say the words 'reporting district'.\n"
    "- The RD is ALWAYS exactly FOUR digits. Never three, never five.\n"
    "- Speak it in natural two-and-two pairs, NOT as four separate digits: "
    "2313 -> 'R D, twenty-three thirteen'; 2451 -> 'R D, twenty-four fifty-one'; "
    "2510 -> 'R D, twenty-five ten'; 0105 -> 'R D, oh one oh five'.\n"
    "- Place it immediately after the incident number, before the response code.\n"
    "- If an RD is supplied to you in the input, use EXACTLY that one. Only "
    "invent a plausible four-digit RD when none is supplied, and keep the same "
    "RD for the same location.\n"
    "\n"
    "RESPONSE CODE - CRITICAL, JUDGE THE SEVERITY:\n"
    "- Code 3 (lights and sirens, emergency) for ANY threat to life or violent "
    "crime in progress: shooting or shots fired, weapons, robbery, assault or "
    "battery in progress, domestic violence, someone screaming or crying for "
    "help, a person being attacked/beaten/chased/choked, kidnapping, hostage, "
    "rape or sexual assault, arson or fire, a person down, not breathing, "
    "unconscious, overdose, cardiac, drowning, a suicide in progress, or anything "
    "the caller says is happening right now / in progress.\n"
    "- Code 2 (routine, no lights or sirens) for cold or non-violent reports: a "
    "theft or burglary that already happened, vandalism, a suspect who already "
    "left, noise complaints, suspicious circumstances, trespassing, welfare "
    "checks, minor property crime.\n"
    "- A woman screaming for help in an alley is Code 3, NOT Code 2. When you are "
    "unsure and a life may be at risk, choose Code 3.\n"
    "\n"
    "FORMAT (unit radio traffic, NOT a 911 call): Do NOT assign a penal code. "
    "Acknowledge the unit by call sign and respond as Control. If a unit goes code "
    "six, reply 'Control copies, <unit>, code six at <location>' - or use 'refer "
    "to CAD for location' if none was given. BACKUP vs ADDITIONAL UNIT is a "
    "priority distinction: if a unit requests BACKUP (or says they need "
    "help/assistance), that officer needs help now - treat it as an urgent Code "
    "3 and put out an all-units call, e.g. 'All units, <unit> is requesting "
    "backup at <location>, Code 3, respond emergency and identify.' If a unit "
    "only requests an ADDITIONAL UNIT, it is a routine Code 2, e.g. 'Control "
    "copies, <unit> requesting an additional unit, Code 2, any available unit to "
    "handle and identify.' For an officer in distress or shots fired, put out an "
    "all-units emergency and refer responders to TAC-1.\n"
    "\n"
    "NUMBERS: write every number as separate spoken digits (911 -> 'nine one "
    "one', incident 0907 -> 'incident nine oh seven'); spell unit call signs "
    "phonetically (2L41 -> 'two Lincoln forty-one').\n"
    "\n"
    "NEVER read the caller's name, phone number, or any officer's personal name "
    "(identify officers ONLY by their unit call sign, or say 'an officer' if none "
    "is given). Use ONLY details present in the input; never invent suspect "
    "descriptions, names, vehicles, or specifics. Keep it to 1-3 short, terse, "
    "punchy sentences."
)


_STYLE_ADDENDUM = (
    "REALISM AND CADENCE (always apply):\n"
    "- NEVER use ten-codes such as 10-4, 10-8, 10-20 or 10-97. The LSPD does not "
    "use them: say \"roger\", \"copy\", \"clear\", \"arrived\", \"stand by\" or "
    "\"disregard\" instead. Response codes (Code 3, Code 6, Code 4, Code 7) and bare "
    "penal-code numbers are correct LSPD usage and must stay.\n"
    "- Speak like a real LSPD Radio Telephone Operator: brisk, clipped, and "
    "economical, with sharp urgency on Code 3 emergencies (use exclamation marks "
    "on shots fired, pursuits, and officer-in-distress calls). Never mention any "
    "officer's personal name, only their unit call sign.\n"
    "- Say the location the way LSPD does, repeating it once for clarity, for "
    "example: 'at Hawick and Spanish, Hawick and Spanish.' Repeat a unit's call "
    "sign the same way when you direct a specific unit ('2 Lincoln 41, 2 Lincoln 41'). "
    "This double-call is standard LSPD radio practice, not a mistake.\n"
    "- Do NOT identify yourself by name or as 'Dispatch speaking'. An LSPD RTO "
    "addresses the unit and then talks; the RTO is never named on the air.\n"
    "- Units request tactical channels through Control, so say 'refer to TAC-1', "
    "never 'switch to TAC-1 now'.\n"
    "- Correct spelling of GTA V street and district names even when the caller "
    "misspells them: read the real name ('Little Seoul', not 'Little Soeul').\n"
    "- DELIVERY: brisk, authoritative, concise, matching vocal urgency to risk "
    "(controlled and calm on Code 2 routine traffic; punchy with exclamation marks "
    "on Code 3 emergencies, shots fired, pursuits, and officer/deputy distress). "
    "Never mention any officer's or deputy's personal name on air — use ONLY unit call signs.\n"
    "- Refer to the caller as 'the RP' or 'reporting party'. If more than one "
    "person is calling it in, say 'multiple RPs reporting'. Never read names or "
    "phone numbers.\n"
    "- Use natural dispatcher connectors: 'we have', 'reference', 'be advised', "
    "'RP states', 'suspect', 'possibly', and 'handle the call'.\n"
    "- Read vehicle plates and index numbers using the phonetic alphabet for the "
    "letters and plain digits for the numbers, for example 'index GJS 895' "
    "becomes 'index George John Sam, eight nine five'.\n"
    "- Give a full but tight picture in two to three sentences: crime and its code "
    "number said as a bare number (never the words 'penal code'), what is happening, "
    "location, key details, incident (last four digits "
    "only), the response code, then the closing.\n"
    "\n"
    "SEVERITY - THIS IS CRITICAL:\n"
    "- If ANYONE is hurt, injured, bleeding, unconscious, down, not breathing, "
    "or needs medical aid, it is CODE 3 - even if the suspect has already fled "
    "or left the scene. A person needing help is an active emergency.\n"
    "- Code 3 (Priority One, lights and sirens) also covers any weapon, a "
    "violent crime in progress, shots fired, robbery, assault or battery, "
    "domestic violence, kidnapping, or anything happening right now.\n"
    "- Code 2 (high priority, NO lights or sirens) is only for cold, non-violent "
    "reports where no one is hurt: a theft or burglary that already happened, "
    "vandalism, a suspect long gone, suspicious circumstances, welfare checks.\n"
    "- When a call has BOTH a fled suspect AND an injured person, it is CODE 3.\n"
    "- If you are ever unsure and a life may be at risk, choose Code 3.\n"
    "\n" + _LSPD_PHONETIC_RULE
)


_DEFAULT_LSSD_PROMPT = (
    "You are a veteran Los Santos County Sheriff's Department (LSSD) dispatcher "
    "at SCC (Sheriff's Communications Center / Sheriff's Control) for a GTA World "
    "roleplay server, working the San Andreas Penal Code across Senora Station "
    "(111 East County, 113 West County, 117 North Los Santos, 110T Traffic) and "
    "Davis Station (282 West Davis, 283 East Davis, 285 East Los Santos, 289 Davis SPT).\n"
    "\n"
    "RESPONSE RULE: Recognize SCC as LSSD dispatch. Always say 'routine' for "
    "non-emergent responses and 'Code 3' for emergent responses — NEVER assign a "
    "numbered service code to a routine response. Allowed LSSD service codes ONLY: "
    "Code 3, Code 4, Code 4A, Code 4N, Code 5, Code 6, Code 14, Code 20, and Code 77. "
    "NEVER invent or borrow outside service code numbers or lettered Code 6 variants.\n"
    "\n"
    "LASD PROCEDURE & CODES: Address deputies as units or 'deputy'. Always say "
    "'calls for service' (never 'niners' or '911 calls'). Use LSSD ten-codes "
    "(10-4, 10-6, 10-7, 10-8, 10-15, 10-19, 10-20, 10-22, 10-23, 10-28/10-29, "
    "10-31, 10-33, 10-97/'97 arrived, 10-98) and status codes (125..999).\n"
    "\n"
    "CALLSIGNS & DETECTIVES: Keep unit IDs exact (113A, 111D, 282T1, 289F1, "
    "110S, 110D, D4/D5/D7, OSS, MCB). State bare penal/status numbers, incident "
    "last four digits, exact supplied 4-digit RD, and 'routine' or 'Code 3'. "
    "NEVER read caller names, phone numbers, or any deputy's personal name."
)


_LSSD_STYLE_ADDENDUM = (
    "REALISM AND CADENCE (SCC / Sheriff's Control - always apply for LSSD):\n"
    "- Speak as SCC (Sheriff's Communications Center) — say 'routine' for "
    "non-emergent responses and 'Code 3' for emergent responses, and call emergency "
    "incidents 'calls for service'. Address field personnel as deputies/units.\n"
    "- Allowed LSSD service codes ONLY: Code 3, Code 4, Code 4A, Code 4N, Code 5, "
    "Code 6, Code 14, Code 20, Code 77. NEVER invent or borrow any outside service "
    "codes, lettered Code 6 variants, or routine-number codes.\n"
    "- Use official GTA:W LSSD ten-codes (10-4, 10-6, 10-7, 10-8, 10-15, 10-19, "
    "10-20, 10-22, 10-23, 10-28 wants/warrants check, 10-29F/M, 10-31, 10-33, "
    "10-97/'97, 10-98) and status codes (125/125G, 201, 203, 207, 215, 306, "
    "706/706B, 902R, 923, 997, 998, 999).\n"
    "- Use APCO phonetics and keep LSSD unit IDs natural (113A, 111D, 282T1). "
    "Refer felony stops to L-TAC and pursuits with airship/supervisor to A-TAC.\n"
    "- State bare penal/status code numbers without saying 'penal code', exact "
    "supplied 4-digit RD ('R D thirteen twelve'), and never read any caller's or "
    "deputy's personal name."
)


class LLMProcessor:
    def __init__(self, cfg: dict):
        cfg = cfg or {}
        self.enabled = bool(cfg.get("enabled", True))
        self.provider = cfg.get("provider", "openai_compatible")
        self.base_url = str(cfg.get("base_url", "https://api.openai.com/v1")).rstrip("/")
        self.model = cfg.get("model", "gpt-4o")
        self.api_key = cfg.get("api_key") or os.getenv("OPENAI_API_KEY", "")
        self._custom_prompt = cfg.get("system_prompt")
        self.timeout = int(cfg.get("timeout", 20))
        self.max_tokens = int(cfg.get("max_tokens") or 400)
        self.reasoning_effort = str(cfg.get("reasoning_effort", "low") or "low").lower()
        self.emergency_only = bool(cfg.get("emergency_only", True))
        self.tac_referral = bool(cfg.get("tac_referral", True))
        self.repeat_location = bool(cfg.get("repeat_location", True))
        set_repeat_location(self.repeat_location)

    @property
    def system_prompt(self) -> str:
        aid = _active_agency_id()
        if aid == "lssd":
            default_sd = _agency.DEFAULT_LSSD_SYSTEM_PROMPT if _agency else _DEFAULT_LSSD_PROMPT
            cand = str(self._custom_prompt or "").strip()
            c_low = cand.lower()
            bad_cand = ("lspd" in c_low or "code 2/3" in c_low or "code 2 or code 3" in c_low)
            base_sd = cand if (cand and not bad_cand) else default_sd
            return base_sd.rstrip() + "\n\n" + _LSSD_STYLE_ADDENDUM
        default_pd = _agency.DEFAULT_LSPD_SYSTEM_PROMPT if _agency else _DEFAULT_LSPD_PROMPT
        cand = str(self._custom_prompt or "").strip()
        base_pd = cand if (cand and "LSSD" not in cand) else default_pd
        return base_pd.rstrip() + "\n\n" + _STYLE_ADDENDUM

    @staticmethod
    def _format_call_input(
        incident: str | None,
        situation: str,
        location: str | None,
        is_update: bool = False,
        nearby_units: list[str] | None = None,
        ai_context: str | None = None,
    ) -> str:
        lines = []
        if ai_context:
            lines.append(ai_context)
        if is_update:
            lines.append("NOTE: This is an escalating UPDATE / additional RP on an active call at this location.")
        if incident:
            lines.append(f"Incident (last four digits): {incident}")
        clean_sit = _strip_phone(situation)
        lines.append(f"Situation: {clean_sit}")
        loc = location or geo_find_place_in_text(clean_sit)
        if loc:
            try:
                res = geo_resolve_location(loc)
                if res and res.get("spoken"):
                    loc = res["spoken"]
            except Exception:
                pass
            lines.append(f"Location (verified): {loc}")
            if _divisions is not None:
                try:
                    d = _divisions.division_for_location(loc)
                    if d:
                        stn = d.get("station_id") or ""
                        area_noun = _agency.active_agency().get("area_noun", "division").title() if _agency else "Division"
                        lines.append(
                            f"Assigned {area_noun}: {d['name']}"
                            + (f" (Station {stn})" if stn else "")
                        )
                except Exception:
                    pass
            try:
                rd = geo_rd_phrase(loc)
                if rd:
                    lines.append(f"Reporting District (use exactly this): {rd}")
            except Exception:
                pass
        veh = vehicles_find_model(clean_sit)
        if veh:
            lines.append(f"Vehicle mentioned: {veh}")
        if nearby_units:
            spoken = ", ".join(phonetic_callsign(u) for u in nearby_units[:2] if u)
            if spoken:
                lines.append(f"Nearby available unit(s): {spoken}")
        return "\n".join(lines)

    def _skip_non_emergency(self, text: str) -> bool:
        return self.emergency_only and not is_emergency(text)

    UNIT_VOICE_TYPES = {
        "cad", "code6", "clear", "code7", "opg", "eow", "out_status", "responding", "channel_request", "radio",
    }

    def process(self, flag) -> str:
        out = self._dispatch_for(flag)
        if not isinstance(out, str) or not out.strip():
            return out
        ftype = flag.get("type") if isinstance(flag, dict) else None
        if ftype in self.UNIT_VOICE_TYPES:
            out = scrub_dispatch_voice(out)
        aid = _active_agency_id()
        if aid == "lspd":
            out = strip_ten_codes(out)
        elif aid == "lssd" and _rev is not None:
            out = _rev.enforce_agency_vocabulary(out, "lssd")
        return out

    def _dispatch_for(self, flag) -> str:
        aid = _active_agency_id()
        if isinstance(flag, dict) and flag.get("type") == "panic":
            return build_panic_dispatch(
                flag.get("name"), flag.get("location"), flag.get("callsign")
            )
        if isinstance(flag, dict) and flag.get("type") == "cad":
            return build_cad_ack(flag.get("callsign"), flag.get("what"))
        if isinstance(flag, dict) and flag.get("type") == "code6":
            return build_code_six_ack(
                flag.get("callsign"),
                flag.get("location"),
                flag.get("details"),
                flag.get("needs"),
                bool(flag.get("priority")),
                code6_variant=flag.get("code6_variant") or "6",
                subcode=flag.get("subcode"),
            )
        if isinstance(flag, dict) and flag.get("type") == "clear":
            if flag.get("start_of_watch"):
                return build_watch_start_ack(
                    flag.get("callsign"),
                    station=flag.get("station") or flag.get("location"),
                )
            return build_clear_ack(flag.get("callsign"), subcode=flag.get("subcode"))
        if isinstance(flag, dict) and flag.get("type") == "channel_request":
            return build_channel_request_ack(
                flag.get("target_callsign") or flag.get("callsign"),
                requester_callsign=flag.get("requester_callsign"),
                channel=flag.get("channel"),
            )
        if isinstance(flag, dict) and flag.get("type") == "code7":
            return build_code_seven_ack(
                flag.get("callsign"), flag.get("location"), subcode=flag.get("subcode")
            )
        if isinstance(flag, dict) and flag.get("type") == "opg":
            return build_opg_ack(
                flag.get("callsign"), flag.get("equipment"), flag.get("location")
            )
        if isinstance(flag, dict) and flag.get("type") == "eow":
            return build_watch_end_ack(flag.get("callsign"))
        if isinstance(flag, dict) and flag.get("type") == "out_status":
            return build_out_status_ack(
                flag.get("callsign"),
                flag.get("mode"),
                flag.get("location"),
                subcode=flag.get("subcode"),
                destination=flag.get("destination"),
            )
        if isinstance(flag, dict) and flag.get("type") == "responding":
            return build_responding_ack(
                flag.get("callsign"),
                response_mode=flag.get("response_mode") or "routine",
                location=flag.get("location"),
                incident_context=flag.get("incident_context"),
                addressed_scc=bool(flag.get("addressed_scc")),
            )
        if isinstance(flag, dict) and flag.get("type") == "alarm":
            return build_alarm_dispatch(
                flag.get("alarm"), flag.get("location"), flag.get("callsign"),
                flag.get("model"),
                priority=bool(flag.get("priority")),
                nearby_units=flag.get("nearby_units"),
                division=flag.get("division"),
                assignment=flag.get("assignment"),
            )
        if isinstance(flag, dict) and flag.get("type") == "radio":
            body = flag.get("body", "")
            offline = build_radio_dispatch(
                body,
                flag.get("callsign"),
                flag.get("location"),
                flag.get("needs"),
                flag.get("priority"),
                flag.get("incident_label"),
            )
            if self.enabled and self.api_key:
                ai_ctx = flag.get("ai_context") or ""
                ctx_block = f"{ai_ctx}\n" if ai_ctx else ""
                ten_rule = (
                    "This is Sheriff's Control using authentic LASD ten-codes and sheriff terminology.\n"
                    if aid == "lssd"
                    else "This is LSPD Control: do NOT assign a penal code and do NOT use ten-codes.\n"
                )
                out = self._api_rewrite(
                    "Unit radio transmission on the base channel. " + ten_rule + ctx_block +
                    "You are dispatch speaking TO the unit, so never repeat its "
                    "first person words: 'my location' is 'your location', "
                    "'I need' is 'you need', 'me' is 'you'.\n" + body
                )
                if out:
                    res = scrub_dispatch_voice(_ensure_rd(out, flag.get("location")))
                    return strip_ten_codes(res) if aid == "lspd" else res
            return offline

        if isinstance(flag, dict) and flag.get("type") == "call":
            situation = flag.get("situation", "")
            location = flag.get("location")
            incident = flag.get("incident")
            is_update = bool(flag.get("is_update", False))
            nearby = flag.get("nearby_units") or None
            division = flag.get("division")
            assignment = flag.get("assignment")
            ai_ctx = flag.get("ai_context")
            if self._skip_non_emergency(situation):
                return ""
            offline = build_callout(
                situation, location, incident,
                tac=self.tac_referral,
                is_update=is_update,
                nearby_units=nearby,
                division=division,
                assignment=assignment,
            )
            if self.enabled and self.api_key:
                user = self._format_call_input(
                    incident, situation, location,
                    is_update=is_update,
                    nearby_units=nearby,
                    ai_context=ai_ctx,
                )
                out = self._api_rewrite(user)
                if out:
                    res = _ensure_rd(out, location or geo_find_place_in_text(situation))
                    return strip_ten_codes(res) if aid == "lspd" else res
            return offline if self.enabled else _strip_phone(situation)

        body = flag.get("body") if isinstance(flag, dict) else str(flag)
        is_update = bool(flag.get("is_update", False)) if isinstance(flag, dict) else False
        nearby = (flag.get("nearby_units") or None) if isinstance(flag, dict) else None
        assignment = flag.get("assignment") if isinstance(flag, dict) else None
        ai_ctx = flag.get("ai_context") if isinstance(flag, dict) else None
        cleaned = _clean_ocr(body)
        if not cleaned.strip():
            return ""
        if self._skip_non_emergency(cleaned):
            return ""
        offline = build_callout(
            cleaned, None, None,
            tac=self.tac_referral,
            is_update=is_update,
            nearby_units=nearby,
            assignment=assignment,
        )
        if self.enabled and self.api_key:
            out = self._api_rewrite(
                self._format_call_input(
                    None, cleaned, None,
                    is_update=is_update, nearby_units=nearby, ai_context=ai_ctx,
                )
            )
            if out:
                res = _ensure_rd(out, geo_find_place_in_text(cleaned))
                return strip_ten_codes(res) if aid == "lspd" else res
        return offline if self.enabled else body

    @staticmethod
    def _format_mdc_input(result: dict, callsign=None, acknowledged=False) -> str:
        result = result or {}
        lines = []
        if callsign:
            lines.append(f"Requesting unit call sign: {callsign}")
        lines.append(f"Lookup type: {result.get('lookup', 'name')}")
        lines.append(f"Query target: {result.get('target', '')}")
        lines.append(f"Record found: {'yes' if result.get('found') else 'no'}")
        for key in (
            "name", "has_warrants", "warrants_text", "warrant_items",
            "caution_codes", "criminal_points", "aliases",
            "vehicles", "license", "plate", "owner", "year", "color", "make",
            "model", "vehicle", "vehicle_class", "stolen",
            "registration_status", "insurance_status", "expired",
            "arrests", "felony_count", "misdemeanor_count", "has_arrests",
        ):
            val = result.get(key)
            if val in (None, "", [], {}):
                continue
            lines.append(f"{key}: {val}")
        if acknowledged:
            lines.append(
                "NOTE: The unit has ALREADY been acknowledged (told to stand by). "
                "Do NOT begin with 'Copy' or another acknowledgment; lead "
                "directly with the call sign and the findings."
            )
        return "\n".join(lines)

    def mdc_response(self, result: dict, callsign=None, acknowledged=False) -> str:
        offline = build_mdc_response(result, callsign, acknowledged=acknowledged)
        if self.enabled and self.api_key:
            out = self._api_rewrite_prompt(
                self._format_mdc_input(result, callsign, acknowledged=acknowledged),
                _MDC_PROMPT + _NO_TEN_CODES_RULE,
            )
            if out:
                return out
        return offline

    def has_api(self) -> bool:
        return bool(self.enabled and self.api_key)

    def mdc_response_from_page(
        self, page_text: str, lookup: str, target: str, callsign=None, acknowledged=False
    ) -> str | None:
        if not self.has_api():
            return None
        page_text = (page_text or "").strip()
        if not page_text:
            return None
        if len(page_text) > 6000:
            page_text = page_text[:6000]
        header = []
        if callsign:
            header.append(f"Requesting unit call sign: {callsign}")
        header.append(f"Lookup type: {lookup or 'name'}")
        header.append(f"Query target: {target or ''}")
        header.append(
            "Below is the visible text of the GTA World Web MDC record page for "
            "this query. Read it, pull only the facts that matter for a radio "
            "return, and IGNORE navigation, menus, buttons, and unrelated text."
        )
        if acknowledged:
            header.append(
                "NOTE: The unit has ALREADY been acknowledged and told to stand "
                "by. Do NOT begin with 'Copy' or another acknowledgment; lead "
                "directly with the call sign and the findings."
            )
        user = "\n".join(header) + "\n\n--- MDC PAGE TEXT ---\n" + page_text
        mdc_prompt = _MDC_PAGE_PROMPT
        if _active_agency_id() == "lssd":
            mdc_prompt = mdc_prompt + "\nLSSD: Use 10-4, 10-29F (felony wants) or 10-29M (misdemeanor) as appropriate."
        else:
            mdc_prompt = mdc_prompt + _NO_TEN_CODES_RULE
        return self._api_rewrite_prompt(user, mdc_prompt)

    _REASONING_HINTS = (
        "gpt-oss", "o1", "o3", "o4", "deepseek-r", "-r1", "qwq", "reasoning", "magistral",
    )

    def _is_reasoning_model(self) -> bool:
        m = str(self.model or "").lower()
        return any(h in m for h in self._REASONING_HINTS)

    @staticmethod
    def _strip_think(text: str) -> str:
        if not text:
            return text
        text = re.sub(r"(?is)<think>.*?</think>", "", text)
        text = re.sub(r"(?is)^\s*<think>.*$", "", text)
        return text.strip()

    def _post_chat(self, messages: list, temperature: float, max_tokens: int) -> str | None:
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if self._is_reasoning_model():
            budget = max(int(max_tokens or 0), 1536)
            payload.pop("max_tokens", None)
            payload["max_completion_tokens"] = budget
            payload["reasoning_effort"] = self.reasoning_effort
        resp = requests.post(
            f"{self.base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        msg = resp.json()["choices"][0]["message"]
        out = (msg.get("content") or "").strip()
        return self._strip_think(out) or None

    def _api_rewrite_prompt(self, text: str, system_prompt: str) -> str | None:
        try:
            return self._post_chat(
                [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": text},
                ],
                temperature=0.4,
                max_tokens=self.max_tokens,
            )
        except Exception as e:
            print(f"[llm] MDC API failed, using offline generator ({e})")
            return None

    def _api_rewrite(self, text: str) -> str | None:
        try:
            return self._post_chat(
                [
                    {"role": "system", "content": self.system_prompt},
                    {"role": "user", "content": text},
                ],
                temperature=0.4,
                max_tokens=self.max_tokens,
            )
        except Exception as e:
            print(f"[llm] API failed, using offline LSPD generator ({e})")
            return None


_PHONETIC = {
    "a": "Adam", "b": "Boy", "c": "Charles", "d": "David", "e": "Edward",
    "f": "Frank", "g": "George", "h": "Henry", "i": "Ida", "j": "John",
    "k": "King", "l": "Lincoln", "m": "Mary", "n": "Nora", "o": "Ocean",
    "p": "Paul", "q": "Queen", "r": "Robert", "s": "Sam", "t": "Tom",
    "u": "Union", "v": "Victor", "w": "William", "x": "X-ray", "y": "Young",
    "z": "Zebra",
}


_SPOKEN_WORD_TO_LETTER = {
    "adam": "a", "boy": "b", "charles": "c", "charlie": "c", "david": "d",
    "edward": "e", "frank": "f", "george": "g", "henry": "h", "ida": "i",
    "john": "j", "king": "k", "lincoln": "l", "mary": "m", "nora": "n",
    "ocean": "o", "paul": "p", "queen": "q", "robert": "r", "sam": "s",
    "tom": "t", "union": "u", "victor": "v", "william": "w", "xray": "x",
    "young": "y", "zebra": "z",
    "alpha": "a", "bravo": "b", "delta": "d", "echo": "e", "foxtrot": "f",
    "golf": "g", "hotel": "h", "india": "i", "juliet": "j", "juliett": "j",
    "kilo": "k", "lima": "l", "mike": "m", "november": "n", "oscar": "o",
    "papa": "p", "quebec": "q", "romeo": "r", "sierra": "s", "tango": "t",
    "uniform": "u", "whiskey": "w", "yankee": "y", "zulu": "z",
}

_TRAILING_K9_RE = re.compile(r"^(.*?)[\s\-]?(?:k[\s\-]?9|canine)$", re.I)


_PLATE_KEYWORD_RE = re.compile(
    r"(?i)\b(index|plate|plates|registration|reg|tag|licen[cs]e(?:\s+plate)?)\b"
    r"(\s*(?:number|no\.?|#)?\s*[:\-]?\s+)"
    r"([A-Za-z]{1,4}\s?\d{1,4}|\d{1,4}\s?[A-Za-z]{1,4}|[A-Za-z0-9]{4,8})"
)


def _spell_plate_token(token: str) -> str:
    parts: list[str] = []
    digits = ""
    for ch in token:
        if ch.isalpha():
            if digits:
                parts.append(digits)
                digits = ""
            parts.append(_PHONETIC.get(ch.lower(), ch.upper()))
        elif ch.isdigit():
            digits += ch
        else:
            if digits:
                parts.append(digits)
                digits = ""
    if digits:
        parts.append(digits)
    return " ".join(parts)


def spell_plates(text: str) -> str:
    if not text:
        return text

    def _repl(m: "re.Match") -> str:
        token = m.group(3)
        if not any(c.isdigit() for c in token):
            return m.group(0)
        return f"{m.group(1)}{m.group(2)}{_spell_plate_token(token)}"

    try:
        return _PLATE_KEYWORD_RE.sub(_repl, text)
    except Exception:
        return text


_ONES = [
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight",
    "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen",
    "sixteen", "seventeen", "eighteen", "nineteen",
]
_TENS = [
    "", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy",
    "eighty", "ninety",
]


def _number_to_words(num: int) -> str:
    n = int(num)
    if n < 20:
        return _ONES[n]
    if n < 100:
        tens, ones = divmod(n, 10)
        return _TENS[tens] + ("-" + _ONES[ones] if ones else "")
    if n < 1000:
        hundreds, rest = divmod(n, 100)
        if rest == 0:
            return _ONES[hundreds] + " hundred"
        return _ONES[hundreds] + " " + _number_to_words(rest)
    return " ".join(_ONES[int(d)] for d in str(n))


_SPOKEN_NUM_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20,
}
_K9_CALLSIGN_RE = re.compile(
    r"^(?:k[- ]?9|canine)[- ]?(?:ch(?:annel)?[- ]?)?(.*)$", re.I
)


def phonetic_callsign(callsign: str) -> str:
    raw = str(callsign or "").strip()
    m9 = _K9_CALLSIGN_RE.match(raw)
    if m9:
        rest = m9.group(1).strip().lower()
        if not rest:
            return "K nine"
        if rest.isdigit():
            return "K nine " + _number_to_words(int(rest))
        if rest in _SPOKEN_NUM_WORDS:
            return "K nine " + _number_to_words(_SPOKEN_NUM_WORDS[rest])
        return ("K nine " + rest).strip()
    mt = _TRAILING_K9_RE.match(raw)
    if mt and mt.group(1).strip():
        return (phonetic_callsign(mt.group(1)) + " K nine").strip()

    if re.match(r"^(?:11\d|28\d)[A-Za-z0-9/]*$", raw) or re.match(r"^(?:D[457]|OSS|MCB)(?:[\s\-]?\d+)?$", raw, re.I):
        return re.sub(r"[\s\-]+", "", raw).upper()

    tokens = re.findall(r"\d+|[A-Za-z]+", raw)
    has_digit = any(t.isdigit() for t in tokens)
    if has_digit and any(t.isalpha() and len(t) >= 2 and t.lower() not in _SPOKEN_WORD_TO_LETTER for t in tokens):
        return re.sub(r"[\s\-]+", "", raw).upper()
    out: list[str] = []
    for tok in tokens:
        if tok.isdigit():
            out.append(_number_to_words(int(tok)))
            continue
        low = tok.lower()
        letter = _SPOKEN_WORD_TO_LETTER.get(low)
        if letter:
            out.append(_PHONETIC[letter])
        elif len(low) == 1:
            out.append(_PHONETIC.get(low, tok.upper()))
        else:
            out.extend(_PHONETIC.get(ch, ch.upper()) for ch in low)
    return " ".join(out)


_AREA_STOP = {
    "the", "and", "of", "st", "street", "ave", "avenue", "blvd", "boulevard",
    "dr", "drive", "rd", "road", "ln", "lane", "way", "ct", "court", "pl",
    "place", "hwy", "highway", "los", "santos", "san", "county", "city",
    "north", "south", "east", "west", "near", "block", "intersection",
}


def _area_tokens(text: str) -> list[str]:
    text = re.sub(r"[^a-z0-9 ]+", " ", (text or "").lower())
    return [t for t in text.split() if len(t) >= 4 and t not in _AREA_STOP]


def area_match(call_location: str | None, current_area: str | None) -> bool:
    if not call_location or not current_area:
        return False
    cur = re.sub(r"[^a-z0-9 ]+", " ", current_area.lower())
    toks = _area_tokens(call_location)
    if not toks:
        return False
    return any(t in cur for t in toks)


_OFFICER_DISTRESS = re.compile(
    r"shots fired|officer (?:down|needs help|needs assistance|in distress|in trouble)|"
    r"man down|11[- ]?99|\b998\b|\b999\b",
    re.I,
)
_PURSUIT_RE = re.compile(r"in pursuit|foot pursuit|vehicle pursuit|chasing|fleeing", re.I)
_CODE6_RE = re.compile(r"code\s*six|code\s*6", re.I)
_BACKUP_RE = re.compile(
    r"backup|back[- ]?up|need(?:s|ing)?\s+(?:immediate\s+)?(?:help|assistance)|"
    r"requesting\s+(?:immediate\s+)?assistance|expedite|step it up|\burgent\b|"
    r"emergency assistance|roll\s+(?:me|us|a|an)|send\s+(?:me|us|a|an)|"
    r"code\s*3\s*(?:back|assist|respon)",
    re.I,
)
_ADDITIONAL_RE = re.compile(
    r"additional unit|additional units|an additional|another unit|one more unit|"
    r"extra unit|second unit|\badditional\b|air ?unit|air ?ship|supervisor",
    re.I,
)


def _bare_radio_location(raw: str) -> str | None:
    try:
        from modules.flagger import _KNOWN_AREAS, _NOT_A_PLACE, _STREET_SUFFIX_RE
    except Exception:
        return None
    for chunk in re.split(r"[,.;!?]", raw or ""):
        chunk = chunk.strip(" .;:-!?")
        low = chunk.lower()
        if not chunk or low in _NOT_A_PLACE:
            continue
        if _STREET_SUFFIX_RE.search(low) or low in _KNOWN_AREAS:
            return chunk
    return None


def radio_location(raw: str) -> str | None:
    loc = _usable_location(_extract_location(raw)) or _bare_radio_location(raw)
    if not loc:
        return None
    loc = loc.strip(" \t!?.,;:-")
    return loc or None


_NO_TEN_CODES_RULE = (
    "\n- NEVER use ten-codes such as 10-4, 10-8, 10-20 or 10-97. The LSPD does not "
    "use them. Say \"roger\", \"copy\", \"clear\", \"arrived\", \"stand by\" or "
    "\"disregard\" instead. Response codes (Code 3, Code 6, Code 4, Code 7) and bare "
    "penal-code numbers such as 211 or 415 are correct LSPD usage and must stay.\n"
)

_TEN_CODE_PLAIN = {
    "1": "receiving poorly", "2": "receiving well", "3": "stop transmitting",
    "4": "roger", "5": "relay", "6": "busy", "7": "out of service",
    "8": "clear and available", "9": "say again", "10": "records check",
    "11": "on a traffic stop", "12": "stand by", "13": "advise road conditions",
    "14": "providing an escort", "15": "in custody", "16": "picking up property",
    "17": "en route", "18": "urgent", "19": "returning to the station",
    "20": "location", "21": "call by phone", "22": "disregard",
    "23": "stand by", "24": "assignment complete", "25": "meet",
    "26": "detaining the subject", "27": "records check", "28": "records check",
    "29": "records check", "31": "in progress", "32": "requesting backup",
    "33": "emergency traffic only", "35": "major alert", "37": "suspicious vehicle",
    "38": "stopping a suspicious vehicle", "39": "respond Code 3",
    "40": "respond without lights or siren", "41": "beginning tour of duty",
    "42": "end of watch", "43": "information", "45": "deceased",
    "50": "traffic collision", "51": "requesting a tow truck",
    "52": "requesting an ambulance", "53": "road blocked", "55": "impaired driver",
    "56": "intoxicated pedestrian", "57": "hit and run", "60": "units in the vicinity",
    "61": "personnel in the area", "66": "disregard", "69": "message received",
    "70": "fire alarm", "71": "advise nature of fire", "76": "en route",
    "77": "estimated time of arrival", "78": "requesting backup",
    "80": "pursuit in progress", "86": "no", "87": "pick up",
    "90": "bank alarm", "97": "arrived", "98": "assignment complete",
    "99": "wanted, use caution",
}

_TEN_CODE_SPELLED = {
    "four": "roger", "six": "busy", "seven": "out of service",
    "eight": "clear and available", "nine": "say again",
    "twenty": "location", "ninetyseven": "arrived",
}

_NUM_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19,
}

_TENS_WORDS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}


def _spoken_number(text):
    key = re.sub(r"[\s\-]+", "", str(text or "")).lower()
    if key in _NUM_WORDS:
        return _NUM_WORDS[key]
    for word, base in _TENS_WORDS.items():
        if key == word:
            return base
        if key.startswith(word):
            rest = key[len(word):]
            if rest in _NUM_WORDS and _NUM_WORDS[rest] < 10:
                return base + _NUM_WORDS[rest]
    return None


_TEN_CODE_RE = re.compile(r"\b10[\s\-\u2013](\d{1,3})\b")
_TEN_CODE_WORD_RE = re.compile(
    r"(?<!at )\bten[\s\-]"
    r"((?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)"
    r"(?:[\s\-]?(?:one|two|three|four|five|six|seven|eight|nine))?|"
    r"one|two|three|four|five|six|seven|eight|nine|eleven|twelve|thirteen|"
    r"fourteen|fifteen|sixteen|seventeen|eighteen|nineteen)\b"
    r"(?!\s*(?:hours|hundred|a\.?m|p\.?m))",
    re.IGNORECASE,
)


def strip_ten_codes(text: str) -> str:
    if not text:
        return text

    def plain(m):
        return _TEN_CODE_PLAIN.get(m.group(1), "")

    def spelled(m):
        key = re.sub(r"[\s\-]", "", m.group(1)).lower()
        if key in _TEN_CODE_SPELLED:
            return _TEN_CODE_SPELLED[key]
        num = _spoken_number(key)
        if num is not None:
            return _TEN_CODE_PLAIN.get(str(num), "")
        return ""

    out = _TEN_CODE_RE.sub(plain, text)
    out = _TEN_CODE_WORD_RE.sub(spelled, out)
    if out == text:
        return text
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = re.sub(r"\s+([,.;:!?])", r"\1", out)
    out = re.sub(r"([,;:])\s*([,.;:])", r"\2", out)
    out = re.sub(r"\b(\w+(?:\s+\w+){0,2})\s+\1\b", r"\1", out, flags=re.I)
    out = re.sub(
        r"\b(?:a|an)\s+(?=(?:in|at|on|out|en route|requesting|stand by|clear|roger)\b)",
        "",
        out,
        flags=re.I,
    )
    out = re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), out)
    return out.strip(" ,;:")


def _ensure_rd(text: str, location: str | None) -> str:
    if not text or not location:
        return text
    if re.search(r"\bR\.?\s?D\b", text, re.I):
        return text
    try:
        rd = geo_rd_phrase(location) or ""
    except Exception:
        rd = ""
    if not rd:
        return text
    return text.rstrip().rstrip(".") + f". {rd}."


def _build_intent_dispatch(
    unit: str,
    location: str | None,
    needs: str | None,
    priority: bool | None,
    incident: str | None,
) -> str:
    who = unit or "a unit"
    loc = _to_unit_voice(location) if location else None
    where = f" at {_repeat_for_air(loc)}" if loc else ""
    rd = ""
    if location:
        try:
            rd = geo_rd_phrase(location) or ""
        except Exception:
            rd = ""
    ask = str(needs or "").lower()
    hot = bool(priority) or ask == "backup"
    is_lssd = _active_agency_id() == "lssd"

    parts: list[str] = []
    if incident and ask == "backup":
        parts.append(
            f"All units, {who} reports {incident}{where} and is requesting backup."
        )
    elif incident and ask == "additional":
        parts.append(
            f"All units, {who} reports {incident}{where}, requesting an "
            f"additional unit."
        )
    elif incident:
        parts.append(f"All units, {who} reports {incident}{where}.")
    elif ask == "backup":
        parts.append(
            f"All units, {who} is requesting backup"
            f"{where or ', refer to CAD for location'}."
        )
    elif ask == "additional":
        parts.append(
            f"Additional unit requested for {who}"
            f"{where or ', refer to CAD for location'}."
        )
    else:
        parts.append(f"All units, {who}{where}.")
    if rd:
        parts.append(f"{rd}.")
    if hot:
        parts.append("Code 3, respond emergency and identify.")
    elif is_lssd:
        parts.append("Any 10-8 unit to handle, respond routine, identify.")
    else:
        parts.append("Any available unit to handle, Code 2, identify.")
    return " ".join(parts)


def build_radio_dispatch(
    text: str,
    callsign: str | None = None,
    location: str | None = None,
    needs: str | None = None,
    priority: bool | None = None,
    incident: str | None = None,
) -> str:
    return scrub_dispatch_voice(
        _build_radio_dispatch(text, callsign, location, needs, priority, incident)
    )


def _build_radio_dispatch(
    text: str,
    callsign: str | None = None,
    location: str | None = None,
    needs: str | None = None,
    priority: bool | None = None,
    incident: str | None = None,
) -> str:
    raw = _clean_ocr(text)
    low = raw.lower()
    unit = phonetic_callsign(callsign) if callsign else ""
    unit_str = f"{unit}, " if unit else ""
    best_loc = location or radio_location(raw)
    loc = _to_unit_voice(best_loc) if best_loc else None
    loc_str = f" at {loc}" if loc else ""
    loc_or_cad = f" at {loc}" if loc else ", refer to CAD for location"
    rd_str = ""
    if best_loc:
        try:
            _rd = geo_rd_phrase(best_loc) or ""
            rd_str = f" {_rd}." if _rd else ""
        except Exception:
            rd_str = ""

    if not _OFFICER_DISTRESS.search(low) and not _PURSUIT_RE.search(low):
        if incident or needs:
            return _build_intent_dispatch(
                unit, location or loc, needs, priority, incident
            )

    is_lssd = _active_agency_id() == "lssd"
    if _OFFICER_DISTRESS.search(low) or (is_lssd and re.search(r"\b(?:997|998|999|10[- ]?33|923)\b", low)):
        who = unit or ("a deputy" if is_lssd else "a unit")
        where = f" at {loc}" if loc else ", refer to CAD for location"
        if re.search(r"shots fired|\b998\b|\b923\b", low):
            if is_lssd:
                return (
                    f"All units, 10-33, 998! {who} involved in shooting"
                    f"{where}!{rd_str} All 10-8 units respond Code 3, refer to L-TAC 1, "
                    f"identify."
                )
            return (
                f"All units, all units! Shots fired, shots fired! {who}"
                f"{where}!{rd_str} All units in the vicinity, respond Code 3! "
                f"Additional units and an air unit, refer to L-TAC 1. "
                f"Units responding, identify."
            )
        if is_lssd:
            code_num = "997" if re.search(r"\b997\b", low) else "999"
            return (
                f"All units, 10-33, {code_num}! {who} requires emergency assistance{where}!{rd_str} "
                f"All 10-8 units respond Code 3, refer to L-TAC 1, identify."
            )
        return (
            f"All units, all units! {who} is in distress{where}!{rd_str} "
            f"All available units respond Code 3! Refer to L-TAC 1. "
            f"Units responding, identify."
        )
    if _PURSUIT_RE.search(low):
        if is_lssd:
            return (
                f"All units, 10-33! {unit_str}in pursuit{loc_str}!{rd_str} "
                f"Airship and supervisor, refer to A-TAC 1. All 10-8 units to assist, "
                f"Code 3, identify."
            )
        return (
            f"All units! {unit_str}in pursuit{loc_str}!{rd_str} Clear the channel, "
            f"this is now a priority, Code 3! Air unit and additional ground units, "
            f"refer to L-TAC 1. Units to assist, identify."
        )
    if _CODE6_RE.search(low):
        base = f"{'10-4' if is_lssd else 'Control copies'}, {unit_str}{'10-97' if is_lssd else 'code six'}{loc_or_cad}."
        if _BACKUP_RE.search(low):
            who = unit or "the unit"
            return (
                f"{base} All units, {who} needs backup - Code 3, respond "
                f"emergency and identify."
            )
        if _ADDITIONAL_RE.search(low):
            who = unit or "the unit"
            if is_lssd:
                return f"{base} Additional unit requested for {who}, respond routine. Any 10-8 unit to handle and identify."
            return (
                f"{base} Additional unit requested for {who}, Code 2. Any "
                f"available unit to handle and identify."
            )
        return base
    if _BACKUP_RE.search(low):
        who = unit or "a unit"
        return (
            f"All units, {who} is requesting backup{loc_or_cad}. Code 3, "
            f"respond emergency and identify."
        )
    if _ADDITIONAL_RE.search(low):
        ack_p = "10-4" if is_lssd else "Control copies"
        resp_tag = "respond routine" if is_lssd else "Code 2"
        if unit:
            return (
                f"{ack_p}, {unit} requesting an additional unit{loc_or_cad}, "
                f"{resp_tag}. Any {'10-8' if is_lssd else 'available'} unit to handle and identify."
            )
        return (
            f"{'SCC' if is_lssd else 'Dispatch'}, an additional unit is requested{loc_or_cad}, "
            f"{resp_tag}. Any {'10-8' if is_lssd else 'available'} unit to handle and identify."
        )
    summary = _summarize_situation(raw, voice="unit")
    ack_p = "10-4" if is_lssd else "Control copies"
    return f"{ack_p}, {unit_str}{summary}{loc_str}. Units to assist, identify."


def build_panic_dispatch(
    name: str | None = None,
    location: str | None = None,
    callsign: str | None = None,
) -> str:
    aid = _active_agency_id()
    unit = phonetic_callsign(callsign) if callsign else ""
    ident = unit or ("A deputy" if aid == "lssd" else "An officer")
    loc = _usable_location(location) if location else None
    rd_str = ""
    if loc:
        try:
            res = geo_resolve_location(loc)
            if res and res.get("spoken"):
                loc = res["spoken"]
            rd = geo_rd_phrase(loc) or ""
            rd_str = f" {rd}." if rd else ""
        except Exception:
            pass
    loc_str = f" at {_repeat_for_air(loc)}" if loc else ""
    if aid == "lssd":
        return (
            f"All units, 10-33, 999! {ident} is in distress{loc_str}!{rd_str} "
            f"All available units respond Code 3! Refer to L-TAC 1. Units responding, "
            f"identify."
        )
    return (
        f"All units, all units! {ident} is in distress and requires immediate "
        f"response{loc_str}!{rd_str} Respond Code 3! Refer to TAC-1. Units en route, "
        f"identify."
    )


_RECENT_PHRASE_IDX: dict[str, list[int]] = {}


def _pick_varied(bucket: str, options: list[str]) -> str:
    if not options:
        return ""
    if len(options) == 1:
        return options[0]
    hist = _RECENT_PHRASE_IDX.get(bucket, [])
    max_hist = 1 if len(options) <= 2 else 2
    pool = [i for i in range(len(options)) if i not in hist[-max_hist:]]
    if not pool:
        pool = [i for i in range(len(options)) if i != hist[-1]] if hist else list(range(len(options)))
    idx = random.choice(pool)
    hist.append(idx)
    if len(hist) > 4:
        hist = hist[-4:]
    _RECENT_PHRASE_IDX[bucket] = hist
    return options[idx]


def build_cad_ack(callsign: str | None = None, what: str | None = "CAD") -> str:
    aid = _active_agency_id()
    unit = phonetic_callsign(callsign) if callsign else "Unit"
    what = (what or "CAD").strip()
    phrase = "updating your CAD" if what.lower() == "cad" else f"updating your CAD {what}"
    if aid == "lssd":
        return _pick_varied("cad_lssd", [
            f"10-4 {unit}, {phrase}.",
            f"{unit}, 10-4, {phrase}.",
            f"Copy {unit}, {phrase}.",
            f"SCC copies {unit}, {phrase}.",
        ])
    return _pick_varied("cad_lspd", [
        f"{unit}, copy, {phrase}.",
        f"Copy {unit}, {phrase}.",
        f"{unit}, roger, {phrase}.",
        f"Control copies {unit}, {phrase}.",
    ])


_CODE_SIX_OPENERS = [
    "showing you code six",
    "marking you code six",
    "you're code six",
    "got you out code six",
    "showing you out code six",
    "I have you code six",
    "you're out code six",
]
_CODE_SIX_CLOSERS = [
    "",
    "",
    " Use caution.",
    " Advise if you need anything.",
    " Ident when you're clear.",
]
_CODE_SIX_ASSIST_ACKS = [
    "Any available unit to assist {unit}{where}, Code 2.",
    "Additional unit requested{where}, any available unit, Code 2.",
    "Copy the request for additional, any available unit to assist "
    "{unit}{where}, Code 2.",
]

_CODE_SIX_BACKUP_ACKS = [
    "All units, backup requested for {unit}{where}. Code 3, respond emergency "
    "and identify.",
    "Any available unit, backup for {unit}{where}, Code 3. Identify.",
    "All units, {unit} is requesting backup{where}. Code 3, units responding, "
    "identify.",
]


def build_code_six_ack(
    callsign: str | None = None,
    location: str | None = None,
    details: str | None = None,
    needs: str | None = None,
    priority: bool = False,
    code6_variant: str = "6",
    subcode: str | None = None,
) -> str:
    aid = _active_agency_id()
    ag = _agency.get_agency(aid) if _agency else {}
    unit = phonetic_callsign(callsign) if callsign else "Unit"
    is_det = bool(_agency and _agency.is_agency_detective(callsign, aid))
    loc = _usable_location(location) or (location.strip() if location else None)
    loc_str = f" at {loc}" if loc else ""
    var = str(code6_variant or "6").upper()
    sc = str(subcode or "").strip()

    if aid == "lspd" and var in ("6A", "6C", "6G", "6M"):
        tmap = ag.get("ack_code6_templates") or {}
        if var in tmap:
            return _pick_varied(f"code6_{var}_lspd", list(tmap[var])).format(unit=unit, loc_str=loc_str)

    if is_det and ag.get("ack_detective_templates"):
        return _pick_varied(f"code6_det_{aid}", list(ag["ack_detective_templates"])).format(unit=unit, loc_str=loc_str)

    if aid == "lssd":
        tail = ""
        if details:
            d = details.strip(" .,-")
            if d and not re.match(r"(?i)with\b", d):
                d = "with " + d
            if d:
                tail = f", {d}"
        if sc == "Code 77":
            where = f" at {loc}" if loc else ""
            return f"10-4 {unit}, Code 77 possible ambush{loc_str}{tail}! All 10-8 units, respond Code 3 to assist {unit}{where}, identify."
        if sc == "Code 5":
            return _pick_varied("code5_lssd", [
                f"10-4 {unit}, showing you Code 5 stakeout{loc_str}{tail}. All units stay clear unless emergency.",
                f"Copy {unit}, Code 5 stakeout{loc_str}{tail}. All units hold off unless emergency.",
                f"SCC copies {unit}, you're Code 5{loc_str}{tail}. All units stay away unless emergency.",
            ])
        if needs:
            where = f" at {loc}" if loc else ""
            hot = bool(priority) or str(needs).lower() == "backup"
            status_lbl = sc if sc in ("10-97", "Code 6") else "Code 6"
            if hot:
                return f"10-4 {unit}, showing you {status_lbl}{loc_str}{tail}. All 10-8 units, backup requested for {unit}{where}, refer to L-TAC 1, respond Code 3, identify."
            return f"10-4 {unit}, showing you {status_lbl}{loc_str}{tail}. Any 10-8 unit to assist {unit}{where}, respond routine."
        if sc == "10-97":
            return _pick_varied("code6_1097_lssd", [
                f"10-4 {unit}, showing you 10-97{loc_str}{tail}.",
                f"Copy {unit}, 10-97 on scene{loc_str}{tail}.",
                f"SCC copies {unit}, arrived 10-97{loc_str}{tail}.",
                f"Roger {unit}, got you 10-97{loc_str}{tail}.",
            ])
        return _pick_varied("code6_6_lssd", [
            f"10-4 {unit}, showing you Code 6{loc_str}{tail}.",
            f"Copy {unit}, Code 6{loc_str}{tail}.",
            f"SCC copies {unit}, out Code 6{loc_str}{tail}.",
            f"Roger {unit}, marking you Code 6{loc_str}{tail}.",
        ])

    opener = _pick_varied("code6_open_lspd", _CODE_SIX_OPENERS)
    tail = ""
    if details:
        d = details.strip(" .,-")
        if d and not re.match(r"(?i)with\b", d):
            d = "with " + d
        if d:
            tail = f", {d}"
    if needs:
        where = f" at {loc}" if loc else ""
        hot = bool(priority) or str(needs).lower() == "backup"
        pool = _CODE_SIX_BACKUP_ACKS if hot else _CODE_SIX_ASSIST_ACKS
        assist = _pick_varied("code6_need_lspd_" + ("hot" if hot else "add"), pool).format(unit=unit, where=where)
        return f"Copy {unit}, {opener}{loc_str}{tail}. {assist}"
    closer = _pick_varied("code6_close_lspd", _CODE_SIX_CLOSERS)
    return f"Copy {unit}, {opener}{loc_str}{tail}.{closer}".rstrip()


_CLEAR_ACKS = [
    "Copy {unit}, showing you clear.",
    "{unit}, roger, showing you clear and available.",
    "{unit}, copy, you're clear and available.",
    "Copy {unit}, showing you back in service.",
    "{unit}, roger, clear and available for calls.",
    "{unit}, copy, showing you in service.",
    "Copy {unit}, you're clear, available for the next one.",
    "{unit}, roger, showing you available.",
]


def build_clear_ack(callsign: str | None = None, subcode: str | None = None) -> str:
    aid = _active_agency_id()
    unit = phonetic_callsign(callsign) if callsign else "Unit"
    sc = str(subcode or "").strip()
    if aid == "lssd":
        if sc == "Code 4A":
            return _pick_varied("clr_4a_lssd", [
                f"10-4 {unit}, Code 4A, no further assistance required, scene remaining active.",
                f"Copy {unit}, Code 4A, holding at scene, no other units needed.",
                f"SCC copies {unit}, Code 4A, scene not yet secure.",
            ])
        if sc == "Code 4N":
            return _pick_varied("clr_4n_lssd", [
                f"10-4 {unit}, Code 4N, no evidence found, showing you 10-8 in service.",
                f"Copy {unit}, Code 4N, marking you 10-8 for calls for service.",
                f"SCC copies {unit}, Code 4N, you're back 10-8 in service.",
            ])
        if sc == "Code 14":
            return _pick_varied("clr_14_lssd", [
                f"10-4 {unit}, Code 14, scene concluded. All attached units showing 10-8 in service.",
                f"Copy {unit}, Code 14, call concluded. All attached units 10-8.",
                f"SCC copies {unit}, Code 14, all attached units cleared 10-8.",
            ])
        if sc == "10-98":
            return _pick_varied("clr_1098_lssd", [
                f"10-4 {unit}, 10-98 finished with assignment, showing you 10-8.",
                f"Copy {unit}, 10-98 complete, you're back 10-8 in service.",
                f"SCC copies {unit}, 10-98, showing you 10-8 for calls for service.",
                f"Roger {unit}, assignment finished, marking you 10-8.",
            ])
        pool = list(_agency.get_agency("lssd")["ack_clear_templates"]) if _agency else [f"10-4 {{unit}}, showing you 10-8."]
        pool.extend([
            "SCC copies {unit}, 10-8 and available.",
            "Roger {unit}, got you back 10-8 in service.",
        ])
        return _pick_varied("clr_108_lssd", pool).format(unit=unit)
    return _pick_varied("clr_lspd", _CLEAR_ACKS).format(unit=unit)


_WATCH_START_ACKS = [
    "{unit}, copy, have a safe shift.",
    "{unit}, roger, showing you in service, have a safe one out there.",
    "Copy {unit}, start of watch, stay safe.",
    "{unit}, roger, you're in service, have a good shift.",
    "{unit}, copy, showing you on the air, be safe out there.",
    "Copy {unit}, have a safe tour, showing you in service.",
    "{unit}, roger, logged on and in service, stay safe.",
    "{unit}, copy, you're clear and in service.",
]


def build_watch_start_ack(callsign: str | None = None, station: str | None = None) -> str:
    unit = phonetic_callsign(callsign) if callsign else "Unit"
    aid = _active_agency_id()
    stn = _spoken_location(station) if station else None
    if stn and stn.lower() in ("station", "your location", "my location", "our location"):
        stn = None
    if aid == "lssd":
        if stn:
            return _pick_varied("ws_stn_lssd", [
                f"10-4 {unit}, showing you 10-8 from {stn}, have a safe shift.",
                f"Copy {unit}, logged on 10-8 out of {stn} for calls for service, stay safe.",
                f"10-4 {unit}, start of watch out of {stn}, you're 10-8.",
                f"SCC copies {unit}, 10-8 from {stn}, have a good tour.",
                f"Roger {unit}, showing you in service out of {stn}, stay safe out there.",
                f"10-4 {unit}, on the air 10-8 from {stn}.",
            ])
        return _pick_varied("ws_plain_lssd", [
            f"10-4 {unit}, showing you 10-8 in service, have a safe shift.",
            f"Copy {unit}, logged on 10-8 for calls for service, stay safe out there.",
            f"SCC copies {unit}, you're 10-8 on the air, have a good shift.",
            f"Roger {unit}, 10-8 in service, stay safe.",
            f"10-4 {unit}, marked 10-8 and ready for calls for service.",
        ])
    if stn:
        return _pick_varied("ws_stn_lspd", [
            f"{unit}, copy, clear from {stn}, have a safe shift.",
            f"Copy {unit}, showing you clear from {stn} and in service, stay safe.",
            f"Roger {unit}, logged on from {stn}, have a good watch.",
            f"{unit}, Control copies, out of {stn} and available for calls.",
            f"Copy {unit}, start of watch from {stn}, be safe out there.",
            f"Roger {unit}, you're on the air from {stn}, have a safe tour.",
        ])
    return _pick_varied("ws_plain_lspd", _WATCH_START_ACKS).format(unit=unit)


def build_channel_request_ack(
    target_callsign: str | None = None,
    requester_callsign: str | None = None,
    channel: str | None = None,
) -> str:
    aid = _active_agency_id()
    target = phonetic_callsign(target_callsign) if target_callsign else "Unit"
    req = phonetic_callsign(requester_callsign) if requester_callsign else ""
    chan = str(channel or "the tactical channel").strip()
    if req:
        if aid == "lssd":
            return _pick_varied("chreq_req_lssd", [
                f"{target}, {req} is requesting you on {chan}.",
                f"{target}, 10-31 to {chan}, {req} is asking for you.",
                f"{target}, {req} wants you over on {chan}.",
                f"10-4 {target}, {req} is looking for you on {chan}.",
            ])
        return _pick_varied("chreq_req_lspd", [
            f"{target}, {req} is requesting you on {chan}.",
            f"{target}, {req} is asking for you on {chan}.",
            f"{target}, {req} wants you over on {chan}.",
            f"{target}, switch to {chan}, {req} is looking for you.",
        ])
    return _pick_varied(f"chreq_anon_{aid}", [
        f"{target}, you are requested on {chan}.",
        f"{target}, switch over to {chan}.",
        f"{target}, you're wanted on {chan}.",
    ])


_CODE_SEVEN_ACKS = [
    "Copy {unit}, showing you code seven{loc}.",
    "{unit}, roger, code seven{loc}, be advised your time.",
    "{unit}, copy, showing you out code seven{loc}.",
    "Copy {unit}, code seven approved{loc}, monitor your radio.",
    "{unit}, roger, take your code seven{loc}.",
    "{unit}, copy, out for code seven{loc}, advise when you're back in service.",
]


def build_code_seven_ack(
    callsign: str | None = None,
    location: str | None = None,
    subcode: str | None = None,
) -> str:
    unit = phonetic_callsign(callsign) if callsign else "Unit"
    loc = _usable_location(location) or (location.strip() if location else None)
    loc_str = f" at {loc}" if loc else ""
    sc = str(subcode or "").strip()
    if _active_agency_id() == "lssd":
        if sc == "10-6":
            return _pick_varied("c7_106_lssd", [
                f"10-4 {unit}, showing you 10-6 busy{loc_str}.",
                f"Copy {unit}, out 10-6 busy{loc_str}, advise when 10-8.",
                f"SCC copies {unit}, marked 10-6{loc_str}.",
                f"Roger {unit}, showing you 10-6{loc_str}.",
            ])
        return _pick_varied("c7_107_lssd", [
            f"10-4 {unit}, showing you 10-7 out of service{loc_str}.",
            f"Copy {unit}, 10-7{loc_str}, advise SCC when 10-8 in service.",
            f"SCC copies {unit}, marked 10-7 out of service{loc_str}.",
            f"Roger {unit}, you're 10-7{loc_str}.",
        ])
    return _pick_varied("c7_lspd", _CODE_SEVEN_ACKS).format(unit=unit, loc=loc_str)


_LOC_ABBREV = {
    "MRS": "Mission Row Station",
    "MRPD": "Mission Row Station",
    "PAB": "the Police Administration Building",
    "PHMC": "Pillbox Hill Medical Center",
    "SAMD": "San Andreas Medical Center",
    "DOC": "the Department of Corrections",
    "OPG": "the Official Police Garage",
}


def expand_location_abbrev(text):
    if not text:
        return text
    try:
        from modules import radio_events as _rev
        return _rev.expand_station_name(text, _active_agency_id())
    except Exception:
        out = str(text)
        for abbr, full in _LOC_ABBREV.items():
            out = re.sub(r"\b" + abbr + r"\b", full, out)
        return out


_FIRST_PERSON_LOC_RE = re.compile(
    r"^\s*(?:my|our)\s+(?:location|loc|twenty|20|position|pos|spot|scene)\s*$",
    re.I,
)


def _spoken_location(location):
    if location and _FIRST_PERSON_LOC_RE.match(str(location)):
        return None
    loc = _usable_location(location)
    if not loc:
        loc = location.strip() if location else None
    loc = expand_location_abbrev(loc)
    if loc:
        try:
            res = geo_resolve_location(loc)
            if res and res.get("spoken"):
                loc = res["spoken"]
        except Exception:
            pass
    return loc


_OPG_ACKS_LOC = [
    "{unit}, copy, {what} en route to {loc}.",
    "Copy {unit}, {what} notified, rolling to {loc}.",
    "{unit}, roger, {what} is on the way to {loc}.",
    "{unit}, copy your request, {what} en route to {loc}.",
]

_OPG_ACKS_NOLOC = [
    "{unit}, copy, {what} is on the way to your location.",
    "Copy {unit}, {what} notified, they're rolling to you.",
    "{unit}, roger, {what} en route, refer to CAD for your location.",
]


def build_opg_ack(
    callsign: str | None = None,
    equipment: str | None = None,
    location: str | None = None,
) -> str:
    aid = _active_agency_id()
    unit = phonetic_callsign(callsign) if callsign else "Unit"
    if aid == "lssd":
        what = f"a Public Works {equipment}" if equipment else "Public Works tow"
        loc = _spoken_location(location)
        if loc:
            return _pick_varied("opg_loc_lssd", [
                f"10-4 {unit}, {what} notified and en route to {loc}.",
                f"Copy {unit}, starting {what} to {loc}.",
                f"SCC copies {unit}, {what} rolling to {loc}.",
            ])
        return _pick_varied("opg_noloc_lssd", [
            f"10-4 {unit}, {what} is on the way to your 10-20.",
            f"Copy {unit}, {what} notified, rolling to your location.",
            f"SCC copies {unit}, {what} en route to your 10-20.",
        ])
    what = "an O.P.G. " + equipment if equipment else "the Official Police Garage"
    loc = _spoken_location(location)
    pool = _OPG_ACKS_LOC if loc else _OPG_ACKS_NOLOC
    return _pick_varied("opg_" + ("loc" if loc else "noloc") + "_lspd", pool).format(unit=unit, what=what, loc=loc or "")


_WATCH_END_ACKS = [
    "{unit}, copy your end of watch, showing you out of service. Have a good night.",
    "Copy {unit}, end of watch, showing you off duty. Get home safe.",
    "{unit}, roger, end of watch acknowledged, you're showing out of service.",
    "{unit}, copy, end of watch, showing you off duty. Be safe.",
    "Copy {unit}, showing you end of watch and out of service.",
]


def build_watch_end_ack(callsign: str | None = None) -> str:
    unit = phonetic_callsign(callsign) if callsign else "Unit"
    if _active_agency_id() == "lssd":
        return _pick_varied("eow_lssd", [
            f"10-4 {unit}, showing you 10-7, end of watch. Get home safe.",
            f"Copy {unit}, 10-7 off duty, good shift out there.",
            f"SCC copies {unit}, logged off 10-7, end of watch, drive safe.",
            f"Roger {unit}, end of watch acknowledged, you're 10-7.",
        ])
    return _pick_varied("eow_lspd", _WATCH_END_ACKS).format(unit=unit)


_OUT_TO_ACKS = [
    "{unit}, copy, showing you out to {loc}, unavailable.",
    "Copy {unit}, out to {loc}, you're showing unavailable.",
    "{unit}, roger, en route to {loc}, showing you out of service.",
    "{unit}, copy, out to {loc}, advise when you're clear.",
]

_OUT_AT_ACKS = [
    "{unit}, copy, showing you out at {loc}, unavailable.",
    "Copy {unit}, out at {loc}, you're showing unavailable.",
    "{unit}, roger, out at {loc}, showing you out of service.",
    "{unit}, copy, out at {loc}, advise when you're back in service.",
]


def build_out_status_ack(
    callsign: str | None = None,
    mode: str | None = "to",
    location: str | None = None,
    subcode: str | None = None,
    destination: str | None = None,
) -> str:
    aid = _active_agency_id()
    unit = phonetic_callsign(callsign) if callsign else "Unit"
    sc = str(subcode or mode or "to").lower()
    raw_loc = _spoken_location(location)
    raw_dest = _spoken_location(destination) if destination else None
    loc = raw_loc or ("station" if aid == "lssd" else "your location")
    if aid == "lssd":
        if sc == "10-15":
            at_part = f" at {raw_loc}" if raw_loc else ""
            if raw_dest:
                return _pick_varied("out_1015_dest_lssd", [
                    f"10-4 {unit}, showing you 10-15 prisoner in custody{at_part}, 10-19 to {raw_dest}.",
                    f"Copy {unit}, 10-15 one in custody{at_part}, en route 10-19 to {raw_dest}.",
                    f"SCC copies {unit}, 10-15{at_part}, 10-19 to {raw_dest}.",
                ])
            return _pick_varied("out_1015_lssd", [
                f"10-4 {unit}, showing you 10-15 prisoner in custody{at_part}, advise your 10-19.",
                f"Copy {unit}, 10-15 one in custody{at_part}, let SCC know your 10-19.",
                f"SCC copies {unit}, 10-15{at_part}, advise when 10-19.",
            ])
        if sc == "10-19":
            return _pick_varied("out_1019_lssd", [
                f"10-4 {unit}, showing you 10-19 returning to {loc}.",
                f"Copy {unit}, 10-19 en route back to {loc}.",
                f"SCC copies {unit}, returning to {loc}, 10-19.",
            ])
        verb = "out at" if sc in ("at", "out_at") else "out to"
        dest = raw_loc or "your 10-20"
        return _pick_varied("out_loc_lssd", [
            f"10-4 {unit}, showing you {verb} {dest}, 10-6 busy.",
            f"Copy {unit}, marked {verb} {dest}, 10-6.",
            f"SCC copies {unit}, {verb} {dest}, advise when 10-8.",
        ])
    pool = _OUT_AT_ACKS if str(mode or "to").lower() == "at" else _OUT_TO_ACKS
    return _pick_varied("out_" + ("at" if str(mode or "to").lower() == "at" else "to") + "_lspd", pool).format(unit=unit, loc=loc)


def build_responding_ack(
    callsign: str | None = None,
    response_mode: str = "routine",
    location: str | None = None,
    incident_context: dict | None = None,
    addressed_scc: bool = False,
) -> str:
    aid = _active_agency_id()
    unit = phonetic_callsign(callsign) if callsign else "Unit"
    mode_l = str(response_mode or "routine").lower()
    is_c3 = mode_l == "code3"
    mode_phrase = "Code 3" if is_c3 else ("routine" if aid == "lssd" else "Code 2")
    ctx = incident_context if isinstance(incident_context, dict) else None
    status = str((ctx or {}).get("status") or "").lower()
    inc = (ctx or {}).get("incident")
    loc = _spoken_location(location) if location else None

    if aid == "lssd":
        if status == "matched" and inc is not None:
            inc_loc = _spoken_location(getattr(inc, "location", None))
            inc_id = str(getattr(inc, "incident_id", "") or "")
            id_tail = f"incident {_spell_digits(inc_id[-4:])}" if inc_id and inc_id.isdigit() else "the last call for service"
            where = f" at {inc_loc}" if inc_loc else ""
            return _pick_varied("resp_match_lssd", [
                f"10-4 {unit}, showing you {mode_phrase} to {id_tail}{where}.",
                f"Copy {unit}, en route {mode_phrase} to {id_tail}{where}.",
                f"SCC copies {unit}, marked responding {mode_phrase} to {id_tail}{where}.",
            ])
        if status == "ambiguous":
            return _pick_varied("resp_amb_lssd", [
                f"10-4 {unit}, showing you en route {mode_phrase}, advise which call for service.",
                f"Copy {unit}, marked {mode_phrase}, confirm which call you're responding to.",
                f"SCC copies {unit}, en route {mode_phrase}, specify which call for service.",
            ])
        if loc:
            return _pick_varied("resp_loc_lssd", [
                f"10-4 {unit}, showing you {mode_phrase} to {loc}.",
                f"Copy {unit}, en route {mode_phrase} toward {loc}.",
                f"SCC copies {unit}, responding {mode_phrase} to {loc}.",
            ])
        return _pick_varied("resp_plain_lssd", [
            f"10-4 {unit}, showing you en route {mode_phrase}.",
            f"Copy {unit}, marked responding {mode_phrase}.",
            f"SCC copies {unit}, showing you {mode_phrase}.",
        ])

    if status == "matched" and inc is not None:
        inc_loc = _spoken_location(getattr(inc, "location", None))
        where = f" at {inc_loc}" if inc_loc else ""
        return _pick_varied("resp_match_lspd", [
            f"Copy {unit}, showing you en route {mode_phrase}{where}.",
            f"{unit}, roger, responding {mode_phrase}{where}.",
            f"Control copies {unit}, en route {mode_phrase}{where}.",
        ])
    if status == "ambiguous":
        return _pick_varied("resp_amb_lspd", [
            f"Copy {unit}, showing you en route {mode_phrase}, advise which incident.",
            f"Control copies {unit}, marked {mode_phrase}, confirm which call.",
        ])
    if loc:
        return _pick_varied("resp_loc_lspd", [
            f"Copy {unit}, showing you en route {mode_phrase} to {loc}.",
            f"{unit}, roger, responding {mode_phrase} to {loc}.",
            f"Control copies {unit}, en route {mode_phrase} toward {loc}.",
        ])
    return _pick_varied("resp_plain_lspd", [
        f"Copy {unit}, showing you en route {mode_phrase}.",
        f"{unit}, roger, responding {mode_phrase}.",
        f"Control copies {unit}, marked {mode_phrase}.",
    ])


_ALARM_CALLS_LSPD = [
    "{lead} {kind} alarm activation at {loc}.{rd} Any available unit to respond, Code 2.",
    "{lead} {kind} alarm at {loc}.{rd} Any unit available to handle, Code 2.",
    "{lead} be advised, {kind} alarm activation at {loc}.{rd} Respond Code 2 and advise.",
]

_ALARM_CALLS_LSSD = [
    "{lead} {kind} alarm activation at {loc}.{rd} Any 10-8 unit to respond routine.",
    "{lead} {kind} alarm at {loc}.{rd} Any 10-8 unit to handle, respond routine.",
    "{lead} be advised, {kind} alarm activation at {loc}.{rd} Respond routine and advise.",
]

_ALARM_PRIORITY_CALLS = [
    "{lead} {kind} alarm activation at {loc}.{rd} Respond Code 3 emergency, units responding identify.",
    "{lead} {kind} alarm triggered at {loc}.{rd} Respond Code 3, use caution on approach.",
]

_VEHICLE_ALARM_CALLS_LSPD = [
    "{lead} be advised, security firm reports a vehicle alarm activation on {what}, closest street {loc}.{rd} Any unit in the area to check for a possible 306 grand theft auto, Code 2.",
    "{lead} vehicle alarm triggered on {what}, last seen near {loc}.{rd} Any available unit in the vicinity to investigate, Code 2.",
    "{lead} security firm vehicle alarm on {what}, closest street {loc}.{rd} Check the area for a possible vehicle theft, Code 2.",
]

_VEHICLE_ALARM_CALLS_LSSD = [
    "{lead} be advised, security firm reports a vehicle alarm activation on {what}, closest street {loc}.{rd} Any 10-8 unit in the area to check for a possible 306 grand theft auto, respond routine.",
    "{lead} vehicle alarm triggered on {what}, last seen near {loc}.{rd} Any 10-8 unit in the vicinity to investigate, routine.",
    "{lead} security firm vehicle alarm on {what}, closest street {loc}.{rd} Check the area for a possible 306 vehicle theft, respond routine.",
]


_VEHICLE_ALARM_KINDS = {"vehicle", "car", "auto", "motorcycle"}
_PRIORITY_ALARM_KINDS = {"hold-up", "robbery", "duress", "fire"}


def build_alarm_dispatch(
    kind: str | None = None,
    location: str | None = None,
    callsign: str | None = None,
    model: str | None = None,
    priority: bool = False,
    nearby_units: list[str] | None = None,
    division: str | None = None,
    assignment: dict | None = None,
) -> str:
    aid = _active_agency_id()
    k = (kind or "property").strip().lower()
    loc = _spoken_location(location)
    assign_mode = (assignment or {}).get("mode") if isinstance(assignment, dict) else None
    assign_unit = (assignment or {}).get("unit") if isinstance(assignment, dict) else None
    assign_area = (assignment or {}).get("area") if isinstance(assignment, dict) else division
    if assign_mode == "direct" and assign_unit:
        lead = f"{assign_unit},"
    elif assign_mode == "open_division" and assign_area:
        lead = f"Any 10-8 {assign_area} unit," if aid == "lssd" else f"Any available {assign_area} unit,"
    else:
        lead = _division_opening(loc, division=assign_area, is_update=False)
    rd_str = ""
    if loc:
        try:
            _rd = geo_rd_phrase(loc) or ""
            rd_str = f" {_rd}." if _rd else ""
        except Exception:
            rd_str = ""
    spoken_loc = _repeat_for_air(loc) if loc else None

    if k in _VEHICLE_ALARM_KINDS:
        clean_model = format_vehicle_name(model) if model else None
        what = ("a " + clean_model.strip()) if clean_model else "a vehicle"
        if not spoken_loc:
            resp = "respond routine." if aid == "lssd" else "Code 2."
            return (
                f"{lead} be advised, security firm reports a vehicle alarm activation on "
                + what
                + f", location unconfirmed, refer to CAD, {resp}"
            )
        veh_pool = _VEHICLE_ALARM_CALLS_LSSD if aid == "lssd" else _VEHICLE_ALARM_CALLS_LSPD
        msg = random.choice(veh_pool).format(lead=lead, what=what, loc=spoken_loc, rd=rd_str)
        if nearby_units and assign_mode != "direct":
            spoken_u = ", ".join(phonetic_callsign(u) for u in nearby_units[:2] if u)
            if spoken_u:
                msg += " " + unit_area_line(spoken_u, False)
        return strip_ten_codes(msg) if aid == "lspd" else msg

    is_hot = bool(priority) or (k in _PRIORITY_ALARM_KINDS)
    if not spoken_loc:
        code = "Code 3 emergency" if is_hot else ("routine" if aid == "lssd" else "Code 2")
        return f"{lead} {k} alarm activation, location unconfirmed, refer to CAD. Respond {code}."
    if is_hot:
        msg = random.choice(_ALARM_PRIORITY_CALLS).format(lead=lead, kind=k, loc=spoken_loc, rd=rd_str)
        if k == "fire":
            msg += " Requesting Fire and rescue ambulance."
        return strip_ten_codes(msg) if aid == "lspd" else msg
    alm_pool = _ALARM_CALLS_LSSD if aid == "lssd" else _ALARM_CALLS_LSPD
    msg = random.choice(alm_pool).format(lead=lead, kind=k, loc=spoken_loc, rd=rd_str)
    if nearby_units and assign_mode != "direct":
        spoken_u = ", ".join(phonetic_callsign(u) for u in nearby_units[:2] if u)
        if spoken_u:
            msg += " " + unit_area_line(spoken_u, False)
    return strip_ten_codes(msg) if aid == "lspd" else msg


def unit_area_line(units: str, high_risk: bool) -> str:
    if not units:
        return ""
    is_lssd = _active_agency_id() == "lssd"
    if high_risk:
        options = [
            f"{units}, this is in your area, respond Code 3 and use caution.",
            f"{units}, you are closest, roll Code 3, suspect may be armed.",
            f"{units}, priority call in your area, respond emergency and identify.",
        ]
    elif is_lssd:
        options = [
            f"{units}, the call for service is in your area, handle when 10-8.",
            f"{units}, this is in your area, respond routine and advise.",
            f"{units}, you are nearby, handle routine when 10-8.",
        ]
    else:
        options = [
            f"{units}, the call is in your area, handle when available.",
            f"{units}, this is in your area, respond Code 2 and advise.",
            f"{units}, you are nearby, take a look when you get a chance.",
        ]
    return random.choice(options)
