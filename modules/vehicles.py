
from __future__ import annotations

import re
from functools import lru_cache

_STREET_WORDS = frozenset({
    "street", "st", "avenue", "ave", "boulevard", "blvd", "drive", "dr",
    "road", "rd", "lane", "ln", "way", "court", "ct", "place", "pl",
    "parkway", "pkwy", "highway", "hwy", "freeway", "fwy", "trail",
    "circus", "passage", "promenade", "vista", "incline", "pass",
    "bridge", "pier", "square", "plaza", "alley", "terrace", "route",
})

_STREET_AFTER_RE = re.compile(
    r"^\s+(?:street|st|avenue|ave|boulevard|blvd|drive|dr|road|rd|lane|ln|"
    r"way|court|ct|place|pl|parkway|pkwy|highway|hwy|freeway|fwy|trail|"
    r"circus|passage|promenade|vista|incline|pass|alley|terrace|square|plaza)\b",
    re.I,
)

SPAWN_NAMES: dict[str, str] = {
    "sentinel": "Sentinel XS",
    "sentinel2": "Sentinel",
    "sentinel3": "Sentinel Classic",
    "sentinel4": "Sentinel Classic Widebody",
    "sentinel5": "Sentinel GTS",
    "felon": "Felon",
    "felon2": "Felon GT",
    "oracle": "Oracle XS",
    "oracle2": "Oracle",
    "zion": "Zion",
    "zion2": "Zion Cabrio",
    "zion3": "Zion Classic",
    "cogcabrio": "Cognoscenti Cabrio",
    "previon": "Previon",
    "postlude": "Postlude",
    "kanjosj": "Kanjo SJ",
    "fr36": "FR36",
    "comet2": "Comet",
    "comet3": "Comet Retro Custom",
    "comet4": "Comet Safari",
    "comet5": "Comet SR",
    "comet6": "Comet S2",
    "comet7": "Comet S2 Cabrio",
    "sultan": "Sultan",
    "sultan2": "Sultan Classic",
    "sultan3": "Sultan RS Classic",
    "sultanrs": "Sultan RS",
    "elegy": "Elegy Retro Custom",
    "elegy2": "Elegy RH8",
    "jester": "Jester",
    "jester2": "Jester Racecar",
    "jester3": "Jester Classic",
    "jester4": "Jester RR",
    "jester5": "Jester RR Widebody",
    "kuruma": "Kuruma",
    "kuruma2": "Armored Kuruma",
    "schafter2": "Schafter",
    "schafter3": "Schafter V12",
    "schafter4": "Schafter LWB",
    "schafter5": "Armored Schafter V12",
    "schafter6": "Armored Schafter LWB",
    "schlagen": "Schlagen GT",
    "schwarzer": "Schwartzer",
    "coquette": "Coquette",
    "coquette2": "Coquette Classic",
    "coquette3": "Coquette BlackFin",
    "coquette4": "Coquette D10",
    "coquette5": "Coquette D1",
    "coquette6": "Coquette D5",
    "banshee": "Banshee",
    "banshee2": "Banshee 900R",
    "banshee3": "Banshee GTS",
    "buffalo": "Buffalo",
    "buffalo2": "Buffalo S",
    "buffalo3": "Sprunk Buffalo",
    "buffalo4": "Buffalo STX",
    "buffalo5": "Buffalo EVX",
    "feltzer2": "Feltzer",
    "feltzer3": "Stirling GT",
    "ninef": "9F",
    "ninef2": "9F Cabrio",
    "rapidgt": "Rapid GT",
    "rapidgt2": "Rapid GT Cabrio",
    "rapidgt3": "Rapid GT Classic",
    "massacro": "Massacro",
    "massacro2": "Massacro Racecar",
    "futo": "Futo",
    "futo2": "Futo GTX",
    "penumbra": "Penumbra",
    "penumbra2": "Penumbra FF",
    "paragon": "Paragon R",
    "paragon2": "Armored Paragon R",
    "paragon3": "Paragon S",
    "jugular": "Jugular",
    "komoda": "Komoda",
    "cypher": "Cypher",
    "vectre": "Vectre",
    "remus": "Remus",
    "euros": "Euros",
    "eurosx32": "Euros X32",
    "zr350": "ZR350",
    "calico": "Calico GTF",
    "rt3000": "RT3000",
    "growler": "Growler",
    "tailgater": "Tailgater",
    "tailgater2": "Tailgater S",
    "warrener": "Warrener",
    "warrener2": "Warrener HKR",
    "tenf": "10F",
    "tenf2": "10F Widebody",
    "omnis": "Omnis",
    "omnisegt": "Omnis e-GT",
    "corsita": "Corsita",
    "sm722": "SM722",
    "lm87": "LM87",
    "torero": "Torero",
    "torero2": "Torero XO",
    "panthere": "Panthere",
    "r300": "300R",
    "virtue": "Virtue",
    "entityxf": "Entity XF",
    "entity2": "Entity XXR",
    "entity3": "Entity MT",
    "cheetah": "Cheetah",
    "cheetah2": "Cheetah Classic",
    "infernus": "Infernus",
    "infernus2": "Infernus Classic",
    "turismor": "Turismo R",
    "turismo2": "Turismo Classic",
    "turismo3": "Turismo Omaggio",
    "italigto": "Itali GTO",
    "italigtb": "Itali GTB",
    "italigtb2": "Itali GTB Custom",
    "italirsx": "Itali RSX",
    "stingertt": "Itali GTO Stinger TT",
    "coureur": "La Coureuse",
    "niobe": "Niobe",
    "envisage": "Envisage",
    "pipistrello": "Pipistrello",
    "vorschlaghammer": "Vorschlaghammer",
    "champion": "Champion",
    "ignus": "Ignus",
    "zeno": "Zeno",
    "nero": "Nero",
    "nero2": "Nero Custom",
    "pfister811": "811",
    "xa21": "XA-21",
    "s80": "S80RR",
    "t20": "T20",
    "x80": "X80 Proto",
    "prototipo": "X80 Proto",
    "fmj": "FMJ",
    "gp1": "GP1",
    "le7b": "RE-7B",
    "sheava": "ETR1",
    "tyrus": "Tyrus",
    "deveste": "Deveste Eight",
    "emerus": "Emerus",
    "krieger": "Krieger",
    "thrax": "Thrax",
    "zorrusso": "Zorrusso",
    "furia": "Furia",
    "tigon": "Tigon",
    "tezeract": "Tezeract",
    "taipan": "Taipan",
    "tyrant": "Tyrant",
    "vagner": "Vagner",
    "visione": "Visione",
    "cyclone": "Cyclone",
    "cyclone2": "Cyclone II",
    "autarch": "Autarch",
    "sc1": "SC1",
    "raiden": "Raiden",
    "neon": "Neon",
    "voltic": "Voltic",
    "zentorno": "Zentorno",
    "osiris": "Osiris",
    "reaper": "Reaper",
    "tempesta": "Tempesta",
    "vacca": "Vacca",
    "adder": "Adder",
    "bullet": "Bullet",
    "dominator": "Dominator",
    "dominator2": "Pisswasser Dominator",
    "dominator3": "Dominator GTX",
    "dominator4": "Apocalypse Dominator",
    "dominator7": "Dominator ASP",
    "dominator8": "Dominator GTT",
    "dominator9": "Dominator GT",
    "dominator10": "Dominator FX",
    "gauntlet": "Gauntlet",
    "gauntlet2": "Redwood Gauntlet",
    "gauntlet3": "Gauntlet Classic",
    "gauntlet4": "Gauntlet Hellfire",
    "gauntlet5": "Gauntlet Classic Custom",
    "gauntlet6": "Hotring Hellfire",
    "vigero": "Vigero",
    "vigero2": "Vigero ZX",
    "vigero3": "Vigero ZX Convertible",
    "ruiner": "Ruiner",
    "ruiner2": "Ruiner 2000",
    "ruiner4": "Ruiner ZZ-8",
    "impaler": "Impaler",
    "impaler5": "Impaler SZ",
    "impaler6": "Impaler LX",
    "sabregt": "Sabre Turbo",
    "sabregt2": "Sabre Turbo Custom",
    "buccaneer": "Buccaneer",
    "buccaneer2": "Buccaneer Custom",
    "chino": "Chino",
    "chino2": "Chino Custom",
    "faction": "Faction",
    "faction2": "Faction Custom",
    "faction3": "Faction Donk",
    "voodoo": "Voodoo Custom",
    "voodoo2": "Voodoo",
    "dukes": "Dukes",
    "dukes2": "Duke O'Death",
    "dukes3": "Beater Dukes",
    "tampa": "Tampa",
    "tampa2": "Drift Tampa",
    "tampa3": "Weaponized Tampa",
    "tulip": "Tulip",
    "tulip2": "Tulip M-100",
    "tahoma": "Tahoma Coupe",
    "broadway": "Broadway",
    "eudora": "Eudora",
    "greenwood": "Greenwood",
    "brigham": "Brigham",
    "clique": "Clique",
    "clique2": "Clique Wagon",
    "yosemite": "Yosemite",
    "yosemite2": "Drift Yosemite",
    "yosemite3": "Yosemite Rancher",
    "yosemite1500": "Yosemite 1500",
    "weevil": "Weevil",
    "weevil2": "Weevil Custom",
    "peyote": "Peyote",
    "peyote2": "Peyote Gasser",
    "peyote3": "Peyote Custom",
    "virgo": "Virgo",
    "virgo2": "Virgo Classic Custom",
    "virgo3": "Virgo Classic",
    "stalion": "Stallion",
    "stalion2": "Burger Shot Stallion",
    "ellie": "Ellie",
    "deviant": "Deviant",
    "vamos": "Vamos",
    "hermes": "Hermes",
    "hustler": "Hustler",
    "nightshade": "Nightshade",
    "phoenix": "Phoenix",
    "picador": "Picador",
    "blade": "Blade",
    "slamvan": "Slamvan",
    "slamvan2": "Lost Slamvan",
    "slamvan3": "Slamvan Custom",
    "moonbeam": "Moonbeam",
    "moonbeam2": "Moonbeam Custom",
    "manana": "Manana",
    "manana2": "Manana Custom",
    "tornado": "Tornado",
    "tornado2": "Tornado Convertible",
    "tornado5": "Tornado Custom",
    "asea": "Asea",
    "asterope": "Asterope",
    "asterope2": "Asterope GZ",
    "cognoscenti": "Cognoscenti",
    "cognoscenti2": "Armored Cognoscenti",
    "cog55": "Cognoscenti 55",
    "cog552": "Armored Cognoscenti 55",
    "cinquemila": "Cinquemila",
    "deity": "Deity",
    "rhinehart": "Rhinehart",
    "emperor": "Emperor",
    "emperor2": "Emperor",
    "fugitive": "Fugitive",
    "glendale": "Glendale",
    "glendale2": "Glendale Custom",
    "ingot": "Ingot",
    "intruder": "Intruder",
    "premier": "Premier",
    "primo": "Primo",
    "primo2": "Primo Custom",
    "regina": "Regina",
    "romero": "Romero Hearse",
    "stanier": "Stanier",
    "stratum": "Stratum",
    "stretch": "Stretch",
    "superd": "Super Diamond",
    "surge": "Surge",
    "washington": "Washington",
    "blista": "Blista",
    "blista2": "Blista Compact",
    "blista3": "Go Go Monkey Blista",
    "brioso": "Brioso R/A",
    "brioso2": "Brioso 300",
    "brioso3": "Brioso 300 Widebody",
    "dilettante": "Dilettante",
    "issi2": "Issi",
    "issi3": "Issi Classic",
    "issi7": "Issi Sport",
    "issi8": "Issi Rally",
    "kanjo": "Blista Kanjo",
    "panto": "Panto",
    "prairie": "Prairie",
    "rhapsody": "Rhapsody",
    "club": "Club",
    "asbo": "Asbo",
    "vivanite": "Vivanite",
    "boor": "Boor",
    "baller": "Baller",
    "baller2": "Baller",
    "baller3": "Baller LE",
    "baller4": "Baller LE LWB",
    "baller5": "Armored Baller LE",
    "baller6": "Armored Baller LE LWB",
    "baller7": "Baller ST",
    "baller8": "Baller ST-D",
    "cavalcade": "Cavalcade",
    "cavalcade2": "Cavalcade",
    "cavalcade3": "Cavalcade XL",
    "dubsta": "Dubsta",
    "dubsta2": "Dubsta",
    "dubsta3": "Dubsta 6x6",
    "granger": "Granger",
    "granger2": "Granger 3600LX",
    "patriot": "Patriot",
    "patriot2": "Patriot Stretch",
    "patriot3": "Patriot Mil-Spec",
    "jubilee": "Jubilee",
    "astron": "Astron",
    "iwagen": "I-Wagen",
    "rebla": "Rebla GTS",
    "novak": "Novak",
    "toros": "Toros",
    "aleutian": "Aleutian",
    "dorado": "Dorado",
    "castigator": "Castigator",
    "terminus": "Terminus",
    "monstrociti": "MonstroCiti",
    "bjxl": "BeeJay XL",
    "contender": "Contender",
    "fq2": "FQ 2",
    "gresley": "Gresley",
    "habanero": "Habanero",
    "huntley": "Huntley S",
    "landstalker": "Landstalker",
    "landstalker2": "Landstalker XL",
    "mesa": "Mesa",
    "mesa3": "Merryweather Mesa",
    "radi": "Radius",
    "rocoto": "Rocoto",
    "seminole": "Seminole",
    "seminole2": "Seminole Frontier",
    "serrano": "Serrano",
    "xls": "XLS",
    "xls2": "Armored XLS",
    "squaddie": "Squaddie",
    "bison": "Bison",
    "bobcatxl": "Bobcat XL",
    "burrito": "Burrito",
    "burrito3": "Burrito",
    "gburrito": "Gang Burrito",
    "gburrito2": "Gang Burrito",
    "camper": "Camper",
    "journey": "Journey",
    "journey2": "Journey II",
    "minivan": "Minivan",
    "minivan2": "Minivan Custom",
    "paradise": "Paradise",
    "pony": "Pony",
    "rumpo": "Rumpo",
    "rumpo3": "Rumpo Custom",
    "speedo": "Speedo",
    "speedo4": "Speedo Custom",
    "surfer": "Surfer",
    "surfer3": "Surfer Custom",
    "youga": "Youga",
    "youga2": "Youga Classic",
    "youga3": "Youga Classic 4x4",
    "youga4": "Youga Custom",
    "boxville": "Boxville",
    "akuma": "Akuma",
    "avarus": "Avarus",
    "bagger": "Bagger",
    "bati": "Bati 801",
    "bati2": "Bati 801RR",
    "bf400": "BF400",
    "carbonrs": "Carbon RS",
    "chimera": "Chimera",
    "cliffhanger": "Cliffhanger",
    "daemon": "Daemon",
    "daemon2": "Daemon Custom",
    "defiler": "Defiler",
    "diablous": "Diabolus",
    "diablous2": "Diabolus Custom",
    "double": "Double-T",
    "enduro": "Enduro",
    "esskey": "Esskey",
    "faggio": "Faggio Sport",
    "faggio2": "Faggio",
    "faggio3": "Faggio Mod",
    "fcr": "FCR 1000",
    "fcr2": "FCR 1000 Custom",
    "gargoyle": "Gargoyle",
    "hakuchou": "Hakuchou",
    "hakuchou2": "Hakuchou Drag",
    "hexer": "Hexer",
    "innovation": "Innovation",
    "lectro": "Lectro",
    "manchez": "Manchez",
    "manchez2": "Manchez Scout",
    "manchez3": "Manchez Scout C",
    "nemesis": "Nemesis",
    "nightblade": "Nightblade",
    "oppressor": "Oppressor",
    "oppressor2": "Oppressor Mk II",
    "pcj": "PCJ 600",
    "powersurge": "Powersurge",
    "ratbike": "Rat Bike",
    "reever": "Reever",
    "ruffian": "Ruffian",
    "sanchez": "Sanchez",
    "sanchez2": "Sanchez",
    "sanctus": "Sanctus",
    "shinobi": "Shinobi",
    "shotaro": "Shotaro",
    "sovereign": "Sovereign",
    "stryder": "Stryder",
    "tavros": "Tavros",
    "thrust": "Thrust",
    "vader": "Vader",
    "vindicator": "Vindicator",
    "vortex": "Vortex",
    "wolfsbane": "Wolfsbane",
    "zombiea": "Zombie Bobber",
    "zombieb": "Zombie Chopper",
    "bifta": "Bifta",
    "blazer": "Blazer",
    "bodhi2": "Bodhi",
    "brawler": "Brawler",
    "caracara2": "Caracara 4x4",
    "draugur": "Draugur",
    "dune": "Dune Buggy",
    "everon": "Everon",
    "everon2": "Hotring Everon",
    "freecrawler": "Freecrawler",
    "hellion": "Hellion",
    "injection": "Injection",
    "kalahari": "Kalahari",
    "kamacho": "Kamacho",
    "l35": "Walton L35",
    "waltonl35": "Walton L35",
    "outlaw": "Outlaw",
    "rancherxl": "Rancher XL",
    "ratel": "Ratel",
    "rebel": "Rusty Rebel",
    "rebel2": "Rebel",
    "riata": "Riata",
    "sandking": "Sandking XL",
    "sandking2": "Sandking SWB",
    "trophytruck": "Trophy Truck",
    "trophytruck2": "Desert Raid",
    "vagrant": "Vagrant",
    "verus": "Verus",
    "winky": "Winky",
    "sadler": "Sadler",
    "benson": "Benson",
    "biff": "Biff",
    "hauler": "Hauler",
    "mule": "Mule",
    "mule4": "Mule Custom",
    "packer": "Packer",
    "phantom": "Phantom",
    "pounder": "Pounder",
    "stockade": "Stockade",
    "flatbed": "Flatbed",
    "towtruck": "Tow Truck",
    "towtruck2": "Tow Truck",
    "casco": "Casco",
    "cheburek": "Cheburek",
    "fagaloa": "Fagaloa",
    "jb700": "JB 700",
    "jb7002": "JB 700W",
    "mamba": "Mamba",
    "michelli": "Michelli GT",
    "monroe": "Monroe",
    "pigalle": "Pigalle",
    "retinue": "Retinue",
    "retinue2": "Retinue Mk II",
    "btype": "Roosevelt",
    "btype3": "Roosevelt Valor",
    "savestra": "Savestra",
    "stinger": "Stinger",
    "stingergt": "Stinger GT",
    "swinger": "Swinger",
    "viseris": "Viseris",
    "z190": "190z",
    "ztype": "Z-Type",
    "deluxo": "Deluxo",
    "gt500": "GT500",
    "nebula": "Nebula Turbo",
    "dynasty": "Dynasty",
    "police": "Police Cruiser",
    "police2": "Police Buffalo",
    "police3": "Police Interceptor",
    "police4": "Unmarked Cruiser",
    "policeb": "Police Bike",
    "sheriff": "Sheriff Cruiser",
    "sheriff2": "Sheriff SUV",
    "fbi": "FIB Buffalo",
    "fbi2": "FIB Granger",
    "pranger": "Park Ranger",
    "ambulance": "Ambulance",
    "firetruk": "Fire Truck",
    "taxi": "Taxi",
    "bus": "Bus",
    "coach": "Dashound",
}

MODELS = tuple(dict.fromkeys((
    "Adder", "Autarch", "Banshee", "Bullet", "Cheetah", "Comet", "Coquette",
    "Cyclone", "Deveste", "Deveste Eight", "Diablous", "Diabolus", "Elegy", "Emerus",
    "Entity XF", "Entity XXR", "Entity MT", "ETR1", "Feltzer", "Furia", "FMJ", "GP1",
    "Infernus", "Ithaca", "Itali GTB", "Itali GTO", "Jester", "Krieger", "Nero", "Ninef",
    "Osiris", "Penetrator", "Pfister", "Reaper", "Sultan", "Tempesta",
    "Thrax", "Tigon", "Turismo", "Tyrant", "Tyrus", "Vacca", "Vagner",
    "Visione", "Voltic", "Zentorno", "Zorrusso", "T20", "X80 Proto",
    "Neon", "Raiden", "Sentinel", "Schafter", "Massacro", "Alpha",
    "Carbonizzare", "Rapid GT", "Surano", "Verlierer", "Omnis", "Tampa",
    "Drift Tampa", "Jugular", "Paragon", "Locust", "Neo", "Komoda",
    "Vectre", "Sultan RS", "Kanjo", "Zion", "Growler", "Itali RSX",
    "Kuruma", "Schlagen", "Schwartzer", "Buffalo", "Cypher", "Remus",
    "Euros", "ZR350", "Calico", "RT3000", "Previon", "10F", "Corsita",
    "SM722", "Panthere", "Virtue", "Niobe", "Envisage", "Pipistrello",
    "Vorschlaghammer", "Champion", "Ignus", "Zeno", "Futo", "Penumbra",
    "Blade", "Buccaneer", "Chino", "Clique", "Coquette BlackFin", "Deviant",
    "Dominator", "Dukes", "Ellie", "Faction", "Gauntlet", "Hermes",
    "Hotknife", "Impaler", "Imperator", "Lurcher", "Manana", "Moonbeam",
    "Nightshade", "Peyote", "Phoenix", "Picador", "Ratloader", "Ruiner",
    "Sabre Turbo", "Slamvan", "Stallion", "Tulip", "Vamos",
    "Vigero", "Virgo", "Voodoo", "Yosemite", "Weevil", "Broadway",
    "Tahoma", "Eudora", "Greenwood", "Brigham", "Hustler",
    "Asea", "Asterope", "Cognoscenti", "Emperor", "Fugitive", "Glendale",
    "Ingot", "Intruder", "Premier", "Primo", "Regina", "Romero", "Stanier",
    "Stratum", "Stretch", "Superd", "Surge", "Tailgater", "Warrener",
    "Washington", "Blista", "Brioso", "Dilettante", "Issi", "Panto",
    "Prairie", "Rhapsody", "Club", "Kanjo SJ", "Vivanite", "Cinquemila",
    "Deity", "Rhinehart", "Postlude", "Boor", "Asbo",
    "Baller", "BeeJay XL", "Cavalcade", "Contender", "Dubsta", "FQ2",
    "Granger", "Gresley", "Habanero", "Huntley S", "Landstalker", "Mesa",
    "Patriot", "Radius", "Rocoto", "Seminole", "Serrano", "Toros",
    "XLS", "Bison", "Bobcat XL", "Burrito", "Camper", "Journey", "Minivan",
    "Paradise", "Pony", "Rumpo", "Speedo", "Surfer", "Youga", "Boxville",
    "Gang Burrito", "Novak", "Astron", "Jubilee", "Iwagen", "Rebla",
    "Aleutian", "Dorado", "Castigator", "Terminus", "MonstroCiti", "Squaddie",
    "Akuma", "Avarus", "Bagger", "Bati 801", "BF400", "Carbon RS",
    "Chimera", "Cliffhanger", "Daemon", "Defiler", "Deathbike", "Double T",
    "Enduro", "Esskey", "Faggio", "FCR 1000", "Gargoyle", "Hakuchou",
    "Hexer", "Innovation", "Lectro", "Manchez", "Nemesis", "Nightblade",
    "Oppressor", "PCJ 600", "Ratbike", "Rampant Rocket", "Ruffian",
    "Sanchez", "Sanctus", "Shotaro", "Sovereign", "Stryder", "Thrust",
    "Vader", "Vindicator", "Vortex", "Wolfsbane", "Zombie", "Tavros",
    "Reever", "Western", "Powersurge", "Shinobi",
    "Bifta", "Blazer", "Bodhi", "Brawler", "Dune Buggy", "Everon",
    "Freecrawler", "Injection", "Kalahari", "Kamacho", "Marshall",
    "Monster", "Outlaw", "Rancher XL", "Rebel", "Riata", "Sandking",
    "Trophy Truck", "Vagrant", "Verus", "Winky", "Zhaba", "Caracara",
    "Draugur", "Hellion", "Ratel", "Walton L35",
    "Bulldozer", "Cutter", "Dump", "Flatbed", "Guardian", "Handler",
    "Mixer", "Rubble", "Tipper", "Dock Handler", "Forklift",
    "Airtug", "Caddy", "Docktug", "Lawn Mower", "Ripley", "Sadler",
    "Scrap Truck", "Towtruck", "Tractor", "Trashmaster", "Utility Truck",
    "Benson", "Biff", "Hauler", "Mule", "Packer", "Phantom", "Pounder",
    "Stockade", "Terrorbyte", "Titan", "Yankee",
    "Cogncabrio", "Exemplar", "F620", "Felon", "Jackal", "Oracle",
    "Sentinel XS", "Windsor", "Zion Cabrio", "Casco", "Cheburek",
    "Coquette Classic", "Fagaloa", "JB 700", "Mamba", "Michelli GT",
    "Monroe", "Pigalle", "Retinue", "Roosevelt", "Savestra", "Stinger",
    "Swinger", "Torero", "Tornado", "Viseris", "Z190", "Zion Classic",
    "Peyote Gasser", "Deluxo", "Stirling GT", "GT500", "Nebula", "Dynasty",
    "Ambulance", "Fire Truck", "Police Cruiser", "Police Buffalo",
    "Police Interceptor", "Police Bike", "Riot", "Sheriff Cruiser",
    "Sheriff SUV", "Park Ranger", "Unmarked Cruiser", "Taxi", "Bus",
    "Coach", "Dashound", "Rental Shuttle", "Tour Bus", "Trailer",
) + tuple(SPAWN_NAMES.values())))

_MODEL_QUALIFIERS = {
    "gtb", "gts", "rs", "rsx", "xs", "xl", "sj", "gt", "turbo", "custom",
    "classic", "cabrio", "convertible", "coupe", "sedan", "wagon", "st",
    "stx", "gtx", "gtf", "rr", "zx", "evx", "widebody", "armored",
}

_UPPER_TOKENS = {
    "gt", "gts", "gtb", "gto", "gtx", "gtf", "gtt", "rs", "rsx", "xs", "xl",
    "sj", "st", "stx", "rr", "zx", "lx", "sz", "fx", "sr", "evx", "lwb",
    "swb", "suv", "rh8", "s2", "d1", "d5", "d10", "tt", "mt", "xo", "gz",
    "asp", "hkr", "etr1", "fmj", "gp1", "bf400", "pcj", "fcr", "zr350",
    "rt3000", "sm722", "lm87", "fr36", "gt500", "jb", "sc1", "xa", "t20",
    "x80", "fib", "ii", "mk",
}


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())


def _strip_variant_digits(key: str) -> str:
    return re.sub(r"\d+$", "", key)


_MODEL_KEYS = frozenset(
    {_norm(m) for m in MODELS if _norm(m)} | set(SPAWN_NAMES.keys())
)
_MODEL_STEMS = frozenset(
    _strip_variant_digits(k)
    for k in _MODEL_KEYS
    if len(_strip_variant_digits(k)) >= 4
)
_MODEL_TOKENS = frozenset(
    tok
    for m in MODELS
    for tok in re.split(r"[^A-Za-z0-9]+", m.lower())
    if len(tok) >= 4 and tok not in _MODEL_QUALIFIERS and tok not in _STREET_WORDS
)
_CANONICAL_BY_KEY: dict[str, str] = {}
for _m in MODELS:
    _k = _norm(_m)
    if _k and _k not in _CANONICAL_BY_KEY:
        _CANONICAL_BY_KEY[_k] = _m


@lru_cache(maxsize=2048)
def format_vehicle_name(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = re.sub(r"\s+", " ", str(raw)).strip(" ,.;:-_")
    if not cleaned:
        return None

    key = _norm(cleaned)
    if key in SPAWN_NAMES:
        return SPAWN_NAMES[key]
    if key in _CANONICAL_BY_KEY:
        return _CANONICAL_BY_KEY[key]

    if " " not in cleaned:
        stem = _strip_variant_digits(key)
        if stem and len(stem) >= 4:
            if stem in SPAWN_NAMES:
                return SPAWN_NAMES[stem]
            if stem in _CANONICAL_BY_KEY:
                return _CANONICAL_BY_KEY[stem]

    words = cleaned.split()
    out: list[str] = []
    for w in words:
        wk = _norm(w)
        if wk in SPAWN_NAMES:
            out.append(SPAWN_NAMES[wk])
        elif wk in _CANONICAL_BY_KEY:
            out.append(_CANONICAL_BY_KEY[wk])
        elif wk in _UPPER_TOKENS:
            out.append(w.upper())
        else:
            stem = _strip_variant_digits(wk)
            if stem and len(stem) >= 4 and (stem in _CANONICAL_BY_KEY or stem in SPAWN_NAMES):
                out.append(SPAWN_NAMES.get(stem) or _CANONICAL_BY_KEY[stem])
            elif w.islower() and any(c.isdigit() for c in w) and re.fullmatch(r"[a-z]+[0-9]+", w):
                out.append(re.sub(r"\d+$", "", w).capitalize())
            else:
                out.append(w)
    return " ".join(out)


@lru_cache(maxsize=2048)
def is_vehicle_model(text: str | None) -> bool:
    if not text:
        return False
    tokens = [t for t in re.split(r"[^A-Za-z0-9]+", str(text).lower()) if t]
    if not tokens:
        return False
    if _STREET_WORDS & set(tokens):
        return False
    key = _norm(text)
    if not key:
        return False
    if key in _MODEL_KEYS:
        return True
    stem = _strip_variant_digits(key)
    if stem and len(stem) >= 4 and stem in _MODEL_STEMS:
        return True
    for t in tokens:
        if t in _MODEL_TOKENS or t in SPAWN_NAMES:
            return True
        ts = _strip_variant_digits(t)
        if ts and len(ts) >= 4 and ts in _MODEL_STEMS:
            return True
    return False


@lru_cache(maxsize=2048)
def find_model(text: str | None) -> str | None:
    if not text:
        return None
    raw = str(text)
    low = raw.lower()

    for tok_m in re.finditer(r"\b([a-z][a-z0-9]{2,20})\b", low):
        tok = tok_m.group(1)
        if _STREET_AFTER_RE.match(raw[tok_m.end():]):
            continue
        if tok in SPAWN_NAMES:
            if any(c.isdigit() for c in tok) or tok in _MODEL_KEYS:
                return SPAWN_NAMES[tok]
        stem = _strip_variant_digits(tok)
        if stem != tok and len(stem) >= 4 and stem in _MODEL_STEMS:
            return format_vehicle_name(tok)

    best = None
    for model in MODELS:
        ml = model.lower()
        for m in re.finditer(r"\b" + re.escape(ml) + r"\b", low):
            if _STREET_AFTER_RE.match(raw[m.end():]):
                continue
            if best is None or len(model) > len(best):
                best = model
            break
    return best


__all__ = ["MODELS", "SPAWN_NAMES", "format_vehicle_name", "is_vehicle_model", "find_model"]
