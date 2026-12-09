
from __future__ import annotations

import re
import time

try:
    from modules.geo import (
        district_for as geo_district_for,
        find_place_in_text as geo_find_place,
        same_area as geo_same_area,
    )
except Exception:
    try:
        from .geo import (
            district_for as geo_district_for,
            find_place_in_text as geo_find_place,
            same_area as geo_same_area,
        )
    except Exception:
        def geo_district_for(_text):
            return None

        def geo_find_place(_text):
            return None

        def geo_same_area(_a, _b):
            return False

try:
    from modules import divisions as _divisions
except Exception:
    try:
        from . import divisions as _divisions
    except Exception:
        _divisions = None


_WEAPON = re.compile(
    r"\b(gun|guns|firearm|pistol|handgun|revolver|rifle|shotgun|ak|uzi|smg|"
    r"armed|arming|weapon|weapons|knife|knives|blade|machete|switchblade|"
    r"bat|crowbar|machine ?gun|brandish\w*|draw\w* (?:a|his|her|their) \w*gun|"
    r"706b?|code\s*77)\b",
    re.I,
)
_VIOLENCE = re.compile(
    r"\b(shot|shots|shoot\w*|shooting|gunshot\w*|gunfire|drive[- ]?by|"
    r"stab\w*|slash\w*|beat\w* up|assault\w*|batter\w*|jump\w* (?:me|him|her)|"
    r"attack\w*|strangl\w*|choke\w*|rape|raping|molest\w*|"
    r"murder\w*|homicide|kill\w*|killed|dead|dying|body|corpse|"
    r"201|203|207|923|997|998|999)\b",
    re.I,
)
_MEDICAL = re.compile(
    r"\b(bleed\w*|blood|unconscious|not breathing|cannot breathe|can'?t breathe|"
    r"overdose|od'?d|seizure|seizing|heart attack|cardiac|stroke|choking|"
    r"collapsed|passed out|unresponsive|injured|injury|wounded|broken \w+|"
    r"burn\w*|hurt bad\w*|dying|ambulance|paramedic|ems|902r)\b",
    re.I,
)
_IN_PROGRESS = re.compile(
    r"\b(in progress|right now|happening|currently|as we speak|still here|"
    r"still (?:there|inside|outside)|just (?:happened|now)|breaking in|"
    r"kicking (?:in|down)|trying to get in|chasing|fleeing|running (?:away|off)|"
    r"on scene|active|ongoing|hurry|please hurry|come quick|help me)\b",
    re.I,
)
_PROPERTY = re.compile(
    r"\b(burglar\w*|burglary|break[- ]?in|broke into|robbery|rob\w*|steal\w*|"
    r"stole|stolen|theft|shoplift\w*|carjack\w*|grand theft|gta|vandal\w*|"
    r"graffiti|tagg\w*|arson|trespass\w*|prowler|suspicious|loiter\w*|215|306)\b",
    re.I,
)
_TRAFFIC = re.compile(
    r"\b(collision|crash\w*|accident|hit and run|hit[- ]and[- ]run|"
    r"reckless driv\w*|street rac\w*|dui|drunk driv\w*|impaired driv\w*|"
    r"rolled over|flipped|t[- ]?boned|rear[- ]?ended|pedestrian struck)\b",
    re.I,
)
_DISTURBANCE = re.compile(
    r"\b(fight\w*|fighting|brawl|riot|disturb\w*|domestic|argu\w*|"
    r"screaming|yelling|threat\w*|harass\w*|stalk\w*|drunk|intoxicat\w*|"
    r"disorderly|noise|loud music|party|protest|125g?)\b",
    re.I,
)
_FIRE = re.compile(
    r"\b(fire|fires|burning|smoke|smoking|flames|explosion|explod\w*|"
    r"gas leak|blaze)\b",
    re.I,
)
_HOSTAGE_KIDNAP = re.compile(
    r"\b(hostage|kidnap\w*|abduct\w*|barricad\w*|held (?:at|against)|"
    r"active shooter|mass shooting|bomb|explosive)\b",
    re.I,
)
_PURSUIT_FLEE = re.compile(
    r"\b(pursuit|fleeing|fled|running away|foot bail|bailed out|chasing|"
    r"high speed|evading)\b",
    re.I,
)
_SUSPECT_DESC = re.compile(
    r"\b(suspect|male|female|wearing|hoodie|mask|masked|ski mask|"
    r"heading (?:north|south|east|west)|northbound|southbound|eastbound|westbound|"
    r"plate|license|black|white|red|blue|silver|grey|gray|green)\b",
    re.I,
)

_OOC = re.compile(
    r"(^|\s)(\(\(|\)\)|//|ooc\b|oocly|\bafk\b|\bbrb\b|\blol\b|\blmao\b|"
    r"\brofl\b|\bwtf\b|\bomg\b|\bidk\b|\bnvm\b|\bxd\b|\bgg\b|\bez\b|"
    r"\bnoob\b|\bscript\b|\brestart\w*\b|\bcrash\w*ed? (?:my )?game\b|"
    r"\bping\b|\bfps\b|\bdesync\b|\bmod(?:s|ded|erator)?\b|\badmin\b|"
    r"\breport(?:ed)? (?:a )?player\b|\bban(?:ned)?\b)",
    re.I,
)
_TEST = re.compile(
    r"\b(this is (?:a|only a) test|just testing|test call|testing testing|"
    r"disregard|dis ?regard|cancel(?:led)? (?:that|the call)|never ?mind|"
    r"my (?:bad|mistake)|wrong number|misdial\w*|butt[- ]?dial\w*|"
    r"pocket[- ]?dial\w*|accident(?:al)?(?:ly)? (?:called|dialed)|"
    r"prank|joking|just kidding|jk\b|false alarm|code four|code 4(?![an]))\b",
    re.I,
)
_INFO_REQUEST = re.compile(
    r"\b(what (?:time|are your hours)|when (?:do|does) you|are you open|"
    r"how (?:do|can) i (?:get|file|obtain|apply)|where (?:do|can) i "
    r"(?:get|file|pay)|non[- ]?emergency (?:line|number)|"
    r"phone number for|transfer me|speak to (?:a|an) (?:officer|supervisor)|"
    r"file a report (?:online|later)|records department|impound (?:lot|fee)|"
    r"pay (?:a|my) (?:ticket|fine)|court date|bail|visiting hours)\b",
    re.I,
)
_HANGUP = re.compile(
    r"\b(hung up|hangup|hang[- ]?up|caller disconnected|line went dead|"
    r"no (?:answer|response|voice)|silent(?: call)?|open line|dead air|"
    r"abandoned call|dropped (?:the )?call)\b",
    re.I,
)
_ROUTINE = re.compile(
    r"\b(cat|kitten|dog|puppy|raccoon|coyote|animal control|"
    r"parking|parked|blocking (?:my|the) driveway|abandoned vehicle|"
    r"pothole|street ?light|graffiti|trash|garbage|litter|"
    r"lost (?:my )?(?:wallet|phone|keys|dog|cat)|found (?:a )?(?:wallet|phone))\b",
    re.I,
)
_GREETING = re.compile(
    r"^\s*(hi|hey|hello|yo|sup|thanks|thank you|ok|okay|k|yes|no|yeah|yep|"
    r"nope|maybe|sure|cool|nice|good|bye|goodbye|cya|later|copy|roger|"
    r"10-4|ten four|affirm\w*|negative)\s*[.!?]*\s*$",
    re.I,
)

_LOC_HINT = re.compile(
    r"\b(street|st|avenue|ave|boulevard|blvd|road|rd|drive|dr|lane|ln|way|"
    r"court|ct|place|pl|highway|hwy|freeway|fwy|alley|plaza|park|mall|"
    r"store|shop|club|bank|motel|hotel|station|hospital|apartment|block|"
    r"corner|intersection|between|across from|near)\b",
    re.I,
)

_REPEAT_CHAR = re.compile(r"(.)\1{5,}")
_LETTERS = re.compile(r"[a-z]", re.I)


class Verdict:

    __slots__ = (
        "broadcast",
        "score",
        "priority",
        "category",
        "reason",
        "signals",
        "has_location",
        "is_update",
        "nearby_units",
        "division",
        "station_id",
    )

    def __init__(
        self,
        broadcast: bool,
        score: int,
        priority: bool,
        category: str,
        reason: str,
        signals=None,
        has_location: bool = False,
        is_update: bool = False,
        nearby_units=None,
        division: str | None = None,
        station_id: str | None = None,
    ) -> None:
        self.broadcast = broadcast
        self.score = score
        self.priority = priority
        self.category = category
        self.reason = reason
        self.signals = list(signals or [])
        self.has_location = has_location
        self.is_update = bool(is_update)
        self.nearby_units = list(nearby_units or [])
        self.division = division
        self.station_id = station_id

    def __repr__(self) -> str:
        return (
            "Verdict(broadcast=%r, score=%d, priority=%r, category=%r, reason=%r)"
            % (self.broadcast, self.score, self.priority, self.category, self.reason)
        )

    def as_dict(self) -> dict:
        return {
            "broadcast": self.broadcast,
            "score": self.score,
            "priority": self.priority,
            "category": self.category,
            "reason": self.reason,
            "signals": list(self.signals),
            "has_location": self.has_location,
            "is_update": self.is_update,
            "nearby_units": list(self.nearby_units),
        }


_POSITIVE = (
    ("hostage", _HOSTAGE_KIDNAP, 42, "high-risk emergency", True),
    ("violence", _VIOLENCE, 36, "violent crime", True),
    ("weapon", _WEAPON, 34, "weapons", True),
    ("medical", _MEDICAL, 32, "medical", True),
    ("fire", _FIRE, 28, "fire", True),
    ("pursuit", _PURSUIT_FLEE, 24, "pursuit", True),
    ("in_progress", _IN_PROGRESS, 22, "in progress", True),
    ("property", _PROPERTY, 18, "property crime", False),
    ("traffic", _TRAFFIC, 16, "traffic", False),
    ("disturbance", _DISTURBANCE, 12, "disturbance", False),
)

_NEGATIVE = (
    ("ooc", _OOC, -60, "out-of-character chatter"),
    ("test", _TEST, -70, "test, prank or cancelled call"),
    ("info_request", _INFO_REQUEST, -55, "information request, not an incident"),
    ("hangup", _HANGUP, -45, "hang-up or open line"),
    ("routine", _ROUTINE, -20, "routine quality-of-life call"),
)


class Brain:

    ALWAYS_PASS = frozenset(
        {
            "panic",
            "code6",
            "code7",
            "cad",
            "clear",
            "opg",
            "eow",
            "out_status",
            "responding",
            "channel_request",
            "mdc",
            "alarm",
        }
    )

    _PRIORITY_HINT = re.compile(
        r"\bback[- ]?up\b|need(?:s|ing)?\s+(?:immediate\s+)?(?:help|assistance)|"
        r"\bcode\s*(?:3|77)\b|\bexpedite\b|shots fired|officer (?:down|needs)|"
        r"deputy (?:down|needs|requires)|body on the ground|man down|woman down|person down|"
        r"unresponsive|not breathing|no pulse|\bdoa\b|\bgsw\b|gunshot|bleeding|stabbed|"
        r"hostage|overdose|\b997\b|\b998\b|\b999\b|\b10[- ]?33\b|11[- ]?99|"
        r"\b706b?\b|\b923\b|\b201\b|\b203\b|\b215\b|"
        r"(?:gun|weapon|knife|blade)\s+(?:drawn|pulled|out)|"
        r"ambulance|\bems\b|fight(?:ing)? in progress|\btaser\b",
        re.I,
    )

    def __init__(self, cfg: dict | None = None) -> None:
        cfg = cfg or {}
        self.enabled = bool(cfg.get("enabled", True))
        self.threshold = int(cfg.get("threshold", 18))
        self.priority_threshold = int(cfg.get("priority_threshold", 50))
        self.repeat_window_sec = int(cfg.get("repeat_window_sec", 120))
        self.require_location = bool(cfg.get("require_location", False))
        self.min_letters = int(cfg.get("min_letters", 12))
        self.log_decisions = bool(cfg.get("log_decisions", False))

        self._recent: dict = {}
        self._area_incidents: dict[str, dict] = {}
        self.units: dict[str, dict] = {}
        self.stats = {
            "evaluated": 0,
            "broadcast": 0,
            "suppressed": 0,
            "priority": 0,
            "updates": 0,
        }


    def note_unit_event(self, flag: dict) -> None:
        if not isinstance(flag, dict):
            return
        cs = str(flag.get("callsign") or "").strip()
        if not cs:
            return
        ftype = str(flag.get("type") or "")
        subcode = str(flag.get("subcode") or "").strip()
        status_map = {
            "code6": subcode or "Code 6",
            "code7": subcode or "Code 7",
            "clear": subcode if subcode in ("Code 14", "Code 4A", "10-8", "10-98") else "Available",
            "eow": "Off Duty",
            "out_status": subcode if subcode in ("10-15", "10-19") else f"Out {flag.get('mode', 'to')}",
            "panic": "PANIC",
            "cad": "On Duty",
            "opg": "Busy (Tow)",
            "radio": "Active",
        }
        status = status_map.get(ftype)
        if not status:
            return
        prev = self.units.get(cs, {})
        loc = (flag.get("location") or "").strip() or prev.get("location", "")
        district = geo_district_for(loc) if loc else prev.get("district")
        self.units[cs] = {
            "callsign": cs,
            "status": status,
            "location": loc,
            "district": district or "",
            "available": ftype == "clear",
            "updated": time.time(),
        }

    def nearby_units(self, location: str | None, max_age_sec: float = 900.0) -> list[str]:
        if not location or not self.units:
            return []
        now = time.time()
        matches: list[str] = []
        for cs, info in self.units.items():
            if info.get("status") in ("Off Duty", "Code 7"):
                continue
            if (now - float(info.get("updated", 0))) > max_age_sec:
                continue
            if info.get("location") and geo_same_area(location, info["location"]):
                matches.append(cs)
        return matches

    def _check_area_update(
        self, location: str, signals: list[str], score: int, priority: bool
    ) -> tuple[bool, bool]:
        if not location or self.repeat_window_sec <= 0:
            return False, False
        now = time.time()
        area_key = re.sub(r"[^a-z0-9]", "", location.lower())
        if not area_key:
            return False, False
        if len(self._area_incidents) > 128:
            cutoff = now - self.repeat_window_sec
            for k in [k for k, v in self._area_incidents.items() if v["ts"] < cutoff]:
                self._area_incidents.pop(k, None)

        prev = self._area_incidents.get(area_key)
        sig_set = set(signals)
        hot_sigs = {"weapon", "violence", "medical", "fire", "hostage", "pursuit"}
        if prev is not None and (now - prev["ts"]) < self.repeat_window_sec:
            new_hot = (sig_set & hot_sigs) - prev["signals"]
            escalated = (priority and not prev["priority"]) or bool(new_hot) or (score >= prev["score"] + 20)
            if escalated:
                prev["signals"] |= sig_set
                prev["priority"] = prev["priority"] or priority
                prev["score"] = max(prev["score"], score)
                prev["ts"] = now
                return False, True
            return False, False
        self._area_incidents[area_key] = {
            "ts": now,
            "signals": set(sig_set),
            "priority": priority,
            "score": score,
        }
        return False, False


    @staticmethod
    def _text_of(flag) -> str:
        if isinstance(flag, str):
            return flag
        if not isinstance(flag, dict):
            return ""
        for key in ("situation", "body", "raw", "details", "what"):
            val = flag.get(key)
            if isinstance(val, str) and val.strip():
                return val
        return ""

    @staticmethod
    def _location_of(flag) -> str:
        if isinstance(flag, dict):
            loc = flag.get("location")
            if isinstance(loc, str):
                return loc.strip()
        return ""

    def _is_repeat(self, key: str) -> bool:
        if not key or self.repeat_window_sec <= 0:
            return False
        now = time.time()
        if len(self._recent) > 256:
            cutoff = now - self.repeat_window_sec
            for k in [k for k, t in self._recent.items() if t < cutoff]:
                self._recent.pop(k, None)
        last = self._recent.get(key)
        if last is not None and (now - last) < self.repeat_window_sec:
            return True
        self._recent[key] = now
        return False

    @staticmethod
    def _repeat_key(text: str, location: str) -> str:
        base = re.sub(r"[^a-z0-9 ]+", " ", (text or "").lower())
        words = [w for w in base.split() if len(w) > 3]
        return " ".join(sorted(set(words))[:8]) + "|" + (location or "").lower()


    def evaluate(self, flag) -> Verdict:
        self.stats["evaluated"] += 1

        ftype = flag.get("type") if isinstance(flag, dict) else None
        text = self._text_of(flag)
        location = self._location_of(flag)
        if not location and text:
            inferred = geo_find_place(text)
            if inferred:
                location = inferred
        has_loc = bool(location) or bool(_LOC_HINT.search(text))

        if isinstance(flag, dict) and flag.get("callsign"):
            self.note_unit_event(flag)

        if not self.enabled or (ftype in self.ALWAYS_PASS):
            prio = False
            if isinstance(flag, dict):
                prio = bool(flag.get("priority"))
                if ftype == "panic":
                    prio = True
                if str(flag.get("needs") or "").lower() == "backup":
                    prio = True
            if not prio and self._PRIORITY_HINT.search(text):
                prio = True
            near = self.nearby_units(location) if ftype == "alarm" else []
            div_name, stn_id = None, None
            if ftype == "alarm" and _divisions is not None:
                allow_div, div_reason, div_info = _divisions.should_receive_call(
                    location, is_priority=prio, is_panic=False
                )
                if div_info:
                    div_name = div_info.get("name")
                    stn_id = div_info.get("station_id")
                if not allow_div:
                    return self._suppress(div_reason, has_loc, 100, "alarm", ["patrol_filter"])
            elif _divisions is not None and location:
                div_info = _divisions.division_for_location(location)
                if div_info:
                    div_name = div_info.get("name")
                    stn_id = div_info.get("station_id")
            v = Verdict(
                True, 100, prio, ftype or "unit traffic",
                "bypass: unit/system traffic" if self.enabled else "brain disabled",
                has_location=has_loc,
                nearby_units=near,
                division=div_name,
                station_id=stn_id,
            )
            self.stats["broadcast"] += 1
            if prio:
                self.stats["priority"] += 1
            return v

        if ftype == "radio" and isinstance(flag, dict):
            sense = flag.get("intent")
            if isinstance(sense, dict) and sense.get("actionable"):
                prio = bool(sense.get("priority")) or bool(flag.get("priority"))
                if str(flag.get("needs") or "").lower() == "backup":
                    prio = True
                reason = sense.get("incident") or sense.get("request") or "request"
                v = Verdict(
                    True,
                    int(sense.get("score") or 0),
                    prio,
                    sense.get("category") or "unit traffic",
                    "unit traffic: %s" % reason,
                    list(sense.get("signals") or []),
                    has_loc,
                )
                self.stats["broadcast"] += 1
                if prio:
                    self.stats["priority"] += 1
                return v

        if not text.strip():
            return self._suppress("empty message", has_loc)

        if _GREETING.match(text.strip()):
            return self._suppress("acknowledgement / greeting only", has_loc)
        if _REPEAT_CHAR.search(text):
            return self._suppress("keysmash / spam", has_loc)
        if len(_LETTERS.findall(text)) < self.min_letters:
            return self._suppress("too short to be an incident", has_loc)

        score = 0
        signals: list[str] = []
        category = "unclassified"
        priority_signal = False
        best_points = 0

        for name, rx, points, cat, is_prio in _POSITIVE:
            if rx.search(text):
                score += points
                signals.append(name)
                if points > best_points:
                    best_points = points
                    category = cat
                if is_prio:
                    priority_signal = True

        blockers: list[str] = []
        for name, rx, points, reason in _NEGATIVE:
            if rx.search(text):
                score += points
                signals.append(name)
                blockers.append(reason)

        if has_loc:
            score += 10
            signals.append("location")

        letters = len(_LETTERS.findall(text))
        if letters >= 60:
            score += 6
            signals.append("detailed")
        if _SUSPECT_DESC.search(text):
            score += 5
            signals.append("description")

        if blockers and score < self.threshold:
            return self._suppress(blockers[0], has_loc, score, category, signals)

        if score < self.threshold:
            return self._suppress(
                "no dispatchable content (score %d < %d)" % (score, self.threshold),
                has_loc, score, category, signals,
            )

        if self.require_location and not has_loc:
            return self._suppress(
                "no usable location", has_loc, score, category, signals
            )

        priority = priority_signal and score >= self.priority_threshold

        div_name, stn_id = None, None
        if _divisions is not None:
            allow_div, div_reason, div_info = _divisions.should_receive_call(
                location, is_priority=priority, is_panic=False
            )
            if div_info:
                div_name = div_info.get("name")
                stn_id = div_info.get("station_id")
            if not allow_div:
                return self._suppress(div_reason, has_loc, score, category, signals + ["patrol_filter"])

        _, is_update = self._check_area_update(location, signals, score, priority)

        if not is_update and self._is_repeat(self._repeat_key(text, location)):
            return self._suppress(
                "duplicate of a call already broadcast",
                has_loc, score, category, signals,
            )

        near = self.nearby_units(location)
        self.stats["broadcast"] += 1
        if priority:
            self.stats["priority"] += 1
        if is_update:
            self.stats["updates"] += 1
        return Verdict(
            True, score, priority, category,
            ("escalating update (score %d)" % score) if is_update else ("score %d" % score),
            signals, has_loc, is_update=is_update, nearby_units=near,
            division=div_name, station_id=stn_id,
        )

    def _suppress(
        self,
        reason: str,
        has_loc: bool = False,
        score: int = 0,
        category: str = "noise",
        signals=None,
    ) -> Verdict:
        self.stats["suppressed"] += 1
        v = Verdict(False, score, False, category, reason, signals, has_loc)
        if self.log_decisions:
            print("[brain] suppressed: %s" % reason)
        return v

    def summary(self) -> str:
        s = self.stats
        return "brain: %d evaluated, %d broadcast, %d suppressed, %d priority" % (
            s["evaluated"], s["broadcast"], s["suppressed"], s["priority"]
        )
