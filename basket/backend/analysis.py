"""Analyst and feature engineering. Append outcomes only after computing features."""
from collections import defaultdict
from datetime import datetime, UTC
import numpy as np
import pandas as pd

STATS = ["pts","reb","ast","three"]
KEYS = STATS + ["minutes"]


def describe(rows):
    out = {}
    for n in (5,10,20):
        data = np.array([[r[k] for k in KEYS] for r in rows[-n:]])
        if len(data):
            out[str(n)] = {k:dict(n=len(data), mean=round(float(col.mean()),2),
                median=float(np.median(col)), variance=round(float(col.var()),2),
                std=round(float(col.std()),2)) for k,col in zip(KEYS,data.T)}
    return out


def profile(rows, tip, opponent):
    if len(rows) < 5:
        return None
    recent = rows[-10:]
    def avg(field, source=recent):
        return round(sum(r[field] for r in source)/len(source), 2)
    duels = [r for r in rows if r["opp"] == opponent]
    return dict(off=avg("off"), defense=avg("defense"), pace=avg("pace"),
                margin=avg("margin"), form=avg("margin",rows[-5:]),
                win=avg("won"), rest=max(0,(tip.date()-rows[-1]["tip"].date()).days-1),
                h2h=avg("margin",duels) if duels else None, meetings=len(duels),
                last=[r["won"] for r in rows[-5:]], n=len(recent))


def player_features(history, home, other, own):
    data = np.array([[r[k] for k in KEYS] for r in history[-20:]])
    return np.concatenate([*(data[-n:].mean(axis=0) for n in (5,10,20)),
        data.std(axis=0), [home, other["defense"],other["pace"],own["rest"],own["pace"]]]).tolist()


def prepare(games, lines, now=None):
    now = now or datetime.now(UTC)
    teams, players, boxes = defaultdict(list), defaultdict(list), defaultdict(list)
    for row in lines:
        boxes[row["game"]].append(row)
    matches, performances, upcoming = [], [], []
    for g in sorted(games,key=lambda x:x["tip"]):
        tip,h,a = g["tip"],g["home"],g["away"]
        done = g["state"] == "post"
        if (done and tip >= now) or (not done and (tip <= now or g["state"] != "pre")):
            continue
        profiles = {t:profile(teams[t],tip,o) for t,o in [(h,a),(a,h)]}
        box = boxes[g["id"]]
        date = tip.date().isoformat()
        eligible = all(profiles.values())
        if eligible:
            x = [profiles[t][k] or 0 for t in (h,a) for k in
                 ("off","defense","pace","margin","form","win","rest","h2h","meetings")]
            if done:
                matches.append(dict(date=date,x=x,y=int(g["hs"]>g["aws"]),id=g["id"],home=h,away=a))
                for r in box:
                    hist = players[r["player"]]
                    if len(hist) >= 5:
                        own = r["team"]
                        features = player_features(hist,own==h,profiles[a if own==h else h],profiles[own])
                        performances.append(dict(date=date,x=features,y=[r[k] for k in STATS]))
        if not done:
            future = dict(id=g["id"],date=date,tip=tip.isoformat(),home=h,away=a,
                          teams=profiles,info=g["info"],players=[],x=x if eligible else None)
            injured = {i["player"]:i["status"] for i in g["info"]["injuries"]}
            for pid,hist in players.items():
                r = hist[-1]
                own = r["team"]
                if own not in (h,a) or (tip-r["tip"]).days > 14:
                    continue
                status = injured.get(pid)
                can = eligible and len(hist)>=5 and status not in ("Out","Doubtful","Suspension","Suspended")
                future["players"].append(dict(id=pid,name=r["name"],team=own,status=status,
                    windows=describe(hist), series=[{k:l[k] for k in KEYS+["date","opp"]} for l in hist[-20:]],
                    x=player_features(hist,own==h,profiles[a if own==h else h],profiles[own]) if can else None))
            future["players"].sort(key=lambda p:-p["windows"]["10"]["minutes"]["mean"])
            upcoming.append(future)
        elif box:
            for t,o,score,against in [(h,a,g["hs"],g["aws"]),(a,h,g["aws"],g["hs"])]:
                roster = [r for r in box if r["team"]==t]
                poss = sum(r["poss"] for r in roster)
                mins = sum(r["minutes"] for r in roster)
                if poss>0 and mins:
                    teams[t].append(dict(tip=tip,opp=o,off=100*score/poss,defense=100*against/poss,
                        pace=poss*240/mins,margin=score-against,won=int(score>against)))
                for r in roster:
                    players[r["player"]].append(dict(**r,tip=tip,date=date,opp=o))
    return pd.DataFrame(matches),pd.DataFrame(performances),upcoming
