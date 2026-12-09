from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from modules import agency as _agency
from modules import divisions as _divisions

try:
    from modules.geo import same_area as _geo_same_area
except Exception:
    def _geo_same_area(_a, _b) -> bool:
        return False


_CHECKABLE_STATUSES = frozenset({
    "code6", "code6a", "code6c", "code6g", "code6m",
    "on_scene", "stakeout", "ambush_caution",
})
_BUSY_STATUSES = frozenset({
    "assigned", "en_route", "on_scene", "custody", "returning", "stakeout", "ambush_caution",
    "code6", "code6a", "code6c", "code6g", "code6m",
    "code7", "out_of_service", "busy", "off_duty", "distress", "pursuit",
})


def _norm_unit_key(cs: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", str(cs or "").lower())


@dataclass
class UnitRecord:
    callsign: str
    key: str
    division_key: str | None = None
    division_name: str | None = None
    station_id: str | None = None
    role: str = "patrol"
    status: str = "available"
    status_since: float = 0.0
    location: str | None = None
    details: str | None = None
    assigned_incident_id: str | None = None
    awaiting_ack: bool = False
    ack_deadline: float = 0.0
    status_checks_sent: int = 0
    last_status_check_at: float = 0.0
    escalated_no_response: bool = False
    last_heard: float = 0.0
    call_count: int = 0
    is_own: bool = False
    response_mode: str | None = None


@dataclass
class IncidentRecord:
    incident_id: str
    ftype: str
    category: str = "call"
    location: str | None = None
    rd: str | None = None
    division_key: str | None = None
    division_name: str | None = None
    urgency: str = "routine"
    summary: str = ""
    assigned_unit: str | None = None
    assigned_units: list[str] = field(default_factory=list)
    acknowledged: bool = False
    re_broadcast_count: int = 0
    created_at: float = 0.0
    updated_at: float = 0.0
    resolved: bool = False


class DispatchState:
    def __init__(self, cfg: dict | None = None, agency_id: str | None = None) -> None:
        self._lock = threading.RLock()
        self.agency_id = (
            _agency.normalize_agency_id(agency_id)
            if agency_id is not None
            else _agency.active_agency_id()
        )
        self.units: dict[str, UnitRecord] = {}
        self.incidents: dict[str, IncidentRecord] = {}
        self._inc_seq = 0
        self._last_emergency_at = 0.0
        self._phrase_idx: dict[str, int] = {}
        self.configure(cfg, agency_id=self.agency_id)

    def configure(self, cfg: dict | None = None, agency_id: str | None = None) -> None:
        with self._lock:
            c = cfg or {}
            if agency_id is not None:
                self.agency_id = _agency.normalize_agency_id(agency_id)
            self.enabled = bool(c.get("enabled", True))
            self.proactive_checks = bool(c.get("proactive_checks", True))
            self.code6_check_sec = max(20.0, float(c.get("code6_check_sec", 300) or 300))
            self.status_followup_sec = max(15.0, float(c.get("status_followup_sec", 90) or 90))
            self.max_status_checks = max(1, int(c.get("max_status_checks", 2) or 2))
            self.unacked_call_sec = max(15.0, float(c.get("unacked_call_sec", 60) or 60))
            self.emergency_defer_sec = max(20.0, float(c.get("emergency_defer_sec", 120) or 120))
            self.direct_assign_enabled = bool(c.get("direct_assign_enabled", True))
            self.unit_stale_sec = max(300.0, float(c.get("unit_stale_sec", 1800) or 1800))

            for u in self.units.values():
                self._refresh_unit_meta(u)

    def reset_for_agency(self, agency_id: str, own_callsigns: list[str] | None = None) -> None:
        with self._lock:
            self.agency_id = _agency.normalize_agency_id(agency_id)
            self.units.clear()
            self.incidents.clear()
            self._last_emergency_at = 0.0
            if own_callsigns:
                self.seed_own_units(own_callsigns)

    def _pick_phrase(self, bucket: str, options: list[str]) -> str:
        if not options:
            return ""
        idx = self._phrase_idx.get(bucket, 0)
        self._phrase_idx[bucket] = (idx + 1) % len(options)
        return options[idx % len(options)]

    def _refresh_unit_meta(self, u: UnitRecord) -> None:
        mgr = _divisions.manager()
        div = mgr.division_for_callsign(u.callsign)
        if div:
            u.division_key = div.get("key")
            u.division_name = div.get("name")
            u.station_id = div.get("station_id")
        else:
            u.division_key = None
            u.division_name = None
            u.station_id = None
        u.role = _agency.classify_unit_role(u.callsign, self.agency_id)

    def _ensure_unit(
        self,
        callsign: str,
        now: float | None = None,
        is_own: bool = False,
    ) -> UnitRecord | None:
        key = _norm_unit_key(callsign)
        if not key:
            return None
        ts = float(time.time() if now is None else now)
        u = self.units.get(key)
        if u is None:
            u = UnitRecord(
                callsign=str(callsign).strip(),
                key=key,
                status="available",
                status_since=ts,
                last_heard=ts,
                is_own=is_own,
            )
            self._refresh_unit_meta(u)
            self.units[key] = u
        else:
            if len(str(callsign).strip()) >= len(u.callsign):
                u.callsign = str(callsign).strip()
            if is_own:
                u.is_own = True
            self._refresh_unit_meta(u)
        return u

    def seed_own_units(self, callsigns: list[str] | None, now: float | None = None) -> None:
        with self._lock:
            for cs in callsigns or []:
                s = str(cs or "").strip()
                if s:
                    self._ensure_unit(s, now=now, is_own=True)

    def get_unit(self, callsign: str | None) -> UnitRecord | None:
        with self._lock:
            return self.units.get(_norm_unit_key(callsign))

    def _mark_unit_answered(self, u: UnitRecord, now: float) -> None:
        u.status_checks_sent = 0
        u.last_status_check_at = 0.0
        u.escalated_no_response = False
        u.awaiting_ack = False
        u.ack_deadline = 0.0
        if u.assigned_incident_id and u.assigned_incident_id in self.incidents:
            inc = self.incidents[u.assigned_incident_id]
            inc.acknowledged = True
            inc.updated_at = now

    def record_unit_event(
        self,
        callsign: str | None,
        event_type: str,
        location: str | None = None,
        code6_variant: str = "6",
        subcode: str | None = None,
        details: str | None = None,
        raw_text: str | None = None,
        incident_id: str | None = None,
        now: float | None = None,
    ) -> UnitRecord | None:
        if not callsign:
            return None
        with self._lock:
            ts = float(time.time() if now is None else now)
            u = self._ensure_unit(callsign, now=ts)
            if u is None:
                return None
            u.last_heard = ts
            if location:
                u.location = str(location).strip()
            if details:
                u.details = str(details).strip()

            ev = str(event_type or "").strip().lower()
            sc = str(subcode or "").strip().lower()
            low = str(raw_text or "").lower()

            if ev == "panic":
                u.status = "distress"
                u.status_since = ts
                self._mark_unit_answered(u, ts)
                self._last_emergency_at = ts
            elif ev == "code6":
                if sc == "code 77":
                    new_st = "ambush_caution"
                elif sc == "code 5":
                    new_st = "stakeout"
                elif sc == "10-97":
                    new_st = "on_scene"
                else:
                    var = str(code6_variant or "6").upper()
                    new_st = "code6c" if var == "6C" else (f"code{var.lower()}" if var in ("6A", "6G", "6M") else "code6")
                if u.status != new_st:
                    u.status = new_st
                    u.status_since = ts
                self._mark_unit_answered(u, ts)
                if new_st in ("code6c", "ambush_caution"):
                    self._last_emergency_at = ts
            elif ev in ("responding", "unit_responding"):
                u.status = "en_route"
                u.status_since = ts
                u.response_mode = sc or "routine"
                if incident_id and incident_id in self.incidents:
                    inc_obj = self.incidents[incident_id]
                    u.assigned_incident_id = incident_id
                    if not u.location and inc_obj.location:
                        u.location = inc_obj.location
                    if u.callsign not in inc_obj.assigned_units:
                        inc_obj.assigned_units.append(u.callsign)
                self._mark_unit_answered(u, ts)
            elif ev in ("clear", "station_departure", "unit_clear"):
                if sc == "code 4a":
                    u.status = "on_scene"
                    u.status_since = ts
                else:
                    inc_id = u.assigned_incident_id
                    if inc_id and inc_id in self.incidents:
                        self.incidents[inc_id].resolved = True
                        if sc == "code 14":
                            for other in self.units.values():
                                if other.assigned_incident_id == inc_id:
                                    other.status = "available"
                                    other.status_since = ts
                                    other.assigned_incident_id = None
                                    self._mark_unit_answered(other, ts)
                    u.status = "available"
                    u.status_since = ts
                    u.assigned_incident_id = None
                self._mark_unit_answered(u, ts)
            elif ev == "code7":
                if sc == "10-6":
                    u.status = "busy"
                elif sc == "10-7":
                    u.status = "out_of_service"
                else:
                    u.status = "code7"
                u.status_since = ts
                self._mark_unit_answered(u, ts)
            elif ev == "eow":
                u.status = "off_duty"
                u.status_since = ts
                u.assigned_incident_id = None
                self._mark_unit_answered(u, ts)
            elif ev in ("cad", "out_status"):
                if sc == "10-15":
                    u.status = "custody"
                elif sc == "10-19":
                    u.status = "returning"
                else:
                    u.status = "busy"
                u.status_since = ts
                self._mark_unit_answered(u, ts)
            elif ev == "channel_request":
                self._mark_unit_answered(u, ts)
            elif ev == "unit_ack":
                self._mark_unit_answered(u, ts)
                if re.search(r"\b(?:code\s*4n|code\s*4|code\s*14|10-98|10-8|clear|available)\b", low) and not re.search(r"\bcode\s*4a\b", low):
                    if u.assigned_incident_id and u.assigned_incident_id in self.incidents:
                        self.incidents[u.assigned_incident_id].resolved = True
                    u.status = "available"
                    u.status_since = ts
                    u.assigned_incident_id = None
                elif re.search(r"\b(?:10-97|on\s*scene|code\s*4a)\b", low):
                    u.status = "on_scene"
                    u.status_since = ts
                elif re.search(r"\b(?:en\s*route|responding|copy|10-4)\b", low):
                    if u.status == "assigned":
                        u.status = "en_route"
                        u.status_since = ts
            elif ev == "radio":
                self._mark_unit_answered(u, ts)
                if re.search(r"shots fired|in distress|man down|officer down|deputy down|997|998|999|10[- ]?33|11[- ]?99|\b706b\b|\b923\b", low):
                    u.status = "distress"
                    u.status_since = ts
                    self._last_emergency_at = ts
                elif re.search(r"in pursuit|vehicle pursuit|foot pursuit", low):
                    u.status = "pursuit"
                    u.status_since = ts
                    self._last_emergency_at = ts
                elif re.search(r"\b10[- ]?15\b|in custody", low):
                    u.status = "custody"
                    u.status_since = ts
                elif re.search(r"\b10[- ]?19\b", low):
                    u.status = "returning"
                    u.status_since = ts
                elif re.search(r"\b10[- ]?6\b", low):
                    u.status = "busy"
                    u.status_since = ts
                elif re.search(r"\b10[- ]?7\b", low):
                    u.status = "out_of_service"
                    u.status_since = ts
                elif re.search(r"\b10[- ]?97\b|on\s*scene", low):
                    u.status = "on_scene"
                    u.status_since = ts
            return u

    def urgency_for(self, flag: dict | None, verdict: Any = None) -> str:
        ftype = str((flag or {}).get("type") or "").lower()
        prio = bool((flag or {}).get("priority")) or bool(getattr(verdict, "priority", False))
        raw = " ".join(
            str((flag or {}).get(k) or "") for k in ("raw", "body", "situation", "alarm")
        ).lower()
        if ftype == "panic" or re.search(
            r"shots?\s+fired|officer\s+(?:down|in distress|needs help)|"
            r"deputy\s+(?:down|in distress|needs help|requires)|man\s+down|"
            r"11[- ]?99|\b999\b|\b998\b|\b997\b|\b10[- ]?33\b|\b706b\b|\b923\b|"
            r"in pursuit|active shooter|hostage|code\s*6\s*(?:c|charles)\b",
            raw,
        ):
            return "emergency"
        if prio or str((flag or {}).get("needs") or "").lower() == "backup" or re.search(
            r"\bcode\s*77\b|\b706\b|\b201\b|\b203\b|\b215\b",
            raw,
        ):
            return "priority"
        if ftype == "channel_request":
            return "elevated"
        if ftype == "responding":
            return "priority" if str((flag or {}).get("response_mode") or "").lower() == "code3" else "routine"
        if getattr(verdict, "is_update", False) or str((flag or {}).get("needs") or "").lower() == "additional":
            return "elevated"
        return "routine"

    def choose_assignment(self, inc: IncidentRecord, now: float | None = None) -> dict[str, Any]:
        with self._lock:
            ts = float(time.time() if now is None else now)
            area_name = inc.division_name
            if inc.urgency == "emergency":
                return {"mode": "all_units", "unit": None, "area": area_name, "candidates": []}

            if not self.direct_assign_enabled or not inc.division_key:
                mode = "open_division" if area_name else "all_units"
                return {"mode": mode, "unit": None, "area": area_name, "candidates": []}

            want_traffic = inc.category == "traffic"
            want_gang = "gang" in (inc.summary or "").lower()

            scored: list[tuple[tuple[int, int, int, float], UnitRecord]] = []
            for u in self.units.values():
                if u.status != "available":
                    continue
                if u.role in ("supervisor", "air"):
                    continue
                if (ts - u.last_heard) > self.unit_stale_sec and not u.is_own:
                    continue
                if u.division_key != inc.division_key:
                    continue

                role_pref = 1
                if want_traffic and u.role == "traffic":
                    role_pref = 0
                elif want_gang and u.role == "specialized":
                    role_pref = 0
                elif not want_traffic and u.role == "patrol":
                    role_pref = 0
                elif u.role == "detective":
                    role_pref = 2

                prox = 0 if (inc.location and u.location and _geo_same_area(inc.location, u.location)) else 1
                scored.append(((role_pref, prox, u.call_count, -u.last_heard), u))

            if not scored:
                mode = "open_division" if area_name else "all_units"
                return {"mode": mode, "unit": None, "area": area_name, "candidates": []}

            scored.sort(key=lambda item: item[0])
            best_u = scored[0][1]
            best_u.status = "assigned"
            best_u.status_since = ts
            best_u.assigned_incident_id = inc.incident_id
            best_u.awaiting_ack = True
            best_u.ack_deadline = ts + self.unacked_call_sec
            best_u.call_count += 1

            inc.assigned_unit = best_u.callsign
            if best_u.callsign not in inc.assigned_units:
                inc.assigned_units.append(best_u.callsign)

            return {
                "mode": "direct",
                "unit": best_u.callsign,
                "area": area_name,
                "candidates": [u.callsign for _, u in scored[:3]],
            }

    def register_incident(
        self,
        flag: dict,
        verdict: Any = None,
        now: float | None = None,
    ) -> tuple[IncidentRecord, dict[str, Any]]:
        with self._lock:
            ts = float(time.time() if now is None else now)
            self._inc_seq += 1
            loc = flag.get("location")
            mgr = _divisions.manager()
            div = mgr.division_for_location(loc) if loc else None
            div_key = div.get("key") if div else None
            div_name = (div.get("name") if div else None) or getattr(verdict, "division", None)
            rd = None
            if loc:
                try:
                    rd = mgr.rd_for_location(loc)
                except Exception:
                    rd = None

            urgency = self.urgency_for(flag, verdict)
            if urgency == "emergency":
                self._last_emergency_at = ts

            inc_id = str(flag.get("incident") or f"inc_{self._inc_seq}")
            summary = str(flag.get("situation") or flag.get("body") or flag.get("alarm") or "")
            cat = str(getattr(verdict, "category", None) or flag.get("type") or "call")
            inc = IncidentRecord(
                incident_id=inc_id,
                ftype=str(flag.get("type") or "call"),
                category=cat,
                location=loc,
                rd=rd,
                division_key=div_key,
                division_name=div_name,
                urgency=urgency,
                summary=summary,
                created_at=ts,
                updated_at=ts,
            )
            self.incidents[inc_id] = inc

            if inc.ftype in ("call", "alarm"):
                assignment = self.choose_assignment(inc, now=ts)
            else:
                assignment = {
                    "mode": "all_units" if urgency == "emergency" else "unit_response",
                    "unit": flag.get("callsign"),
                    "area": div_name,
                    "candidates": [],
                }
            return inc, assignment

    def _emergency_active(self, now: float) -> bool:
        if (now - self._last_emergency_at) < self.emergency_defer_sec:
            return True
        return any(u.status in ("distress", "pursuit") for u in self.units.values())

    def poll_proactive_actions(self, now: float | None = None) -> list[dict[str, Any]]:
        with self._lock:
            if not self.enabled or not self.proactive_checks:
                return []
            ts = float(time.time() if now is None else now)
            if self._emergency_active(ts):
                return []

            ag = _agency.get_agency(self.agency_id)
            actions: list[dict[str, Any]] = []

            for u in list(self.units.values()):
                if u.status in _CHECKABLE_STATUSES:
                    interval = (
                        min(180.0, self.code6_check_sec * 0.6)
                        if u.status == "code6c"
                        else self.code6_check_sec
                    )
                    loc_str = f" at {u.location}" if u.location else ""

                    if u.status_checks_sent == 0 and (ts - u.status_since) >= interval:
                        tmpl = self._pick_phrase("status_check", ag["status_check_templates"])
                        u.status_checks_sent = 1
                        u.last_status_check_at = ts
                        actions.append(
                            {
                                "kind": "status_check",
                                "callsign": u.callsign,
                                "urgency": "elevated" if u.status == "code6c" else "routine",
                                "text": tmpl.format(unit=u.callsign, loc_str=loc_str),
                            }
                        )
                    elif (
                        1 <= u.status_checks_sent < self.max_status_checks
                        and (ts - u.last_status_check_at) >= self.status_followup_sec
                    ):
                        tmpl = self._pick_phrase("status_followup", ag["status_followup_templates"])
                        u.status_checks_sent += 1
                        u.last_status_check_at = ts
                        actions.append(
                            {
                                "kind": "status_followup",
                                "callsign": u.callsign,
                                "urgency": "elevated",
                                "text": tmpl.format(unit=u.callsign, loc_str=loc_str),
                            }
                        )
                    elif (
                        u.status_checks_sent >= self.max_status_checks
                        and not u.escalated_no_response
                        and (ts - u.last_status_check_at) >= self.status_followup_sec
                    ):
                        tmpl = self._pick_phrase("status_no_resp", ag["status_no_response_templates"])
                        u.escalated_no_response = True
                        u.last_status_check_at = ts
                        actions.append(
                            {
                                "kind": "status_no_response",
                                "callsign": u.callsign,
                                "urgency": "priority",
                                "text": tmpl.format(unit=u.callsign, loc_str=loc_str),
                            }
                        )

                if u.awaiting_ack and u.ack_deadline > 0.0 and ts >= u.ack_deadline:
                    u.awaiting_ack = False
                    u.ack_deadline = 0.0
                    inc = self.incidents.get(u.assigned_incident_id or "")
                    if u.status == "assigned":
                        u.status = "available"
                        u.status_since = ts
                    u.assigned_incident_id = None
                    if inc and not inc.acknowledged and not inc.resolved and inc.re_broadcast_count < 1:
                        inc.re_broadcast_count += 1
                        loc_str = f" at {inc.location}" if inc.location else ""
                        area = inc.division_name or ag.get("area_noun", "division")
                        tmpl = self._pick_phrase("unacked", ag["unacked_followup_templates"])
                        actions.append(
                            {
                                "kind": "unacked_followup",
                                "callsign": u.callsign,
                                "incident_id": inc.incident_id,
                                "urgency": "elevated" if inc.urgency == "priority" else "routine",
                                "text": tmpl.format(unit=u.callsign, loc_str=loc_str, area=area),
                            }
                        )

            return actions

    def format_assignment_line(
        self,
        assignment: dict[str, Any] | None,
        call_body: str,
        urgency: str = "routine",
    ) -> str:
        ag = _agency.get_agency(self.agency_id)
        if not assignment:
            return f"All units, {call_body}"
        mode = assignment.get("mode")
        unit = assignment.get("unit")
        area = assignment.get("area")
        if mode == "direct" and unit:
            tmpl = self._pick_phrase("direct_assign", ag["direct_assign_templates"])
            return tmpl.format(unit=unit, body=call_body)
        if mode == "open_division" and area:
            tmpl = self._pick_phrase("open_div", ag["open_division_templates"])
            return tmpl.format(area=area, body=call_body)
        if urgency == "emergency":
            return f"All units, all units! {call_body}"
        return f"All units, {call_body}"

    def build_ai_context(
        self,
        flag: dict | None,
        inc: IncidentRecord | None = None,
        assignment: dict[str, Any] | None = None,
    ) -> str:
        with self._lock:
            ag = _agency.get_agency(self.agency_id)
            lines = [
                f"Agency: {ag['short']} ({ag['name']}); Dispatch identity: {ag['dispatch_name']}.",
                "Rules: Use the exact operational context below; never invent unit statuses, locations, or names.",
            ]
            if assignment:
                mode = assignment.get("mode")
                unit = assignment.get("unit")
                area = assignment.get("area")
                if mode == "direct" and unit:
                    lines.append(f"Assignment instruction: Directly assign to available unit {unit}.")
                elif mode == "open_division" and area:
                    lines.append(f"Assignment instruction: Open broadcast to {area} units.")
                else:
                    lines.append("Assignment instruction: All-units broadcast.")
            if inc:
                lines.append(f"Urgency tier: {inc.urgency}.")
                if inc.division_name:
                    lines.append(f"Patrol area: {inc.division_name}.")
                if inc.rd:
                    lines.append(f"Reporting District (exact 4 digits): {inc.rd}.")
            cs = (flag or {}).get("callsign")
            if cs:
                role = _agency.classify_unit_role(cs, self.agency_id)
                lines.append(f"Speaking unit: {cs} (role: {role}).")
            active_summary = []
            for u in list(self.units.values())[:6]:
                st = u.status
                loc = f" @ {u.location}" if u.location else ""
                active_summary.append(f"{u.callsign}={st}{loc}")
            if active_summary:
                lines.append("Active unit statuses: " + "; ".join(active_summary))
            return "\n".join(lines)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "agency_id": self.agency_id,
                "units": [
                    {
                        "callsign": u.callsign,
                        "division": u.division_name or "Roaming",
                        "role": u.role,
                        "status": u.status,
                        "location": u.location or "",
                        "checks": u.status_checks_sent,
                        "escalated": u.escalated_no_response,
                    }
                    for u in self.units.values()
                ],
                "active_incidents": sum(1 for i in self.incidents.values() if not i.resolved),
            }

    def resolve_last_incident(
        self,
        callsign: str | None = None,
        now: float | None = None,
        max_age_sec: float = 900.0,
    ) -> dict[str, Any]:
        with self._lock:
            ts = float(time.time() if now is None else now)
            active: list[IncidentRecord] = []
            for inc in self.incidents.values():
                if inc.resolved:
                    continue
                if inc.ftype not in ("call", "alarm") and not (
                    inc.ftype in ("radio", "panic") and inc.urgency in ("priority", "emergency")
                ):
                    continue
                if (ts - inc.created_at) <= max_age_sec:
                    active.append(inc)
            if not active:
                return {"status": "none", "incident": None, "candidates": []}
            active.sort(key=lambda item: item.created_at, reverse=True)
            if len(active) == 1:
                return {"status": "matched", "incident": active[0], "candidates": [active[0]]}

            unit = self.units.get(_norm_unit_key(callsign)) if callsign else None
            if unit and unit.division_key:
                same_div = [inc for inc in active if inc.division_key == unit.division_key]
                if len(same_div) == 1:
                    return {"status": "matched", "incident": same_div[0], "candidates": [same_div[0]]}

            newest, second = active[0], active[1]
            if not newest.assigned_units and (newest.created_at - second.created_at) >= 120.0:
                return {"status": "matched", "incident": newest, "candidates": [newest]}
            return {"status": "ambiguous", "incident": None, "candidates": active[:3]}
