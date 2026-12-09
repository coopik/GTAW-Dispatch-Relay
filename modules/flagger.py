from __future__ import annotations

import re
import time
from collections import OrderedDict, deque
from difflib import SequenceMatcher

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
    from modules import file_watcher as _fw
except Exception:
    try:
        from . import file_watcher as _fw
    except Exception:
        _fw = None

try:
    from modules.geo import is_known_place as geo_is_known_place
    from modules.vehicles import find_model as find_vehicle_model
    from modules.vehicles import format_vehicle_name
    from modules.vehicles import is_vehicle_model
except Exception:
    try:
        from .geo import is_known_place as geo_is_known_place
        from .vehicles import find_model as find_vehicle_model
        from .vehicles import format_vehicle_name
        from .vehicles import is_vehicle_model
    except Exception:
        def geo_is_known_place(_text):
            return False

        def find_vehicle_model(_text):
            return None

        def format_vehicle_name(text):
            return text

        def is_vehicle_model(_text):
            return False

try:
    from modules.intent import analyze as radio_intent
except Exception:
    try:
        from .intent import analyze as radio_intent
    except Exception:
        radio_intent = None

_HUD_CHANNEL_RE = re.compile(
    r"^\(\s*(?P<chan>[A-Za-z][A-Za-z0-9 _-]{0,18}?)\s*(?::[^)]*)?\)\s*"
)
_LEAD_TS_RE = re.compile(r"^\[\d{1,2}:\d{2}:\d{2}\]\s*")
_RADIO_TAG_RE = re.compile(
    r"\bsays\s*\[[^\]]*\b(?:radio|dispatch|hq|air)\b", re.I
)

DEFAULT_IGNORED_CHANNELS = (
    "pm", "dm", "whisper", "w", "ooc", "b", "looc", "global", "ame", "ado",
    "me", "do", "local", "say", "shout", "s", "low", "megaphone", "phone",
    "cellphone", "news", "ad", "advert", "twt", "tweet", "pmto", "pmfrom",
)

_SELF_NOISE = [
    r"dispatch relay",
    r"recent flagged",
    r"flagged:",
    r"dispatch:",
    r"synth queue",
    r"playback queue",
    r"play queue",
    r"watching",
    r"loop error",
    r"tts/?fx error",
    r"llm error",
    r"init error",
    r"select the chat",
    r"select a window",
    r"calibration",
    r"saved region",
    r"stopping\b",
    r"^\s*started\.?\s*$",
    r"^\s*idle\s*$",
    r"^\s*running\s*$",
    r"computer[- ]aided dispatch",
    r"for emergencies",
    r"emergencies dial",
    r"non[- ]?emergenc",
    r"welcome to",
    r"discord\.gg",
]

_DISPATCH_ECHO_NOISE = [
    r"all units",
    r"be advised",
    r"respond code",
    r"rescue ambulance",
    r"now occurring",
    r"reporting party",
    r"caller reports",
    r"officer in distress",
    r"refer to tac",
    r"did not provide a location",
    r"units responding",
    r"units to assist",
    r"control copies",
]

_DIGIT_NOISE = {"ill", "iii", "lll", "il", "li", "l", "i"}

_URGENT_RE = re.compile(
    r"shots fired|officer (?:down|needs help|needs assistance|in distress|in trouble)|"
    r"deputy (?:down|needs help|needs assistance|in distress|in trouble)|"
    r"man down|11[- ]?99|\b997\b|\b998\b|\b999\b|\b10[- ]?33\b|\b706B?\b|\b923\b|\b902R\b|"
    r"\bcode[-\s]*77\b|in pursuit|foot pursuit|vehicle pursuit",
    re.IGNORECASE,
)

_RADIO_KEYWORDS = re.compile(
    r"code[-\s]*six|code[-\s]*6[acgm]?\b|code[-\s]*(?:3|4[an]?|5|14|20|77|four)\b|shots fired|"
    r"officer (?:down|needs help|needs assistance|in distress|in trouble|requesting)|"
    r"deputy (?:down|needs help|needs assistance|in distress|in trouble|requesting)|"
    r"need(?:s|ing)?\s+(?:an?\s+)?(?:additional|backup|back[- ]?up|another unit|assistance|supervisor|air unit|airship)|"
    r"requesting\s+(?:an?\s+)?(?:additional|backup|back[- ]?up|supervisor|unit|air ?ship|assistance)|"
    r"roll\s+(?:me|us|a|an|out)\b|send\s+(?:me|us|a|an)\b|"
    r"in pursuit|foot pursuit|vehicle pursuit|in custody|man down|"
    r"(?:felony|t)[- ]?stop|\b[la][- ]?tac\s*\d*\b|\b(?:125G?|706B?|902R|923|997|998|999)\b|"
    r"10[- ]?(?:1|2|3|6|7|8|9|15|19|21|22|23|28|29[fm]?|31|33|97|98)\b|11[- ]?99",
    re.IGNORECASE,
)

_K9_WORD = r"(?:k[- ]?9|canine)"
_NUM_WORD = (
    r"(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty)"
)
_CALLSIGN_CORE = (
    r"[0-9]{2,3}[A-Za-z]+/[0-9]?[A-Za-z]+[0-9]{1,2}|"
    r"[A-Za-z]{1,3}[- ]?[0-9]{2,3}[- ]?" + _K9_WORD + r"|"
    r"[0-9]{1,3}[- ]?[A-Za-z]{1,4}[- ]?" + _K9_WORD + r"|"
    + _K9_WORD + r"[- ]?(?:ch(?:annel)?[- ]?)?(?:[0-9]{1,3}|" + _NUM_WORD + r")|"
    r"[0-9]{1,3}[- ]?[A-Za-z]{1,5}[- ]?[0-9]{1,3}|"
    r"(?:11[0-9]|28[0-9])[A-Za-z]{1,3}|"
    r"(?:111|113|117|282|283|285)|"
    r"(?:D[457][0-9]?|OSS[0-9]*|MCB[0-9]*)|"
    r"[A-Za-z]{1,3}[- ]?[0-9]{2,3}|"
    + _K9_WORD
)
_CALLSIGN_RE = re.compile(r"^\s*(" + _CALLSIGN_CORE + r")\b", re.I)

_CODE_SIX_RE = re.compile(
    r"code[-\s]*(?:six|6)\s*(?P<var>charles|adam|george|mary|[acgm])?\b",
    re.I,
)
_CODE_SIX_LSSD_RE = re.compile(
    r"(?:code[-\s]*(?:six|6)|\b10[- ]?(?:97|11)\b|\bcode[-\s]*(?:5|77)\b)",
    re.I,
)
_CODE_SIX_BACKUP_RE = re.compile(
    r"\bback[- ]?up\b|need(?:s|ing)?\s+(?:immediate\s+)?(?:help|assistance)|"
    r"requesting\s+(?:immediate\s+)?assistance|\bcover unit\b|\ba cover\b|"
    r"\bcode\s*3\b|\bexpedite\b",
    re.I,
)
_CODE_SIX_EMERGENCY_RE = re.compile(
    r"body on the ground|body in the|man down|woman down|person down|"
    r"unresponsive|not breathing|no pulse|\bdoa\b|\bgsw\b|gunshot|"
    r"bleeding|stabbed|\bstabbing\b|hostage|overdose|"
    r"(?:gun|weapon|knife|blade)\s+(?:drawn|pulled|out)|"
    r"fight(?:ing)? in progress|actively resisting|\btaser\b|"
    r"ambulance|\bems\b|rescue ambulance",
    re.I,
)
_CODE_SIX_HANDOFF_RE = re.compile(
    r"shots fired|officer (?:down|needs|in distress|in trouble)|"
    r"deputy (?:down|needs|in distress|in trouble)|in pursuit|"
    r"foot pursuit|vehicle pursuit|\b923\b|\b997\b|\b998\b|\b999\b|\b10[- ]?33\b|11[- ]?99",
    re.I,
)
_CODE_SIX_LOC_RE = re.compile(
    r"\b(?:on|at|near|by)\s+([A-Za-z0-9 .'\-/&]+?)"
    r"(?=,|\.\s|\.$|;|\bwith\b|\boccupied\b|\bocc\b|\bindex\b|\bplate\b|"
    r"\bregistration\b|\breg\b|\bi have\b|\bi've\b|\bwe have\b|\bwe've\b|$)",
    re.I,
)
_CODE_SIX_NEEDS_RE = re.compile(
    r"\b(?:additionals?|additional units?|another unit|one more unit|"
    r"more units?|second unit|extra unit|units? to assist|"
    r"supervisor|air ?unit|air ?ship)\b",
    re.I,
)
_SENTENCE_BREAK_RE = re.compile(r"(?<=[A-Za-z0-9)\"'])\s*[.!?;]+\s+")
_LOC_STOP_RE = re.compile(
    r"\b(?:i have|i've|we have|we've|i am|i'm|we are|we're|there is|there's|"
    r"there are|it is|it's|he is|she is|they are|showing|advise|be advised|"
    r"send|start|roll|request|requesting|need|needs|needing|standby|stand by|"
    r"possible|suspect|subject|male|female|victim|occupant)\b",
    re.I,
)
_MAX_LOC_WORDS = 8
_STREET_SUFFIX_RE = re.compile(
    r"\b(?:drive|dr|avenue|ave|av|street|st|boulevard|blvd|road|rd|way|lane|ln|"
    r"court|ct|place|pl|plaza|park|parkway|pkwy|highway|hwy|freeway|fwy|terrace|"
    r"circle|cir|alley|trail|route|rte|bridge|pier|docks|station|mall|square)\b\.?$",
    re.I,
)
_KNOWN_AREAS = {
    "mission row", "pillbox hill", "davis", "strawberry", "vinewood",
    "east vinewood", "west vinewood", "vinewood hills", "del perro",
    "vespucci", "vespucci beach", "rockford hills", "burton", "morningwood",
    "chamberlain hills", "la mesa", "el burro heights", "sandy shores",
    "paleto bay", "grapeseed", "harmony", "banning", "elysian island",
    "terminal", "little seoul", "textile city", "hawick", "downtown",
    "downtown vinewood", "alta", "richman", "pacific bluffs", "tataviam",
    "cypress flats", "murrieta heights", "rancho", "mirror park",
    "pillbox south", "legion square", "maze bank", "forum drive",
    "grove street", "strawberry avenue", "innocence boulevard",
}
_NOT_A_PLACE = {
    "be advised", "advised", "standby", "stand by", "copy", "copy that",
    "thanks", "thank you", "no further", "nothing further", "code four",
    "code 4", "clear", "en route", "enroute", "on scene", "out", "out here",
    "i am out", "im out", "one moment", "go ahead", "received", "roger",
    "affirm", "affirmative", "negative", "show me", "mark me", "put me",
}
_CODE_SIX_DETAIL_RE = re.compile(
    r"\b((?:with|occupied|occ|index|plate|registration|reg)\b.*)$",
    re.I,
)

_CODE_SEVEN_RE = re.compile(r"\bcode[-\s]*(?:seven|7)\b", re.I)
_CODE_SEVEN_LSSD_RE = re.compile(
    r"(?:\b10[- ]?(?:6|7)\b|(?:show|mark|put)\s+(?:me|us)\s+(?:busy|out\s+of\s+service)\b)",
    re.I,
)
_CLEAR_LSPD_RE = re.compile(
    r"(?:show\s*me\s*clear\b|showing\s*(?:me\s*)?clear\b|"
    r"(?:i'?m|im|we'?re|were)?\s*clear(?:ing|ed)?\b|"
    r"back\s*in\s*service\b|(?:mark|put|show)\s*(?:me|us)\s*"
    r"(?:clear|available|in\s*service)\b|"
    r"(?:i'?m|im|we'?re|were|now|back|again)\s+(?:available)\b|"
    r"\bavailable\s+for\s+(?:call|calls|service|assignment|detail|details)\b|"
    r"\bin\s*service\b)",
    re.I,
)
_CLEAR_RE = re.compile(
    r"(?:show\s*me\s*clear\b|showing\s*(?:me\s*)?clear\b|"
    r"(?:i'?m|im|we'?re|were)?\s*clear(?:ing|ed)?\b|"
    r"back\s*in\s*service\b|(?:mark|put|show)\s*(?:me|us)\s*"
    r"(?:clear|available|in\s*service|10[- ]?8|10[- ]?98)\b|"
    r"(?:i'?m|im|we'?re|were|now|back|again)\s+(?:available|10[- ]?8|10[- ]?98)\b|"
    r"\bavailable\s+for\s+(?:call|calls|service|assignment|detail|details|calls\s+for\s+service)\b|"
    r"\bin\s*service\b|\b10[- ]?(?:8|98)\b|\bcode[-\s]*(?:14|4[an]?)\b)",
    re.I,
)
_CLEAR_FROM_RE = re.compile(r"\bclear(?:ing)?\s+from\b\s*(?P<where>.*)$", re.I)
_CLEAR_NEG_RE = re.compile(
    r"all\s*clear|clear(?:ing|ed)?\s*(?:the|this|that)\b|"
    r"clear\s*(?:copy|channel|air|frequency|traffic)\b|not\s*clear\b|"
    r"is\s*(?:it|this)\s*clear\b",
    re.I,
)
_CLEAR_SELF_LSPD_RE = re.compile(
    r"(?:show\s*me\s*clear|showing\s*(?:me\s*)?clear|"
    r"(?:i'?m|im|we'?re|were)\s*clear(?:ing|ed)?|"
    r"(?:mark|put|show)\s*(?:me|us)\s*(?:clear|available|in\s*service)|"
    r"back\s*in\s*service|clear(?:ing)?\s+from)",
    re.I,
)
_CLEAR_SELF_RE = re.compile(
    r"(?:show\s*me\s*clear|showing\s*(?:me\s*)?clear|"
    r"(?:i'?m|im|we'?re|were)\s*(?:clear(?:ing|ed)?|10[- ]?8|10[- ]?98)|"
    r"(?:mark|put|show)\s*(?:me|us)\s*(?:clear|available|in\s*service|10[- ]?8|10[- ]?98)|"
    r"back\s*in\s*service|clear(?:ing)?\s+from|\b10[- ]?(?:8|98)\b|\bcode\s*(?:14|4[an]?)\b)",
    re.I,
)
_CLEAR_ASK_RE = re.compile(
    r"\?|\b(?:any|anyone|anybody|any\s*units?|who(?:'s|s|\s+is)|which\s*unit|"
    r"do\s*(?:we|you)\s*have|is\s*(?:there|anyone|any)|are\s*(?:there|any|you)|"
    r"got\s*(?:a|an|any)|need(?:s|ing)?\s*(?:a|an|any|another)|request(?:s|ing)?|"
    r"looking\s*for|can\s*(?:i|we|you)|could\s*(?:i|we|you)|available\s*unit)\b",
    re.I,
)
_CODE_SEVEN_LOC_RE = re.compile(
    r"(?:at|on|near|by|from|@)\s+([A-Za-z0-9 .'\-/&]+?)(?=,|\.\s|\.$|;|$)",
    re.I,
)

DEFAULT_MDC_NAME_PATTERNS = [
    r"(?:code ?ten|code ?10|10[ -]?29|name check|wants?(?: and warrants?)? check|warrant check|wants? check)(?: on| for| of)? (?P<target>[a-z'.-]+(?: [a-z'.-]+){1,3})",
    r"(?:let me get|lemme get|get me|gimme|give me|can (?:you|i)(?: get| run| pull)?|could you|would you|please|run|do|need|pull up|pull|look ?up|check)(?: me| us| a| the)* (?:code ?ten|code ?10|10[ -]?29|name check|wants?(?: and warrants?)? check|warrant check|wants? check|check|name)(?: on| for| of)? (?P<target>[a-z'.-]+(?: [a-z'.-]+){1,3})",
    r"(?:run|pull(?: up)?|look ?up|get|do)(?: me| us)?(?: a| the)? name(?: check)?(?: on| for| of)? (?P<target>[a-z'.-]+(?: [a-z'.-]+){1,3})",
    r"(?:run|check|pull(?: up)?) (?P<target>[a-z'.-]+(?: [a-z'.-]+){1,3}) (?:for me|for wants(?: and warrants)?|for warrants|through (?:the )?(?:mdc|system|dispatch)|in the (?:mdc|system))",
]

DEFAULT_MDC_PLATE_PATTERNS = [
    r"(?:look ?up|run|check|pull(?: up)?|do|can (?:you|i)(?: run| check| pull)?|could you|would you|please)(?: me| a| this| that| the| us)* (?:license )?(?:plate|tag|registration|reg)(?: number)?(?: of| on| for)? (?P<plate>[a-z0-9][a-z0-9 -]{1,12})",
    r"(?:code ?28|10[ -]?28|code ?27|10[ -]?27)(?: on| for| of)? (?P<plate>[a-z0-9][a-z0-9 -]{1,12})",
    r"(?:who(?:'s| is| owns)|registered owner of|ro of|owner of|dmv(?: on| for| check)?) (?:the )?(?:plate |tag )?(?P<plate>[a-z0-9]{2,3}[ -]?[a-z0-9]{2,4})",
]

_OPG_LSPD_RE = re.compile(
    r"\bopg\b|\bo\.p\.g\.?\b|\bofficial police garage\b|"
    r"\b(?:tow\s+truck|flat\s?bed|wrecker|rotator|tow)\b",
    re.I,
)
_OPG_LSSD_RE = re.compile(
    r"\bpublic\s+works\b|\bcounty\s+(?:tow|flat\s?bed|wrecker|public\s+works)\b|"
    r"\b(?:tow\s+truck|flat\s?bed|wrecker|rotator|tow)\b",
    re.I,
)
_OPG_EQUIP_RE = re.compile(
    r"\b(flat\s?bed|tow\s?truck|towing|tow|wrecker|rotator|transport)\b", re.I
)
_OPG_ASK_RE = re.compile(
    r"\b(?:roll|send|start|dispatch|request(?:ing|ed)?|need|needs|require|get|call|"
    r"have|can|could|would|advise)\b",
    re.I,
)
_EOW_RE = re.compile(
    r"\bend\s*of\s*(?:watch|shift|tour)\b|\be\.?\s?o\.?\s?w\.?\b|"
    r"\bgoing\s+off\s+duty\b|\bsigning\s+off\b|\blogging\s+off\b|"
    r"\b10[- ]?7\b[^.]{0,30}\b(?:off\s*duty|end\s*of\s*watch|night|shift|tour|e\.?\s?o\.?\s?w\.?)\b|"
    r"\b10[- ]?7\s+for\s+the\s+(?:night|day|shift)\b|"
    r"\bout\s+of\s+service\s+for\s+the\s+(?:night|day|shift)\b",
    re.I,
)
_UNIT_ACK_RE = re.compile(
    r"\b(?:10[- ]?4|copy(?:\s+that)?|roger|en\s*route|enroute|"
    r"responding|on\s*scene|show\s*(?:me|us)\s*(?:responding|en\s*route)|"
    r"code\s*(?:four|4[an]?)|i'?m\s*(?:code\s*4|ok|good|fine))\b",
    re.I,
)
_OUT_STATUS_RE = re.compile(
    r"\bout\s+(?P<mode>to|at)\s+(?P<where>[A-Za-z0-9][A-Za-z0-9 .'/&-]*)", re.I
)
_OUT_TEN_STATUS_RE = re.compile(
    r"\b10[- ]?(?P<tc>15|19)\b(?P<tail>[^.!?\n]*)", re.I
)
_ALARM_RE = re.compile(
    r"\b(?:silent|audible|burglar(?:y)?|commercial|residential|business|property|"
    r"vehicle|car|auto|motorcycle|fire|hold\s?-?up|robbery|duress)\s+alarm\b|"
    r"\balarm\s+(?:activation|call|going\s+off|tripped|sounding|drop|was\s+set\s+off|set\s+off)\b|"
    r"\b(?:activated|tripped)\s+alarm\b",
    re.I,
)
_ALARM_KIND_RE = re.compile(
    r"\b(silent|audible|burglary|burglar|commercial|residential|business|property|"
    r"vehicle|car|auto|motorcycle|fire|hold\s?-?up|robbery|duress)\b",
    re.I,
)

_VEHICLE_KINDS = {"vehicle", "car", "auto", "motorcycle"}
_VEHICLE_ALARM_RE = re.compile(r"\b(?:vehicle|car|auto|motorcycle)\b", re.I)
_SECURITY_FIRM_RE = re.compile(
    r"\b(?:security|alarm)\s*(?:firm|company|co\.?|services?|systems?|"
    r"monitoring|response|centre|center|dispatch)\b",
    re.I,
)
_MODEL_FIELD_STOP = (
    r"(?=\s*(?:[,.;|\n]|"
    r"\b(?:closest\s+street|last\s+(?:known\s+)?(?:location|seen|position)|"
    r"location|address|street|area|district|plate|licen[cs]e|tag|reg|color|colour|owner)\b\s*[:\-]?|"
    r"\b[A-Za-z][A-Za-z ]{1,18}\s*:|$))"
)
_EXPLICIT_MODEL_RE = re.compile(
    r"\b(?:vehicle\s+model|model|make|vehicle)\s*[:\-]\s*(?P<model>[A-Za-z0-9][A-Za-z0-9 '\-]{1,32}?)"
    + _MODEL_FIELD_STOP,
    re.I,
)
_VEHICLE_MODEL_RE = re.compile(
    r"\balarm\s+(?:went\s+off|was\s+set\s+off|set\s+off|activation|activated|triggered|tripped)\s+"
    r"(?:on|for)\s+(?:a|an)?\s*(?P<model2>[A-Za-z0-9][A-Za-z0-9 '\-]{1,32}?)"
    + _MODEL_FIELD_STOP
    + r"|\b(?:on|for)\s+(?:a|an)\s+(?P<model3>[A-Za-z0-9][A-Za-z0-9 '\-]{1,32}?)"
    + _MODEL_FIELD_STOP,
    re.I,
)
_ALARM_FIELD_STOP = (
    r"(?=\s*(?:[.;|\n]|"
    r"\b(?:model|make|vehicle|plate|licen[cs]e|tag|color|colour|owner)\b\s*[:\-]|$))"
)
_LAST_LOCATION_RE = re.compile(
    r"\blast\s+(?:known\s+)?(?:location|seen|position)\b\s*"
    r"(?:was\s+|at\s+|near\s+|:\s*|-\s*)?(?P<loc>[^.;|\n]{3,64}?)"
    + _ALARM_FIELD_STOP,
    re.I,
)

_CLOSEST_STREET_RE = re.compile(
    r"\bclosest\s+street\s*(?:is\s+|was\s+|:\s*|-\s*|\s+)"
    r"(?P<loc>[^.;|\n]{3,64}?)"
    + _ALARM_FIELD_STOP,
    re.I,
)
_ALARM_LOCATION_FIELD_RE = re.compile(
    r"\b(?:location|address|street)\s*[:\-]\s*(?P<loc>[^.;|\n]{3,64}?)"
    + _ALARM_FIELD_STOP,
    re.I,
)
_SET_OFF_ON_RE = re.compile(
    r"\balarm\s+(?:was\s+)?(?:set|went)\s+off\s+(?:on|at|in|near)\s+"
    r"(?P<loc>[^.;|\n]{3,60}?)"
    r"(?=\s*(?:,|\.|;|\||\bclosest\b|\blast\b|\bmodel\b|\bvehicle\b|$))",
    re.I,
)
_LOC_TAIL_JUNK_RE = re.compile(
    r"(?i)\s*\b(?:closest\s+street.*|last\s+(?:known\s+)?(?:location|seen).*|"
    r"model\s*[:\-].*|vehicle\s*[:\-].*|plate\s*[:\-].*|"
    r"please\s+respond.*|any\s+unit.*|code\s*\d+.*)$"
)
_ALARM_CONT_LINE_RE = re.compile(
    r"^\s*(?:closest\s+street|last\s+(?:known\s+)?(?:location|seen)|location|address|street|model|plate)\s*[:\-]",
    re.I,
)
_ALARM_CLOSE_RE = re.compile(
    r"\bcode\s*(?:4|four)\b|\bunfounded\b|\bfalse\s+alarm\b|\bno\s+signs?\b|"
    r"\bnothing\s+(?:showing|here|found|further)\b|\ball\s+clear\b|"
    r"\bno\s+(?:suspects?|entry|forced\s+entry|damage|sign)\b|\bsecure\b|"
    r"\bdisregard\b|\bcancel(?:led|ed|ling)?\b|\bno\s+longer\b|\bturned\s+out\b|"
    r"\bgonna\s+be\b|\bgoing\s+to\s+be\b|\bwas\s+a\b|\bhandled\b|"
    r"\bchecks?\s+(?:out|clear|okay|ok)\b",
    re.I,
)
_ALARM_PAST_RE = re.compile(
    r"\b(?:last|previous|prior|earlier|that|the\s+other)\s+(?:\w+\s+){0,2}alarm\b",
    re.I,
)

_CHAT_SPEAKER_RE = re.compile(
    r"[A-Za-z][\w'.\-]*(?:\s+[A-Za-z][\w'.\-]*){0,3}\s+"
    r"(?:says|shouts|whispers|exclaims|mutters|asks|yells|screams|states|"
    r"radios|responds|adds|continues|answers|replies)\s*"
    r"(?:\[[^\]]*\]|\([^)]*\))?\s*:",
    re.IGNORECASE,
)
_CHAT_TAG_RE = re.compile(
    r"\[(?:ems|pd|fd|police|fire|ambulance|911|!|s\d+|ch\s*[:|]|dispatch|"
    r"info|radio|cad|mdt|mdc|ooc|do|me)\b",
    re.IGNORECASE,
)

_PANIC_RE = re.compile(r"(?:panic\s*(?:button|alarm)|distress\s*(?:beacon|button|alarm))", re.I)
_PANIC_CALLSIGN_RE = re.compile(r"\((\d{1,3}[A-Za-z]{1,3}\d{0,3})\)")
_PANIC_ACTIVE_RE = re.compile(r"activat|press|push|hit|trigger|enabl", re.I)
_PANIC_NAME_RE = re.compile(
    r"(?:officer|deputy|dep\.?|off\.?|sergeant|sgt\.?|detective|det\.?|"
    r"lieutenant|lt\.?|corporal|cpl\.?|sheriff|trooper|captain|cpt\.?|"
    r"chief|cadet|recruit|sr\.?|master|principal|lead|senior)\s+"
    r"([A-Za-z][A-Za-z'.\-]+(?:\s+[A-Za-z][A-Za-z'.\-]+){0,3})",
    re.I,
)
_RANK_TOKENS = {
    "officer", "deputy", "dep", "off", "sergeant", "sgt", "detective", "det",
    "lieutenant", "lt", "corporal", "cpl", "sheriff", "trooper", "captain",
    "cpt", "chief", "cadet", "recruit", "sr", "lead", "senior", "police",
    "master", "principal",
}
_CAD_UPDATE_RE = re.compile(
    r"\bcad\b[^.]*\b(?:location|status|position|update)\b|"
    r"\bupdate\b[^.]*\bcad\b|"
    r"\bupdate\s+my\s+(?:location|status|position)\b|"
    r"\b(?:location|status)\s+update\b",
    re.I,
)
_CAD_UPDATE_LSSD_RE = re.compile(
    r"\b(?:cad|mdt)\b[^.]*\b(?:location|status|position|update|10[- ]?20)\b|"
    r"\bupdate\b[^.]*\b(?:cad|mdt|10[- ]?20)\b|"
    r"\bupdate\s+my\s+(?:location|status|position|10[- ]?20)\b|"
    r"\b(?:location|status)\s+update\b",
    re.I,
)
_ANY_CALLSIGN_RE = re.compile(r"\b(" + _CALLSIGN_CORE + r")\b", re.I)


class Flagger:
    def __init__(self, cfg: dict, agency_id: str | None = None):
        cfg = cfg or {}
        if agency_id is not None:
            self.agency_id = _agency.normalize_agency_id(agency_id) if _agency else str(agency_id).lower()
        elif cfg.get("agency_id"):
            self.agency_id = _agency.normalize_agency_id(cfg.get("agency_id")) if _agency else str(cfg.get("agency_id")).lower()
        elif _agency is not None:
            self.agency_id = _agency.active_agency_id()
        else:
            self.agency_id = "lspd"
        flags = re.IGNORECASE
        self.patterns = [re.compile(p, flags) for p in cfg.get("patterns", [])]
        ignore = list(cfg.get("ignore_patterns", [])) + _SELF_NOISE
        self.ignore = [re.compile(p, flags) for p in ignore]
        self._echo_ignore = [re.compile(p, flags) for p in _DISPATCH_ECHO_NOISE]
        self.min_body_length = int(cfg.get("min_body_length", 6))
        self.fuzzy_threshold = float(cfg.get("fuzzy_threshold", 0.82))
        maxlen = int(cfg.get("dedup_history", 400))
        self._dedup_maxlen = maxlen
        _cd = cfg.get("dedup_cooldown_sec")
        self.dedup_cooldown = float(180 if _cd is None else _cd)
        self._seen: "OrderedDict[str, float]" = OrderedDict()
        self._seen_calls: "OrderedDict[str, float]" = OrderedDict()
        self._seen_status: "OrderedDict[str, float]" = OrderedDict()
        _sd = cfg.get("status_dedup_sec")
        self.status_dedup_sec = float(90 if _sd is None else _sd)
        cb = cfg.get("call_block", {}) or {}
        self.call_block_enabled = bool(cb.get("enabled", True))
        ignored = cfg.get("ignore_channels")
        if ignored is None:
            ignored = list(DEFAULT_IGNORED_CHANNELS)
        self.ignored_channels = {
            str(c).strip().lower().replace(" ", "")
            for c in ignored
            if str(c).strip()
        }
        self.radio_enabled = bool(cfg.get("radio_traffic", True))
        self.require_structure = bool(cfg.get("require_chat_structure", True))
        self.panic_enabled = bool(cfg.get("panic_button", True))
        cad_cfg = cfg.get("cad_updates", {}) or {}
        self.cad_enabled = bool(cad_cfg.get("enabled", True))
        self.cad_scope = str(cad_cfg.get("scope", "own")).lower()
        c6_cfg = cfg.get("code_six", {}) or {}
        self.code6_enabled = bool(c6_cfg.get("enabled", True))
        self.code6_scope = str(c6_cfg.get("scope", "own")).lower()
        self.code6_detail = str(c6_cfg.get("detail", "detailed")).lower()
        clr_cfg = cfg.get("clear_ack", {}) or {}
        self.clear_enabled = bool(clr_cfg.get("enabled", True))
        self.clear_scope = str(clr_cfg.get("scope", "own")).lower()
        c7_cfg = cfg.get("code_seven", {}) or {}
        self.code7_enabled = bool(c7_cfg.get("enabled", True))
        self.code7_scope = str(c7_cfg.get("scope", "own")).lower()
        opg_cfg = cfg.get("opg", {}) or {}
        self.opg_enabled = bool(opg_cfg.get("enabled", True))
        self.opg_scope = str(opg_cfg.get("scope", "own")).lower()
        eow_cfg = cfg.get("end_of_watch", {}) or {}
        self.eow_enabled = bool(eow_cfg.get("enabled", True))
        self.eow_scope = str(eow_cfg.get("scope", "own")).lower()
        out_cfg = cfg.get("out_status", {}) or {}
        self.out_status_enabled = bool(out_cfg.get("enabled", True))
        self.out_status_scope = str(out_cfg.get("scope", "own")).lower()
        resp_cfg = cfg.get("responding", {}) or {}
        self.responding_enabled = bool(resp_cfg.get("enabled", True))
        self.responding_scope = str(resp_cfg.get("scope", "own")).lower()
        ch_cfg = cfg.get("channel_request", {}) or {}
        self.channel_request_enabled = bool(ch_cfg.get("enabled", True))
        self.channel_request_scope = str(ch_cfg.get("scope", "own")).lower()
        alarm_cfg = cfg.get("alarms", {}) or {}
        self.alarm_enabled = bool(alarm_cfg.get("enabled", True))
        self.require_callsigns = bool(cfg.get("require_callsigns", False))
        self.callsign_fallback_hits = 0
        self.vehicle_alarm_enabled = bool(alarm_cfg.get("vehicle", False))
        mdc_cfg = cfg.get("mdc_lookup", {}) or {}
        self.mdc_enabled = bool(mdc_cfg.get("enabled", False))
        self.mdc_scope = str(mdc_cfg.get("scope", "own")).lower()
        if _agency is not None:
            ag_name_pats, ag_plate_pats = _agency.default_mdc_patterns_for(self.agency_id)
        else:
            ag_name_pats, ag_plate_pats = DEFAULT_MDC_NAME_PATTERNS, DEFAULT_MDC_PLATE_PATTERNS
        self.mdc_name_res = self._compile_list(
            mdc_cfg.get("name_patterns") or ag_name_pats, re.I
        )
        self.mdc_plate_res = self._compile_list(
            mdc_cfg.get("plate_patterns") or ag_plate_pats, re.I
        )
        self.own_callsigns = [
            self._norm_callsign(c)
            for c in (
                cfg.get("own_callsigns")
                or cfg.get("callsigns")
                or cad_cfg.get("callsigns")
                or []
            )
            if str(c).strip() and self._norm_callsign(c)
        ]
        self._own_callsign_set = frozenset(self.own_callsigns)
        self.callsigns_unset = not self.own_callsigns
        self.needs_callsigns = False
        self.skip_names = [
            str(n).strip().lower()
            for n in (cfg.get("skip_own_names") or [])
            if str(n).strip()
        ]
        self.stability_frames = max(1, int(cfg.get("stability_frames") or 1))
        self._frame_counts: dict = {}
        self._scope_refusal = False
        self._dedup_hit = False
        self._simulate_bypass = False
        self._last_skip_reason: str | None = None
        self._last_skip_bypassable = False

    @classmethod
    def _normalize(cls, line: str) -> str:
        key = re.sub(r"[^a-z0-9 ]+", " ", line.lower())
        tokens = key.split()
        while tokens and (
            not re.search(r"[a-z]", tokens[0])
            or tokens[0] in _DIGIT_NOISE
            or tokens[0] == "911"
        ):
            tokens.pop(0)
        return " ".join(tokens).strip()

    def _seen_lookup(
        self,
        store: "OrderedDict[str, float]",
        key: str,
        fuzzy: bool,
        cooldown: float | None = None,
    ) -> bool:
        now = time.monotonic()
        window = self.dedup_cooldown if cooldown is None else float(cooldown)
        match = None
        if key in store:
            match = key
        elif fuzzy and len(key) >= 24:
            for prev in store:
                if SequenceMatcher(None, key, prev).ratio() >= self.fuzzy_threshold:
                    match = prev
                    break
        if match is not None:
            last = store[match]
            if window > 0 and (now - last) >= window:
                del store[match]
                store[key] = now
                store.move_to_end(key)
                self._evict(store)
                return True
            store[match] = now
            store.move_to_end(match)
            return False
        store[key] = now
        self._evict(store)
        return True

    def _evict(self, store: "OrderedDict[str, float]") -> None:
        while len(store) > self._dedup_maxlen:
            store.popitem(last=False)

    def _is_new(self, line: str) -> bool:
        if self._simulate_bypass:
            return True
        key = self._normalize(line)
        if not key:
            return False
        return self._seen_lookup(self._seen, key, fuzzy=True)

    def _is_new_status(self, line: str) -> bool:
        if self._simulate_bypass:
            return True
        key = self._normalize(line)
        if not key:
            return False
        fresh = self._seen_lookup(
            self._seen_status, key, fuzzy=False, cooldown=self.status_dedup_sec
        )
        if not fresh:
            self._dedup_hit = True
            self._last_skip_reason = "duplicate status within cooldown"
            self._last_skip_bypassable = True
        return fresh

    def _is_new_call(self, key: str) -> bool:
        if self._simulate_bypass:
            return True
        if not key:
            return False
        return self._seen_lookup(self._seen_calls, key, fuzzy=not key.isdigit())

    @staticmethod
    def _looks_like_garbage(text: str) -> bool:
        t = text.strip()
        if len(t) < 4:
            return True
        clean = sum(c.isalnum() or c.isspace() for c in t)
        if clean < 0.72 * len(t):
            return True
        tokens = re.findall(r"[A-Za-z0-9']+", t)
        if not tokens:
            return True

        def _real_word(w: str) -> bool:
            if not re.fullmatch(r"[A-Za-z]{3,}", w):
                return False
            wl = w.lower()
            if not re.search(r"[aeiou]", wl):
                return False
            if re.search(r"(.)\1\1", wl):
                return False
            if re.search(r"[bcdfghjklmnpqrstvwxyz]{5,}", wl):
                return False
            return True

        real = [w for w in tokens if _real_word(w)]
        if len(real) < 2 or len(real) < 0.5 * len(tokens):
            return True
        return False

    @staticmethod
    def _looks_like_sign(text: str) -> bool:
        t = text
        tl = t.lower()
        if re.search(
            r"\[(?:ems|pd|fd|911|!|dispatch)\b|\bdials\s+911|\bcalled\s+911|"
            r"[a-z][\w'.\-]*\s+says\s*(?:\[[^\]]*\]|\([^)]*\))?\s*:",
            tl,
        ):
            return False
        if re.search(r"[\u2122\u00ae\u00a9]", t):
            return True
        if re.search(r"\d+\s*[\"\u201d\u2019']\s*x\s*\d+", t):
            return True
        if re.search(
            r"in case of emergency|for fire,? police|police or par|safety supply|"
            r"signquick|fire safety|emergency servi|emergency dial|dial 9\s*-?1\s*-?1|"
            r"911 service|911 phone|our address|address text|building is closed|"
            r"custom message|smartsign|accuform|compliance sign|red rectangle|"
            r"\bsign\b",
            tl,
        ):
            return True
        if re.search(r"9\s*-?1\s*-?1|911|emergency", tl):
            words = re.findall(r"[A-Za-z]{3,}", t)
            caps = [w for w in words if w.isupper()]
            if len(words) >= 2 and len(caps) / len(words) >= 0.5:
                return True
        return False

    def channel_of(self, line: str) -> str:
        text = _LEAD_TS_RE.sub("", (line or "").strip())
        if not text:
            return "unknown"
        m = _HUD_CHANNEL_RE.match(text)
        if m:
            return m.group("chan").strip().lower().replace(" ", "")
        if _RADIO_TAG_RE.search(text):
            return "radio"
        if _fw is not None:
            try:
                return (_fw.parse_line(text).channel or "unknown").lower()
            except Exception:
                return "unknown"
        return "unknown"

    def _is_ignored_channel(self, line: str) -> bool:
        return self.channel_of(line) in self.ignored_channels

    @classmethod
    def _has_chat_structure(cls, text: str) -> bool:
        if _CHAT_SPEAKER_RE.search(text):
            return True
        if _CHAT_TAG_RE.search(text):
            return True
        if "*" in text and re.search(r"\bdials?\b", text, re.IGNORECASE):
            return True
        return False

    @staticmethod
    def extract_body(line: str) -> str:
        cleaned = re.sub(r"^\s*\[?\d{1,2}:\d{2}(:\d{2})?\]?\s*", "", line)
        return cleaned.strip() or line.strip()

    @staticmethod
    def _field_label(line: str) -> str | None:
        l = re.sub(r"^[\s>*\u2022\u00b7|.\-,:]+", "", line.strip().lower())
        if re.match(r"(situation|nature|details|call type|reason)\b", l):
            return "situation"
        if re.match(r"(location|address|street)\b", l):
            return "location"
        if re.match(r"(call\s*id|log\s*(?:number|no|num|id|#)?|incident|case|event|ref)\b", l):
            return "incident"
        if re.match(r"(phone|number|caller|contact)\b", l):
            return "ignore"
        if re.match(r"#\s*\d{3,}", l):
            return "incident_inline"
        return None

    @staticmethod
    def _scan_incident(lines: list[str]) -> str | None:
        text = " ".join(lines)
        m = re.search(
            r"(?:incident|call\s*id|log\s*(?:number|no|num|id|#)?|case|cad|event|ref)"
            r"\D{0,6}(\d[\d\-\s]{2,}\d)",
            text, re.IGNORECASE,
        )
        if not m:
            m = re.search(r"#\s*(\d{3,})", text)
        if not m:
            return None
        digits = re.sub(r"\D", "", m.group(1))
        return digits[-4:] if len(digits) >= 3 else None

    def _parse_call_block(self, lines: list[str]) -> dict | None:
        if not self.call_block_enabled:
            return None
        fields: dict[str, str] = {}
        i, n = 0, len(lines)
        while i < n:
            line = lines[i]
            label = self._field_label(line)
            if label == "incident_inline":
                m = re.search(r"#\s*(\d{3,})", line)
                if m:
                    fields.setdefault("incident", m.group(1))
                i += 1
                continue
            if label is None:
                i += 1
                continue
            if label == "incident":
                same = re.sub(r"\D", "", line)
                if same:
                    fields.setdefault("incident", same)
                    i += 1
                    continue
                if i + 1 < n and re.match(r"^#?\s*\d[\d\s]{2,}$", lines[i + 1].strip()):
                    fields.setdefault("incident", re.sub(r"\D", "", lines[i + 1]))
                    i += 2
                    continue
                i += 1
                continue
            parts = line.split(":", 1)
            value = parts[1].strip() if len(parts) > 1 else ""
            if not value:
                j = i + 1
                buff = []
                while j < n and self._field_label(lines[j]) is None and lines[j].strip():
                    buff.append(lines[j].strip())
                    j += 1
                value = " ".join(buff)
                i = j
            else:
                i += 1
            if label != "ignore" and value:
                fields.setdefault(label, value)
            continue

        situation = fields.get("situation", "").strip()
        location = (fields.get("location") or "").strip() or None

        incident = None
        if "incident" in fields:
            digits = re.sub(r"\D", "", fields["incident"])
            incident = digits[-4:] if digits else None
        if not incident:
            incident = self._scan_incident(lines)

        if not situation or not (location or incident):
            return None
        if self._looks_like_garbage(situation):
            return None
        return _rev.make_event(
            _rev.EVENT_CALL,
            "call",
            self.agency_id,
            incident=incident,
            situation=situation,
            location=location,
            raw="; ".join(f"{k}={v}" for k, v in fields.items() if k != "ignore"),
        ) if _rev else {
            "type": "call",
            "incident": incident,
            "situation": situation,
            "location": location,
            "raw": "; ".join(f"{k}={v}" for k, v in fields.items() if k != "ignore"),
        }

    def _is_own_message(self, line: str) -> bool:
        if not self.skip_names:
            return False
        body = self._strip_speaker_meta(line, keep_speaker=True)
        m = re.match(
            r"^\s*([A-Za-z][\w'.\-]*(?:\s+[A-Za-z][\w'.\-]*){0,3})"
            r"\s+says\s*(?:\[[^\]]*\]|\([^)]*\))?\s*:",
            body,
        )
        if not m:
            return False
        speaker = m.group(1).strip().lower()
        return any(
            speaker == n or speaker.startswith(n) or n in speaker
            for n in self.skip_names
        )

    _PHONETIC_LETTERS = {
        "adam": "a", "boy": "b", "charles": "c", "charlie": "c", "david": "d",
        "edward": "e", "frank": "f", "george": "g", "henry": "h", "ida": "i",
        "john": "j", "king": "k", "lincoln": "l", "mary": "m", "nora": "n",
        "ocean": "o", "paul": "p", "queen": "q", "robert": "r", "sam": "s",
        "supervisor": "s", "tom": "t", "union": "u", "victor": "v", "william": "w", "xray": "x",
        "young": "y", "zebra": "z", "lima": "l", "tango": "t", "alpha": "a",
        "bravo": "b", "delta": "d", "echo": "e", "foxtrot": "f", "golf": "g",
        "hotel": "h", "india": "i", "juliet": "j", "kilo": "k", "mike": "m",
        "november": "n", "oscar": "o", "papa": "p", "quebec": "q",
        "romeo": "r", "sierra": "s", "uniform": "u", "whiskey": "w",
        "yankee": "y", "zulu": "z",
    }

    _NUMBER_WORDS = {
        "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
        "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
        "eleven": "11", "twelve": "12", "thirteen": "13", "fourteen": "14",
        "fifteen": "15", "sixteen": "16", "seventeen": "17",
        "eighteen": "18", "nineteen": "19", "twenty": "20",
    }

    @classmethod
    def _norm_callsign(cls, value: str) -> str:
        raw = str(value or "").lower()
        raw = re.sub(r"\bcanine\b", "k9", raw)
        raw = re.sub(r"\bk[- ]9", "k9", raw)
        raw = re.sub(r"\bch(?:annel)?[- ]?(?=\d)", "", raw)
        raw = re.sub(
            r"[a-z]+",
            lambda m: cls._NUMBER_WORDS.get(m.group(0), m.group(0)),
            raw,
        )
        raw = re.sub(
            r"[a-z]+",
            lambda m: cls._PHONETIC_LETTERS.get(m.group(0), m.group(0)),
            raw,
        )
        return re.sub(r"[^a-z0-9]", "", raw)

    def _match_own_callsign(self, callsign: str) -> bool:
        n = self._norm_callsign(callsign)
        if not n or not self.own_callsigns:
            return False
        return n in self._own_callsign_set

    def _scope_allows(self, scope: str, callsign: str | None) -> bool:
        if self._simulate_bypass or str(scope).lower() != "own":
            return True
        if not self.own_callsigns:
            if self.require_callsigns:
                self.callsign_fallback_hits += 1
                self.needs_callsigns = True
                self._scope_refusal = True
                self._last_skip_reason = "filtered by scope='own' (no own callsigns configured)"
                self._last_skip_bypassable = True
                return False
            return True
        if not callsign:
            self._scope_refusal = True
            self._last_skip_reason = "filtered by scope='own' (missing callsign)"
            self._last_skip_bypassable = True
            return False
        if self._match_own_callsign(callsign):
            return True
        self._scope_refusal = True
        self._last_skip_reason = f"filtered by scope='own' (callsign '{callsign}' not in {self.own_callsigns})"
        self._last_skip_bypassable = True
        return False

    def _parse_panic(self, line: str) -> dict | None:
        if not self.panic_enabled:
            return None
        if not (_PANIC_RE.search(line) and _PANIC_ACTIVE_RE.search(line)):
            return None
        name = None
        m = _PANIC_NAME_RE.search(line)
        if m:
            tokens = m.group(1).split()
            while len(tokens) > 1 and tokens[0].strip(".").lower() in _RANK_TOKENS:
                tokens.pop(0)
            name = " ".join(tokens[:2]).strip(" .,-")
        callsign = None
        mp = _PANIC_CALLSIGN_RE.search(line)
        if mp:
            callsign = mp.group(1).strip()
        else:
            mc = _ANY_CALLSIGN_RE.search(line)
            if mc:
                callsign = mc.group(1).strip()
        location = None
        ml = re.search(
            r"\b(?:at|near|on|in|by the)\s+([A-Za-z0-9 ,.'/\-]{3,})", line, re.I
        )
        if ml:
            location = ml.group(1).strip(" .,]-")
        key = "panic:" + (
            self._norm_callsign(name or "") or self._normalize(line) or line.lower()
        )
        if not self._is_new_call(key):
            return None
        return _rev.make_event(
            _rev.EVENT_PANIC,
            "panic",
            self.agency_id,
            name=name or None,
            callsign=callsign,
            location=location or None,
            raw=line.strip(),
        ) if _rev else {
            "type": "panic",
            "name": name or None,
            "callsign": callsign,
            "location": location or None,
            "raw": line.strip(),
        }

    def _prep_body(self, line: str) -> str:
        body = self._strip_speaker_meta(line)
        if body and _rev is not None and self.agency_id == "lssd":
            body = _rev.expand_abbreviated_ten_codes(body, "lssd")
        return body

    def _parse_cad(self, line: str) -> dict | None:
        if not self.cad_enabled:
            return None
        body = self._prep_body(line)
        cad_rx = _CAD_UPDATE_LSSD_RE if self.agency_id == "lssd" else _CAD_UPDATE_RE
        if not body or not cad_rx.search(body):
            return None
        m = _CALLSIGN_RE.match(body)
        callsign = m.group(1).strip() if m else None
        if not callsign:
            m2 = _ANY_CALLSIGN_RE.search(body)
            callsign = m2.group(1).strip() if m2 else None
        if not callsign:
            return None
        if not self._scope_allows(self.cad_scope, callsign):
            return None
        low = body.lower()
        has_loc = bool(re.search(r"location|position|10[- ]?20", low))
        has_stat = bool(re.search(r"status", low))
        if has_loc and has_stat:
            what = "status and location"
        elif has_stat:
            what = "status"
        elif has_loc:
            what = "location"
        else:
            what = "CAD"
        if not self._is_new(body):
            return None
        return _rev.make_event(
            _rev.EVENT_CAD_UPDATE, "cad", self.agency_id,
            callsign=callsign, what=what, raw=body,
        ) if _rev else {"type": "cad", "callsign": callsign, "what": what, "raw": body}

    def _parse_code6(self, line: str) -> dict | None:
        if not self.code6_enabled:
            return None
        body = self._prep_body(line)
        if not body:
            return None
        is_lssd = self.agency_id == "lssd"
        mc6 = (_CODE_SIX_LSSD_RE if is_lssd else _CODE_SIX_RE).search(body)
        if not mc6:
            return None
        if _CODE_SIX_HANDOFF_RE.search(body):
            return None
        raw_matched = mc6.group(0).lower()
        code6_variant = "6"
        subcode = "Code 6"
        if is_lssd:
            if "77" in raw_matched:
                subcode = "Code 77"
            elif re.search(r"\bcode\s*5\b", raw_matched):
                subcode = "Code 5"
            elif re.search(r"\b10[- ]?(?:97|11)\b", raw_matched):
                subcode = "10-97"
        else:
            raw_var = str(mc6.groupdict().get("var") or "").strip().lower()
            var_map = {"a": "6A", "adam": "6A", "c": "6C", "charles": "6C", "g": "6G", "george": "6G", "m": "6M", "mary": "6M"}
            code6_variant = var_map.get(raw_var, "6")
            subcode = code6_variant if code6_variant == "6" else f"Code {code6_variant}"

        if subcode == "Code 77" or _CODE_SIX_BACKUP_RE.search(body) or code6_variant == "6C":
            needs, priority = "backup", True
        elif _CODE_SIX_NEEDS_RE.search(body) or code6_variant == "6A":
            needs, priority = "additional", False
        else:
            needs, priority = None, False
        if _CODE_SIX_EMERGENCY_RE.search(body):
            priority = True
            needs = needs or "backup"
        m = _CALLSIGN_RE.match(body)
        callsign = m.group(1).strip() if m else None
        if not callsign:
            m2 = _ANY_CALLSIGN_RE.search(body)
            callsign = m2.group(1).strip() if m2 else None
        if not callsign:
            return None
        if not self._scope_allows(self.code6_scope, callsign):
            return None
        after = body[mc6.end():]
        after = re.sub(
            r"^\s*(?:on\s+)?(?:a|an)?\s*(?:t[- ]?stop|traffic\s+stop|felony\s+stop)\s+",
            " ",
            after,
            flags=re.I,
        )
        location = None
        ml = _CODE_SIX_LOC_RE.search(after)
        if ml:
            location = ml.group(1).strip(" .,-") or None
        if not location:
            location = self._bare_location(after)
        location = self._clean_location(location)
        details = None
        if self.code6_detail == "detailed":
            md = _CODE_SIX_DETAIL_RE.search(after)
            if md:
                details = md.group(1).strip(" .,-") or None
                if details:
                    cut = _SENTENCE_BREAK_RE.search(details)
                    if cut:
                        details = details[: cut.start()].strip(" .,-") or None
        if not self._is_new_status(body):
            return None
        return _rev.make_event(
            _rev.EVENT_UNIT_ON_SCENE,
            "code6",
            self.agency_id,
            callsign=callsign,
            code6_variant=code6_variant,
            subcode=subcode,
            location=location,
            details=details,
            needs=needs,
            priority=priority,
            raw=body,
        ) if _rev else {
            "type": "code6",
            "callsign": callsign,
            "code6_variant": code6_variant,
            "subcode": subcode,
            "location": location,
            "details": details,
            "needs": needs,
            "priority": priority,
            "raw": body,
        }

    @staticmethod
    def _clean_location(where: str | None) -> str | None:
        if not where:
            return None
        text = str(where).strip()
        cut = _SENTENCE_BREAK_RE.search(text)
        if cut:
            text = text[: cut.start()]
        stop = _LOC_STOP_RE.search(text)
        if stop and stop.start() > 0:
            text = text[: stop.start()]
        text = text.strip(" .,-;:")
        words = text.split()
        if len(words) > _MAX_LOC_WORDS:
            text = " ".join(words[:_MAX_LOC_WORDS])
        text = text.strip(" .,-;:")
        if len(re.sub(r"[^A-Za-z0-9]", "", text)) < 2:
            return None
        return text or None

    @staticmethod
    def _bare_location(after: str) -> str | None:
        for chunk in after.split(","):
            chunk = chunk.strip(" .;:-")
            if not chunk:
                continue
            low = chunk.lower()
            if low in _NOT_A_PLACE:
                continue
            if _CODE_SIX_DETAIL_RE.search(chunk):
                break
            if _STREET_SUFFIX_RE.search(low) or low in _KNOWN_AREAS:
                return chunk
            words = low.split()
            if (1 <= len(words) <= 4 and all(w.replace("'", "").replace("-", "").isalpha()
                                             for w in words)
                    and not any(w in _NOT_A_PLACE for w in words)):
                return chunk
        return None

    def _parse_clear(self, line: str) -> dict | None:
        if not self.clear_enabled:
            return None
        body = self._prep_body(line)
        if not body:
            return None
        is_lssd = self.agency_id == "lssd"
        c6_rx = _CODE_SIX_LSSD_RE if is_lssd else _CODE_SIX_RE
        c7_rx = _CODE_SEVEN_LSSD_RE if is_lssd else _CODE_SEVEN_RE
        if c6_rx.search(body) or c7_rx.search(body):
            return None
        if _CLEAR_NEG_RE.search(body):
            return None
        clr_re = _CLEAR_RE if is_lssd else _CLEAR_LSPD_RE
        clr_self_re = _CLEAR_SELF_RE if is_lssd else _CLEAR_SELF_LSPD_RE
        if not clr_self_re.search(body) and _CLEAR_ASK_RE.search(body):
            return None
        start_of_watch = False
        station = _rev.match_station_departure(body, self.agency_id) if _rev else None
        if station:
            start_of_watch = True
        else:
            mfrom = _CLEAR_FROM_RE.search(body)
            if mfrom:
                start_of_watch = True
                station = (mfrom.group("where") or "").strip(" .,-") or None
            elif not clr_re.search(body):
                return None
        m = _CALLSIGN_RE.match(body)
        callsign = m.group(1).strip() if m else None
        if not callsign:
            m2 = _ANY_CALLSIGN_RE.search(body)
            callsign = m2.group(1).strip() if m2 else None
        if not callsign:
            return None
        if not self._scope_allows(self.clear_scope, callsign):
            return None
        if not self._is_new_status(body):
            return None
        subcode = "clear"
        if is_lssd:
            if re.search(r"\bcode\s*14\b", body, re.I):
                subcode = "Code 14"
            elif re.search(r"\bcode\s*4\s*a\b", body, re.I):
                subcode = "Code 4A"
            elif re.search(r"\bcode\s*4\s*n\b", body, re.I):
                subcode = "Code 4N"
            elif re.search(r"\bcode\s*(?:4|four)\b", body, re.I):
                subcode = "Code 4"
            elif re.search(r"\b10[- ]?98\b", body):
                subcode = "10-98"
            elif re.search(r"\b10[- ]?8\b", body):
                subcode = "10-8"
        ev_kind = (_rev.EVENT_STATION_DEPARTURE if start_of_watch else _rev.EVENT_UNIT_CLEAR) if _rev else "clear"
        flag = _rev.make_event(
            ev_kind, "clear", self.agency_id, callsign=callsign, subcode=subcode, raw=body
        ) if _rev else {"type": "clear", "callsign": callsign, "subcode": subcode, "raw": body}
        if start_of_watch:
            flag["start_of_watch"] = True
            flag["station"] = station
            flag["location"] = station
        return flag

    def _parse_code7(self, line: str) -> dict | None:
        if not self.code7_enabled:
            return None
        body = self._prep_body(line)
        if not body or _EOW_RE.search(body):
            return None
        is_lssd = self.agency_id == "lssd"
        rx = _CODE_SEVEN_LSSD_RE if is_lssd else _CODE_SEVEN_RE
        m7 = rx.search(body)
        if not m7:
            return None
        m = _CALLSIGN_RE.match(body)
        callsign = m.group(1).strip() if m else None
        if not callsign:
            m2 = _ANY_CALLSIGN_RE.search(body)
            callsign = m2.group(1).strip() if m2 else None
        if not callsign:
            return None
        if not self._scope_allows(self.code7_scope, callsign):
            return None
        matched = m7.group(0).lower()
        if is_lssd and "6" in matched and "code" not in matched:
            subcode = "10-6"
        elif is_lssd and "7" in matched and "code" not in matched:
            subcode = "10-7"
        else:
            subcode = "Code 7"
        after = body[m7.end():]
        location = None
        ml = _CODE_SEVEN_LOC_RE.search(after)
        if ml:
            location = ml.group(1).strip(" .,-") or None
        if not self._is_new_status(body):
            return None
        return _rev.make_event(
            _rev.EVENT_UNIT_UNAVAILABLE,
            "code7",
            self.agency_id,
            callsign=callsign,
            subcode=subcode,
            location=location,
            raw=body,
        ) if _rev else {"type": "code7", "callsign": callsign, "subcode": subcode, "location": location, "raw": body}

    @staticmethod
    def _trailing_location(body: str, start: int = 0) -> str | None:
        tail = (body or "")[start:]
        m = re.search(r"\b(?:to|at|on|near|by|@)\s+(?P<where>.+)$", tail, re.I)
        if not m:
            return None
        where = m.group("where")
        where = re.sub(r"(?i)\b(?:we'?re|i'?m|im|were|we are|i am)\b", " ", where)
        where = re.sub(r"(?i)^the\s+", "", where.strip())
        where = re.sub(r"\s{2,}", " ", where).strip(" .,-;:")
        where = re.sub(r"\s+,", ",", where)
        where = Flagger._clean_location(where)
        if not where or len(re.sub(r"[^A-Za-z0-9]", "", where)) < 3:
            return None
        return where

    def _line_callsign(self, body: str) -> str | None:
        m = _CALLSIGN_RE.match(body)
        callsign = m.group(1).strip() if m else None
        if not callsign:
            m2 = _ANY_CALLSIGN_RE.search(body)
            callsign = m2.group(1).strip() if m2 else None
        return callsign or None

    def _parse_opg(self, line: str) -> dict | None:
        if not self.opg_enabled:
            return None
        body = self._strip_speaker_meta(line)
        if not body:
            return None
        opg_rx = _OPG_LSSD_RE if self.agency_id == "lssd" else _OPG_LSPD_RE
        m_opg = opg_rx.search(body)
        if not m_opg or not _OPG_ASK_RE.search(body):
            return None
        callsign = self._line_callsign(body)
        if not self._scope_allows(self.opg_scope, callsign):
            return None
        equipment = None
        eq = _OPG_EQUIP_RE.search(body)
        if eq:
            key = re.sub(r"[^a-z]", "", eq.group(1).lower())
            equipment = {
                "flatbed": "flatbed",
                "towtruck": "tow truck",
                "towing": "tow truck",
                "tow": "tow truck",
                "wrecker": "tow truck",
                "rotator": "rotator",
                "transport": "transport",
            }.get(key)
        location = self._trailing_location(body, m_opg.end())
        if not self._is_new_status(body):
            return None
        return _rev.make_event(
            _rev.EVENT_TOW_REQUEST,
            "opg",
            self.agency_id,
            callsign=callsign,
            equipment=equipment,
            location=location,
            raw=body,
        ) if _rev else {
            "type": "opg",
            "callsign": callsign,
            "equipment": equipment,
            "location": location,
            "raw": body,
        }

    def _parse_eow(self, line: str) -> dict | None:
        if not self.eow_enabled:
            return None
        body = self._prep_body(line)
        if not body or not _EOW_RE.search(body):
            return None
        if "?" in body:
            return None
        callsign = self._line_callsign(body)
        if not self._scope_allows(self.eow_scope, callsign):
            return None
        if not self._is_new_status(body):
            return None
        return _rev.make_event(
            _rev.EVENT_WATCH_END, "eow", self.agency_id, callsign=callsign, raw=body
        ) if _rev else {"type": "eow", "callsign": callsign, "raw": body}

    def _parse_out_status(self, line: str) -> dict | None:
        if not self.out_status_enabled:
            return None
        body = self._prep_body(line)
        if not body:
            return None
        is_lssd = self.agency_id == "lssd"
        c6_rx = _CODE_SIX_LSSD_RE if is_lssd else _CODE_SIX_RE
        c7_rx = _CODE_SEVEN_LSSD_RE if is_lssd else _CODE_SEVEN_RE
        if c6_rx.search(body) or c7_rx.search(body):
            return None
        if _EOW_RE.search(body):
            return None
        m = _OUT_STATUS_RE.search(body)
        if m:
            mode = m.group("mode").lower()
            where = (m.group("where") or "").strip(" .,-;:")
            where = re.sub(r"(?i)\bfor\s+(?:the\s+)?(?:night|day|shift)\b", "", where).strip()
            where = self._clean_location(where) or ""
            if len(re.sub(r"[^A-Za-z0-9]", "", where)) < 2:
                return None
            callsign = self._line_callsign(body)
            if not self._scope_allows(self.out_status_scope, callsign):
                return None
            if not self._is_new_status(body):
                return None
            return _rev.make_event(
                _rev.EVENT_UNIT_OUT_STATUS,
                "out_status",
                self.agency_id,
                mode=mode,
                subcode=f"out_{mode}",
                callsign=callsign,
                location=where,
                raw=body,
            ) if _rev else {
                "type": "out_status",
                "mode": mode,
                "subcode": f"out_{mode}",
                "callsign": callsign,
                "location": where,
                "raw": body,
            }
        if is_lssd:
            mt = _OUT_TEN_STATUS_RE.search(body)
            if mt:
                tc = mt.group("tc")
                mode = f"10-{tc}"
                tail = mt.group("tail") or ""
                dest = None
                loc_source = tail
                if tc == "15":
                    m19 = re.search(r"\b10[- ]?19\b(?P<d>[^.!?\n]*)", tail, re.I)
                    if m19:
                        loc_source = re.split(r",?\s*\b10[- ]?19\b", tail, maxsplit=1, flags=re.I)[0]
                        dtail = (m19.group("d") or "").strip(" ,.")
                        dest = self._trailing_location(dtail, 0)
                        if not dest:
                            md_to = re.search(r"\b(?:to\s+)?([A-Za-z][A-Za-z0-9 '\-]{2,40})", dtail, re.I)
                            if md_to:
                                dest = md_to.group(1).strip(" .,-")
                loc = self._trailing_location(loc_source, 0)
                if not loc and tc == "19":
                    ml_to = re.search(r"\b(?:to\s+)?([A-Za-z][A-Za-z0-9 '\-]{2,40})", tail.strip(" ,."), re.I)
                    if ml_to:
                        loc = ml_to.group(1).strip(" .,-")
                callsign = self._line_callsign(body)
                if not self._scope_allows(self.out_status_scope, callsign):
                    return None
                if not self._is_new_status(body):
                    return None
                return _rev.make_event(
                    _rev.EVENT_UNIT_OUT_STATUS,
                    "out_status",
                    self.agency_id,
                    mode=mode,
                    subcode=mode,
                    callsign=callsign,
                    location=loc,
                    destination=dest,
                    raw=body,
                ) if _rev else {
                    "type": "out_status",
                    "mode": mode,
                    "subcode": mode,
                    "callsign": callsign,
                    "location": loc,
                    "destination": dest,
                    "raw": body,
                }
        return None

    def _parse_responding(self, line: str) -> dict | None:
        if not self.responding_enabled or _rev is None:
            return None
        raw_body = self._strip_speaker_meta(line)
        body = self._prep_body(line)
        if not body:
            return None
        parsed = _rev.parse_unit_responding(body, self.agency_id, _CALLSIGN_CORE)
        if not parsed:
            return None
        callsign = parsed["callsign"]
        if not self._scope_allows(self.responding_scope, callsign):
            return None
        dedup_key = f"resp:{self._norm_callsign(callsign)}:{parsed['response_mode']}:{parsed.get('refers_to') or parsed.get('location') or ''}"
        if not self._is_new_status(dedup_key):
            return None
        return _rev.make_event(
            _rev.EVENT_UNIT_RESPONDING,
            "responding",
            self.agency_id,
            callsign=callsign,
            response_mode=parsed["response_mode"],
            refers_to=parsed.get("refers_to"),
            location=parsed.get("location"),
            addressed_scc=bool(parsed.get("addressed_scc")),
            subcode=parsed["response_mode"],
            raw=raw_body or body,
        )

    def _parse_channel_request(self, line: str) -> dict | None:
        if not self.channel_request_enabled or _rev is None:
            return None
        body = self._prep_body(line)
        if not body:
            return None
        parsed = _rev.parse_channel_request(body, self.agency_id, _CALLSIGN_CORE)
        if not parsed:
            return None
        target = parsed["target_callsign"]
        requester = parsed.get("requester_callsign")
        channel = parsed["channel"]
        if not self._scope_allows(self.channel_request_scope, target):
            return None
        dedup_key = f"chanreq:{self._norm_callsign(target)}:{channel.lower()}"
        if not self._is_new_status(dedup_key):
            return None
        return _rev.make_event(
            _rev.EVENT_CHANNEL_REQUEST,
            "channel_request",
            self.agency_id,
            callsign=target,
            target_callsign=target,
            requester_callsign=requester,
            channel=channel,
            subcode=parsed.get("subcode") or "channel_request",
            raw=body,
        )

    @staticmethod
    def _extract_raw_model(body: str) -> str | None:
        body = body or ""
        m_exp = _EXPLICIT_MODEL_RE.search(body)
        if m_exp:
            val = re.sub(r"\s+", " ", (m_exp.group("model") or "")).strip(" ,.;:-")
            val = _LOC_TAIL_JUNK_RE.sub("", val).strip(" ,.;:-")
            if val and val.lower() not in ("vehicle", "car", "auto", "alarm", "unknown", "none"):
                if not (geo_is_known_place(val) and not is_vehicle_model(val)):
                    if 2 <= len(val) <= 34:
                        return val

        scrubbed = _CLOSEST_STREET_RE.sub(" ", body)
        scrubbed = _ALARM_LOCATION_FIELD_RE.sub(" ", scrubbed)
        scrubbed = _LAST_LOCATION_RE.sub(" ", scrubbed)

        known = find_vehicle_model(scrubbed)
        if known:
            return known

        m = _VEHICLE_MODEL_RE.search(scrubbed)
        if not m:
            return None
        for key in ("model2", "model3"):
            try:
                val = m.group(key)
            except Exception:
                val = None
            if not val:
                continue
            val = re.sub(r"\s+", " ", val).strip(" ,.;:-")
            val = _LOC_TAIL_JUNK_RE.sub("", val).strip(" ,.;:-")
            if val.lower() in ("vehicle", "car", "auto", "alarm", "unknown", "none"):
                continue
            if geo_is_known_place(val) and not is_vehicle_model(val):
                continue
            if 2 <= len(val) <= 34:
                return val
        return None

    @classmethod
    def _alarm_model(cls, body: str) -> str | None:
        raw = cls._extract_raw_model(body)
        if not raw:
            return None
        return format_vehicle_name(raw) or raw

    @staticmethod
    def _clean_alarm_location(value, raw_model: str | None = None):
        if not value:
            return None
        val = _LOC_TAIL_JUNK_RE.sub("", str(value))
        val = re.sub(r"(?i)^\s*(?:a|an|the)\s+", "", val)
        val = re.sub(r"\s+", " ", val).strip(" ,.;:-")
        if len(re.sub(r"[^A-Za-z0-9]", "", val)) < 3:
            return None
        if raw_model:
            rm_norm = re.sub(r"[^a-z0-9]", "", raw_model.lower())
            v_norm = re.sub(r"[^a-z0-9]", "", val.lower())
            if rm_norm and (v_norm == rm_norm or v_norm.startswith(rm_norm)):
                if not geo_is_known_place(val):
                    return None
        if is_vehicle_model(val):
            return None
        return val

    def _vehicle_alarm_location(self, body: str, raw_model: str | None = None):
        clean_body = _EXPLICIT_MODEL_RE.sub(" ", body or "")
        candidates = []
        for rx in (_CLOSEST_STREET_RE, _ALARM_LOCATION_FIELD_RE, _LAST_LOCATION_RE, _SET_OFF_ON_RE):
            mm = rx.search(clean_body)
            if mm:
                candidates.append(self._clean_alarm_location(mm.group("loc"), raw_model=raw_model))

        for cand in candidates:
            if cand and geo_is_known_place(cand):
                return cand
        for cand in candidates:
            if cand:
                return cand
        return None

    def _parse_alarm(self, line: str) -> dict | None:
        if not self.alarm_enabled:
            return None
        body = self._strip_speaker_meta(line)
        if not body:
            return None
        m = _ALARM_RE.search(body)
        if not m or _PANIC_RE.search(body):
            return None
        if _ALARM_CLOSE_RE.search(body) or _ALARM_PAST_RE.search(body):
            return None
        kind = "property"
        m_hi = re.search(r"\b(hold\s?-?up|robbery|duress|fire)\b", body, re.I)
        if m_hi:
            kind = re.sub(r"\s+", "", m_hi.group(1).lower()).replace("-", "")
            kind = {"holdup": "hold-up"}.get(kind, kind)
        else:
            mk = _ALARM_KIND_RE.search(body)
            if mk:
                kind = re.sub(r"\s+", "", mk.group(1).lower()).replace("-", "")
                kind = {"burglar": "burglary", "holdup": "hold-up"}.get(kind, kind)
        is_security_firm = bool(_SECURITY_FIRM_RE.search(body))
        is_vehicle = kind in _VEHICLE_KINDS or (
            bool(_VEHICLE_ALARM_RE.search(body)) and is_security_firm
        )
        model = None
        raw_model = None
        if is_vehicle:
            if not self.vehicle_alarm_enabled:
                self._scope_refusal = True
                return None
            kind = "vehicle"
            raw_model = self._extract_raw_model(body)
            model = format_vehicle_name(raw_model) if raw_model else None

        if is_vehicle or is_security_firm:
            location = self._vehicle_alarm_location(body, raw_model=raw_model)
            if not location:
                stripped = _EXPLICIT_MODEL_RE.sub(" ", body)
                fallback = self._trailing_location(stripped, min(m.end(), len(stripped))) or \
                    self._trailing_location(stripped)
                location = self._clean_alarm_location(fallback, raw_model=raw_model)
        else:
            location = self._trailing_location(body, m.end())
            if not location:
                location = self._trailing_location(body)

        callsign = None if is_security_firm else self._line_callsign(body)
        if not location and callsign and not is_vehicle:
            return None
        if not self._is_new(body):
            return None
        is_priority = kind in ("hold-up", "robbery", "duress", "fire")
        return _rev.make_event(
            _rev.EVENT_ALARM,
            "alarm",
            self.agency_id,
            alarm=kind,
            model=model,
            raw_model=raw_model,
            callsign=callsign,
            location=location,
            priority=is_priority,
            raw=body,
        ) if _rev else {
            "type": "alarm",
            "alarm": kind,
            "model": model,
            "raw_model": raw_model,
            "callsign": callsign,
            "location": location,
            "priority": is_priority,
            "raw": body,
        }

    @staticmethod
    def _compile_list(patterns, flags) -> list:
        out = []
        for p in (patterns or []):
            try:
                out.append(re.compile(p, flags))
            except Exception:
                pass
        return out

    @staticmethod
    def _mdc_target(match) -> str:
        try:
            gd = match.groupdict()
            if gd.get("target"):
                return gd["target"]
        except Exception:
            pass
        try:
            if match.groups():
                return match.group(1) or ""
        except Exception:
            pass
        return ""

    @staticmethod
    def _looks_like_plate(token: str) -> bool:
        clean = re.sub(r"[^A-Za-z0-9]", "", token or "")
        if not (2 <= len(clean) <= 8):
            return False
        return any(c.isalpha() for c in clean) and any(c.isdigit() for c in clean)

    def _scan_plate(self, body: str, callsign: str | None) -> str:
        cs_key = re.sub(r"[^A-Za-z0-9]", "", (callsign or "")).upper()
        cleaned = re.sub(r"(?i)\b(?:10[ -]?\d{1,2}[A-Za-z]?|code[ -]?\d{1,2}[A-Za-z]?)\b", " ", body or "")
        token_re = r"[A-Za-z]{1,4}[ -]?\d{1,4}|\d{1,4}[ -]?[A-Za-z]{1,4}|[A-Za-z0-9]{4,8}"

        def _find(space: str) -> str:
            best = ""
            for tok in re.findall(token_re, space or ""):
                key = re.sub(r"[^A-Za-z0-9]", "", tok).upper()
                if not self._looks_like_plate(tok):
                    continue
                if cs_key and key == cs_key:
                    continue
                best = tok
            return best

        kw = re.search(r"(?i)\b(?:plate|tag|registration|reg)\b", cleaned)
        after = cleaned[kw.end():] if kw else ""
        return _find(after) or _find(cleaned)

    @staticmethod
    def _strip_rp_spelling(name: str) -> str:
        if not name:
            return name
        s = re.sub(r"(?i)\b(?:[a-z]-){2,}[a-z]\b", " ", name)
        s = re.sub(r"[.,;:]+", " ", s)
        tokens = [t for t in s.split() if len(re.sub(r"[^A-Za-z]", "", t)) > 1]
        return " ".join(tokens).strip()

    def _parse_mdc(self, line: str) -> dict | None:
        if not self.mdc_enabled:
            return None
        if not (self.mdc_name_res or self.mdc_plate_res):
            return None
        body = self._prep_body(line)
        if not body:
            return None
        m = _CALLSIGN_RE.match(body)
        callsign = m.group(1).strip() if m else None
        if not callsign:
            m2 = _ANY_CALLSIGN_RE.search(body)
            callsign = m2.group(1).strip() if m2 else None
        if not self._scope_allows(self.mdc_scope, callsign):
            return None
        if re.search(r"(?i)\b(?:10[ -]?28|10[ -]?29|code ?10|dmv)\b", body) and re.search(r"(?i)\b(?:license )?(?:plate|tag|registration|reg)\b", body):
            cand_p = self._scan_plate(body, callsign)
            if self._looks_like_plate(cand_p):
                target = re.sub(r"[^A-Za-z0-9]", "", cand_p).upper()
                if not self._is_new(body):
                    return None
                return _rev.make_event(
                    _rev.EVENT_MDC_LOOKUP, "mdc", self.agency_id,
                    lookup="plate", target=target, callsign=callsign, raw=body,
                ) if _rev else {"type": "mdc", "lookup": "plate", "target": target,
                        "callsign": callsign, "raw": body}
        for rx in self.mdc_plate_res:
            mm = rx.search(body)
            if not mm:
                continue
            raw_target = self._mdc_target(mm).strip(" .,-")
            candidate = raw_target if self._looks_like_plate(raw_target) else self._scan_plate(body, callsign)
            if not self._looks_like_plate(candidate):
                continue
            target = re.sub(r"[^A-Za-z0-9]", "", candidate).upper()
            if not self._is_new(body):
                return None
            return _rev.make_event(
                _rev.EVENT_MDC_LOOKUP, "mdc", self.agency_id,
                lookup="plate", target=target, callsign=callsign, raw=body,
            ) if _rev else {"type": "mdc", "lookup": "plate", "target": target,
                    "callsign": callsign, "raw": body}
        for rx in self.mdc_name_res:
            mm = rx.search(body)
            if not mm:
                continue
            target = re.sub(r"\s+", " ", self._mdc_target(mm)).strip(" .,-")
            target = self._strip_rp_spelling(target)
            if re.match(r"(?i)^(?:plate|tag|registration|reg|license|dmv|vehicle)\b", target):
                continue
            if len(re.sub(r"[^A-Za-z]", "", target)) < 3:
                continue
            target = " ".join(w.capitalize() for w in target.split())
            if not self._is_new(body):
                return None
            return _rev.make_event(
                _rev.EVENT_MDC_LOOKUP, "mdc", self.agency_id,
                lookup="name", target=target, callsign=callsign, raw=body,
            ) if _rev else {"type": "mdc", "lookup": "name", "target": target,
                    "callsign": callsign, "raw": body}
        return None

    def _stabilize(self, lines: list[str]) -> list[str]:
        if self.stability_frames <= 1:
            return lines
        counts: dict = {}
        out: list[str] = []
        for line in lines:
            key = self._normalize(line)
            if not key:
                out.append(line)
                continue
            seen = self._frame_counts.get(key, 0) + 1
            counts[key] = max(seen, counts.get(key, 0))
            if seen >= self.stability_frames:
                out.append(line)
        self._frame_counts = counts
        return out

    @staticmethod
    def _merge_wrapped_alarms(lines: list[str]) -> list[str]:
        merged: list[str] = []
        for raw in lines:
            ln = str(raw or "")
            if (
                merged
                and _ALARM_CONT_LINE_RE.match(ln)
                and (_SECURITY_FIRM_RE.search(merged[-1]) or _ALARM_RE.search(merged[-1]))
            ):
                merged[-1] = merged[-1].rstrip() + " " + ln.strip()
            else:
                merged.append(ln)
        return merged

    def _parse_unit_ack(self, line: str) -> dict | None:
        body = self._prep_body(line)
        if not body or not _UNIT_ACK_RE.search(body):
            return None
        callsign = self._line_callsign(body)
        if not callsign:
            return None
        return _rev.make_event(
            _rev.EVENT_UNIT_ACK, "unit_ack", self.agency_id, callsign=callsign, raw=body
        ) if _rev else {"type": "unit_ack", "callsign": callsign, "raw": body}

    def process(self, lines: list[str], simulate: bool = False) -> list[dict]:
        self._simulate_bypass = bool(simulate)
        self._last_skip_reason = None
        self._last_skip_bypassable = False
        try:
            lines = self._merge_wrapped_alarms(lines)
            flags: list[dict] = []
            call = self._parse_call_block(lines)
            if call is not None:
                key = call["incident"] or self._normalize(
                    (call["situation"] or "") + " " + (call["location"] or "")
                )
                if self._is_new_call(key):
                    flags.append(call)

            line_iter = lines if simulate else self._stabilize(lines)
            for line in line_iter:
                self._scope_refusal = False
                self._dedup_hit = False
                if self._is_ignored_channel(line):
                    self._last_skip_reason = f"ignored channel ({self.channel_of(line)})"
                    continue
                if self._field_label(line) is not None:
                    continue
                if any(p.search(line) for p in self.ignore):
                    self._last_skip_reason = "matched ignore pattern"
                    continue
                if not self._has_chat_structure(line) and any(p.search(line) for p in self._echo_ignore):
                    self._last_skip_reason = "matched dispatch echo suppression"
                    continue
                panic = self._parse_panic(line)
                if panic is not None:
                    flags.append(panic)
                    continue
                cad = self._parse_cad(line)
                if cad is not None:
                    flags.append(cad)
                    continue
                code6 = self._parse_code6(line)
                if code6 is not None:
                    flags.append(code6)
                    continue
                code7 = self._parse_code7(line)
                if code7 is not None:
                    flags.append(code7)
                    continue
                opg = self._parse_opg(line)
                if opg is not None:
                    flags.append(opg)
                    continue
                eow = self._parse_eow(line)
                if eow is not None:
                    flags.append(eow)
                    continue
                clear = self._parse_clear(line)
                if clear is not None:
                    flags.append(clear)
                    continue
                outs = self._parse_out_status(line)
                if outs is not None:
                    flags.append(outs)
                    continue
                resp = self._parse_responding(line)
                if resp is not None:
                    flags.append(resp)
                    continue
                chanreq = self._parse_channel_request(line)
                if chanreq is not None:
                    flags.append(chanreq)
                    continue
                alarm = self._parse_alarm(line)
                if alarm is not None:
                    flags.append(alarm)
                    continue
                mdc = self._parse_mdc(line)
                if mdc is not None:
                    flags.append(mdc)
                    continue
                if self._is_own_message(line):
                    self._last_skip_reason = "own speaker message skipped"
                    continue
                if self._scope_refusal or self._dedup_hit:
                    continue
                is_911 = any(p.search(line) for p in self.patterns)
                if not is_911:
                    radio = self._parse_radio(line)
                    if radio is not None:
                        flags.append(radio)
                    else:
                        ack = self._parse_unit_ack(line)
                        if ack is not None:
                            flags.append(ack)
                    continue
                body = self.extract_body(line)
                if len(body) < self.min_body_length:
                    continue
                if self._looks_like_garbage(body):
                    continue
                if self._looks_like_sign(body):
                    continue
                if self.require_structure and not self._has_chat_structure(line):
                    continue
                if not self._is_new(line):
                    self._last_skip_reason = "duplicate line within cooldown"
                    self._last_skip_bypassable = True
                    continue
                flags.append({"type": "chat", "body": body, "raw": body})
            return flags
        finally:
            self._simulate_bypass = False

    @classmethod
    def _strip_speaker_meta(cls, line: str, keep_speaker: bool = False) -> str:
        body = cls.extract_body(line)
        body = re.sub(r"^[\s:;>*\-|.,]+", "", body)
        prev = None
        while prev != body:
            prev = body
            body = re.sub(r"^\s*\[[^\]]*\]\s*", "", body)
            body = re.sub(r"^[\s:;>*\-|.,]+", "", body)
        if not keep_speaker:
            m = re.search(
                r"[A-Za-z][\w'.\-]*(?:\s+[A-Za-z][\w'.\-]*){0,3}"
                r"\s+says\s*(?:\[[^\]]*\]|\([^)]*\))?\s*:\s*",
                body,
            )
            if m:
                body = body[m.end():].strip()
        return body.strip()

    def _parse_radio(self, line: str) -> dict | None:
        if not self.radio_enabled:
            return None
        body = self._strip_speaker_meta(line)
        if not body:
            return None
        if len(body) < self.min_body_length:
            return None

        keyworded = bool(_RADIO_KEYWORDS.search(body))
        sense = None
        if radio_intent is not None:
            try:
                sense = radio_intent(body)
            except Exception:
                sense = None
        if sense is not None and sense.meta:
            return None
        if not keyworded and (sense is None or not sense.actionable):
            return None

        if not _URGENT_RE.search(body) and not (sense is not None and sense.actionable):
            has_real_word = bool(re.search(r"\b[A-Za-z]{3,}\b", body))
            if not (keyworded and has_real_word):
                if self._looks_like_garbage(body):
                    return None
        m2 = _CALLSIGN_RE.match(body)
        callsign = m2.group(1).strip() if m2 else None
        if not callsign:
            return None
        if not self._is_new(body):
            self._last_skip_reason = "duplicate radio traffic within cooldown"
            self._last_skip_bypassable = True
            return None

        flag = _rev.make_event(
            _rev.EVENT_RADIO, "radio", self.agency_id, body=body, callsign=callsign, raw=body
        ) if _rev else {"type": "radio", "body": body, "callsign": callsign, "raw": body}
        if sense is not None:
            flag["needs"] = sense.request
            flag["priority"] = bool(sense.priority)
            flag["location"] = sense.location
            flag["incident_label"] = sense.incident
            flag["intent"] = sense.as_dict()
        return flag

    def process_lines(self, lines: list[str]) -> list[str]:
        return [f["body"] for f in self.process(lines) if f["type"] == "chat"]
