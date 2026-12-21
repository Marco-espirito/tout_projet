from backend.analysis import describe, prepare, KEYS
from backend.collect import decimal
from datetime import datetime, UTC, timedelta


def test_price():
    assert decimal(-200)==1.5 and decimal(120)==2.2
    assert decimal(None) is None and decimal(0) is None


def test_windows():
    d=describe([dict.fromkeys(KEYS,i) for i in range(20)])
    assert d["5"]["pts"]["mean"]==17
    assert d["10"]["ast"]["median"]==14.5
    assert d["20"]["reb"]["variance"]==33.25


def test_time():
    now=datetime.now(UTC)
    games=[dict(id=str(i),tip=now-timedelta(days=8-i),home="H",away="A",
                state="post",hs=100,aws=95) for i in range(7)]
    lines=[dict(game=g["id"],player=t,team=t,poss=90,**dict.fromkeys(KEYS,12))
           for g in games for t in "HA"]
    m,p,_=prepare(games,lines)
    games[5]["hs"]=10
    lines[10]["pts"]=45
    m2,p2,_=prepare(games,lines)
    assert m.x[0]==m2.x[0] and p.x[0]==p2.x[0]
    assert m.x[1]!=m2.x[1] and p.x[2]!=p2.x[2]

def test_models():
    import pandas as pd
    import numpy as np
    from backend.models import evaluate
    rng=np.random.default_rng(42)
    m=pd.DataFrame([dict(date=f"{i//6:02}",home="a",away="b",id=str(i),
                    x=rng.random(8).tolist(),y=i%2) for i in range(180)])
    p=pd.concat([m]*4,ignore_index=True)
    p["y"]=rng.random((720,4)).tolist()
    future=[dict(x=m.x[0],players=[dict(x=m.x[1])])]
    assert not evaluate(m[:30],p,future)["ready"]
    report=evaluate(m,p,future)
    assert report["sizes"]==[108,36,36]
    assert 0<future[0]["p"]<1 and len(future[0]["players"][0]["prediction"])==4
    assert min(h["date"] for h in report["history"])>=report["test"]


def test_feed():
    from backend.collect import normalize
    stamp=datetime.now(UTC)
    event=dict(id="1",date=(stamp+timedelta(days=1)).isoformat(),
        status={"type":dict(completed=False,state="pre")},
        competitions=[dict(competitors=[dict(homeAway=k,team=dict(abbreviation=k,displayName=k))
                                        for k in ("home","away")])])
    offer=dict(provider=dict(name="test"),homeTeamOdds=dict(moneyLine=105),awayTeamOdds=dict(moneyLine=-125))
    data=dict(pickcenter=[offer])
    g,rows,quotes=normalize(event,data,stamp)
    assert g["hs"] is None and not rows and quotes[0]["away"]==1.8
    assert not normalize(event,data,stamp+timedelta(days=2))[2]
