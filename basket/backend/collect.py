"""Data Collector. ESPN public JSON, sequential requests and disk cache."""
import json
import time
import urllib.request
import urllib.error
from datetime import datetime, timedelta, UTC
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/"
CACHE = Path("data")
last = 0


def fetch(kind, key, ttl):
    global last
    CACHE.mkdir(exist_ok=True)
    file = CACHE / f"{kind}-{key}.json"
    if file.exists() and time.time() - file.stat().st_mtime < ttl:
        return json.loads(file.read_bytes()), file.stat().st_mtime
    time.sleep(max(0, last + 1 - time.monotonic()))
    last = time.monotonic()
    param = "event" if kind == "summary" else "dates"
    with urllib.request.urlopen(f"{ROOT}{kind}?{param}={key}", timeout=15) as result:
        raw = result.read()
    obj = json.loads(raw)
    tmp = file.with_suffix(".tmp")
    tmp.write_bytes(raw)
    tmp.replace(file)
    return obj, file.stat().st_mtime


def stream(days=56, errors=None):
    today = datetime.now(ZoneInfo("America/New_York")).date()
    for offset in range(2, -days-1, -1):
        key = (today + timedelta(days=offset)).strftime("%Y%m%d")
        try:
            board, _ = fetch("scoreboard", key, 900 if offset >= -1 else 604800)
            for e in board["events"]:
                state = e["status"]["type"]["state"]
                if state == "post" and not e["status"]["type"]["completed"]:
                    continue
                try:
                    detail, stamp = fetch("summary", e["id"], 900 if offset >= -1 else 2592000)
                    if state == "post" and not detail.get("boxscore", {}).get("players"):
                        detail, stamp = fetch("summary", e["id"], 900)
                    yield e, detail, datetime.fromtimestamp(stamp, UTC)
                except (OSError, ValueError, KeyError) as err:
                    if isinstance(err, urllib.error.HTTPError) and err.code in (403,429):
                        raise
                    if errors is not None:
                        errors.append(f"{e['id']} {err}")
                    yield e, {}, None
        except (OSError, ValueError, KeyError) as err:
            print(key, err, flush=True)
            if errors is not None:
                errors.append(f"{key} {err}")
            if isinstance(err, urllib.error.HTTPError) and err.code in (403,429):
                break


if __name__ == "__main__":
    for event, box, stamp in stream():
        print(event["shortName"], stamp, flush=True)

def decimal(value):
    if not value or abs(value) < 100:
        return None
    return round(1 + (value / 100 if value > 0 else -100 / value), 4)


def news(detail):
    return [dict(team=t["team"]["abbreviation"], name=i["athlete"]["displayName"],
                 player=i["athlete"]["id"], status=i.get("status", "Inconnu"), date=i.get("date"))
            for t in detail.get("injuries", []) for i in t.get("injuries", []) if i.get("athlete")]


def normalize(event, detail, stamp):
    teams = {c["homeAway"]: c for c in event["competitions"][0]["competitors"]}
    done = event["status"]["type"]["completed"]
    tip = datetime.fromisoformat(event["date"])
    code = {k:v["team"]["abbreviation"] for k,v in teams.items()}
    info = {code[k]:dict(name=v["team"]["displayName"],logo=v["team"].get("logo"))
            for k,v in teams.items()}
    info.update(injuries=news(detail) if not done else [], coverage=[
        t["team"]["abbreviation"] for t in detail.get("injuries", [])],
        fetched=stamp.isoformat() if stamp else None)
    game = dict(id=event["id"], tip=tip, **code, info=info,
                hs=int(teams["home"]["score"]) if done else None,
                aws=int(teams["away"]["score"]) if done else None,
                state="post" if done else event["status"]["type"]["state"])
    prices, rows = [], []
    if stamp and stamp < tip and game["state"] == "pre":
        for offer in detail.get("pickcenter", []):
            pair = {k:decimal(offer.get(k+"TeamOdds", {}).get("moneyLine")) for k in code}
            if all(pair.values()):
                prices.append(dict(game=event["id"], observed=stamp,
                                   provider=offer["provider"]["name"], **pair))
                break
    if done:
        for t in detail.get("boxscore", {}).get("players", []):
            stats = t["statistics"][0]
            for p in stats["athletes"]:
                if p.get("didNotPlay") or not p.get("stats"):
                    continue
                s = dict(zip(stats["keys"], p["stats"]))
                if not s.get("minutes","").isdigit():
                    continue
                fga = int(s["fieldGoalsMade-fieldGoalsAttempted"].split("-")[1])
                fta = int(s["freeThrowsMade-freeThrowsAttempted"].split("-")[1])
                rows.append(dict(game=event["id"], team=t["team"]["abbreviation"],
                    player=p["athlete"]["id"], name=p["athlete"]["displayName"],
                    minutes=int(s["minutes"]), pts=int(s["points"]), reb=int(s["rebounds"]),
                    ast=int(s["assists"]), three=int(s["threePointFieldGoalsMade-threePointFieldGoalsAttempted"].split("-")[0]),
                    poss=fga+.44*fta-int(s["offensiveRebounds"])+int(s["turnovers"])))
        if any(sum(r["pts"] for r in rows if r["team"] == code[k]) != score
               for k,score in (("home",game["hs"]),("away",game["aws"]))):
            rows = []
    return game, rows, prices


def ingest(days):
    from . import db
    errors = []
    for event, box, stamp in stream(days, errors):
        try:
            game, rows, prices = normalize(event, box, stamp)
            if game["state"] == "post" and not rows:
                errors.append(game["id"]+" feuille incomplète")
            with db.engine.begin() as conn:
                db.save(conn, db.games, [game])
                db.save(conn, db.lines, rows)
                db.save(conn, db.odds, prices)
        except (ValueError, KeyError, TypeError, IndexError) as err:
            errors.append(f"{event['id']} {err}")
    return errors
