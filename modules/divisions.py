from __future__ import annotations

import copy
import re
from typing import Any

DEFAULT_DIVISIONS_CFG: dict[str, Any] = {
    "enabled": True,
    "patrol_filter": "all",
    "active_division": "auto",
    "announce_division": True,
    "supervisor_station_id": "2",
    "supervisor_beats": [60, 70, 80],
    "callsign_overrides": {},
    "stations": {
        "south_central": {
            "name": "South Central",
            "station_id": "2",
            "rd_prefix": "23",
            "beat_range": [30, 39],
            "explicit_callsigns": [],
            "callsign_prefixes": ["23"],
            "districts": [
                "Davis", "Strawberry", "Chamberlain Hills", "Rancho",
                "Carson", "South Los Santos", "Mission Row", "Pillbox Hill",
                "Legion Square", "Textile City", "Downtown Los Santos",
                "La Mesa", "Cypress Flats", "El Burro Heights",
                "Murrieta Heights", "East Los Santos", "Banning",
                "Elysian Island", "Terminal", "Port of Los Santos",
                "Maze Bank Arena",
            ],
            "district_rds": {},
        },
        "west_valley": {
            "name": "West Valley",
            "station_id": "2",
            "rd_prefix": "24",
            "beat_range": [40, 49],
            "explicit_callsigns": ["2Q21", "2Q23"],
            "callsign_prefixes": ["24"],
            "districts": [
                "Del Perro", "Del Perro Beach", "Puerto Del Sol",
                "Vespucci", "Vespucci Beach", "Vespucci Canals",
                "Rockford Hills", "Richman", "Richman Glen",
                "Morningwood", "Burton", "Pacific Bluffs",
                "Little Seoul", "La Puerta", "Chumash", "North Chumash",
                "Tongva Hills", "Tongva Valley", "Banham Canyon",
                "Los Santos International Airport", "LSIA",
                "GWC and Golfing Society",
            ],
            "district_rds": {},
        },
        "vinewood": {
            "name": "Vinewood",
            "station_id": "2",
            "rd_prefix": "25",
            "beat_range": [50, 59],
            "explicit_callsigns": [],
            "callsign_prefixes": ["25"],
            "districts": [
                "Vinewood", "West Vinewood", "East Vinewood",
                "Downtown Vinewood", "Vinewood Hills", "Hawick", "Alta",
                "Mirror Park", "Tataviam Mountains", "Vinewood Racetrack",
                "Land Act Dam", "Sandy Shores", "Grapeseed", "Paleto Bay",
                "Harmony", "Grand Senora Desert", "Great Chaparral",
                "Bolingbroke Penitentiary",
            ],
            "district_rds": {},
        },
    },
}

_PHONETIC_WORDS = {
    "adam": "a", "alpha": "a", "boy": "b", "bravo": "b",
    "charles": "c", "charlie": "c", "david": "d", "delta": "d",
    "edward": "e", "echo": "e", "frank": "f", "foxtrot": "f",
    "george": "g", "golf": "g", "henry": "h", "hotel": "h",
    "ida": "i", "india": "i", "john": "j", "juliet": "j", "juliett": "j",
    "king": "k", "kilo": "k", "lincoln": "l", "lima": "l",
    "mary": "m", "mike": "m", "nora": "n", "november": "n",
    "ocean": "o", "oscar": "o", "paul": "p", "papa": "p",
    "queen": "q", "quebec": "q", "robert": "r", "romeo": "r",
    "sam": "s", "sierra": "s", "supervisor": "s",
    "tom": "t", "tango": "t", "union": "u", "uniform": "u",
    "victor": "v", "william": "w", "whiskey": "w",
    "xray": "x", "young": "y", "yankee": "y", "zebra": "z", "zulu": "z",
}

_NUM_WORDS = {
    "zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
    "ten": "10", "eleven": "11", "twelve": "12", "thirteen": "13",
    "fourteen": "14", "fifteen": "15", "sixteen": "16", "seventeen": "17",
    "eighteen": "18", "nineteen": "19", "twenty": "20", "thirty": "30",
    "forty": "40", "fifty": "50", "sixty": "60", "seventy": "70",
    "eighty": "80", "ninety": "90",
}

_CS_SPLIT_RE = re.compile(r"^(\d{1,2})([A-Za-z]{1,4})(\d{1,3})$")


def _norm_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())


def _norm_callsign_token(callsign: str | None) -> str:
    raw = str(callsign or "").lower()
    raw = re.sub(r"\bcanine\b", "k9", raw)
    raw = re.sub(r"\bk[- ]9", "k9", raw)
    raw = re.sub(
        r"[a-z]+",
        lambda m: _NUM_WORDS.get(m.group(0), m.group(0)),
        raw,
    )
    raw = re.sub(
        r"[a-z]+",
        lambda m: _PHONETIC_WORDS.get(m.group(0), m.group(0)),
        raw,
    )
    return re.sub(r"[^a-z0-9]", "", raw)


def _parse_callsign(callsign: str | None) -> tuple[str, str, int] | None:
    norm = _norm_callsign_token(callsign)
    if not norm:
        return None
    m = _CS_SPLIT_RE.match(norm)
    if not m:
        return None
    return m.group(1), m.group(2).upper(), int(m.group(3))


def _parse_beat_range(val: Any) -> tuple[int, int] | None:
    if isinstance(val, (list, tuple)) and len(val) >= 2:
        try:
            a, b = int(val[0]), int(val[1])
            return (min(a, b), max(a, b))
        except (TypeError, ValueError):
            return None
    if isinstance(val, str):
        nums = re.findall(r"\d+", val)
        if len(nums) >= 2:
            a, b = int(nums[0]), int(nums[1])
            return (min(a, b), max(a, b))
    return None


def _parse_beat_list(val: Any) -> set[int]:
    out: set[int] = set()
    if isinstance(val, (list, tuple, set)):
        items = val
    elif isinstance(val, str):
        items = re.split(r"[,\s]+", val.strip())
    else:
        return out
    for it in items:
        try:
            if str(it).strip():
                out.add(int(str(it).strip()))
        except ValueError:
            continue
    return out


def _stable_hash(text: str) -> int:
    h = 0x811C9DC5
    for ch in str(text or "").encode("utf-8", "ignore"):
        h ^= ch
        h = (h * 0x01000193) & 0xFFFFFFFF
    return h


class DivisionManager:
    def __init__(self, cfg: dict | None = None, own_callsigns: list[str] | None = None) -> None:
        self.enabled = True
        self.patrol_filter = "all"
        self.active_division = "auto"
        self.announce_division = True
        self.supervisor_station_id = "2"
        self.supervisor_beats: set[int] = {60, 70, 80}
        self.own_callsigns: list[str] = []
        self.callsign_overrides: dict[str, str] = {}
        self.stations: dict[str, dict[str, Any]] = {}
        self._district_to_div: dict[str, str] = {}
        self._explicit_rd: dict[str, str] = {}
        self.configure(cfg, own_callsigns)

    def configure(self, cfg: dict | None = None, own_callsigns: list[str] | None = None) -> None:
        merged = copy.deepcopy(DEFAULT_DIVISIONS_CFG)
        if isinstance(cfg, dict):
            for k in (
                "enabled",
                "patrol_filter",
                "active_division",
                "announce_division",
                "supervisor_station_id",
                "supervisor_beats",
            ):
                if k in cfg and cfg[k] is not None:
                    merged[k] = cfg[k]
            if isinstance(cfg.get("callsign_overrides"), dict):
                merged["callsign_overrides"] = dict(cfg["callsign_overrides"])
            if isinstance(cfg.get("stations"), dict) and cfg["stations"]:
                new_stations: dict[str, dict[str, Any]] = {}
                for sk, sv in cfg["stations"].items():
                    if not isinstance(sv, dict):
                        continue
                    base = copy.deepcopy(merged["stations"].get(sk, {}))
                    base.update(sv)
                    new_stations[str(sk)] = base
                if new_stations:
                    merged["stations"] = new_stations

        self.enabled = bool(merged.get("enabled", True))
        pf = str(merged.get("patrol_filter", "all") or "all").strip().lower()
        self.patrol_filter = pf if pf in ("all", "assigned_plus_priority", "assigned_only") else "all"
        self.active_division = str(merged.get("active_division", "auto") or "auto").strip().lower()
        self.announce_division = bool(merged.get("announce_division", True))
        self.supervisor_station_id = re.sub(
            r"[^0-9A-Za-z]", "", str(merged.get("supervisor_station_id") or "")
        ).strip()
        self.supervisor_beats = _parse_beat_list(merged.get("supervisor_beats", [60, 70, 80]))
        self.own_callsigns = [str(c).strip() for c in (own_callsigns or []) if str(c).strip()]

        self.callsign_overrides = {
            _norm_callsign_token(k): str(v).strip().lower()
            for k, v in (merged.get("callsign_overrides") or {}).items()
            if str(k).strip() and str(v).strip()
        }

        self.stations = {}
        self._district_to_div = {}
        self._explicit_rd = {}

        for raw_key, spec in (merged.get("stations") or {}).items():
            key = str(raw_key).strip().lower()
            name = str(spec.get("name") or raw_key).strip()
            station_id = re.sub(r"[^0-9A-Za-z]", "", str(spec.get("station_id") or "")).strip()
            rd_prefix = re.sub(r"\D", "", str(spec.get("rd_prefix") or station_id))[:2]
            beat_range = _parse_beat_range(spec.get("beat_range"))
            explicit_raw = spec.get("explicit_callsigns") or []
            if isinstance(explicit_raw, str):
                explicit_raw = [s.strip() for s in explicit_raw.split(",") if s.strip()]
            explicit_cs = {
                _norm_callsign_token(c)
                for c in explicit_raw
                if _norm_callsign_token(c)
            }
            raw_prefixes = spec.get("callsign_prefixes")
            if isinstance(raw_prefixes, str):
                raw_prefixes = [s.strip() for s in raw_prefixes.split(",") if s.strip()]
            prefixes = [
                _norm_key(p)
                for p in (raw_prefixes or [])
                if _norm_key(p)
            ]
            if not prefixes and beat_range is None and station_id:
                prefixes = [_norm_key(station_id)]
            districts = [str(d).strip() for d in (spec.get("districts") or []) if str(d).strip()]
            district_rds = {
                _norm_key(dk): re.sub(r"\D", "", str(dv))
                for dk, dv in (spec.get("district_rds") or {}).items()
                if _norm_key(dk) and re.sub(r"\D", "", str(dv))
            }
            entry = {
                "key": key,
                "name": name,
                "station_id": station_id,
                "rd_prefix": rd_prefix,
                "beat_range": beat_range,
                "explicit_callsigns": explicit_cs,
                "callsign_prefixes": prefixes,
                "districts": districts,
                "district_rds": district_rds,
            }
            self.stations[key] = entry
            for d in districts:
                dk = _norm_key(d)
                if dk:
                    self._district_to_div[dk] = key
            for dk, rdv in district_rds.items():
                self._explicit_rd[dk] = rdv

    def list_divisions(self) -> list[dict[str, Any]]:
        return list(self.stations.values())

    def get(self, key: str | None) -> dict[str, Any] | None:
        if not key:
            return None
        return self.stations.get(str(key).strip().lower())

    def is_supervisor_callsign(self, callsign: str | None) -> bool:
        if not self.enabled or not callsign:
            return False
        parsed = _parse_callsign(callsign)
        if not parsed:
            return False
        st_id, _letters, beat = parsed
        if self.supervisor_station_id and st_id != self.supervisor_station_id:
            return False
        return beat in self.supervisor_beats

    def division_for_callsign(self, callsign: str | None) -> dict[str, Any] | None:
        if not self.enabled or not callsign:
            return None
        norm = _norm_callsign_token(callsign)
        if not norm:
            return None
        if norm in self.callsign_overrides:
            hit = self.get(self.callsign_overrides[norm])
            if hit:
                return hit
        for st in self.stations.values():
            if norm in st.get("explicit_callsigns", set()):
                return st
        if self.is_supervisor_callsign(callsign):
            return None
        parsed = _parse_callsign(callsign)
        if parsed is not None:
            st_id, _letters, beat = parsed
            for st in self.stations.values():
                br = st.get("beat_range")
                if not br:
                    continue
                if st["station_id"] and st_id != st["station_id"]:
                    continue
                if br[0] <= beat <= br[1]:
                    return st
        best = None
        best_len = 0
        shared_station = (
            len({st["station_id"] for st in self.stations.values() if st["station_id"]}) == 1
        )
        for st in self.stations.values():
            for pref in st["callsign_prefixes"]:
                if shared_station and len(pref) <= 1:
                    continue
                if norm.startswith(pref) and len(pref) > best_len:
                    best = st
                    best_len = len(pref)
        return best

    def assigned_divisions(self, own_callsigns: list[str] | None = None) -> list[dict[str, Any]]:
        if not self.enabled:
            return []
        if self.active_division == "all":
            return []
        if self.active_division != "auto":
            pinned = self.get(self.active_division)
            return [pinned] if pinned else []
        cs_list = own_callsigns if own_callsigns is not None else self.own_callsigns
        out: list[dict[str, Any]] = []
        seen: set[str] = set()
        for cs in cs_list:
            div = self.division_for_callsign(cs)
            if div and div["key"] not in seen:
                seen.add(div["key"])
                out.append(div)
        return out

    def active_label(self) -> str:
        if not self.enabled:
            return "Divisions: Off"
        divs = self.assigned_divisions()
        if not divs:
            if self.active_division == "auto" and any(
                self.is_supervisor_callsign(c) for c in self.own_callsigns
            ):
                return "Division Supervisor (All Areas)"
            return "All Divisions"
        parts = []
        for d in divs[:2]:
            rdp = d.get("rd_prefix") or ""
            st = d.get("station_id") or ""
            tag = f"RD {rdp}xx" if rdp else (f"Stn {st}" if st else "")
            parts.append(f"{d['name']} ({tag})" if tag else d["name"])
        return " / ".join(parts)

    def division_for_location(self, location: str | None, district_hint: str | None = None) -> dict[str, Any] | None:
        if not self.enabled:
            return None
        candidates: list[str] = []
        if district_hint:
            candidates.append(district_hint)
        if location:
            candidates.append(location)
            try:
                from modules.geo import district_for
                d = district_for(location)
                if d:
                    candidates.insert(0, d)
            except Exception:
                pass
        for cand in candidates:
            ck = _norm_key(cand)
            if ck in self._district_to_div:
                return self.stations.get(self._district_to_div[ck])
        low_loc = _norm_key(location or "")
        if low_loc:
            for dk, div_key in self._district_to_div.items():
                if len(dk) >= 4 and dk in low_loc:
                    return self.stations.get(div_key)
        return None

    def rd_for_location(self, location: str | None, district_hint: str | None = None) -> str | None:
        if not self.enabled or not location:
            return None
        for cand in (location, district_hint or ""):
            ck = _norm_key(cand)
            if ck and ck in self._explicit_rd:
                return self._explicit_rd[ck]
        div = self.division_for_location(location, district_hint=district_hint)
        if not div:
            return None
        pref = div.get("rd_prefix") or ""
        if not pref:
            return None
        pref_num = pref.zfill(2)[:2]
        seed = _norm_key(location) or _norm_key(district_hint or div["key"])
        beat = (_stable_hash(seed) % 98) + 1
        return f"{pref_num}{beat:02d}"

    def should_receive_call(
        self,
        location: str | None,
        is_priority: bool = False,
        is_panic: bool = False,
    ) -> tuple[bool, str, dict[str, Any] | None]:
        call_div = self.division_for_location(location)
        if not self.enabled or self.patrol_filter == "all":
            return True, "all divisions", call_div
        if is_panic:
            return True, "panic bypass", call_div
        assigned = self.assigned_divisions()
        if not assigned:
            return True, "no assigned division", call_div
        if call_div is None:
            return True, "location unmapped", None
        assigned_keys = {d["key"] for d in assigned}
        if call_div["key"] in assigned_keys:
            return True, f"in assigned division ({call_div['name']})", call_div
        if self.patrol_filter == "assigned_plus_priority" and is_priority:
            return True, f"priority citywide ({call_div['name']})", call_div
        names = "/".join(d["name"] for d in assigned)
        return False, f"outside patrol area ({call_div['name']}; assigned {names})", call_div


_MANAGER = DivisionManager()


def configure(cfg: dict | None = None, own_callsigns: list[str] | None = None) -> None:
    _MANAGER.configure(cfg, own_callsigns)


def manager() -> DivisionManager:
    return _MANAGER


def list_divisions() -> list[dict[str, Any]]:
    return _MANAGER.list_divisions()


def is_supervisor_callsign(callsign: str | None) -> bool:
    return _MANAGER.is_supervisor_callsign(callsign)


def division_for_callsign(callsign: str | None) -> dict[str, Any] | None:
    return _MANAGER.division_for_callsign(callsign)


def assigned_divisions(own_callsigns: list[str] | None = None) -> list[dict[str, Any]]:
    return _MANAGER.assigned_divisions(own_callsigns)


def division_for_location(location: str | None, district_hint: str | None = None) -> dict[str, Any] | None:
    return _MANAGER.division_for_location(location, district_hint=district_hint)


def rd_for_location(location: str | None, district_hint: str | None = None) -> str | None:
    return _MANAGER.rd_for_location(location, district_hint=district_hint)


def should_receive_call(
    location: str | None, is_priority: bool = False, is_panic: bool = False
) -> tuple[bool, str, dict[str, Any] | None]:
    return _MANAGER.should_receive_call(location, is_priority=is_priority, is_panic=is_panic)


__all__ = [
    "DEFAULT_DIVISIONS_CFG",
    "DivisionManager",
    "configure",
    "manager",
    "list_divisions",
    "is_supervisor_callsign",
    "division_for_callsign",
    "assigned_divisions",
    "division_for_location",
    "rd_for_location",
    "should_receive_call",
]
