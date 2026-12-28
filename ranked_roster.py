"""Shared validation of UN6 ratings and lineups returned by Tourney."""
import json
from pathlib import Path

TRANSFORMATIONS = frozenset(range(47, 57)) | {73, 75}


def parse_roster(data):
    rows = data.get("characters") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        return [], "roster.error", [], None
    catalog = json.loads(Path(__file__).with_name("chars_un6.json").read_text(encoding="utf8"))["characters"]
    seen = set()
    for row in rows:
        cid = row.get("id") if isinstance(row, dict) else None
        if (type(cid) is not int or cid in seen or str(cid) not in catalog
                or row.get("code") != catalog[str(cid)]["code"]
                or not isinstance(row.get("name"), str) or not row["name"].strip()):
            return [], "roster.error", [], None
        seen.add(cid)
    rows = [row for row in rows if row["id"] not in TRANSFORMATIONS]
    saved = data.get("lineup")
    if saved is None:
        return [], "lineup.update", [], None
    if (not isinstance(saved, list) or len(saved) not in (0, 5)
            or any(cid is not None and type(cid) is not int for cid in saved)):
        return [], "roster.error", [], None
    saved = [cid if cid == 0 or cid not in saved[:i] else None for i, cid in enumerate(saved)]
    shuffle = data.get("shuffle")
    if shuffle is not None and type(shuffle) is not bool:
        return [], "roster.error", [], None
    if rows and shuffle is not None:
        from i18n import tr
        rows.insert(0, dict(id=0, code="?", name=tr("lineup.random")))
    return rows, None if rows else "roster.empty", saved, shuffle


COLORS = ("#efac78", "#4bd795", "#53adff", "#b28efa", "#ff6574",
          "#90a3bc", "#ff9442", "#ffd060", "#65e3ef", "#e09aff")


BADGES = ("academy", "genin", "chunin", "tokubetsu_jonin", "jonin",
          "anbu", "sannin", "kage", "legendary_kage", "shinobi_god")
DIVISION_STARS = {"III": 1, "II": 2, "I": 3}


TITLES = ("Estudiante de Academia", "Genin", "Chūnin", "Tokubetsu Jōnin", "Jōnin",
          "ANBU", "Sannin", "Kage", "Kage legendario", "Dios Shinobi")


def validate_rating(data):
    try:
        if data["game"] != "UN6" or type(data["placed"]) is not bool:
            return None, "rank.update"
        for key in ("season", "placement_total", "placement_count", "wins", "losses", "streak", "best_streak"):
            if type(data[key]) is not int or data[key] < 0:
                return None, "rank.update"
        if not data["placement_total"] or data["placement_count"] > data["placement_total"]:
            return None, "rank.update"
        if data["placed"] != (data["placement_count"] == data["placement_total"]):
            return None, "rank.update"
        if data.get("provisional_rank") is not None and not isinstance(data["provisional_rank"], str):
            return None, "rank.update"
        if data["placed"]:
            rank = data["rank"]
            if not (0 <= rank["tier"] < len(TITLES) and isinstance(rank["tier"], int)
                    and isinstance(rank["name"], str) and rank["division"] in ("I", "II", "III")
                    and isinstance(data["pc"], int)
                    and (rank["remaining"] is None or 0 <= rank["progress"] < 100)):
                return None, "rank.update"
    except (KeyError, TypeError, ValueError):
        return None, "rank.update"
    return data, None


def roster_move(index, count, columns, size, key):
    if key in ("previous", "next"):
        page = (index // size + (-1 if key == "previous" else 1)) % ((count-1)//size+1)
        return min(count-1, page*size + index % size)
    if key == "left" and index % columns == 0:
        return index
    if key == "right" and index % columns == columns-1:
        return index
    target = index + {"left": -1, "right": 1, "up": -columns, "down": columns}.get(key, 0)
    return target if 0 <= target < count else index
