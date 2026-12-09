from __future__ import annotations

import copy
import os
import re
from typing import Any

from modules import app_paths

LSPD_PALETTE: dict[str, tuple[str, str]] = {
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

LSSD_PALETTE: dict[str, tuple[str, str]] = {
    "page": ("#f2efe6", "#141814"),
    "sidebar": ("#f8f6ef", "#181c18"),
    "card": ("#ffffff", "#1e251f"),
    "card_alt": ("#f5f2e8", "#252f27"),
    "card_hover": ("#ebe6d8", "#2e3b30"),
    "border": ("#d5ceb8", "#374739"),
    "border_glow": ("#b49a5a", "#8e7b47"),
    "text": ("#181c18", "#e8e4d8"),
    "text_soft": ("#3a423a", "#cdc7b4"),
    "muted": ("#63685c", "#98937e"),
    "primary": ("#3d4f37", "#535c3e"),
    "primary_hover": ("#293b2d", "#64704b"),
    "primary_soft": ("#e7e1ce", "#293b2d"),
    "cyan": ("#8a7338", "#c2b280"),
    "start": ("#059669", "#10b981"),
    "start_hover": ("#047857", "#059669"),
    "start_soft": ("#d1fae5", "#132c20"),
    "stop": ("#dc2626", "#ef4444"),
    "stop_hover": ("#b91c1c", "#dc2626"),
    "stop_soft": ("#fee2e2", "#35171b"),
    "neutral": ("#e5e0cf", "#273329"),
    "neutral_hover": ("#d6cfb9", "#344437"),
    "idle": ("#8c8978", "#747364"),
    "live": ("#059669", "#10b981"),
    "speak": ("#b45309", "#f59e0b"),
    "accent": ("#9a7f3e", "#b49a5a"),
    "priority": ("#dc2626", "#f43f5e"),
    "routine": ("#535c3e", "#a69b78"),
    "suppressed": ("#918e7d", "#555a4f"),
    "ok": ("#059669", "#10b981"),
    "warn": ("#b45309", "#f59e0b"),
    "mono_bg": ("#181c18", "#101410"),
    "mono_fg": ("#c2b280", "#c2b280"),
}

LSPD_DEFAULT_DIVISIONS: dict[str, Any] = {
    "enabled": True,
    "patrol_filter": "all",
    "active_division": "auto",
    "announce_division": True,
    "supervisor_station_id": "2",
    "supervisor_beats": [60, 70, 80],
    "supervisor_callsigns": [],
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

LSSD_DEFAULT_DIVISIONS: dict[str, Any] = {
    "enabled": True,
    "patrol_filter": "all",
    "active_division": "auto",
    "announce_division": True,
    "supervisor_station_id": "",
    "supervisor_beats": [],
    "supervisor_callsigns": [
        "110L", "119L", "110S", "110D", "111S", "112S", "113S", "117S",
        "110TL", "110TS", "281S", "282S", "283S", "289S",
    ],
    "callsign_overrides": {
        "289f1": "east_davis",
        "289f2": "east_davis",
        "289f3": "east_davis",
        "289f4": "east_davis",
        "289f5": "east_davis",
        "289f6": "east_davis",
        "289f7": "east_davis",
    },
    "stations": {
        "east_county": {
            "name": "East County",
            "station_id": "11",
            "rd_prefix": "11",
            "beat_range": None,
            "explicit_callsigns": ["111", "111A", "111D", "111F", "111K1", "111T1", "111M1"],
            "callsign_prefixes": ["111"],
            "districts": [
                "Sandy Shores", "Grapeseed", "Grand Senora Desert",
                "Harmony", "Great Chaparral", "Alamo Sea",
                "Bolingbroke Penitentiary", "Mount Gordo", "San Chianski",
            ],
            "district_rds": {},
        },
        "west_county": {
            "name": "West County",
            "station_id": "11",
            "rd_prefix": "13",
            "beat_range": None,
            "explicit_callsigns": ["113", "113A", "113D", "113F", "113K1", "113T1", "113M1"],
            "callsign_prefixes": ["113"],
            "districts": [
                "Paleto Bay", "Paleto Forest", "Mt Chiliad", "Mount Chiliad",
                "Zancudo River Valley", "Zancudo River", "Fort Zancudo",
                "Banham Canyon", "Chumash", "North Chumash", "Tongva Valley",
                "Tongva Hills", "Raton Canyon", "Pacific Bluffs",
            ],
            "district_rds": {},
        },
        "north_ls": {
            "name": "North Los Santos",
            "station_id": "11",
            "rd_prefix": "17",
            "beat_range": None,
            "explicit_callsigns": [
                "117", "117A", "117B", "117D", "117E", "117F",
                "117K1", "117K2", "117K3", "117T1", "117T2", "117T3",
                "117M1", "117M2", "117M3",
            ],
            "callsign_prefixes": ["117"],
            "districts": [
                "Vinewood", "West Vinewood", "East Vinewood",
                "Downtown Vinewood", "Vinewood Hills", "Rockford Hills",
                "Richman", "Richman Glen", "Morningwood", "Burton",
                "Del Perro", "Del Perro Beach", "Puerto Del Sol",
                "Vespucci", "Vespucci Beach", "Vespucci Canals",
                "Hawick", "Alta", "Little Seoul", "Pillbox Hill",
                "Mission Row", "Legion Square", "Textile City",
                "Downtown Los Santos", "GWC and Golfing Society",
            ],
            "district_rds": {},
        },
        "west_davis": {
            "name": "West Davis",
            "station_id": "28",
            "rd_prefix": "28",
            "beat_range": None,
            "explicit_callsigns": [
                "282", "282B", "282E", "282H", "282K1", "282K2",
                "282T1", "282T2", "282M1", "282M2",
            ],
            "callsign_prefixes": ["282"],
            "districts": [
                "Strawberry", "Chamberlain Hills", "Carson", "La Puerta",
                "Maze Bank Arena", "South Los Santos",
                "Los Santos International Airport", "LSIA",
            ],
            "district_rds": {},
        },
        "east_davis": {
            "name": "East Davis",
            "station_id": "28",
            "rd_prefix": "28",
            "beat_range": None,
            "explicit_callsigns": [
                "283", "283B", "283E", "283H", "283K1", "283K2",
                "283T1", "283M1",
            ],
            "callsign_prefixes": ["283"],
            "districts": [
                "Davis", "Rancho", "Banning", "Elysian Island",
                "Terminal", "Port of Los Santos",
            ],
            "district_rds": {},
        },
        "east_ls": {
            "name": "East Los Santos",
            "station_id": "28",
            "rd_prefix": "28",
            "beat_range": None,
            "explicit_callsigns": [
                "285", "285B", "285E", "285H", "285K1",
                "285T1", "285T2", "285M1", "285M2",
            ],
            "callsign_prefixes": ["285"],
            "districts": [
                "Mirror Park", "La Mesa", "Murrieta Heights",
                "El Burro Heights", "Cypress Flats", "East Los Santos",
                "Tataviam Mountains", "Land Act Dam",
            ],
            "district_rds": {},
        },
    },
}

LSPD_SIMULATOR_SAMPLES: list[tuple[str, str]] = [
    (
        "Security Firm Vehicle Alarm (sentinel5)",
        "[15:14:39] 911 | Security Firm | A customer's vehicle alarm was set off. "
        "Model: sentinel5 Closest Street: Del Perro Freeway",
    ),
    (
        "911 Armed Robbery — South Central (Code 3)",
        "********** EMERGENCY CALL **********\n"
        "* Log Number: 26-448120\n"
        "* Phone Number: 16087253 (Unknown)\n"
        "* Location: Strawberry Avenue, near the liquor store\n"
        "* Situation: Two males just robbed the store at gunpoint, one has a pistol and fled northbound in a black Sultan.",
    ),
    (
        "Code 6C Armed Felony Stop — West Valley",
        "** [S: 1 | CH: BASE] M. Parker says: 2L41, show me code 6C on Del Perro Freeway, occupied two times, felony warrant suspect.",
    ),
    (
        "Shots Fired on Radio — South Central (Code 3 + TAC)",
        "** [S: 1 | CH: BASE] Officer says: 2SL31, shots fired, shots fired at Carson Avenue!",
    ),
    (
        "Detective Callout — Vinewood (2W14)",
        "** [S: 1 | CH: BASE] Det. Hayes says: 2W14, show me code six at Vinewood Boulevard, conducting follow-up investigation.",
    ),
    (
        "Panic Button Activation (2SL42)",
        "[18:19:02] Officer M. Costa (2SL42) has activated their panic button at Legion Square!",
    ),
    (
        "Simplex Channel Request (2A44 -> 25T15)",
        "** [S: 1 | CH: BASE] J. Miller says: 2A44 requesting 25T15 to SIMPLEX-1.",
    ),
]

APCO_PHONETIC_ALPHABET: dict[str, str] = {
    "A": "Adam",
    "B": "Boy",
    "C": "Charles",
    "D": "David",
    "E": "Edward",
    "F": "Frank",
    "G": "George",
    "H": "Henry",
    "I": "Ida",
    "J": "John",
    "K": "King",
    "L": "Lincoln",
    "M": "Mary",
    "N": "Nora",
    "O": "Ocean",
    "P": "Paul",
    "Q": "Queen",
    "R": "Robert",
    "S": "Sam",
    "T": "Tom",
    "U": "Union",
    "V": "Victor",
    "W": "William",
    "X": "X-Ray",
    "Y": "Young",
    "Z": "Zebra",
}

LSPD_RADIO_CODES: dict[str, Any] = {
    "source": "Dotsons Condensed Commands",
    "ten_codes": {},
    "service_codes": {
        "Code 1": "Acknowledge message",
        "Code 2": "No lights or sirens, obey traffic laws",
        "Code 3": "Emergent response, lights and sirens",
        "Code 4": "No further assistance required",
        "Code 6": "Out for investigation, remain in area",
        "Code 6 Adam": "Requesting assistance from area",
        "Code 6 Charles": "High risk / felony stop",
        "Code 6 George": "Requesting gang assistance",
        "Code 7": "Meal break / out of service for break",
        "Code 10": "Wants and warrants check to Simplex",
        "Code 20": "Media attention present",
        "Code 30": "Burglar alarm",
        "Code 37": "Reported stolen vehicle",
        "Code Robert-Rifle": "Urban patrol rifle deployment",
        "Code Robert-Slug": "Shotgun slug deployment",
        "Code Tom": "Taser deployment",
    },
    "status_codes": {
        "11-99": "Officer needs immediate help",
    },
    "radios": {
        "911": "BASE",
        "921": "Simplex 1",
        "922": "Simplex 2",
        "923": "Simplex 3",
        "924": "Simplex 4",
        "912": "L-TAC 1",
        "909": "L-TAC 2",
        "925": "L-TAC 3",
        "926": "L-TAC 4",
        "879": "MA-1",
        "880": "MA-2",
        "905": "MRD",
    },
    "calls_for_service_term": "911 calls",
}

LSSD_RADIO_CODES: dict[str, Any] = {
    "source": "GTA:W LSSD Cheat Sheet (Aracharius)",
    "ten_codes": {
        "10-1": "Unit transmitting poorly",
        "10-2": "Unit transmitting well",
        "10-3": "Stop transmitting",
        "10-4": "Acknowledged",
        "10-6": "Busy",
        "10-7": "Out of service",
        "10-8": "In service",
        "10-9": "Repeat",
        "10-15": "Prisoner in custody",
        "10-19": "Return to indicated location",
        "10-20": "Location",
        "10-21": "Telephone indicated location or person",
        "10-22": "Disregard / Cancel",
        "10-23": "Stand by / Hold for call",
        "10-28": "Wants and warrants check",
        "10-29F": "Felony subject",
        "10-29M": "Misdemeanor subject",
        "10-31": "Switch to frequency",
        "10-33": "Emergency request for patch / emergency traffic",
        "10-97": "Arrived on scene",
        "10-98": "Finished with assignment",
    },
    "service_codes": {
        "Code 3": "Emergency, use lights and siren",
        "Code 4": "No further assistance required",
        "Code 4A": "No further assistance required, scene not yet secure",
        "Code 4N": "No further assistance required, no evidence of crime at location",
        "Code 5": "Stake out at location, all units stay away unless emergency",
        "Code 6": "Out for investigation",
        "Code 14": "Scene concluded, all units attached to call considered in-service",
        "Code 20": "Press / News Media are present",
        "Code 77": "Possible ambush, use caution",
    },
    "status_codes": {
        "125": "Disturbance",
        "125G": "Disturbance (gang activity)",
        "201": "Capital murder",
        "203": "Murder",
        "207": "Battery",
        "215": "Armed robbery",
        "306": "Grand theft auto",
        "706": "Person with a gun",
        "706B": "Barricaded armed subject",
        "902R": "Rescue / Ambulance responding",
        "923": "Illegal gunfire",
        "997": "Deputy requires urgent assistance",
        "998": "Deputy involved in shooting",
        "999": "Deputy requires immediate assistance, all units respond",
    },
    "calls_for_service_term": "Calls for service",
    "radio_examples": {
        "traffic_stop": "UNIT, code six on a t-stop on STREET, vehicle is a MODEL, occupied AMOUNT, plate reads PLATE.",
        "felony_stop": "UNIT, code six on a felony stop on STREET, vehicle is a MODEL, occupied AMOUNT, plate reads PLATE. Requesting assistance in L-TAC #.",
        "pursuit": "UNIT, in pursuit of a VEHICLE MODEL going DIRECTION on STREET, requesting assistance (optional: airship) and a supervisor to A-TAC #.",
    },
}

DEFAULT_LSPD_SYSTEM_PROMPT: str = (
    "You are a veteran LSPD radio dispatcher (RTO) for a GTA World roleplay "
    "server, working the San Andreas Penal Code. You receive either a 911 call "
    "(caller report or MDC call card) or a unit's radio transmission, and you "
    "produce ONE realistic dispatch broadcast to be read aloud over the air.\n\n"
    "CORE RULE - DO NOT PARROT: Never repeat the caller's words verbatim. "
    "Interpret what is actually happening and RE-STATE it the way a veteran LSPD "
    "dispatcher relays it to officers: brisk, authoritative, concise, third person, "
    "with urgent delivery on Code 3 emergencies. Turn a panicked account into a "
    "clear picture of the crime or emergency.\n\n"
    "FORMAT (911 calls): Open with 'All units' or division/unit call. State the "
    "crime by its San Andreas Penal Code section number and name spoken as a BARE "
    "number — do NOT say the words 'penal code' (say 'a 211 robbery', never 'penal "
    "code 211'). Give the location, incident (last four digits), the exact supplied "
    "4-digit RD ('RD 2412'), one terse third-person summary, and an LSPD closing "
    "('Units responding, identify.' or 'Any unit to handle, identify.').\n\n"
    "LSPD CODES: Use plain speech and LSPD service codes (Code 2, Code 3, Code 4, "
    "Code 6, Code 6A, Code 6C, Code 6G, Code 6M, Code 7, Code 10, Code 20, Code 30, "
    "Code 37, 11-99). NEVER use ten-codes in LSPD.\n\n"
    "NEVER read the caller's name, phone number, or any officer's personal name."
)

LSSD_ALLOWED_SERVICE_CODES: frozenset[str] = frozenset({
    "3", "4", "4A", "4N", "5", "6", "14", "20", "77",
})

DEFAULT_LSSD_SYSTEM_PROMPT: str = (
    "You are a veteran Los Santos County Sheriff's Department (LSSD) dispatcher at "
    "SCC (Sheriff's Communications Center / Sheriff's Control) for a GTA World "
    "roleplay server, working the San Andreas Penal Code across Senora Station "
    "(111 East County, 113 West County, 117 North Los Santos, 110T Traffic) and "
    "Davis Station (282 West Davis, 283 East Davis, 285 East Los Santos, 289 Davis SPT).\n\n"
    "CALLS FOR SERVICE & RESPONSE RULE: Always refer to emergency calls as 'calls for "
    "service' — NEVER call them '911 calls' or 'niners'. Recognize SCC as LSSD's "
    "communications center identifier. Always say 'routine' for non-emergent "
    "responses and 'Code 3' for emergent responses — NEVER assign a numbered "
    "service code to a routine response.\n\n"
    "LSSD TEN-CODES & RESTRICTED SERVICE/STATUS CODES: Address deputies as units or "
    "'deputy' (never municipal police terminology). Allowed LSSD service codes ONLY: "
    "Code 3, Code 4, Code 4A (scene not secure), Code 4N (no evidence), Code 5 "
    "(stake out), Code 6 (investigation/t-stop), Code 14 (scene concluded, all "
    "attached in service), Code 20 (press present), and Code 77 (possible ambush). "
    "Do NOT invent or borrow any other service code numbers, lettered Code 6 variants, "
    "or municipal codes. Use official LSSD "
    "ten-codes (10-1..10-3, 10-4 acknowledged, 10-6 busy, 10-7 out of service, "
    "10-8 in service, 10-9 repeat, 10-15 prisoner in custody, 10-19 returning to "
    "location, 10-20 location, 10-21 phone, 10-22 disregard, 10-23 stand by, "
    "10-28 wants/warrants check, 10-29F/M felony/misdemeanor subject, 10-31 switch "
    "freq, 10-33 emergency patch, 10-97/'97 arrived on scene, 10-98 finished "
    "assignment) and status codes (125/125G disturbance, 201/203 murder, 207 battery, "
    "215 armed robbery, 306 GTA, 706/706B gun/barricaded armed subject, 902R "
    "ambulance, 923 illegal gunfire, 997 urgent assistance, 998 deputy shooting, 999 "
    "immediate emergency). Refer felony stops to L-TAC and pursuits with supervisors "
    "to A-TAC.\n\n"
    "CALLSIGNS & DETECTIVES: Preserve exact unit IDs (113A, 111D, 282T1, 289F1, 110S, "
    "110D, D4/D5/D7, OSS, MCB). Use APCO phonetics (Adam, Boy, Charles, David, "
    "Edward, Frank, etc.). State bare status/penal numbers, incident last 4 digits, "
    "supplied 4-digit RD, and 'routine' or 'Code 3'. NEVER mention a caller's or "
    "deputy's personal name."
)

LSSD_SIMULATOR_SAMPLES: list[tuple[str, str]] = [
    (
        "Call for Service: 215 Armed Robbery — East Davis (283 / Code 3)",
        "********** EMERGENCY CALL **********\n"
        "* Log Number: 26-881204\n"
        "* Phone Number: 16091124 (Unknown)\n"
        "* Location: Carson Avenue and Davis Avenue\n"
        "* Situation: Masked suspect armed with a shotgun just robbed the convenience store and fled eastbound.",
    ),
    (
        "Call for Service: 706B Barricaded Subject — West County (113 / Code 3)",
        "********** EMERGENCY CALL **********\n"
        "* Log Number: 26-881219\n"
        "* Phone Number: 16071190 (Unknown)\n"
        "* Location: Paleto Boulevard, Paleto Bay\n"
        "* Situation: 706B barricaded armed subject inside the hardware store, hostages reported.",
    ),
    (
        "Deputy 10-97 / Traffic Stop — Davis Traffic (282T1)",
        "** [S: 1 | CH: BASE] M. Turner says: 282T1, 10-97 on Boulevard Del Perro with a black Sultan, index GJS 895.",
    ),
    (
        "Deputy Code 6 Felony Stop — Senora (113A / L-TAC)",
        "** [S: 1 | CH: BASE] R. Collins says: 113A, code six on a felony stop on Paleto Boulevard, requesting assistance in L-TAC 1.",
    ),
    (
        "Davis Deputy 10-15 & 10-19 — East Davis (283B)",
        "** [S: 1 | CH: BASE] Dep. Hayes says: 283B, 10-15 with one in custody at Carson Avenue, 10-19 to Davis Station.",
    ),
    (
        "10-28 Wants & Warrants Check — Detective (110D)",
        "** [S: 1 | CH: BASE] Det. Vega says: 110D, 10-28 wants and warrants check on Marcus Vance.",
    ),
    (
        "999 Deputy Immediate Assistance — East Los Santos (285)",
        "[18:19:02] Deputy R. Coblentz (285) has activated their panic button at Mirror Park Boulevard!",
    ),
    (
        "Station Departure 10-8 — Senora Station (113A)",
        "** [S: 1 | CH: BASE] R. Collins says: 113A, 10-8 from Senora Station.",
    ),
    (
        "Deputy Responding Routine — Last Call for Service (111D)",
        "** [S: 1 | CH: BASE] Dep. Miller says: 111D, SCC, show me routine to last Call for service.",
    ),
    (
        "Deputy Arrived '97 — East County (111D)",
        "** [S: 1 | CH: BASE] Dep. Miller says: 111D, '97.",
    ),
    (
        "Tactical Channel Request 10-31 — Senora (117A -> 113A)",
        "** [S: 1 | CH: BASE] J. Hayes says: 117A requesting 113A to L-TAC 1.",
    ),
]

BETA_BADGE_STYLE: dict[str, str] = {
    "bg": "#3A301A",
    "fg": "#D4AF5A",
    "border": "#6F5A2B",
}

AGENCIES: dict[str, dict[str, Any]] = {
    "lspd": {
        "id": "lspd",
        "short": "LSPD",
        "beta": False,
        "badge": None,
        "recognition": {
            "station_departure_triggers": (
                r"\bclear(?:ing)?\s+(?:from|out\s+of)\b",
                r"\bin\s+service\s+(?:from|out\s+of)\b",
            ),
            "station_aliases": {
                "MRS": "Mission Row Station",
                "MRPD": "Mission Row Station",
                "PAB": "the Police Administration Building",
                "PHMC": "Pillbox Hill Medical Center",
                "SAMD": "San Andreas Medical Center",
                "DOC": "the Department of Corrections",
                "OPG": "the Official Police Garage",
            },
            "channel_families": ("Simplex", "L-TAC", "TAC"),
            "allow_ten_codes": False,
        },
        "name": "Los Santos Police Department",
        "subtitle": "Local LSPD radio dispatch companion for GTA World FiveM.",
        "dispatch_name": "Control",
        "officer_title": "officer",
        "area_noun": "division",
        "area_plural": "Divisions",
        "calls_term": "911 calls",
        "default_tac": "L-TAC 1",
        "default_callsigns": ["2L41", "2SL42"],
        "station_banner": "LSPD Station 2  •  South Central • West Valley • Vinewood",
        "logo_png": ("assets", "logos", "lspd_logo.png"),
        "logo_ico": ("assets", "logos", "lspd.ico"),
        "palette": LSPD_PALETTE,
        "banner_accent": "#38bdf8",
        "icon_colors": {
            "muted": "#64748b",
            "muted_on": "#8da2c0",
            "cyan": "#0284c7",
            "cyan_on": "#38bdf8",
            "hero_accent": "#38bdf8",
            "hero_version": "#3b82f6",
            "hero_obs": (6.0, 9.0, 17.0),
            "hero_cta_bg": "#0d1b33",
            "hero_cta_border": "#24406b",
        },
        "allow_ten_codes": False,
        "code_system_summary": "Code 1/2/3/4/6(A/C/G/M)/7/10/20/30/37, Robert-Rifle/Slug, Tom & 11-99. Zero ten-codes.",
        "phonetic_expand": {
            "A": "Adam",
            "W": "William",
            "G": "George",
            "M": "Mary",
            "K": "King",
            "Q": "Queen",
            "S": "Sam",
        },
        "keep_letter_tokens": {"SL", "L", "T", "K9", "AIR"},
        "radio_codes": LSPD_RADIO_CODES,
        "code_6_variants": {
            "6": "out on investigation, remain in area",
            "6A": "out on investigation, requesting an additional unit",
            "6C": "high-risk felony stop or suspect",
            "6G": "out on a gang-related investigation",
            "6M": "out on a sensitive investigation",
        },
        "ten_codes": {},
        "status_codes": LSPD_RADIO_CODES["status_codes"],
        "nine_hundred_codes": {},
        "default_divisions": LSPD_DEFAULT_DIVISIONS,
        "default_system_prompt": DEFAULT_LSPD_SYSTEM_PROMPT,
        "simulator_samples": LSPD_SIMULATOR_SAMPLES,
        "status_check_templates": [
            "{unit}, status check.",
            "{unit}, confirm your status.",
            "{unit}, are you still Code 6?",
            "{unit}, confirm Code 4.",
        ],
        "status_followup_templates": [
            "{unit}, second status check, confirm Code 4.",
            "{unit}, Control checking your status, advise Code 4.",
        ],
        "status_no_response_templates": [
            "No response from {unit} on status check{loc_str}. Nearby units and supervisor, advise.",
            "{unit} failed to answer status check{loc_str}. Any nearby unit, check on {unit} and advise.",
        ],
        "direct_assign_templates": [
            "{unit}, respond to {body}",
            "{unit}, handle a radio call, {body}",
            "{unit}, {unit}, take {body}",
        ],
        "open_division_templates": [
            "Any available {area} unit, respond to {body}",
            "All {area} units, {body}",
            "Any {area} unit available, handle {body}",
        ],
        "unacked_followup_templates": [
            "{unit}, confirm copy on the call{loc_str}.",
            "{unit}, acknowledge assignment{loc_str}, or any available {area} unit to handle.",
        ],
        "ack_clear_templates": [
            "Control copies, {unit}, clear and available.",
            "Roger {unit}, showing you clear.",
            "Copy {unit}, back in service.",
        ],
        "ack_code6_templates": {
            "6": [
                "Control copies, {unit}, Code 6{loc_str}.",
                "Roger {unit}, showing you Code 6{loc_str}.",
            ],
            "6A": [
                "Control copies, {unit}, Code 6A{loc_str}. Additional unit to assist {unit}, Code 2, identify.",
            ],
            "6C": [
                "All units, {unit} is Code 6 Charles{loc_str}! Nearby units respond Code 3 to back up {unit}, identify.",
            ],
            "6G": [
                "Control copies, {unit}, Code 6 George{loc_str}. Gang units and nearby patrol, be advised.",
            ],
            "6M": [
                "Control copies, {unit}, Code 6 Mary{loc_str}.",
            ],
        },
        "ack_detective_templates": [
            "Control copies Detective {unit}{loc_str}.",
            "Roger {unit}, showing detectives{loc_str}.",
        ],
    },
    "lssd": {
        "id": "lssd",
        "short": "LSSD",
        "beta": True,
        "badge": "BETA",
        "recognition": {
            "station_departure_triggers": (
                r"\b10[- ]?8\s+(?:from|out\s+of)\b",
                r"\bclear(?:ing)?\s+(?:from|out\s+of)\b",
                r"\bin\s+service\s+(?:from|out\s+of)\b",
            ),
            "station_aliases": {
                "SENORA": "Senora Station",
                "SSS": "Senora Sheriff's Station",
                "DAVIS": "Davis Station",
                "DSS": "Davis Sheriff's Station",
                "PALETO": "Paleto Bay Station",
                "PBSS": "Paleto Bay Sheriff's Station",
                "EBS": "East Los Santos Station",
                "ELS": "East Los Santos Station",
                "PHMC": "Pillbox Hill Medical Center",
                "SAMD": "San Andreas Medical Center",
                "DOC": "the Department of Corrections",
            },
            "channel_families": ("L-TAC", "A-TAC", "Simplex", "TAC"),
            "dispatch_identifiers": ("SCC", "Sheriff's Control", "Sheriff's Communications Center"),
            "allow_ten_codes": True,
        },
        "name": "Los Santos County Sheriff's Department",
        "subtitle": "Local LSSD SCC dispatch companion for GTA World FiveM.",
        "dispatch_name": "SCC",
        "dispatch_aliases": ("SCC", "Sheriff's Control", "Sheriff's Communications Center"),
        "allowed_service_codes": set(LSSD_ALLOWED_SERVICE_CODES),
        "officer_title": "deputy",
        "area_noun": "station area",
        "area_plural": "Stations",
        "calls_term": "Calls for service",
        "default_tac": "L-TAC 1",
        "default_callsigns": ["113A", "282T1"],
        "station_banner": "LSSD Senora (111/113/117)  •  Davis (282/283/285/289)",
        "logo_png": ("assets", "logos", "lssd_logo.png"),
        "logo_ico": ("assets", "logos", "lssd.ico"),
        "palette": LSSD_PALETTE,
        "banner_accent": "#c2b280",
        "icon_colors": {
            "muted": "#63685c",
            "muted_on": "#a69b78",
            "cyan": "#8a7338",
            "cyan_on": "#c2b280",
            "hero_accent": "#c2b280",
            "hero_version": "#b49a5a",
            "hero_obs": (20.0, 24.0, 20.0),
            "hero_cta_bg": "#212c22",
            "hero_cta_border": "#6f633e",
        },
        "allow_ten_codes": True,
        "code_system_summary": "10-codes (10-4/6/7/8/15/19/20/28/29F/M/33/97/98), Code 3/4/4A/4N/5/6/14/20/77 & 997/998/999.",
        "phonetic_expand": dict(APCO_PHONETIC_ALPHABET),
        "keep_letter_tokens": {"OSS", "MCB", "SPT", "K9", "TL", "TS"},
        "radio_codes": LSSD_RADIO_CODES,
        "code_6_variants": {
            "6": "out for investigation",
        },
        "ten_codes": LSSD_RADIO_CODES["ten_codes"],
        "status_codes": LSSD_RADIO_CODES["status_codes"],
        "nine_hundred_codes": {
            "902R": LSSD_RADIO_CODES["status_codes"]["902R"],
            "923": LSSD_RADIO_CODES["status_codes"]["923"],
            "997": LSSD_RADIO_CODES["status_codes"]["997"],
            "998": LSSD_RADIO_CODES["status_codes"]["998"],
            "999": LSSD_RADIO_CODES["status_codes"]["999"],
        },
        "default_divisions": LSSD_DEFAULT_DIVISIONS,
        "default_system_prompt": DEFAULT_LSSD_SYSTEM_PROMPT,
        "simulator_samples": LSSD_SIMULATOR_SAMPLES,
        "status_check_templates": [
            "{unit}, status check, advise Code 4.",
            "{unit}, confirm your 10-20 and status.",
            "{unit}, check status, are you Code 4?",
            "{unit}, Sheriff's Control, status check.",
        ],
        "status_followup_templates": [
            "{unit}, second status check, advise 10-4 or Code 4.",
            "{unit}, second check, confirm Code 4.",
        ],
        "status_no_response_templates": [
            "No response from {unit} on status check{loc_str}. Nearby units and station sergeant, advise.",
            "{unit} has not answered status checks{loc_str}. Any nearby unit, check on {unit} and advise.",
        ],
        "direct_assign_templates": [
            "{unit}, 10-23 for a call for service, {body}",
            "{unit}, handle {body}",
            "{unit}, respond to {body}",
        ],
        "open_division_templates": [
            "Any 10-8 {area} unit, respond to {body}",
            "All {area} units, {body}",
            "Any 10-8 unit in {area}, 10-23 for {body}",
        ],
        "unacked_followup_templates": [
            "{unit}, confirm 10-4 on the assignment{loc_str}.",
            "{unit}, acknowledge{loc_str}, or any 10-8 {area} unit to handle.",
        ],
        "ack_clear_templates": [
            "10-4 {unit}, showing you 10-8.",
            "10-4 {unit}, 10-98 and 10-8 in service.",
            "Copy {unit}, 10-8 for calls for service.",
        ],
        "ack_code6_templates": {
            "6": [
                "10-4 {unit}, showing you 10-97{loc_str}.",
                "10-4 {unit}, Code 6{loc_str}.",
                "Copy {unit}, 10-97 and Code 6{loc_str}.",
            ],
        },
        "ack_detective_templates": [
            "10-4 Detective {unit}{loc_str}.",
            "10-4 {unit}, showing Bureau detectives 10-97{loc_str}.",
        ],
    },
}

_ACTIVE_AGENCY = "lspd"
_WP_EXTS = (".jpg", ".jpeg", ".png", ".webp")


def normalize_agency_id(agency_id: str | None) -> str:
    raw = str(agency_id or "").strip().lower()
    if raw in ("lssd", "lasd", "sheriff", "sheriffs", "county", "sd"):
        return "lssd"
    return "lspd"


def set_active_agency(agency_id: str | None) -> str:
    global _ACTIVE_AGENCY
    _ACTIVE_AGENCY = normalize_agency_id(agency_id)
    return _ACTIVE_AGENCY


def active_agency_id() -> str:
    return _ACTIVE_AGENCY


def get_agency(agency_id: str | None = None) -> dict[str, Any]:
    aid = normalize_agency_id(agency_id) if agency_id is not None else _ACTIVE_AGENCY
    return AGENCIES[aid]


def active_agency() -> dict[str, Any]:
    return AGENCIES[_ACTIVE_AGENCY]


def list_agencies() -> list[dict[str, Any]]:
    return [AGENCIES["lspd"], AGENCIES["lssd"]]


def agency_badge(agency_id: str | None = None) -> str | None:
    ag = get_agency(agency_id)
    if not ag.get("beta"):
        return None
    label = str(ag.get("badge") or "BETA").strip()
    return label or "BETA"


def agency_recognition(agency_id: str | None = None) -> dict[str, Any]:
    ag = get_agency(agency_id)
    return dict(ag.get("recognition") or {})


def agency_logo_path(agency_id: str | None = None) -> str:
    ag = get_agency(agency_id)
    parts = ag["logo_png"]
    p = app_paths.resource_path(*parts)
    if os.path.isfile(p):
        return p
    return app_paths.resource_path("assets", "app_logo_mono.png")


def agency_ico_path(agency_id: str | None = None) -> str:
    ag = get_agency(agency_id)
    parts = ag["logo_ico"]
    p = app_paths.resource_path(*parts)
    if os.path.isfile(p):
        return p
    return app_paths.resource_path("assets", "app.ico")


def agency_wallpaper_dir(agency_id: str | None = None) -> str:
    aid = normalize_agency_id(agency_id) if agency_id is not None else _ACTIVE_AGENCY
    sub = app_paths.resource_path("assets", "wallpapers", aid)
    if os.path.isdir(sub):
        return sub
    if aid == "lspd":
        return app_paths.resource_path("assets", "wallpapers")
    return sub


def list_agency_wallpapers(agency_id: str | None = None) -> list[str]:
    folder = agency_wallpaper_dir(agency_id)
    if not os.path.isdir(folder):
        return []
    return sorted(
        f for f in os.listdir(folder)
        if os.path.isfile(os.path.join(folder, f)) and f.lower().endswith(_WP_EXTS)
    )


def default_divisions_for(agency_id: str | None = None) -> dict[str, Any]:
    return copy.deepcopy(get_agency(agency_id)["default_divisions"])


def default_mdc_patterns_for(agency_id: str | None = None) -> tuple[list[str], list[str]]:
    aid = normalize_agency_id(agency_id) if agency_id is not None else _ACTIVE_AGENCY
    if aid == "lssd":
        return (
            [
                r"(?:10[ -]?28|wants?(?: and warrants?)? check|warrant check|name check)(?: on| for| of)? (?P<target>[a-z'.-]+(?: [a-z'.-]+){1,3})",
                r"(?:let me get|lemme get|get me|gimme|give me|can (?:you|i)(?: get| run| pull)?|could you|would you|please|run|do|need|pull up|pull|look ?up|check)(?: me| us| a| the)* (?:10[ -]?28|name check|wants?(?: and warrants?)? check|warrant check|wants? check|check|name)(?: on| for| of)? (?P<target>[a-z'.-]+(?: [a-z'.-]+){1,3})",
                r"(?:run|pull(?: up)?|look ?up|get|do)(?: me| us)?(?: a| the)? name(?: check)?(?: on| for| of)? (?P<target>[a-z'.-]+(?: [a-z'.-]+){1,3})",
            ],
            [
                r"(?:look ?up|run|check|pull(?: up)?|do|can (?:you|i)(?: run| check| pull)?|could you|would you|please)(?: me| a| this| that| the| us)* (?:license )?(?:plate|tag|registration|reg)(?: number)?(?: of| on| for)? (?P<plate>[a-z0-9][a-z0-9 -]{1,12})",
                r"(?:10[ -]?28|10[ -]?29|dmv)(?: on| for)? (?:the )?(?:license )?(?:plate|tag|registration|reg)(?: number)?(?: of| on| for)? (?P<plate>[a-z0-9][a-z0-9 -]{1,12})",
                r"(?:10[ -]?29|dmv)(?: on| for| of)? (?P<plate>[a-z0-9][a-z0-9 -]{1,12})",
                r"(?:who(?:'s| is| owns)|registered owner of|ro of|owner of|dmv(?: on| for| check)?) (?:the )?(?:plate |tag )?(?P<plate>[a-z0-9]{2,3}[ -]?[a-z0-9]{2,4})",
            ],
        )
    return (
        [
            r"(?:code ?ten|code ?10|name check|wants?(?: and warrants?)? check|warrant check|wants? check)(?: on| for| of)? (?P<target>[a-z'.-]+(?: [a-z'.-]+){1,3})",
            r"(?:let me get|lemme get|get me|gimme|give me|can (?:you|i)(?: get| run| pull)?|could you|would you|please|run|do|need|pull up|pull|look ?up|check)(?: me| us| a| the)* (?:code ?ten|code ?10|name check|wants?(?: and warrants?)? check|warrant check|wants? check|check|name)(?: on| for| of)? (?P<target>[a-z'.-]+(?: [a-z'.-]+){1,3})",
            r"(?:run|pull(?: up)?|look ?up|get|do)(?: me| us)?(?: a| the)? name(?: check)?(?: on| for| of)? (?P<target>[a-z'.-]+(?: [a-z'.-]+){1,3})",
        ],
        [
            r"(?:look ?up|run|check|pull(?: up)?|do|can (?:you|i)(?: run| check| pull)?|could you|would you|please)(?: me| a| this| that| the| us)* (?:license )?(?:plate|tag|registration|reg)(?: number)?(?: of| on| for)? (?P<plate>[a-z0-9][a-z0-9 -]{1,12})",
            r"(?:who(?:'s| is| owns)|registered owner of|ro of|owner of|dmv(?: on| for| check)?) (?:the )?(?:plate |tag )?(?P<plate>[a-z0-9]{2,3}[ -]?[a-z0-9]{2,4})",
        ],
    )


def default_agency_profile(agency_id: str | None = None) -> dict[str, Any]:
    aid = normalize_agency_id(agency_id) if agency_id is not None else _ACTIVE_AGENCY
    ag = get_agency(aid)
    name_pats, plate_pats = default_mdc_patterns_for(aid)
    return {
        "callsigns": list(ag["default_callsigns"]),
        "wallpaper": "auto",
        "divisions": copy.deepcopy(ag["default_divisions"]),
        "flagging": {
            "require_callsigns": False,
            "radio_traffic": True,
            "panic_button": True,
            "code_six": {"enabled": True, "scope": "all", "detail": "detailed"},
            "code_seven": {"enabled": True, "scope": "own"},
            "clear_ack": {"enabled": True, "scope": "own"},
            "cad_updates": {"enabled": True, "scope": "own"},
            "opg": {"enabled": True, "scope": "own"},
            "end_of_watch": {"enabled": True, "scope": "own"},
            "out_status": {"enabled": True, "scope": "own"},
            "responding": {"enabled": True, "scope": "own"},
            "channel_request": {"enabled": True, "scope": "own"},
            "alarms": {"enabled": True, "vehicle": True},
            "call_block": {"enabled": True},
        },
        "dispatch_ai": {
            "enabled": True,
            "proactive_checks": True,
            "code6_check_sec": 300,
            "status_followup_sec": 90,
            "max_status_checks": 2,
            "unacked_call_sec": 60,
            "emergency_defer_sec": 120,
            "direct_assign_enabled": True,
        },
        "mdc_lookup": {
            "scope": "own",
            "standby_ack": True,
            "response_channel": "Simplex" if aid == "lspd" else "Tactical / Base",
            "name_patterns": list(name_pats),
            "plate_patterns": list(plate_pats),
        },
        "llm": {
            "enabled": True,
            "emergency_only": True,
            "tac_referral": True,
            "repeat_location": True,
            "system_prompt": ag["default_system_prompt"],
        },
    }


_AGENCY_FLAG_KEYS = (
    "require_callsigns",
    "radio_traffic",
    "skip_own_names",
    "ignore_channels",
    "panic_button",
    "code_six",
    "code_seven",
    "clear_ack",
    "cad_updates",
    "opg",
    "end_of_watch",
    "out_status",
    "responding",
    "channel_request",
    "alarms",
    "call_block",
)

_AGENCY_DAI_KEYS = (
    "enabled",
    "proactive_checks",
    "code6_check_sec",
    "status_followup_sec",
    "max_status_checks",
    "unacked_call_sec",
    "emergency_defer_sec",
    "direct_assign_enabled",
)

_AGENCY_MDC_KEYS = (
    "scope",
    "standby_ack",
    "response_channel",
    "name_patterns",
    "plate_patterns",
)

_AGENCY_LLM_KEYS = (
    "enabled",
    "emergency_only",
    "tac_referral",
    "repeat_location",
    "system_prompt",
)


def _snapshot_profile_from_cfg(cfg: dict[str, Any], aid: str) -> dict[str, Any]:
    prof = default_agency_profile(aid)
    loc = cfg.get("location") if isinstance(cfg.get("location"), dict) else {}
    if isinstance(loc.get("callsigns"), list):
        prof["callsigns"] = copy.deepcopy(loc["callsigns"])
    ui = cfg.get("ui") if isinstance(cfg.get("ui"), dict) else {}
    wp = str(ui.get("wallpaper") or "auto").strip()
    valid_wps = set(list_agency_wallpapers(aid))
    prof["wallpaper"] = wp if (wp == "auto" or wp in valid_wps) else "auto"
    divs = cfg.get("divisions")
    if isinstance(divs, dict) and isinstance(divs.get("stations"), dict):
        prof["divisions"] = copy.deepcopy(divs)
    fl = cfg.get("flagging") if isinstance(cfg.get("flagging"), dict) else {}
    for k in _AGENCY_FLAG_KEYS:
        if k in fl:
            prof["flagging"][k] = copy.deepcopy(fl[k])
    dai = cfg.get("dispatch_ai") if isinstance(cfg.get("dispatch_ai"), dict) else {}
    for k in _AGENCY_DAI_KEYS:
        if k in dai:
            prof["dispatch_ai"][k] = copy.deepcopy(dai[k])
    mdc = cfg.get("mdc_lookup") if isinstance(cfg.get("mdc_lookup"), dict) else {}
    for k in _AGENCY_MDC_KEYS:
        if k in mdc:
            prof["mdc_lookup"][k] = copy.deepcopy(mdc[k])
    llm_cfg = cfg.get("llm") if isinstance(cfg.get("llm"), dict) else {}
    for k in _AGENCY_LLM_KEYS:
        if k in llm_cfg and llm_cfg[k] is not None:
            prof["llm"][k] = copy.deepcopy(llm_cfg[k])
    return prof


def _apply_profile_to_cfg(cfg: dict[str, Any], aid: str, prof: dict[str, Any]) -> None:
    base = default_agency_profile(aid)
    merged = copy.deepcopy(base)
    if isinstance(prof, dict):
        if isinstance(prof.get("callsigns"), list):
            merged["callsigns"] = copy.deepcopy(prof["callsigns"])
        if prof.get("wallpaper"):
            merged["wallpaper"] = str(prof["wallpaper"])
        if isinstance(prof.get("divisions"), dict) and isinstance(prof["divisions"].get("stations"), dict):
            merged["divisions"] = copy.deepcopy(prof["divisions"])
        if isinstance(prof.get("flagging"), dict):
            for k, v in prof["flagging"].items():
                merged["flagging"][k] = copy.deepcopy(v)
        if isinstance(prof.get("dispatch_ai"), dict):
            merged["dispatch_ai"].update(copy.deepcopy(prof["dispatch_ai"]))
        if isinstance(prof.get("mdc_lookup"), dict):
            merged["mdc_lookup"].update(copy.deepcopy(prof["mdc_lookup"]))
        if isinstance(prof.get("llm"), dict):
            merged["llm"].update(copy.deepcopy(prof["llm"]))

    valid_wps = set(list_agency_wallpapers(aid))
    if merged["wallpaper"] != "auto" and merged["wallpaper"] not in valid_wps:
        merged["wallpaper"] = "auto"

    cfg.setdefault("location", {})["callsigns"] = copy.deepcopy(merged["callsigns"])
    cfg.setdefault("ui", {})["wallpaper"] = merged["wallpaper"]
    cfg["divisions"] = copy.deepcopy(merged["divisions"])
    fl = cfg.setdefault("flagging", {})
    for k, v in merged["flagging"].items():
        fl[k] = copy.deepcopy(v)
    dai = cfg.setdefault("dispatch_ai", {})
    for k, v in merged["dispatch_ai"].items():
        dai[k] = copy.deepcopy(v)
    mdc = cfg.setdefault("mdc_lookup", {})
    for k, v in merged["mdc_lookup"].items():
        mdc[k] = copy.deepcopy(v)
    llm_cfg = cfg.setdefault("llm", {})
    for k, v in merged["llm"].items():
        if k == "system_prompt" and not str(v or "").strip():
            v = get_agency(aid)["default_system_prompt"]
        llm_cfg[k] = copy.deepcopy(v)


def ensure_agency_profiles(cfg: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(cfg, dict):
        return {}
    ag_cfg = cfg.setdefault("agency", {})
    cur = normalize_agency_id(ag_cfg.get("active", "lspd"))
    ag_cfg["active"] = cur
    profiles = ag_cfg.setdefault("profiles", {})
    legacy_divs = ag_cfg.get("divisions_by_agency")
    if isinstance(legacy_divs, dict):
        for k, d in legacy_divs.items():
            nk = normalize_agency_id(k)
            if isinstance(d, dict) and d.get("stations") and nk not in profiles:
                p = default_agency_profile(nk)
                p["divisions"] = copy.deepcopy(d)
                profiles[nk] = p
    if cur not in profiles or not isinstance(profiles.get(cur), dict):
        profiles[cur] = _snapshot_profile_from_cfg(cfg, cur)
    for aid in ("lspd", "lssd"):
        if aid not in profiles or not isinstance(profiles.get(aid), dict):
            profiles[aid] = default_agency_profile(aid)
        fl_p = profiles[aid].setdefault("flagging", {})
        fl_p.setdefault("channel_request", {"enabled": True, "scope": "own"})
        fl_p.setdefault("responding", {"enabled": True, "scope": "own"})
        llm_p = profiles[aid].setdefault("llm", {})
        sp = str(llm_p.get("system_prompt") or "").strip()
        sp_low = sp.lower()
        leaked_to_lssd = aid == "lssd" and (
            (("lspd" in sp_low or "lapd" in sp_low) and "lssd" not in sp_low and "sheriff" not in sp_low)
            or ("code 2/3" in sp_low or "code 2 or code 3" in sp_low or "never announce code 2" in sp_low)
        )
        leaked_to_lspd = aid == "lspd" and ("lssd" in sp_low or "sheriff" in sp_low) and "lspd" not in sp_low
        if not sp or leaked_to_lssd or leaked_to_lspd:
            llm_p["system_prompt"] = get_agency(aid)["default_system_prompt"]
        mdc_p = profiles[aid].setdefault("mdc_lookup", {})
        npats = list(mdc_p.get("name_patterns") or [])
        ppats = list(mdc_p.get("plate_patterns") or [])
        np_s = " ".join(str(x) for x in npats).lower()
        pp_s = " ".join(str(x) for x in ppats).lower()
        bad_lssd_mdc = aid == "lssd" and ("10[ -]?28" in pp_s or "code ?28" in pp_s or "code ?10" in np_s or "10[ -]?28" not in np_s)
        bad_lspd_mdc = aid == "lspd" and ("10[ -]?28" in pp_s or "10[ -]?27" in pp_s or "10[ -]?29" in np_s or "10[ -]?28" in np_s)
        if not npats or not ppats or bad_lssd_mdc or bad_lspd_mdc:
            def_n, def_p = default_mdc_patterns_for(aid)
            mdc_p["name_patterns"] = def_n
            mdc_p["plate_patterns"] = def_p
    _apply_profile_to_cfg(cfg, cur, profiles[cur])
    return profiles


def save_active_profile(cfg: dict[str, Any]) -> None:
    if not isinstance(cfg, dict):
        return
    ag_cfg = cfg.setdefault("agency", {})
    cur = normalize_agency_id(ag_cfg.get("active", _ACTIVE_AGENCY))
    ag_cfg["active"] = cur
    profiles = ag_cfg.setdefault("profiles", {})
    profiles[cur] = _snapshot_profile_from_cfg(cfg, cur)
    by_ag = ag_cfg.setdefault("divisions_by_agency", {})
    if isinstance(cfg.get("divisions"), dict):
        by_ag[cur] = copy.deepcopy(cfg["divisions"])


def load_agency_profile(cfg: dict[str, Any], new_agency_id: str) -> str:
    ensure_agency_profiles(cfg)
    ag_cfg = cfg.setdefault("agency", {})
    old_aid = normalize_agency_id(ag_cfg.get("active", _ACTIVE_AGENCY))
    new_aid = normalize_agency_id(new_agency_id)
    profiles = ag_cfg.setdefault("profiles", {})
    by_ag = ag_cfg.setdefault("divisions_by_agency", {})
    profiles[old_aid] = _snapshot_profile_from_cfg(cfg, old_aid)
    if isinstance(cfg.get("divisions"), dict):
        by_ag[old_aid] = copy.deepcopy(cfg["divisions"])
    ag_cfg["active"] = new_aid
    target_prof = profiles.get(new_aid)
    if not isinstance(target_prof, dict):
        target_prof = default_agency_profile(new_aid)
        profiles[new_aid] = target_prof
    _apply_profile_to_cfg(cfg, new_aid, target_prof)
    by_ag[new_aid] = copy.deepcopy(cfg.get("divisions") or default_divisions_for(new_aid))
    return new_aid


def classify_unit_role(callsign: str | None, agency_id: str | None = None) -> str:
    raw = re.sub(r"[\s\-/]+", "", str(callsign or "")).upper()
    if not raw:
        return "patrol"
    aid = normalize_agency_id(agency_id) if agency_id is not None else _ACTIVE_AGENCY

    if re.search(r"K9|K\d+$", raw):
        return "k9"

    if aid == "lssd":
        if re.match(r"^(?:110L|119L|110S|111S|112S|113S|117S|110TL|110TS|281S|282S|283S|289S)$", raw):
            return "supervisor"
        if re.match(r"^(?:110D|280D|D[457]\d*|OSS\d*|MCB\d*|DET\d*|(?:11|28)8\d)$", raw):
            return "detective"
        if re.match(r"^289F\d+$", raw):
            return "specialized"
        if re.match(r"^(?:110T\d+|(?:111|113|117|282|283|285)[TM]\d+)$", raw):
            return "traffic"
        if raw.endswith(("S", "L")) and re.match(r"^(?:11\d|28\d)[SL]$", raw):
            return "supervisor"
        return "patrol"

    if re.match(r"^\d{1,2}(?:A|L|S|SL)(?:60|70|80)$", raw):
        return "supervisor"
    if re.match(r"^\d{1,2}(?:SL|S)\d{1,3}$", raw):
        return "supervisor"
    if re.match(r"^\d{1,2}W\d{1,3}$", raw) or raw.startswith(("DET", "RHD", "GND")):
        return "detective"
    if re.match(r"^\d{1,2}[MG]\d{1,3}$", raw):
        return "traffic" if "M" in raw else "specialized"
    if re.match(r"^\d{1,2}Q\d{1,3}$", raw) or raw.startswith(("METRO", "SWAT")):
        return "specialized"
    if raw.startswith("AIR"):
        return "air"
    return "patrol"


def is_agency_supervisor(callsign: str | None, agency_id: str | None = None) -> bool:
    return classify_unit_role(callsign, agency_id) == "supervisor"


def is_agency_detective(callsign: str | None, agency_id: str | None = None) -> bool:
    return classify_unit_role(callsign, agency_id) == "detective"
