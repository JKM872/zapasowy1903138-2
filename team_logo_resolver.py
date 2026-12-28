"""
Team logo / player photo resolver (design K7+) with a committed media cache.

Usage:
    from team_logo_resolver import resolve_media, get_logo_url, media_for_page

    resolve_media("Arsenal", "football")      # -> {url, source, license, author, attributionUrl} or None
    get_logo_url("Arsenal", "football")       # -> "https://r2.thesportsdb.com/..." or None (wrapper)
    media_for_page(matches)                   # API: cache only + optional live lookups

Cache filler (GitHub Actions `media_cache.yml`, 06:30 / 14:30 UTC):
    python team_logo_resolver.py --fill [--days 2026-10-27,2026-10-28] [--budget-sec 300]

Sources, in order (free only):
  teams   -> cache -> TheSportsDB v1 key 123 -> ESPN (only MEDIA_ALLOW_ESPN=1)
             -> Wikidata P154 / P41 (Commons-hosted free file)
             -> LiveSport participantsData (during batch fill, from matchUrl)
  players -> cache -> Wikidata P18 (Commons file with license + author, boosted
             with full names parsed from LiveSport matchUrl)
             -> TheSportsDB player (tennis, using full name from matchUrl)
             -> LiveSport participantsData (during batch fill, from matchUrl)
  doubles -> none
SofaScore images are never used. Every URL passes the https host allowlist.

Cache ``outputs/media_cache.json``: ``sport|kind|folded`` -> ``{url, source, license,
author, attributionUrl, ts}``; hits are refreshed after 30 days, misses after 7 days
and rate-limited (429) misses after 1 hour. The file is written only by the filler,
never at request time (live lookups during a request stay in memory).
"""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from tools.team_names import fold, player_alternative  # noqa: E402

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
_SPORTSDB_BASE = "https://www.thesportsdb.com/api/v1/json"
# Key "3" was retired (HTTP 403); "123" is TheSportsDB's current free key.
_API_KEY = os.environ.get("THESPORTSDB_API_KEY") or "123"
_CACHE_FILE = _ROOT / "outputs" / "media_cache.json"
_LEGACY_CACHE_FILE = _ROOT / "team_logos_cache.json"   # read once by the filler (migration)
_CACHE_TTL = 30 * 24 * 3600      # hits: 30 days
_NEGATIVE_TTL = 7 * 24 * 3600    # misses / errors: 7 days
_RATE_LIMIT_TTL = 3600           # 429: 1 hour
_REQUEST_TIMEOUT = 6             # seconds
_USER_AGENT = "PicklyMedia/1.0 (https://github.com/JKM872/zapasowy1903138-2)"
_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)
_WIKIDATA_API = "https://www.wikidata.org/w/api.php"
_COMMONS_API = "https://commons.wikimedia.org/w/api.php"
LIVE_LOOKUPS_PER_REQUEST = int(os.environ.get('MEDIA_LIVE_LOOKUPS', '0') or 0)

# Hosts a served image may come from. Anything else (SofaScore CDN included) is dropped.
_ALLOWED_HOSTS = frozenset({
    "r2.thesportsdb.com", "www.thesportsdb.com",
    "upload.wikimedia.org", "thumb.wikimedia.org",
    "static.flashscore.com",
    "assets.nhle.com",
})
_ESPN_HOSTS = frozenset({"a.espncdn.com"})

# Seconds between requests per source; enforced only while filling (filler sets it).
_MIN_INTERVAL = {"thesportsdb": 2.4, "wikidata": 1.0, "espn": 1.0, "livesport": 0.35}
_throttle = False
_last_call: Dict[str, float] = {}

PLAYER_SPORTS = frozenset({"tennis", "table_tennis"})
_INDIVIDUAL_SPORTS = {"tennis", "table_tennis", "table-tennis", "darts", "snooker"}

_TSDB_SPORT = {
    "football": "Soccer", "basketball": "Basketball", "hockey": "Ice Hockey",
    "volleyball": "Volleyball", "handball": "Handball", "baseball": "Baseball",
    "rugby": "Rugby", "tennis": "Tennis",
}
# Wikidata items: sport (P641) for clubs, occupation (P106) for players.
_WD_SPORT = {
    "football": "Q2736", "basketball": "Q5372", "hockey": "Q41466",
    "volleyball": "Q1734", "handball": "Q8418", "baseball": "Q5369", "rugby": "Q5849",
}
_WD_OCCUPATION = {"tennis": "Q10833314", "table_tennis": "Q13382519"}

# ESPN (opt-in only): our (sport, league) -> ESPN site API league path.
_ESPN_LEAGUES = {
    ("hockey", "nhl"): "hockey/nhl",
    ("basketball", "nba"): "basketball/nba",
    ("basketball", "wnba"): "basketball/wnba",
    ("basketball", "ncaa"): "basketball/mens-college-basketball",
    ("basketball", "ncaa women"): "basketball/womens-college-basketball",
    ("baseball", "mlb"): "baseball/mlb",
    ("football", "premier league"): "soccer/eng.1",
    ("football", "championship"): "soccer/eng.2",
    ("football", "laliga"): "soccer/esp.1",
    ("football", "bundesliga"): "soccer/ger.1",
    ("football", "serie a"): "soccer/ita.1",
    ("football", "ligue 1"): "soccer/fra.1",
    ("football", "eredivisie"): "soccer/ned.1",
    ("football", "primeira liga"): "soccer/por.1",
    ("football", "super lig"): "soccer/tur.1",
    ("football", "super league"): "soccer/gre.1",
    ("football", "mls"): "soccer/usa.1",
}


class _RateLimited(Exception):
    """HTTP 429 from a source."""


def _sport_key(sport: Optional[str]) -> str:
    s = (sport or "").strip().lower().replace("-", "_").replace(" ", "_")
    return s or "any"


def _kind_for(sport: Optional[str]) -> str:
    return "photo" if _sport_key(sport) in PLAYER_SPORTS else "logo"


def espn_allowed() -> bool:
    return os.environ.get("MEDIA_ALLOW_ESPN", "").strip() == "1"


def allowed_media_url(url: Any) -> bool:
    """https + allowlisted host. SofaScore never; ESPN only when MEDIA_ALLOW_ESPN=1."""
    if not isinstance(url, str) or not url:
        return False
    try:
        parts = urllib.parse.urlparse(url)
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or not host or "sofascore" in host:
        return False
    if host in _ALLOWED_HOSTS:
        return True
    return host in _ESPN_HOSTS and espn_allowed()


_GLOBAL_LEAGUE_COUNTRIES = frozenset({
    "", "world", "europe", "international", "intl", "european",
})

_UNAMBIGUOUS_GLOBAL_LEAGUES = frozenset({
    "nba", "wnba", "nhl", "mlb", "nfl", "euroleague", "eurocup",
    "champions league", "uefa champions league", "europa league", "uefa europa league",
    "conference league", "uefa conference league", "khl", "shl", "liiga",
    "ekstraklasa", "la liga", "laliga", "ligue 1", "eredivisie", "primeira liga",
    "mls", "acb", "plusliga", "six nations", "top 14", "urc", "ufc", "cba", "nbb",
})

_TSDB_LEAGUE_SPORT_MAP = {
    "football": "Soccer", "basketball": "Basketball", "hockey": "Ice Hockey",
    "volleyball": "Volleyball", "handball": "Handball", "baseball": "Baseball",
    "rugby": "Rugby", "american_football": "American Football",
    "cricket": "Cricket", "futsal": "Soccer", "floorball": "Ice Hockey",
    "bandy": "Ice Hockey",
}

# Verified TheSportsDB v1 league IDs keyed by (sport, folded_country_or_underscore, folded_league).
_TSDB_LEAGUE_IDS: Dict[Tuple[str, str, str], str] = {
    # Football — major domestic leagues & cups
    ("football", "england", "premier league"): "4328",
    ("football", "england", "championship"): "4329",
    ("football", "england", "league one"): "4396",
    ("football", "england", "league two"): "4397",
    ("football", "england", "fa cup"): "4482",
    ("football", "england", "efl cup"): "4570",
    ("football", "spain", "la liga"): "4335",
    ("football", "spain", "laliga"): "4335",
    ("football", "spain", "la liga 2"): "4400",
    ("football", "spain", "laliga2"): "4400",
    ("football", "spain", "copa del rey"): "4483",
    ("football", "italy", "serie a"): "4332",
    ("football", "italy", "serie b"): "4394",
    ("football", "italy", "coppa italia"): "4506",
    ("football", "germany", "bundesliga"): "4331",
    ("football", "germany", "2 bundesliga"): "4399",
    ("football", "germany", "dfb pokal"): "4484",
    ("football", "france", "ligue 1"): "4334",
    ("football", "france", "ligue 2"): "4401",
    ("football", "netherlands", "eredivisie"): "4337",
    ("football", "portugal", "primeira liga"): "4344",
    ("football", "portugal", "liga portugal"): "4344",
    ("football", "portugal", "liga portugal 2"): "4676",
    ("football", "poland", "ekstraklasa"): "4422",
    ("football", "scotland", "premiership"): "4330",
    ("football", "belgium", "jupiler pro league"): "4338",
    ("football", "belgium", "pro league"): "4338",
    ("football", "turkey", "super lig"): "4339",
    ("football", "greece", "super league"): "4336",
    ("football", "austria", "bundesliga"): "4621",
    ("football", "switzerland", "super league"): "4675",
    ("football", "denmark", "superliga"): "4340",
    ("football", "sweden", "allsvenskan"): "4347",
    ("football", "norway", "eliteserien"): "4358",
    ("football", "brazil", "serie a"): "4351",
    ("football", "argentina", "liga profesional"): "4406",
    ("football", "mexico", "liga mx"): "4350",
    ("football", "usa", "mls"): "4346",
    # Football — international cups
    ("football", "_", "champions league"): "4480",
    ("football", "_", "uefa champions league"): "4480",
    ("football", "_", "europa league"): "4481",
    ("football", "_", "uefa europa league"): "4481",
    ("football", "_", "conference league"): "5071",
    ("football", "_", "uefa conference league"): "5071",
    # Basketball
    ("basketball", "_", "nba"): "4387",
    ("basketball", "usa", "nba"): "4387",
    ("basketball", "_", "euroleague"): "4546",
    ("basketball", "_", "eurocup"): "4547",
    ("basketball", "spain", "acb"): "4408",
    ("basketball", "italy", "lega a"): "4433",
    ("basketball", "germany", "bbl"): "4431",
    ("basketball", "france", "lnb"): "4432",
    ("basketball", "turkey", "super lig"): "4436",
    ("basketball", "turkey", "bsl"): "4436",
    ("basketball", "greece", "basket league"): "4434",
    ("basketball", "poland", "basket liga"): "4435",
    ("basketball", "china", "cba"): "4548",
    ("basketball", "brazil", "nbb"): "4549",
    # Ice Hockey
    ("hockey", "_", "nhl"): "4380",
    ("hockey", "usa", "nhl"): "4380",
    ("hockey", "canada", "nhl"): "4380",
    ("hockey", "_", "khl"): "4920",
    ("hockey", "sweden", "shl"): "4419",
    ("hockey", "finland", "liiga"): "4924",
    ("hockey", "germany", "del"): "4923",
    ("hockey", "switzerland", "nla"): "4925",
    ("hockey", "switzerland", "national league"): "4925",
    ("hockey", "czech republic", "extraliga"): "4921",
    # Baseball / American Football / Volleyball / Handball / Rugby
    ("baseball", "_", "mlb"): "4424",
    ("baseball", "usa", "mlb"): "4424",
    ("american_football", "_", "nfl"): "4391",
    ("american_football", "usa", "nfl"): "4391",
    ("american_football", "usa", "ncaa"): "4479",
    ("volleyball", "poland", "plusliga"): "4973",
    ("handball", "germany", "bundesliga"): "4964",
    ("handball", "_", "champions league"): "4966",
    ("rugby", "england", "premiership"): "4414",
    ("rugby", "france", "top 14"): "4430",
    ("rugby", "_", "united rugby championship"): "4446",
    ("rugby", "_", "urc"): "4446",
    ("rugby", "_", "six nations"): "4714",
}

_tsdb_country_leagues_cache: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}


def _league_country_key(country: Optional[str], sport: Optional[str] = None) -> str:
    sp = _sport_key(sport)
    raw = fold(country or "", sp)
    return "_" if raw in _GLOBAL_LEAGUE_COUNTRIES else raw


def league_cache_key(league: str, sport: Optional[str] = None, country: Optional[str] = None) -> str:
    """Country-scoped league cache key so homonymous leagues never collide."""
    sp = _sport_key(sport)
    ct = _league_country_key(country, sp)
    lg = fold(league, sp)
    return f"{sp}|league|{ct}|{lg}"


def cache_key(name: str, sport: Optional[str], kind: Optional[str] = None) -> str:
    sp = _sport_key(sport)
    return f"{sp}|{kind or _kind_for(sport)}|{fold(name, sp)}"


# ---------------------------------------------------------------------------
# Cache (outputs/media_cache.json). Loaded once; written only by save_media_cache().
# ---------------------------------------------------------------------------
_mem_cache: Dict[str, Dict[str, Any]] = {}
_loaded = False
_aliases_cache: Optional[Dict[str, str]] = None
_cache_ver = 0
_token_idx_sig: Optional[Tuple[int, int, int]] = None
_token_idx: Dict[str, Tuple[List[Tuple[frozenset, Dict[str, Any]]], Dict[str, List[int]]]] = {}
_readonly_memo_sig: Optional[Tuple[int, int, int]] = None
_readonly_memo: Dict[str, Optional[Dict[str, Any]]] = {}


def _get_sport_token_index(
    cache: Dict[str, Dict[str, Any]], sp_k: str
) -> Tuple[List[Tuple[frozenset, Dict[str, Any]]], Dict[str, List[int]]]:
    """Inverted token index per sport for O(1) candidate lookup instead of O(N) full-cache scan."""
    global _token_idx_sig, _token_idx
    sig = (id(cache), len(cache), _cache_ver)
    if _token_idx_sig != sig:
        _token_idx = {}
        _token_idx_sig = sig
    built = _token_idx.get(sp_k)
    if built is not None:
        return built
    prefix = f"{sp_k}|logo|"
    plen = len(prefix)
    entries: List[Tuple[frozenset, Dict[str, Any]]] = []
    inv: Dict[str, List[int]] = {}
    for ck, cv in cache.items():
        if not ck.startswith(prefix) or not cv.get("url"):
            continue
        ctoks = frozenset(t for t in ck[plen:].split() if len(t) > 2)
        if not ctoks:
            continue
        idx = len(entries)
        entries.append((ctoks, cv))
        for tok in ctoks:
            inv.setdefault(tok, []).append(idx)
    built = (entries, inv)
    _token_idx[sp_k] = built
    return built


def _load_aliases() -> Dict[str, str]:
    global _aliases_cache
    if _aliases_cache is not None:
        return _aliases_cache
    p = _ROOT / "outputs" / "team_aliases.json"
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            _aliases_cache = raw.get("aliases") if isinstance(raw, dict) else {}
            if not isinstance(_aliases_cache, dict):
                _aliases_cache = {}
        except (json.JSONDecodeError, OSError):
            _aliases_cache = {}
    else:
        _aliases_cache = {}
    return _aliases_cache


def _load_file_cache() -> Dict[str, Dict[str, Any]]:
    """Media cache entries (loaded from disk once per process)."""
    global _loaded
    if _loaded or _mem_cache:
        return _mem_cache
    _loaded = True
    if _CACHE_FILE.exists():
        try:
            with open(_CACHE_FILE, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                _mem_cache.update({k: v for k, v in data.items() if isinstance(v, dict)})
        except (json.JSONDecodeError, OSError):
            pass
    return _mem_cache


def _save_file_cache() -> None:
    """No-op at request time: only the filler persists the cache (save_media_cache)."""
    return None


def save_media_cache(path: Optional[Path] = None) -> None:
    """Write the cache, one entry per line in key order (stable, reviewable diffs)."""
    target = Path(path or _CACHE_FILE)
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"{json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False, sort_keys=True)}"
             for k, v in sorted(_mem_cache.items())]
    tmp = target.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("{\n" + ",\n".join(lines) + ("\n" if lines else "") + "}\n")
    os.replace(tmp, target)


def _ttl(entry: Dict[str, Any]) -> int:
    if entry.get("url"):
        return _CACHE_TTL
    return _RATE_LIMIT_TTL if entry.get("miss") == "429" else _NEGATIVE_TTL


def _fresh(entry: Optional[Dict[str, Any]], now: float) -> bool:
    return bool(entry) and now - float(entry.get("ts") or 0) < _ttl(entry)


def _normalize_media_url(url: Any) -> Any:
    """Upgrade retired www.thesportsdb.com/images/... URLs to r2.thesportsdb.com."""
    if isinstance(url, str) and url.startswith("https://www.thesportsdb.com/images/"):
        return "https://r2.thesportsdb.com/images/" + url[len("https://www.thesportsdb.com/images/"):]
    return url


def _public(entry: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """API shape of a cached hit, or None (miss, or host no longer allowed)."""
    if not entry:
        return None
    norm_url = _normalize_media_url(entry.get("url"))
    if not allowed_media_url(norm_url):
        return None
    return {
        "url": norm_url,
        "source": entry.get("source"),
        "license": entry.get("license"),
        "author": entry.get("author"),
        "attributionUrl": entry.get("attributionUrl"),
    }


def media_from_url(url: Any) -> Optional[Dict[str, Any]]:
    """Media object for a pre-resolved URL from a match file (allowlist applied)."""
    if not allowed_media_url(url):
        return None
    host = urllib.parse.urlparse(url).hostname or ""
    source = ("thesportsdb" if "thesportsdb" in host else
              "wikimedia" if "wikimedia" in host else
              "livesport" if "flashscore" in host else
              "nhl" if "nhle.com" in host else "espn")
    attribution = "https://www.nhl.com" if source == "nhl" else None
    return {"url": url, "source": source, "license": None, "author": None, "attributionUrl": attribution}


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

def _wait_throttle(source: str) -> None:
    if _throttle:
        wait = _MIN_INTERVAL.get(source, 1.0) - (time.time() - _last_call.get(source, 0.0))
        if wait > 0:
            time.sleep(wait)
    _last_call[source] = time.time()


def _get_json(url: str, source: str) -> Any:
    _wait_throttle(source)
    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=_REQUEST_TIMEOUT) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise _RateLimited(source) from e
        raise


def _get_text(url: str, source: str) -> str:
    _wait_throttle(source)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": _BROWSER_UA,
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,pl;q=0.8",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=_REQUEST_TIMEOUT) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise _RateLimited(source) from e
        raise


def _strip_html(value: Any, limit: int = 120) -> Optional[str]:
    text = re.sub(r"<[^>]+>", " ", str(value or ""))
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit] or None


# ---------------------------------------------------------------------------
# Name variants
# ---------------------------------------------------------------------------

# Suffixes that mark a variant of a side, not a different side. Ordered longest
# first so "U18 K" / "U20 W" is stripped before "K" / "W".
_SIDE_SUFFIXES = (
    " u23 w", " u21 w", " u20 w", " u19 w", " u18 w", " u17 w",
    " u23 k", " u21 k", " u20 k", " u19 k", " u18 k", " u17 k",
    " women", " ladies", " reserves", " juniors", " junior", " youth",
    " u23", " u22", " u21", " u20", " u19", " u18", " u17", " u16",
    " (k)", " (w)", " (am)", " fem", " res", " am", " iii",
    " k", " w",
    " ii", " 2", " b",
)

_PAREN_TAG_RE = re.compile(r"\s*\([A-Za-z0-9]{1,5}\)\s*$")
_CLUB_PREFIX_RE = re.compile(
    r"^(?:fc|fk|sk|sc|ac|as|cf|cd|ca|cs|sv|tsv|vfb|vfl|hc|hk|bc|bk|kk|vc|afc|mks|gks|ks|azs)\s+",
    re.IGNORECASE,
)
_CLUB_SUFFIX_RE = re.compile(
    r"\s+(?:fc|fk|sk|sc|hc|hk|bc|bk|kk|vc|afc|cf|cd|bld)$",
    re.IGNORECASE,
)

_PL_TO_EN = {
    # Countries seen in the data, plus their common neighbours.
    "algieria": "Algeria", "belgia": "Belgium", "belize": "Belize",
    "brazylia": "Brazil", "chile": "Chile", "chorwacja": "Croatia",
    "czarnogóra": "Montenegro", "czarnogora": "Montenegro",
    "czechy": "Czech Republic", "dominikana": "Dominican Republic",
    "finlandia": "Finland", "francja": "France", "grecja": "Greece",
    "gwatemala": "Guatemala", "guatemala": "Guatemala",
    "hiszpania": "Spain", "holandia": "Netherlands", "indonezja": "Indonesia",
    "irlandia": "Ireland", "islandia": "Iceland", "jamajka": "Jamaica",
    "japonia": "Japan", "kambodża": "Cambodia", "kambodza": "Cambodia",
    "kanada": "Canada", "kenia": "Kenya", "kolumbia": "Colombia",
    "kostaryka": "Costa Rica", "kuba": "Cuba", "łotwa": "Latvia",
    "lotwa": "Latvia", "maroko": "Morocco", "meksyk": "Mexico",
    "niemcy": "Germany", "nikaragua": "Nicaragua", "norwegia": "Norway",
    "panama": "Panama", "paragwaj": "Paraguay", "polska": "Poland",
    "portoryko": "Puerto Rico", "portugalia": "Portugal",
    "rumunia": "Romania", "senegal": "Senegal", "serbia": "Serbia",
    "słowacja": "Slovakia", "slowacja": "Slovakia",
    "słowenia": "Slovenia", "slowenia": "Slovenia",
    "szkocja": "Scotland", "szwajcaria": "Switzerland", "szwecja": "Sweden",
    "timor wschodni": "East Timor", "turcja": "Turkey", "ukraina": "Ukraine",
    "urugwaj": "Uruguay", "wenezuela": "Venezuela", "węgry": "Hungary",
    "wegry": "Hungary", "wietnam": "Vietnam", "włochy": "Italy",
    "wlochy": "Italy", "austria": "Austria", "dania": "Denmark",
    "estonia": "Estonia", "litwa": "Lithuania", "bułgaria": "Bulgaria",
    "bulgaria": "Bulgaria", "armenia": "Armenia", "gruzja": "Georgia",
    "izrael": "Israel", "egipt": "Egypt", "nigeria": "Nigeria",
    "ghana": "Ghana", "australia": "Australia", "chiny": "China",
    "korea": "South Korea", "korea płd.": "South Korea", "korea południowa": "South Korea",
    "korea poludniowa": "South Korea", "tajlandia": "Thailand", "filipiny": "Philippines",
    "peru": "Peru", "ekwador": "Ecuador", "boliwia": "Bolivia",
    "argentyna": "Argentina", "honduras": "Honduras", "salwador": "El Salvador",
    "haiti": "Haiti", "trynidad i tobago": "Trinidad and Tobago",
    "curacao": "Curacao", "surinam": "Suriname",
    "chińskie tajpej": "Chinese Taipei", "chinskie tajpej": "Chinese Taipei",
    "nowa zelandia": "New Zealand", "stany zjednoczone": "USA",
    "wielka brytania": "Great Britain", "kazachstan": "Kazakhstan",
    "hongkong": "Hong Kong", "białoruś": "Belarus", "bialorus": "Belarus",
    "tunezja": "Tunisia", "kamerun": "Cameroon", "kosowo": "Kosovo",
    "mołdawia": "Moldova", "moldawia": "Moldova", "azerbejdżan": "Azerbaijan",
    "azerbejdzan": "Azerbaijan", "bośnia i hercegowina": "Bosnia and Herzegovina",
    "macedonia północna": "North Macedonia", "macedonia polnocna": "North Macedonia",
}

_EN_COUNTRIES = frozenset(v.lower() for v in _PL_TO_EN.values())


def _normalize_name(name: str) -> str:
    return name.strip().lower()


def _strip_side_suffix(name: str) -> Optional[str]:
    """Base side for a women's/youth/reserve variant, or None.

    Matching ignores case but the result keeps the original spelling, so the term
    stays readable in logs and usable by a case-sensitive source.
    """
    lowered = name.lower()
    for suffix in _SIDE_SUFFIXES:
        if lowered.endswith(suffix) and len(lowered) > len(suffix) + 2:
            return name[: -len(suffix)].strip()
    return None


def _name_variants(team_name: str) -> List[str]:
    """Search terms to try, best first, without duplicates."""
    raw = team_name.strip()
    lowered = raw.lower()
    variants: List[str] = [raw]

    # "St.Louis Cardinals" -> "St. Louis Cardinals"
    spaced = re.sub(r"\.(?=\S)", ". ", raw)
    if spaced != raw:
        variants.append(spaced)

    # "AEK (CYP)" -> "AEK"
    untagged = _PAREN_TAG_RE.sub("", raw).strip()
    if untagged and untagged != raw and len(untagged) >= 3:
        variants.append(untagged)

    translated = _PL_TO_EN.get(lowered)
    if translated:
        variants.append(translated)

    base = _strip_side_suffix(untagged or raw)
    if base:
        variants.append(base)
        base_translated = _PL_TO_EN.get(base.lower())
        if base_translated:
            variants.append(base_translated)

    # Club prefix/suffix stripped (only if remainder is still meaningful)
    for seed in (untagged or raw, base or ""):
        if not seed:
            continue
        stripped = _CLUB_SUFFIX_RE.sub("", _CLUB_PREFIX_RE.sub("", seed)).strip()
        if stripped and stripped.lower() != seed.lower() and len(stripped) >= 4:
            variants.append(stripped)

    seen: set = set()
    out: List[str] = []
    for v in variants:
        key = v.strip().lower()
        if v.strip() and key not in seen:
            seen.add(key)
            out.append(v.strip())
    return out


# ---------------------------------------------------------------------------
# LiveSport URL slug & participantsData helpers
# ---------------------------------------------------------------------------

_LS_SLUG_ID_RE = re.compile(r"^([a-z0-9-]+)-[A-Za-z0-9]{8}$")


def _slug_to_words(slug: str) -> str:
    return " ".join(w.capitalize() for w in slug.split("-") if w)


def extract_slug_names_from_livesport_url(match_url: Optional[str]) -> List[str]:
    """Extract clean human names from a LiveSport match URL slug.

    Example:
      .../tenis/fritz-taylor-UH09iaZ6/kovacevic-aleksandar-AudsF90U/
      -> ['Fritz Taylor', 'Taylor Fritz', 'Kovacevic Aleksandar', 'Aleksandar Kovacevic']
    """
    if not match_url or "livesport.com" not in match_url:
        return []
    try:
        path = urllib.parse.urlparse(match_url).path.strip("/")
    except ValueError:
        return []
    parts = path.split("/")
    out: List[str] = []
    for seg in parts:
        m = _LS_SLUG_ID_RE.match(seg)
        if not m:
            continue
        words = [w.capitalize() for w in m.group(1).split("-") if w]
        if len(words) >= 2:
            out.append(" ".join(words))
            # LiveSport tennis URLs often use surname-firstname ("fritz-taylor")
            out.append(" ".join(words[1:] + [words[0]]))
        elif words:
            out.append(words[0])
    return out


def match_full_player_name(short_name: str, sport: Optional[str], match_url: Optional[str]) -> Optional[str]:
    """Resolve an abbreviated player name ('Fritz T.') to full name ('Taylor Fritz')
    using the match's LiveSport URL slug when unambiguous."""
    if not short_name or not match_url:
        return None
    targets = {fold(short_name, sport), player_alternative(short_name, sport)} - {""}
    surname = next((w.lower() for w in re.split(r"\s+", short_name.strip()) if len(w.strip(".")) > 1), "")
    for cand in extract_slug_names_from_livesport_url(match_url):
        f = fold(cand, sport)
        if f in targets:
            return cand
        # Also accept when surname matches and candidate has 2+ full words
        if surname and len(cand.split()) >= 2:
            cwords = [w.lower() for w in cand.split()]
            if surname in cwords:
                # Check initial match if short_name has an initial
                initials = [w.strip(".").lower() for w in re.split(r"\s+", short_name.strip()) if len(w.strip(".")) == 1]
                other_words = [w for w in cwords if w != surname]
                if not initials or any(ow.startswith(initials[0]) for ow in other_words):
                    # Prefer "Firstname Surname" order (surname last)
                    if cwords[-1] == surname:
                        return cand
    return None


def parse_livesport_participants(html: str) -> Dict[str, List[Dict[str, Any]]]:
    """Parse LiveSport's embedded ``participantsData`` JSON from match page HTML."""
    if not html:
        return {}
    idx = html.find('"participantsData":')
    if idx == -1:
        idx = html.find("participantsData:")
    if idx == -1:
        return {}
    brace = html.find("{", idx)
    if brace == -1:
        return {}
    try:
        obj, _ = json.JSONDecoder().raw_decode(html[brace:])
        return obj if isinstance(obj, dict) else {}
    except (ValueError, TypeError):
        return {}


def _valid_livesport_image(p: Dict[str, Any]) -> Optional[str]:
    """Return a clean high-res participant image URL or None (never generic small icons)."""
    url = p.get("image_path")
    if not isinstance(url, str) or not url:
        return None
    # Never fall back to small_image_path (often a generic sport silhouette)
    if url == p.get("small_image_path"):
        return None
    if "/res/image/data/" not in url:
        return None
    if not allowed_media_url(url):
        return None
    return url


def fetch_livesport_match_media(match_url: str) -> Dict[str, Dict[str, Any]]:
    """Fetch a LiveSport match page once and return ``{'home': ..., 'away': ...}`` records."""
    if not match_url or "livesport.com" not in match_url:
        return {}
    html = _get_text(match_url, "livesport")
    pdata = parse_livesport_participants(html)
    out: Dict[str, Dict[str, Any]] = {}
    for side in ("home", "away"):
        arr = pdata.get(side)
        if not isinstance(arr, list) or not arr:
            continue
        # Doubles have 2 entries in the side array — skip single portrait for doubles
        if len(arr) > 1:
            continue
        p = arr[0] if isinstance(arr[0], dict) else {}
        url = _valid_livesport_image(p)
        if not url:
            continue
        detail = p.get("detail_link") or ""
        attr_url = (
            f"https://www.livesport.com{detail}"
            if isinstance(detail, str) and detail.startswith("/")
            else match_url
        )
        out[side] = {
            "name": str(p.get("name") or ""),
            "url": url,
            "source": "livesport",
            "license": None,
            "author": None,
            "attributionUrl": attr_url,
        }
    return out


# ---------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------

def _tsdb_record(team: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    url = team.get("strBadge") or team.get("strLogo") or None
    if not allowed_media_url(url):
        return None
    tid = team.get("idTeam")
    return {"url": url, "source": "thesportsdb", "license": None, "author": None,
            "attributionUrl": f"https://www.thesportsdb.com/team/{tid}" if tid else "https://www.thesportsdb.com"}


def _query_badge(term: str, sport: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """One TheSportsDB team search. Returns a media record or None.

    With a known sport only a team of that sport counts ("Arsenal" the club, not
    a namesake in another sport)."""
    encoded = urllib.parse.quote(term, safe="")
    data = _get_json(f"{_SPORTSDB_BASE}/{_API_KEY}/searchteams.php?t={encoded}", "thesportsdb")
    teams: List[Any] = (data or {}).get("teams") or []
    want = _TSDB_SPORT.get(_sport_key(sport))
    for team in teams:
        if not isinstance(team, dict):
            continue
        if want and team.get("strSport") and team.get("strSport") != want:
            continue
        rec = _tsdb_record(team)
        if rec:
            return rec
    return None


def _tsdb_team(name: str, sport: Optional[str], max_terms: Optional[int] = None) -> Optional[Dict[str, Any]]:
    for term in _name_variants(name)[:max_terms]:
        rec = _query_badge(term, sport)
        if isinstance(rec, str):          # a bare URL (stubbed source)
            rec = media_from_url(rec)
        if rec:
            return rec
    return None


def _tsdb_player(name: str, sport: Optional[str], full_name: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """TheSportsDB player search (full names only; uses LiveSport full_name when available)."""
    query_name = full_name or name
    target = {fold(name, sport), player_alternative(name, sport)} - {""}
    if full_name:
        target.add(fold(full_name, sport))
        target.add(player_alternative(full_name, sport))
        target.discard("")
    words = [w for w in re.split(r"\s+", query_name.strip()) if len(w.strip(".")) > 1]
    if len(words) < 2:
        return None
    encoded = urllib.parse.quote(" ".join(words), safe="")
    data = _get_json(f"{_SPORTSDB_BASE}/{_API_KEY}/searchplayers.php?p={encoded}", "thesportsdb")
    want = _TSDB_SPORT.get(_sport_key(sport))
    for p in (data or {}).get("player") or []:
        if not isinstance(p, dict) or (want and p.get("strSport") != want):
            continue
        if fold(p.get("strPlayer"), sport) not in target:
            continue
        url = p.get("strCutout") or p.get("strThumb") or p.get("strRender")
        if allowed_media_url(url):
            pid = p.get("idPlayer")
            return {"url": url, "source": "thesportsdb", "license": None, "author": None,
                    "attributionUrl": f"https://www.thesportsdb.com/player/{pid}" if pid else "https://www.thesportsdb.com"}
    return None


_espn_teams: Dict[str, List[Tuple[set, str]]] = {}


def _espn_team(name: str, sport: Optional[str], league: Optional[str]) -> Optional[Dict[str, Any]]:
    """Big-league logo from ESPN's site API. Only with MEDIA_ALLOW_ESPN=1 (no license)."""
    if not espn_allowed():
        return None
    path = _ESPN_LEAGUES.get((_sport_key(sport), (league or "").strip().lower()))
    if not path:
        return None
    if path not in _espn_teams:
        data = _get_json(f"https://site.api.espn.com/apis/site/v2/sports/{path}/teams?limit=500", "espn")
        rows: List[Tuple[set, str]] = []
        for lg in ((data or {}).get("sports") or [{}])[0].get("leagues") or []:
            for t in lg.get("teams") or []:
                team = t.get("team") or {}
                logos = team.get("logos") or []
                href = logos[0].get("href") if logos else None
                names = {fold(team.get(k), sport) for k in ("displayName", "shortDisplayName", "name", "location")}
                if href:
                    rows.append((names - {""}, href))
        _espn_teams[path] = rows
    f = fold(name, sport)
    for names, href in _espn_teams[path]:
        if f in names and allowed_media_url(href):
            return {"url": href, "source": "espn", "license": None, "author": None,
                    "attributionUrl": "https://www.espn.com"}
    return None


def _commons_file(filename: str) -> Optional[Dict[str, Any]]:
    """Commons file -> {url, license, author, attributionUrl}; None when not a free file."""
    params = urllib.parse.urlencode({
        "action": "query", "format": "json", "prop": "imageinfo",
        "iiprop": "url|extmetadata", "iiurlwidth": "256",
        "iiextmetadatafilter": "Artist|LicenseShortName|LicenseUrl|NonFree",
        "titles": f"File:{filename}",
    })
    data = _get_json(f"{_COMMONS_API}?{params}", "wikidata")
    pages = ((data or {}).get("query") or {}).get("pages") or {}
    for page in pages.values():
        info = (page.get("imageinfo") or [None])[0]
        if not info:
            continue
        meta = info.get("extmetadata") or {}
        lic = _strip_html((meta.get("LicenseShortName") or {}).get("value"), 60)
        nonfree = str((meta.get("NonFree") or {}).get("value") or "").lower() in ("true", "1", "yes")
        if not lic or nonfree or re.search(r"fair use|non-free", lic, re.I):
            return None
        url = info.get("thumburl") or info.get("url")
        url = url.split("?", 1)[0] if url else url   # drop utm_* tracking params
        if not allowed_media_url(url):
            return None
        return {
            "url": url,
            "source": "wikimedia",
            "license": lic,
            "author": _strip_html((meta.get("Artist") or {}).get("value")) or "Unknown author",
            "attributionUrl": info.get("descriptionurl") or f"https://commons.wikimedia.org/wiki/File:{urllib.parse.quote(filename)}",
        }
    return None


def _wd_search(text: str, statements: Iterable[str]) -> List[str]:
    query = " ".join([text] + [f"haswbstatement:{s}" for s in statements])
    params = urllib.parse.urlencode({"action": "query", "list": "search", "format": "json",
                                     "srsearch": query, "srlimit": "12"})
    data = _get_json(f"{_WIKIDATA_API}?{params}", "wikidata")
    hits = ((data or {}).get("query") or {}).get("search") or []
    return [h.get("title") for h in hits if isinstance(h, dict) and str(h.get("title", "")).startswith("Q")]


def _wd_entities(ids: List[str]) -> Dict[str, Any]:
    params = urllib.parse.urlencode({"action": "wbgetentities", "format": "json",
                                     "ids": "|".join(ids), "props": "labels|aliases|claims",
                                     "languages": "en|pl|de|fr|es|it|cs|sk"})
    data = _get_json(f"{_WIKIDATA_API}?{params}", "wikidata")
    return (data or {}).get("entities") or {}


def _wd_names(entity: Dict[str, Any]) -> List[str]:
    names = [v.get("value") for v in (entity.get("labels") or {}).values() if isinstance(v, dict)]
    for vals in (entity.get("aliases") or {}).values():
        names += [v.get("value") for v in vals if isinstance(v, dict)]
    return [n for n in names if n]


def _wd_file(entity: Dict[str, Any], prop: str) -> Optional[str]:
    for claim in (entity.get("claims") or {}).get(prop) or []:
        value = ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if isinstance(value, str) and value:
            return value
    return None


_MIN_BIRTH_YEAR = 1975   # players born earlier are not on today's tours


def _wd_birth_year(entity: Dict[str, Any]) -> Optional[int]:
    for claim in (entity.get("claims") or {}).get("P569") or []:
        value = ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {}
        m = re.match(r"^\+?(\d{4})-", str(value.get("time") or "")) if isinstance(value, dict) else None
        if m:
            return int(m.group(1))
    return None


def _wikidata(name: str, sport: Optional[str], kind: str, full_name: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Wikidata P18 (players) / P154 (clubs) / P41 (national team flags) with Commons attribution.

    Only an unambiguous name match counts: two candidates that both fold to the
    name (e.g. two "Y. Jeong") give no photo rather than possibly the wrong face."""
    sp = _sport_key(sport)
    prop = "P18" if kind == "photo" else "P154"
    if kind == "photo":
        occ = _WD_OCCUPATION.get(sp)
        if not occ:
            return None
        statements = [f"P106={occ}", prop]
        targets = {fold(name, sp), player_alternative(name, sp)} - {""}
        if full_name:
            targets.add(fold(full_name, sp))
            targets.add(player_alternative(full_name, sp))
            targets.discard("")
        source_text = full_name or name
        text = " ".join(w for w in re.split(r"\s+", source_text.strip()) if len(w.strip(".")) > 1)
    else:
        wd_sport = _WD_SPORT.get(sp)
        statements = ([f"P641={wd_sport}"] if wd_sport else []) + [prop]
        variants = _name_variants(name)
        targets = {fold(v, sp) for v in variants} - {""}
        text = name.strip()
    if not text:
        return None
    ids = _wd_search(text, statements)
    if ids:
        matches = []
        for _qid, entity in _wd_entities(ids).items():
            if kind == "photo" and (_wd_birth_year(entity) or 9999) < _MIN_BIRTH_YEAR:
                continue                                  # a retired namesake, not today's player
            if any(fold(n, sp) in targets for n in _wd_names(entity)):
                filename = _wd_file(entity, prop)
                if filename:
                    matches.append(filename)
        if len(set(matches)) == 1:
            return _commons_file(matches[0])

    # National team flag fallback (P41 on sovereign state / country, public domain)
    if kind == "logo":
        country = next((v for v in _name_variants(name) if v.lower() in _EN_COUNTRIES), None)
        if country:
            c_ids = _wd_search(country, ["P41", "P31=Q3624078"])
            if c_ids:
                c_matches = []
                c_fold = fold(country, sp)
                for _qid, entity in _wd_entities(c_ids).items():
                    if any(fold(n, sp) == c_fold for n in _wd_names(entity)):
                        fn = _wd_file(entity, "P41")
                        if fn:
                            c_matches.append(fn)
                if len(set(c_matches)) == 1:
                    return _commons_file(c_matches[0])
    return None


# ---------------------------------------------------------------------------
# Core lookup
# ---------------------------------------------------------------------------

def _lookup(name: str, sport: Optional[str], kind: str, league: Optional[str],
            network: str, full_name: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Run the source chain. network: 'full' (filler) or 'tsdb' (request time, teams only)."""
    if kind == "photo":
        if network != "full":
            return None
        rec = _wikidata(name, sport, "photo", full_name=full_name)
        if not rec and _sport_key(sport) == "tennis":
            rec = _tsdb_player(name, sport, full_name=full_name)
        return rec
    rec = _tsdb_team(name, sport, max_terms=None if network == "full" else 2)
    if rec or network != "full":
        return rec
    rec = _espn_team(name, sport, league)
    if rec:
        return rec
    return _wikidata(name, sport, "logo")


def resolve_media(name: str, sport: Optional[str] = None, kind: Optional[str] = None,
                  league: Optional[str] = None, network: str = "full",
                  force: bool = False, full_name: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Logo (teams) or photo (players) for *name* as ``{url, source, license, author,
    attributionUrl}``, or None.

    network: 'full' runs every source, 'tsdb' only TheSportsDB (teams), 'none' is
    cache only. Results (misses too) go into the in-memory cache; the file is only
    written by save_media_cache() (the filler).
    """
    if not name or not str(name).strip():
        return None
    kind = kind or _kind_for(sport)
    if kind == "photo" and "/" in name:
        return None                                   # doubles: no single photo
    global _cache_ver, _readonly_memo_sig, _readonly_memo
    cache = _load_file_cache()
    key = cache_key(name, sport, kind)
    sig = (id(cache), len(cache), _cache_ver)
    memo_k: Optional[str] = None
    if network == "none" and not force and len(cache) >= 50:
        if _readonly_memo_sig != sig or len(_readonly_memo) > 8192:
            _readonly_memo = {}
            _readonly_memo_sig = sig
        memo_k = f"{key}|{sport or ''}"
        if memo_k in _readonly_memo:
            hit = _readonly_memo[memo_k]
            return dict(hit) if hit is not None else None
    now = time.time()
    cached = cache.get(key)
    # Also check player_alternative / abbreviated-to-full player key in cache
    # (e.g. Pinnacle "Raluca Georgiana Serban" <-> LiveSport "Serban R. G.")
    variant_hit = None
    if kind == "photo" and not (cached and cached.get("url")):
        sp_k = _sport_key(sport)
        alt = player_alternative(name, sp_k)
        if alt:
            vc = cache.get(f"{sp_k}|photo|{alt}")
            if vc and vc.get("url"):
                variant_hit = vc
        if not variant_hit:
            # Surname + first-initial match against cached players of the same sport
            parts = [p for p in fold(name, sp_k).split() if p]
            if len(parts) >= 2:
                # Try both "Firstname Surname" -> "surname f" and "Surname Firstname"
                for cand in (
                    f"{parts[-1]} {parts[0][0]}",
                    f"{parts[0]} {parts[-1][0]}",
                    f"{parts[-1]} {parts[0]}",
                ):
                    vc = cache.get(f"{sp_k}|photo|{cand}")
                    if vc and vc.get("url"):
                        variant_hit = vc
                        break
    # Also check base variant key & team_aliases in cache for teams (e.g. "Aberdeen W" -> "Aberdeen")
    if kind == "logo" and not (cached and cached.get("url")):
        sp_k = _sport_key(sport)
        aliases = _load_aliases()
        alias_fold = aliases.get(f"{sp_k}|{fold(name, sp_k)}")
        if alias_fold:
            vc = cache.get(f"{sp_k}|logo|{alias_fold}")
            if vc and vc.get("url"):
                variant_hit = vc
        if not variant_hit:
            for v in _name_variants(name)[1:]:
                vk = cache_key(v, sport, kind)
                vc = cache.get(vk)
                if vc and vc.get("url"):
                    variant_hit = vc
                    break
        # Unambiguous token-subset fallback inside the same sport (e.g. "Wolverhampton Wanderers" -> "wolverhampton")
        if not variant_hit:
            ntoks = frozenset(t for t in fold(name, sp_k).split() if len(t) > 2)
            if ntoks:
                hits = []
                if len(cache) < 50:
                    prefix = f"{sp_k}|logo|"
                    for ck, cv in cache.items():
                        if not ck.startswith(prefix) or not cv.get("url"):
                            continue
                        ctoks = frozenset(t for t in ck[len(prefix):].split() if len(t) > 2)
                        if ctoks and (ntoks <= ctoks or ctoks <= ntoks):
                            hits.append(cv)
                            if len(hits) > 1:
                                break
                else:
                    entries, inv = _get_sport_token_index(cache, sp_k)
                    cand_ids: set = set()
                    for tok in ntoks:
                        ids = inv.get(tok)
                        if ids:
                            cand_ids.update(ids)
                    for idx in cand_ids:
                        ctoks, cv = entries[idx]
                        if ntoks <= ctoks or ctoks <= ntoks:
                            hits.append(cv)
                            if len(hits) > 1:
                                break
                if len(hits) == 1:
                    variant_hit = hits[0]
    # Migrated team_logos_cache.json hit (sport unknown): fallback for teams only.
    legacy = cache.get(f"any|logo|{fold(name, 'any')}") if kind == "logo" else None
    if cached and _fresh(cached, now) and not force:
        res = _public(cached) or _public(variant_hit) or _public(legacy)
        if memo_k is not None:
            _readonly_memo[memo_k] = dict(res) if res is not None else None
        return res
    if network == "none":
        res = (
            (_public(cached) if cached and cached.get("url") else None)
            or _public(variant_hit)
            or _public(legacy)
        )
        if memo_k is not None:
            _readonly_memo[memo_k] = dict(res) if res is not None else None
        return res

    try:
        rec = _lookup(name, sport, kind, league, network, full_name=full_name)
        entry: Dict[str, Any] = dict(rec, ts=int(now)) if rec else {"url": None, "miss": "none", "ts": int(now)}
    except _RateLimited as e:
        entry = {"url": None, "miss": "429", "rateLimitedBy": str(e) or None, "ts": int(now)}
    except Exception:
        entry = {"url": None, "miss": "error", "ts": int(now)}
    if entry.get("miss") in ("error", "429") and cached and cached.get("url"):
        # A failed refresh keeps the stale hit (retried on the next run).
        entry = cached
    cache[key] = entry
    _cache_ver += 1
    return _public(entry) or _public(variant_hit) or _public(legacy)


def get_logo_url(team_name: str, sport: Optional[str] = None) -> Optional[str]:
    """Badge URL for a team or None (wrapper over resolve_media).

    Individual sports return None without any request: competitors are people,
    and their photos come from resolve_media(kind='photo')."""
    if not team_name or not team_name.strip():
        return None
    if sport and sport.strip().lower() in _INDIVIDUAL_SPORTS:
        return None
    rec = resolve_media(team_name, sport, "logo")
    return rec["url"] if rec else None


def get_logo_url_cached_only(team_name: str, sport: Optional[str] = None) -> Optional[str]:
    """Logo URL only from the cache – no network call."""
    if not team_name:
        return None
    rec = resolve_media(team_name, sport, "logo", network="none")
    return rec["url"] if rec else None


def media_for_page(matches: List[Dict[str, Any]], live_budget: int = LIVE_LOOKUPS_PER_REQUEST) -> List[Dict[str, Any]]:
    """Fill homeLogo/awayLogo + homeMedia/awayMedia for one API page.

    Cache only, plus at most *live_budget* TheSportsDB lookups for team names the
    cache has never seen (players are never looked up live). Nothing is written
    to disk."""
    cache = _load_file_cache()
    for m in matches:
        sport = m.get("sport")
        kind = _kind_for(sport)
        for side in ("home", "away"):
            try:
                name = m.get(f"{side}Team")
                pre = media_from_url(m.get(f"{side}Logo"))
                if pre:
                    m[f"{side}Logo"] = pre["url"]
                    m[f"{side}Media"] = pre
                    continue
                m[f"{side}Logo"] = ""
                m[f"{side}Media"] = None
                if not name:
                    continue
                rec = resolve_media(name, sport, kind, league=m.get("league"), network="none")
                if (not rec and kind == "logo" and live_budget > 0
                        and cache_key(name, sport, kind) not in cache):
                    live_budget -= 1
                    rec = resolve_media(name, sport, kind, network="tsdb")
                if rec:
                    m[f"{side}Logo"] = rec["url"]
                    m[f"{side}Media"] = rec
            except Exception:
                continue
    return matches


def split_match_teams(match_label: Optional[str]) -> Tuple[str, str]:
    """Split ``'Team A vs Team B'`` or ``'Team A - Team B'`` into ``(home, away)``."""
    if not match_label or not isinstance(match_label, str):
        return "", ""
    for sep in (" vs ", " VS ", " v ", " - ", " – "):
        if sep in match_label:
            left, right = match_label.split(sep, 1)
            return left.strip(), right.strip()
    return "", ""


def attach_cached_media(
    item: Dict[str, Any],
    *,
    sport: Optional[str] = None,
    home_name: Optional[str] = None,
    away_name: Optional[str] = None,
) -> Dict[str, Any]:
    """Attach cache-only ``homeMedia`` / ``awayMedia`` (never touches locked rows)."""
    if not isinstance(item, dict) or item.get("locked"):
        return item
    sp = sport or item.get("sport")
    kind = _kind_for(sp)
    h = home_name if home_name is not None else (item.get("homeTeam") or item.get("home"))
    a = away_name if away_name is not None else (item.get("awayTeam") or item.get("away"))
    if (not h or not a) and item.get("match"):
        sh, sa = split_match_teams(item.get("match"))
        h = h or sh
        a = a or sa
    if h:
        rec = resolve_media(str(h), sp, kind, network="none")
        if rec:
            item["homeMedia"] = rec
            if "homeLogo" in item or item.get("homeTeam"):
                item["homeLogo"] = rec["url"]
    if a:
        rec = resolve_media(str(a), sp, kind, network="none")
        if rec:
            item["awayMedia"] = rec
            if "awayLogo" in item or item.get("awayTeam"):
                item["awayLogo"] = rec["url"]
    return item


# ---------------------------------------------------------------------------
# Batch enrichment (legacy helper)
# ---------------------------------------------------------------------------

def enrich_matches_with_logos(matches: List[Dict[str, Any]]) -> None:
    """
    Add ``home_logo_url`` and ``away_logo_url`` to each match dict (in-place).

    Each unique team name hits the network at most once.
    """
    team_names: set = set()
    for m in matches:
        for k in ("home_team", "away_team"):
            if m.get(k):
                team_names.add(m[k])
    resolved: Dict[str, Optional[str]] = {name: get_logo_url(name) for name in team_names}
    for m in matches:
        m["home_logo_url"] = resolved.get(m.get("home_team", ""))
        m["away_logo_url"] = resolved.get(m.get("away_team", ""))


# ---------------------------------------------------------------------------
# Filler (media_cache.yml)
# ---------------------------------------------------------------------------

def migrate_legacy_cache() -> int:
    """Copy team_logos_cache.json hits (no sport recorded) to ``any|logo|<fold>``."""
    if not _LEGACY_CACHE_FILE.exists():
        return 0
    try:
        legacy = json.loads(_LEGACY_CACHE_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return 0
    cache = _load_file_cache()
    added = 0
    for name, v in legacy.items():
        url = (v or {}).get("url") if isinstance(v, dict) else None
        rec = media_from_url(url)
        key = f"any|logo|{fold(name, 'any')}"
        if rec and key not in cache:
            cache[key] = dict(rec, attributionUrl="https://www.thesportsdb.com",
                              ts=int((v or {}).get("ts") or time.time()))
            added += 1
    return added


def competitors(days: List[str], results_dir: Path) -> List[Tuple[str, str, Optional[str], bool]]:
    """(name, sport, league, qualifies) from results/matches_<day>_*.json, qualifying first."""
    seen: Dict[Tuple[str, str], Tuple[str, str, Optional[str], bool]] = {}
    for day in days:
        for f in sorted(results_dir.glob(f"matches_{day}_*.json")):
            try:
                data = json.loads(f.read_text(encoding="utf-8-sig"))
            except (json.JSONDecodeError, OSError):
                continue
            rows = data.get("matches") if isinstance(data, dict) else data
            file_sport = data.get("sport") if isinstance(data, dict) else None
            for m in rows or []:
                if not isinstance(m, dict):
                    continue
                sport = _sport_key(m.get("sport") or file_sport)
                if sport == "any":
                    continue
                for k in ("homeTeam", "awayTeam", "home_team", "away_team"):
                    name = (m.get(k) or "").strip()
                    if not name:
                        continue
                    key = (sport, fold(name, sport))
                    q = bool(m.get("qualifies"))
                    if key not in seen or (q and not seen[key][3]):
                        seen[key] = (name, sport, m.get("league"), q)
        for sf in sorted(results_dir.glob(f"standings_{day}_*.json")):
            try:
                sdata = json.loads(sf.read_text(encoding="utf-8-sig"))
            except (json.JSONDecodeError, OSError):
                continue
            for tbl in (sdata.get("tables") or {}).values():
                if not isinstance(tbl, dict):
                    continue
                sport = _sport_key(tbl.get("sport") or sdata.get("sport"))
                if sport == "any" or sport in PLAYER_SPORTS:
                    continue
                lg = tbl.get("league")
                for row in tbl.get("rows") or []:
                    if not isinstance(row, dict):
                        continue
                    name = (row.get("team") or "").strip()
                    if not name:
                        continue
                    key = (sport, fold(name, sport))
                    if key not in seen:
                        seen[key] = (name, sport, lg, False)
    return sorted(seen.values(), key=lambda c: (not c[3], c[1], c[0].lower()))


def livesport_matches_for_days(
    days: List[str],
    results_dir: Path,
) -> List[Tuple[str, str, str, str, bool]]:
    """Return ``(home, away, sport, match_url, qualifies)`` for LiveSport-linked matches,
    newest day first, qualifying first, round-robin interleaved across sports so no
    single sport starves the others."""
    seen_urls: set = set()
    by_bucket: Dict[Tuple[int, str], List[Tuple[str, str, str, str, bool]]] = {}
    # Process newest days first
    for day in sorted(days, reverse=True):
        for f in sorted(results_dir.glob(f"matches_{day}_*.json")):
            try:
                data = json.loads(f.read_text(encoding="utf-8-sig"))
            except (json.JSONDecodeError, OSError):
                continue
            rows = data.get("matches") if isinstance(data, dict) else data
            file_sport = data.get("sport") if isinstance(data, dict) else None
            for m in rows or []:
                if not isinstance(m, dict):
                    continue
                url = str(m.get("matchUrl") or m.get("livesportUrl") or "").strip()
                if "livesport.com" not in url or url in seen_urls:
                    continue
                sport = _sport_key(m.get("sport") or file_sport)
                if sport == "any":
                    continue
                home = str(m.get("homeTeam") or m.get("home_team") or "").strip()
                away = str(m.get("awayTeam") or m.get("away_team") or "").strip()
                if not home and not away:
                    continue
                seen_urls.add(url)
                q = bool(m.get("qualifies"))
                by_bucket.setdefault((0 if q else 1, sport), []).append((home, away, sport, url, q))

    out: List[Tuple[str, str, str, str, bool]] = []
    for tier in (0, 1):
        sports = sorted(sp for (t, sp) in by_bucket if t == tier)
        idx = 0
        while True:
            added_any = False
            for sp in sports:
                lst = by_bucket[(tier, sp)]
                if idx < len(lst):
                    out.append(lst[idx])
                    added_any = True
            if not added_any:
                break
            idx += 1
    return out


def _store_livesport_pair(
    cache: Dict[str, Dict[str, Any]],
    home: str,
    away: str,
    sport: str,
    ls_media: Dict[str, Dict[str, Any]],
    now: int,
) -> int:
    """Match LiveSport home/away records to our home/away names (handles reversed sides)
    and store into cache without overwriting existing valid URLs."""
    kind = _kind_for(sport)
    candidates = [rec for rec in (ls_media.get("home"), ls_media.get("away")) if rec]
    if not candidates:
        return 0

    def _side_score(local_name: str, ls_name: str) -> int:
        if not local_name or not ls_name:
            return 0
        lf = fold(local_name, sport)
        rf = fold(ls_name, sport)
        if lf == rf or lf == player_alternative(ls_name, sport):
            return 3
        ltoks = {w for w in lf.split() if len(w) > 1}
        rtoks = {w for w in rf.split() if len(w) > 1}
        return len(ltoks & rtoks)

    h_rec = ls_media.get("home")
    a_rec = ls_media.get("away")
    # Detect if LiveSport order is swapped relative to our match dict
    if h_rec and a_rec and home and away:
        direct = _side_score(home, h_rec.get("name", "")) + _side_score(away, a_rec.get("name", ""))
        swapped = _side_score(home, a_rec.get("name", "")) + _side_score(away, h_rec.get("name", ""))
        if swapped > direct:
            h_rec, a_rec = a_rec, h_rec

    added = 0
    for local_name, rec in ((home, h_rec), (away, a_rec)):
        if not local_name or not rec:
            continue
        if kind == "photo" and "/" in local_name:
            continue
        for alias in {local_name, rec.get("name", "")} - {""}:
            k = cache_key(alias, sport, kind)
            existing = cache.get(k)
            # Never clobber an existing valid image URL (keeps TheSportsDB/Wikimedia priority)
            if existing and existing.get("url") and allowed_media_url(existing.get("url")):
                continue
            cache[k] = {
                "url": rec["url"],
                "source": rec["source"],
                "license": rec.get("license"),
                "author": rec.get("author"),
                "attributionUrl": rec.get("attributionUrl"),
                "ts": now,
            }
            if alias == local_name:
                added += 1
    return added


def fill(days: List[str], budget_sec: float, results_dir: Path) -> Dict[str, int]:
    """Fill cache using two fast complementary phases:
    1. Fast concurrent LiveSport ``participantsData`` sweep (newest day first,
       qualifying first, round-robin across sports — fills ~90%+ of clubs &
       players without overwriting existing TheSportsDB/Wikimedia hits).
    2. TheSportsDB + Wikidata/Commons lookups for remaining uncached competitors
       (Forebet-only matches, table tennis players, national flags).
    """
    from concurrent.futures import ThreadPoolExecutor

    global _throttle
    _throttle = True
    started = time.time()
    stats = {
        "competitors": 0, "fresh": 0, "looked_up": 0, "hits": 0,
        "livesport_matches": 0, "livesport_hits": 0,
        "rate_limited": 0, "migrated": migrate_legacy_cache(), "skipped_budget": 0,
    }
    cache = _load_file_cache()
    ls_matches = livesport_matches_for_days(days, results_dir)

    # Map (sport, folded_name) -> match_url so Phase 2 can also extract full player names
    url_by_comp: Dict[Tuple[str, str], str] = {}
    for home, away, sport, murl, _q in ls_matches:
        for n in (home, away):
            if n:
                url_by_comp.setdefault((sport, fold(n, sport)), murl)

    # Phase 1 (up to 75% of budget): Fast polite parallel LiveSport sweep
    # Only touches matches where home OR away still lacks a valid cached URL.
    ls_deadline = started + budget_sec * 0.75
    pending_ls: List[Tuple[str, str, str, str]] = []
    seen_missing_keys: set = set()
    for home, away, sport, murl, _q in ls_matches:
        kind = _kind_for(sport)
        hk = cache_key(home, sport, kind) if home else ""
        ak = cache_key(away, sport, kind) if away else ""
        need_h = bool(home) and not (kind == "photo" and "/" in home) and not resolve_media(home, sport, kind, network="none") and hk not in seen_missing_keys
        need_a = bool(away) and not (kind == "photo" and "/" in away) and not resolve_media(away, sport, kind, network="none") and ak not in seen_missing_keys
        if not need_h and not need_a:
            continue
        if need_h:
            seen_missing_keys.add(hk)
        if need_a:
            seen_missing_keys.add(ak)
        pending_ls.append((home, away, sport, murl))

    # Fetch in small batches of 4 concurrent requests (fast yet gentle on LiveSport)
    _throttle = False
    batch_size = 4
    rate_hit = False
    with ThreadPoolExecutor(max_workers=batch_size) as pool:
        for i in range(0, len(pending_ls), batch_size):
            if rate_hit or time.time() > ls_deadline:
                stats["skipped_budget"] += max(0, len(pending_ls) - i)
                break
            chunk = pending_ls[i : i + batch_size]
            futs = [(item, pool.submit(fetch_livesport_match_media, item[3])) for item in chunk]
            now_ts = int(time.time())
            for (home, away, sport, _murl), fut in futs:
                try:
                    ls_media = fut.result()
                    stats["livesport_matches"] += 1
                    added = _store_livesport_pair(cache, home, away, sport, ls_media, now_ts)
                    stats["livesport_hits"] += added
                    stats["hits"] += added
                except _RateLimited:
                    stats["rate_limited"] += 1
                    rate_hit = True
                except Exception:
                    continue
            time.sleep(0.08)

    # Phase 2 (remaining budget): TheSportsDB + Wikidata/Commons for anything still missing
    _throttle = True
    all_comps = competitors(days, results_dir)
    for name, sport, league, _q in all_comps:
        stats["competitors"] += 1
        kind = _kind_for(sport)
        if kind == "photo" and "/" in name:
            continue
        k = cache_key(name, sport, kind)
        existing = cache.get(k)
        if existing and existing.get("url") and allowed_media_url(existing.get("url")):
            stats["fresh"] += 1
            continue
        if _fresh(existing, time.time()):
            stats["fresh"] += 1
            continue
        if time.time() - started > budget_sec:
            stats["skipped_budget"] += 1
            continue
        full_name = (
            match_full_player_name(name, sport, url_by_comp.get((sport, fold(name, sport))))
            if kind == "photo"
            else None
        )
        rec = resolve_media(name, sport, kind, league=league, network="full", force=True, full_name=full_name)
        stats["looked_up"] += 1
        entry = cache.get(k) or {}
        if not rec and entry.get("miss") == "429":
            stats["rate_limited"] += 1
            src = entry.get("rateLimitedBy") or "thesportsdb"
            _MIN_INTERVAL[src] = min(6.0, _MIN_INTERVAL.get(src, 1.0) * 1.5)
            if time.time() + 65 < started + budget_sec:
                time.sleep(60)
                rec = resolve_media(name, sport, kind, league=league, network="full", force=True, full_name=full_name)
        if rec:
            stats["hits"] += 1

    save_media_cache()
    _throttle = False
    return stats


def totals_competitors(totals_path: Path = _ROOT / "outputs" / "totals_btts.json") -> List[Tuple[str, str, Optional[str], bool]]:
    """Return unique (name, sport, league, True) competitors from outputs/totals_btts.json (or encrypted Pro vault)."""
    raw = None
    try:
        from tools import pro_vault
        vault_p = totals_path.parent / "vault" / (totals_path.stem + ".enc")
        dec = pro_vault.read_vault(vault_p)
        if isinstance(dec, dict):
            raw = dec
    except Exception:
        pass
    if raw is None:
        if not totals_path.exists():
            return []
        try:
            raw = json.loads(totals_path.read_text(encoding="utf-8"))
        except Exception:
            return []
    seen: Dict[Tuple[str, str], Tuple[str, str, Optional[str], bool]] = {}
    for d in (raw.get("days") or [])[:3]:
        for p in d.get("picks") or []:
            sp = _sport_key(p.get("sport"))
            if sp == "any":
                continue
            for side in ("home", "away"):
                nm = str(p.get(side) or "").strip()
                if not nm:
                    continue
                k = (sp, fold(nm, sp))
                if k not in seen:
                    seen[k] = (nm, sp, p.get("league"), True)
    return sorted(seen.values(), key=lambda c: (c[1], c[0].lower()))


def fill_totals_media(budget_sec: float = 120.0, results_dir: Path = _ROOT / "results") -> Dict[str, int]:
    """Resolve missing logos & player photos for every competitor on /totals.

    Phase 1 (fast 4x parallel): cross-match missing /totals competitors against recent
      ``results/matches_*.json`` LiveSport URLs and pull their 100x100 badges/photos.
    Phase 2 (remaining budget): Wikidata P154/P18 + TheSportsDB fallback.
    """
    from concurrent.futures import ThreadPoolExecutor

    global _throttle
    started = time.time()
    cache = _load_file_cache()
    comps = totals_competitors()
    stats = {
        "competitors": len(comps),
        "already_resolved": 0,
        "livesport_matches": 0,
        "livesport_hits": 0,
        "looked_up": 0,
        "hits": 0,
        "skipped_budget": 0,
    }

    missing: List[Tuple[str, str, Optional[str]]] = []
    for name, sport, league, _q in comps:
        kind = _kind_for(sport)
        if kind == "photo" and "/" in name:
            continue
        if resolve_media(name, sport, kind, league=league, network="none"):
            stats["already_resolved"] += 1
            continue
        missing.append((name, sport, league))

    # Phase 1: Fast LiveSport matchUrl recovery from recent results/matches_*.json (newest first)
    if missing and results_dir.exists():
        ls_exact: Dict[Tuple[str, str], Tuple[str, str, str, str]] = {}
        ls_toks: Dict[str, List[Tuple[frozenset, Tuple[str, str, str, str]]]] = {}
        need_exact = {(sp, fold(nm, sp)) for nm, sp, _ in missing}
        for f in sorted(results_dir.glob("matches_*.json"), reverse=True)[:120]:
            try:
                data = json.loads(f.read_text(encoding="utf-8-sig"))
            except (json.JSONDecodeError, OSError):
                continue
            rows = data.get("matches") if isinstance(data, dict) else data
            fsp = data.get("sport") if isinstance(data, dict) else None
            for m in rows or []:
                if not isinstance(m, dict):
                    continue
                url = str(m.get("matchUrl") or m.get("livesportUrl") or "").strip()
                if "livesport.com" not in url:
                    continue
                sp = _sport_key(m.get("sport") or fsp)
                if sp == "any":
                    continue
                h = str(m.get("homeTeam") or m.get("home_team") or "").strip()
                a = str(m.get("awayTeam") or m.get("away_team") or "").strip()
                for nm in (h, a):
                    if not nm:
                        continue
                    fk = fold(nm, sp)
                    if fk and (sp, fk) not in ls_exact:
                        rec_t = (h, a, sp, url)
                        ls_exact[(sp, fk)] = rec_t
                        toks = frozenset(t for t in fk.split() if len(t) > 2)
                        if toks:
                            ls_toks.setdefault(sp, []).append((toks, rec_t))
                    alt = player_alternative(nm, sp) if _kind_for(sp) == "photo" else ""
                    if alt and (sp, alt) not in ls_exact:
                        ls_exact[(sp, alt)] = (h, a, sp, url)
            if need_exact <= set(ls_exact.keys()):
                break

        # Pick unique LiveSport URLs covering missing /totals competitors
        url_jobs: Dict[str, Tuple[str, str, str, List[Tuple[str, str]]]] = {}
        for name, sport, _league in missing:
            fk = fold(name, sport)
            hit = ls_exact.get((sport, fk))
            if not hit and _kind_for(sport) == "photo":
                alt = player_alternative(name, sport)
                if alt:
                    hit = ls_exact.get((sport, alt))
                if not hit:
                    parts = [p for p in fk.split() if p]
                    if len(parts) >= 2:
                        for cand in (f"{parts[-1]} {parts[0][0]}", f"{parts[0]} {parts[-1][0]}"):
                            if (sport, cand) in ls_exact:
                                hit = ls_exact[(sport, cand)]
                                break
            if not hit:
                ntoks = frozenset(t for t in fk.split() if len(t) > 2)
                if ntoks:
                    cands = [v for toks, v in ls_toks.get(sport, []) if ntoks <= toks or toks <= ntoks]
                    if len(cands) == 1:
                        hit = cands[0]
            if hit:
                lh, la, lsp, lurl = hit
                if lurl not in url_jobs:
                    url_jobs[lurl] = (lh, la, lsp, [])
                url_jobs[lurl][3].append((name, sport))

        # Budget Phase 1 from *now* so disk scan time never starves network fetches
        ls_deadline = max(time.time() + min(45.0, budget_sec * 0.65), started + budget_sec * 0.70)
        job_list = list(url_jobs.items())
        _throttle = False
        rate_hit = False
        batch_size = 4
        with ThreadPoolExecutor(max_workers=batch_size) as pool:
            for i in range(0, len(job_list), batch_size):
                if rate_hit or time.time() > ls_deadline:
                    break
                chunk = job_list[i : i + batch_size]
                futs = [(item, pool.submit(fetch_livesport_match_media, item[0])) for item in chunk]
                now_ts = int(time.time())
                for (_url, (lh, la, lsp, extras)), fut in futs:
                    try:
                        ls_media = fut.result()
                        stats["livesport_matches"] += 1
                        added = _store_livesport_pair(cache, lh, la, lsp, ls_media, now_ts)
                        # Also alias under the exact /totals competitor spelling
                        for extra_name, extra_sp in extras:
                            if not resolve_media(extra_name, extra_sp, network="none"):
                                added += _store_livesport_pair(
                                    cache, extra_name, "", extra_sp,
                                    _pick_matching_side(extra_name, extra_sp, ls_media),
                                    now_ts,
                                )
                        stats["livesport_hits"] += added
                        stats["hits"] += added
                    except _RateLimited:
                        rate_hit = True
                    except Exception:
                        continue
                time.sleep(0.06)

    # Phase 2: Wikidata + TheSportsDB for anything still unresolved
    _throttle = True
    for name, sport, league in missing:
        kind = _kind_for(sport)
        if resolve_media(name, sport, kind, league=league, network="none"):
            continue
        if time.time() - started > budget_sec:
            stats["skipped_budget"] += 1
            continue
        rec = resolve_media(name, sport, kind, league=league, network="full", force=True)
        stats["looked_up"] += 1
        if rec:
            stats["hits"] += 1
    save_media_cache()
    _throttle = False
    return stats


def _tsdb_league_lookup(league_id: str) -> Optional[Dict[str, Any]]:
    url = f"{_SPORTSDB_BASE}/{_API_KEY}/lookupleague.php?id={urllib.parse.quote(str(league_id))}"
    data = _get_json(url, "thesportsdb")
    leagues = (data or {}).get("leagues") or []
    if not leagues or not isinstance(leagues[0], dict):
        return None
    row = leagues[0]
    badge = _normalize_media_url(row.get("strBadge") or row.get("strLogo"))
    if not allowed_media_url(badge):
        return None
    return {
        "url": badge,
        "source": "thesportsdb",
        "license": None,
        "author": None,
        "attributionUrl": None,
    }


def _tsdb_league_by_country(league: str, sport: str, country: str) -> Optional[Dict[str, Any]]:
    ct = _league_country_key(country, sport)
    tsdb_sport = _TSDB_LEAGUE_SPORT_MAP.get(sport)
    if ct == "_" or not tsdb_sport:
        return None
    ck = (country.strip().lower(), tsdb_sport)
    items = _tsdb_country_leagues_cache.get(ck)
    if items is None:
        q = urllib.parse.urlencode({"c": country.strip(), "s": tsdb_sport})
        data = _get_json(f"{_SPORTSDB_BASE}/{_API_KEY}/search_all_leagues.php?{q}", "thesportsdb")
        raw = (data or {}).get("countries") or (data or {}).get("leagues") or []
        items = [x for x in raw if isinstance(x, dict)]
        _tsdb_country_leagues_cache[ck] = items
    target = fold(league, sport)
    if not target:
        return None
    target_toks = {t for t in target.split() if len(t) > 1}
    best: Optional[Tuple[int, Dict[str, Any]]] = None
    for row in items:
        badge = _normalize_media_url(row.get("strBadge"))
        if not allowed_media_url(badge):
            continue
        names = [row.get("strLeague") or ""]
        alt = row.get("strLeagueAlternate") or ""
        if alt:
            names.extend(x.strip() for x in str(alt).split(",") if x.strip())
        for nm in names:
            nf = fold(nm, sport)
            if not nf:
                continue
            score = 0
            if nf == target:
                score = 100
            elif nf == f"{ct} {target}" or target == f"{ct} {nf}":
                score = 95
            elif len(target) >= 4 and (nf.endswith(f" {target}") or target in nf):
                ntoks = {t for t in nf.split() if len(t) > 1}
                overlap = len(target_toks & ntoks)
                if overlap >= max(1, len(target_toks)):
                    score = 70 - abs(len(ntoks) - len(target_toks))
            if score and (best is None or score > best[0]):
                best = (score, {
                    "url": badge,
                    "source": "thesportsdb",
                    "license": None,
                    "author": None,
                    "attributionUrl": None,
                })
    return best[1] if best else None


def _wikidata_league(league: str, sport: str, country: str) -> Optional[Dict[str, Any]]:
    ct = _league_country_key(country, sport)
    lg_clean = str(league or "").strip()
    if not lg_clean:
        return None
    query = f"{country.strip()} {lg_clean}" if ct != "_" and country.strip().lower() not in lg_clean.lower() else lg_clean
    ids = _wd_search(query, [])
    if not ids:
        return None
    entities = _wd_entities(ids[:4])
    comp_hints = ("league", "cup", "championship", "tournament", "division", "liga", "serie", "bundesliga", "premiership", "competition", "association", "super")
    sport_hint = sport.replace("_", " ")
    for qid in ids[:4]:
        ent = entities.get(qid)
        if not isinstance(ent, dict):
            continue
        desc = str(((ent.get("descriptions") or {}).get("en") or {}).get("value") or "").lower()
        labels = " ".join(n.lower() for n in _wd_names(ent))
        blob = f"{labels} {desc}"
        if not any(h in blob for h in comp_hints):
            continue
        # Reject wrong-country homonyms strictly
        if ct != "_" and ct not in fold(blob, sport):
            continue
        if sport_hint == "football" and not any(w in blob for w in ("football", "soccer", "uefa", "fifa", "liga", "league", "cup")):
            continue
        if sport_hint == "basketball" and not any(w in blob for w in ("basketball", "nba", "euroleague", "eurocup", "acb", "basket", "baloncesto", "pallacanestro", "bsl")):
            continue
        if sport_hint == "hockey" and not any(w in blob for w in ("hockey", "nhl", "khl", "shl", "liiga", "ice", "extraliga")):
            continue
        if sport_hint == "baseball" and not any(w in blob for w in ("baseball", "mlb", "world series", "npb")):
            continue
        if sport_hint == "volleyball" and not any(w in blob for w in ("volleyball", "plusliga", "volley")):
            continue
        if sport_hint == "handball" and not any(w in blob for w in ("handball", "ehf", "hbl")):
            continue
        if sport_hint == "rugby" and not any(w in blob for w in ("rugby", "six nations", "top 14", "urc")):
            continue
        if sport_hint == "american football" and not any(w in blob for w in ("american football", "nfl", "ncaa", "college football")):
            continue
        fn = _wd_file(ent, "P154")
        if fn:
            rec = _commons_file(fn)
            if rec:
                return rec
    return None


def resolve_league_media(
    league: str,
    sport: Optional[str] = None,
    country: Optional[str] = None,
    *,
    network: str = "none",
    force: bool = False,
) -> Optional[Dict[str, Any]]:
    """Country-scoped competition crest/badge as ``{url, source, license, author,
    attributionUrl}``, or None. Never mixes homonymous leagues across countries."""
    if not league or not str(league).strip():
        return None
    sp = _sport_key(sport)
    ct = _league_country_key(country, sp)
    lg_fold = fold(league, sp)
    if not lg_fold:
        return None

    cache = _load_file_cache()
    key = league_cache_key(league, sp, country)
    now = time.time()
    cached = cache.get(key)

    global_fallback = None
    if ct == "_" or lg_fold in _UNAMBIGUOUS_GLOBAL_LEAGUES:
        gk = f"{sp}|league|_|{lg_fold}"
        if gk != key:
            gc = cache.get(gk)
            if gc and gc.get("url"):
                global_fallback = gc

    if cached and _fresh(cached, now) and not force:
        return _public(cached) or _public(global_fallback)
    if network == "none":
        return (_public(cached) if cached and cached.get("url") else None) or _public(global_fallback)

    rec = None
    rate_limited_by: Optional[str] = None
    try:
        tid = _TSDB_LEAGUE_IDS.get((sp, ct, lg_fold)) or (
            _TSDB_LEAGUE_IDS.get((sp, "_", lg_fold)) if (ct == "_" or lg_fold in _UNAMBIGUOUS_GLOBAL_LEAGUES) else None
        )
        if tid:
            try:
                rec = _tsdb_league_lookup(tid)
            except _RateLimited as e:
                rate_limited_by = str(e) or "thesportsdb"
        if not rec and ct != "_" and not rate_limited_by:
            try:
                rec = _tsdb_league_by_country(league, sp, str(country or ""))
            except _RateLimited as e:
                rate_limited_by = str(e) or "thesportsdb"
        if not rec:
            rec = _wikidata_league(league, sp, str(country or ""))
        if rec:
            entry: Dict[str, Any] = dict(rec, ts=int(now))
        elif rate_limited_by:
            entry = {"url": None, "miss": "429", "rateLimitedBy": rate_limited_by, "ts": int(now)}
        else:
            entry = {"url": None, "miss": "none", "ts": int(now)}
    except _RateLimited as e:
        entry = {"url": None, "miss": "429", "rateLimitedBy": str(e) or None, "ts": int(now)}
    except Exception:
        entry = {"url": None, "miss": "error", "ts": int(now)}
    if entry.get("miss") in ("error", "429") and cached and cached.get("url"):
        entry = cached
    cache[key] = entry
    global _cache_ver
    _cache_ver += 1
    return _public(entry) or _public(global_fallback)


def standings_leagues(results_dir: Path, max_days: int = 7) -> List[Tuple[str, str, str, int]]:
    """Return unique (sport, country, league, row_count) from recent standings snapshots + curated list."""
    seen: Dict[Tuple[str, str, str], Tuple[str, str, str, int]] = {}
    if results_dir.exists():
        files = sorted(results_dir.glob("standings_*.json"), reverse=True)
        dates_seen: set = set()
        for f in files:
            m = re.match(r"^standings_(\d{4}-\d{2}-\d{2})_", f.name)
            if m:
                dates_seen.add(m.group(1))
                if len(dates_seen) > max_days:
                    break
            try:
                data = json.loads(f.read_text(encoding="utf-8-sig"))
            except (json.JSONDecodeError, OSError):
                continue
            for t in (data.get("tables") or {}).values():
                if not isinstance(t, dict):
                    continue
                sp = _sport_key(t.get("sport") or data.get("sport"))
                lg = str(t.get("league") or "").strip()
                ctry = str(t.get("country") or "").strip()
                rc = int(t.get("rowCount") or len(t.get("rows") or []))
                if not lg or sp == "any":
                    continue
                k = (sp, _league_country_key(ctry, sp), fold(lg, sp))
                if k not in seen or rc > seen[k][3]:
                    seen[k] = (sp, ctry, lg, rc)
    return sorted(seen.values(), key=lambda x: (-x[3], x[0], x[1].lower(), x[2].lower()))


def fill_leagues(budget_sec: float = 120.0, results_dir: Path = _ROOT / "results") -> Dict[str, int]:
    """Fill country-scoped competition crests in outputs/media_cache.json."""
    global _throttle
    _throttle = True
    started = time.time()
    _load_file_cache()
    stats = {"curated": 0, "snapshot_leagues": 0, "fresh": 0, "looked_up": 0, "hits": 0, "skipped_budget": 0}

    # Phase 1: curated major world leagues (fast deterministic ID lookups, Wikidata fallback on 429)
    curated_items = [
        (sp, "" if ct == "_" else ct.title(), lg, tid)
        for (sp, ct, lg), tid in _TSDB_LEAGUE_IDS.items()
    ]
    stats["curated"] = len(curated_items)
    seen_tids: Dict[str, Dict[str, Any]] = {}
    tsdb_limited = False
    for sp, ctry, lg, tid in curated_items:
        key = league_cache_key(lg, sp, ctry)
        existing = _mem_cache.get(key)
        if existing and existing.get("url") and _fresh(existing, time.time()):
            stats["fresh"] += 1
            continue
        if tid in seen_tids:
            _mem_cache[key] = dict(seen_tids[tid])
            stats["hits"] += 1
            continue
        if time.time() - started > budget_sec:
            stats["skipped_budget"] += 1
            continue
        try:
            rec = None if tsdb_limited else _tsdb_league_lookup(tid)
            if not rec:
                rec = _wikidata_league(lg, sp, ctry)
            stats["looked_up"] += 1
            if rec:
                entry = dict(rec, ts=int(time.time()))
                _mem_cache[key] = entry
                seen_tids[tid] = entry
                stats["hits"] += 1
        except _RateLimited:
            tsdb_limited = True
            try:
                rec = _wikidata_league(lg, sp, ctry)
                stats["looked_up"] += 1
                if rec:
                    entry = dict(rec, ts=int(time.time()))
                    _mem_cache[key] = entry
                    seen_tids[tid] = entry
                    stats["hits"] += 1
            except Exception:
                continue
        except Exception:
            continue

    # Phase 2: active leagues from recent standings_*.json snapshots (skip if TSDB rate-limited)
    snap_leagues = standings_leagues(results_dir)
    stats["snapshot_leagues"] = len(snap_leagues)
    if not tsdb_limited:
        for sp, ctry, lg, _rc in snap_leagues:
            key = league_cache_key(lg, sp, ctry)
            existing = _mem_cache.get(key)
            if existing and existing.get("url") and _fresh(existing, time.time()):
                stats["fresh"] += 1
                continue
            if time.time() - started > budget_sec:
                stats["skipped_budget"] += 1
                continue
            rec = resolve_league_media(lg, sp, ctry, network="full")
            stats["looked_up"] += 1
            if rec:
                stats["hits"] += 1
            elif (_mem_cache.get(key) or {}).get("miss") == "429":
                tsdb_limited = True
                _mem_cache.pop(key, None)
                break

    save_media_cache()
    _throttle = False
    return stats


def _pick_matching_side(name: str, sport: str, ls_media: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Select the single home/away LiveSport media record matching *name*."""
    nf = fold(name, sport)
    ntoks = {w for w in nf.split() if len(w) > 1}
    best_rec = None
    best_sc = 0
    for rec in (ls_media.get("home"), ls_media.get("away")):
        if not rec:
            continue
        rf = fold(rec.get("name", ""), sport)
        sc = 0
        if nf == rf or nf == player_alternative(rec.get("name", ""), sport):
            sc = 10
        else:
            rtoks = {w for w in rf.split() if len(w) > 1}
            sc = len(ntoks & rtoks)
            if sc == 0 and ntoks and rtoks:
                # Check surname match for tennis players
                if (nf.split()[-1] in rtoks) or (nf.split()[0] in rtoks):
                    sc = 1
        if sc > best_sc:
            best_sc = sc
            best_rec = rec
    return {"home": best_rec} if best_rec else {}


def _main(argv: List[str]) -> int:
    import argparse
    from datetime import datetime, timedelta, timezone
    ap = argparse.ArgumentParser(description="Fill outputs/media_cache.json (logos/photos).")
    ap.add_argument("--fill", action="store_true")
    ap.add_argument("--fill-totals", action="store_true", help="Fill logos/photos for outputs/totals_btts.json")
    ap.add_argument("--fill-leagues", action="store_true", help="Fill country-scoped league/cup badges")
    ap.add_argument("--days", default="", help="comma-separated YYYY-MM-DD (default: today+tomorrow UTC)")
    ap.add_argument("--budget-sec", type=float, default=300.0)
    ap.add_argument("--results-dir", default=str(_ROOT / "results"))
    a = ap.parse_args(argv)
    if not a.fill and not a.fill_totals and not a.fill_leagues:
        ap.error("one of --fill, --fill-totals, or --fill-leagues is required")
    if a.fill_leagues:
        lst = fill_leagues(budget_sec=min(a.budget_sec, 180.0), results_dir=Path(a.results_dir))
        print("media cache leagues: " + ", ".join(f"{k}={v}" for k, v in lst.items()) + f", entries={len(_mem_cache)}")
        if not a.fill and not a.fill_totals:
            return 0
    if a.fill_totals:
        st = fill_totals_media(budget_sec=a.budget_sec, results_dir=Path(a.results_dir))
        print("media cache totals: " + ", ".join(f"{k}={v}" for k, v in st.items()) + f", entries={len(_mem_cache)}")
        if not a.fill:
            return 0
    today = datetime.now(timezone.utc).date()
    days = [d.strip() for d in a.days.split(",") if d.strip()] or \
        [today.isoformat(), (today + timedelta(days=1)).isoformat()]
    for d in days:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
            print(f"bad day {d!r}")
            return 1
    stats = fill(days, a.budget_sec, Path(a.results_dir))
    print(f"media cache {days}: " + ", ".join(f"{k}={v}" for k, v in stats.items())
          + f", entries={len(_mem_cache)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
