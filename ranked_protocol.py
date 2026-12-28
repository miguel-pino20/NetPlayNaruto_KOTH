"""Tourney UN6 queue protocol shared by desktop and Android."""
from datetime import datetime

from discord_auth import AccountError
from koth_client import DEFAULT_URL

PATH = "/api/netplay/ranked/un6/queue/"
RULES = "un6-s0-v1"
ROUTES = {"p2p": "P2P", "netplay": "Netplay", "zerotier": "ZeroTier"}


def request(api_call, session, action, ticket=None, offer=None, extra=None):
    body = dict(game="UN6", action=action, protocol=8)
    if action != "status":
        body["ticket"] = ticket
    if action == "join":
        body.update(rules=RULES)
    if extra:
        body.update(extra)
    if action in ("accept", "reject", "report", "play"):
        body["offer"] = offer
    try:
        result = api_call(DEFAULT_URL, "POST", PATH, body, timeout=5, follow_redirects=False,
                          extra_headers={"X-Netplay-Session": session})
    except AccountError as exc:
        if exc.code == 409:
            return str(exc).split(": ")[-1]
        if exc.code in (404, 405):
            return "update"
        if exc.code in (401, 403):
            return "login"
        if exc.code == 400:
            return "invalid"
        raise
    season = result.get("season")
    if season is not None:
        if (not isinstance(season, dict) or type(season.get("official")) is not bool
                or season.get("state") not in ("active", "scheduled", "paused", "closed")
                or not isinstance(season.get("name"), str)
                or any(type(season.get(k)) is not int or season[k] < 0
                       for k in ("id", "number", "winner", "participant"))):
            return "update"
    if result.get("simulation") is not (not (season and season["official"])) or result.get("game") != "UN6" or result.get("rules") != RULES:
        return "update"
    state = result["state"]
    if state != "idle" and result.get("protocol") != 8:
        return "update"
    if state not in ("idle", "searching", "reserved", "ready", "measuring", "checking") or not isinstance(result["counts"]["searching"], int):
        raise ValueError("queue response")
    stamp = datetime.fromisoformat(result["server_time"].replace("Z", "+00:00"))
    for field in ("joined", "deadline"):
        if field in result:
            result[field] = (datetime.fromisoformat(result[field].replace("Z", "+00:00")) - stamp).total_seconds()
    if state != "idle" and "joined" not in result:
        raise ValueError("missing joined")
    if state in ("reserved", "ready") and not (result.get("offer") and "deadline" in result
                                                and set(result["methods"]).intersection(ROUTES)):
        raise ValueError("invalid offer")
    return result


def failure_reason(series):
    """Describe the observed event without assigning responsibility."""
    from i18n import tr
    status = series["status"]
    source = series.get("failure_source")
    if status == "closed" and source in ("session", "process"):
        return tr("ft2." + source)
    if status == "network" and source == "startup_timeout":
        return tr("ft2.startup_timeout")
    return tr("ft2." + status)
