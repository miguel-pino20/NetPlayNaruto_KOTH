"""Shared desktop and Android progress goals and history fallback."""
from collections import Counter

MISSION_GOALS = (("total", 3), ("wins", 5))


def read_stats(fetch, cancelled, *, include_favorites=True):
    counts = Counter()
    characters = Counter()
    victories = Counter()
    portraits = {}
    page = 1
    while not cancelled.is_set():
        data = fetch("history/?summary=1" if page == 1 else f"history/?page={page}")
        # Older Tourney versions ignore summary and return the first page.
        if page == 1 and "stats" in data:
            return data["stats"]
        if (type(data["page"]) is not int or data["page"] != page
                or type(data["pages"]) is not int or data["pages"] < page
                or not isinstance(data["fights"], list)):
            raise ValueError("History changed during loading")
        for fight in data["fights"]:
            counts[{"Victoria": "wins", "Derrota": "losses", "Empate": "draws"}[fight["outcome"]]] += 1
            # Missions need only outcomes, even if player details are missing.
            if not include_favorites:
                continue
            players = fight["players"]
            rivals = [i for i, player in enumerate(players) if player["name"] == fight["rival"]]
            if len(players) != 2 or len(rivals) != 1:
                continue
            own = players[1 - rivals[0]]
            name = (own.get("character") or "").strip()
            if name:
                characters[name] += 1
                if fight["outcome"] == "Victoria":
                    victories[name] += 1
                if own.get("portrait"):
                    portraits[name] = own["portrait"]
        if page >= data["pages"]:
            break
        page += 1
    total = sum(counts.values())
    favorites = [
        dict(name=name, uses=uses, wins=victories[name], rate=100 * victories[name] / uses,
             portrait=portraits.get(name))
        for name, uses in characters.most_common(5)
    ]
    return dict(total=total, wins=counts["wins"], losses=counts["losses"],
                rate=100 * counts["wins"] / total if total else 0, favorites=favorites)
