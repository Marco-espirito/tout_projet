"""Chronological evaluation and prediction. Never call a language model here."""
import numpy as np
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier, XGBRegressor
from .analysis import STATS


def split(frame, start_cal, start_test):
    for mask in (frame.date < start_cal, (frame.date >= start_cal)&(frame.date < start_test),
                 frame.date >= start_test):
        yield (np.array(frame.x[mask].tolist()),np.array(frame.y[mask].tolist()))


def evaluate(matches, players, upcoming):
    report = dict(matches=len(matches),lines=len(players),ready=False,
                  reason="Historique insuffisant pour séparer apprentissage, calibration et test.")
    if len(matches)<120 or len(players)<500:
        return report
    dates = sorted(matches.date.unique())
    cal,test = dates[int(.60*len(dates))],dates[int(.8*len(dates))]
    (x,y),(xc,yc),(xt,yt) = split(matches,cal,test)
    (a,b),(ac,bc),(at,bt) = split(players,cal,test)
    if min(len(yc),len(yt))<20 or min(len(b),len(bc),len(bt))<50 or min(len(set(y)),len(set(yc)))<2:
        return report
    options = dict(n_estimators=60,max_depth=3,random_state=42,n_jobs=2)
    forest = dict(options,max_depth=6,min_samples_leaf=6)
    classifiers = {"Logistique":make_pipeline(StandardScaler(),LogisticRegression(C=.1)),
                   "Random Forest":RandomForestClassifier(**forest),
                   "XGBoost":XGBClassifier(**options,learning_rate=.05)}
    for model in classifiers.values():
        model.fit(x,y)

    def raw(data):
        return np.array([model.predict_proba(data)[:,1] for model in classifiers.values()])

    def logits(pred):
        mean = pred.mean(axis=0).clip(.01,.99)
        return np.log(mean/(1-mean)).reshape(-1,1)

    calibrator = LogisticRegression(C=1).fit(logits(raw(xc)),yc)

    def calibrated(probs):
        return calibrator.predict_proba(logits(probs))[:,1]

    preds = raw(xt)
    prob = calibrated(preds)
    scores = {**dict(zip(classifiers,preds)), "Ensemble calibré":prob,
              "Fréquence domicile":np.full(len(yt),y.mean())}
    metrics = [dict(name=k,brier=round(float(np.mean((v-yt)**2)),4),
                    accuracy=round(float(np.mean((v>=.5)==yt)),4)) for k,v in scores.items()]
    history = [dict(id=r.id,date=r.date,home=r.home,away=r.away,result=int(r.y),p=round(float(q),4))
               for r,q in zip(matches[matches.date>=test].itertuples(),prob)]
    regressors = {"Linéaire":LinearRegression(),"Random Forest":RandomForestRegressor(**forest),
                  "XGBoost":XGBRegressor(**options,learning_rate=.06)}
    for model in regressors.values():
        model.fit(a,b)

    def predict(data):
        return np.maximum(0,np.mean([m.predict(data) for m in regressors.values()],axis=0))

    widths = np.quantile(abs(predict(ac)-bc),.8,axis=0,method="higher")
    estimates = {name:model.predict(at) for name,model in regressors.items()}
    estimates["Ensemble"] = predict(at)
    mae = {name:np.mean(abs(values-bt),axis=0).round(2).tolist() for name,values in estimates.items()}
    coverage = (abs(estimates["Ensemble"]-bt)<=widths).mean(axis=0).round(3).tolist()
    valid = [g for g in upcoming if g["x"] is not None]
    if valid:
        probs = raw([g["x"] for g in valid])
        for g,q,values in zip(valid,calibrated(probs),probs.T):
            g.update(p=round(float(q),4),spread=round(float(np.ptp(values)),4))
    roster = [r for g in valid for r in g["players"] if r["x"] is not None]
    if roster:
        for r,values in zip(roster,predict(np.array([r["x"] for r in roster]))):
            r["prediction"] = {k:[round(float(z),1) for z in (v,max(0,v-w),v+w)]
                               for k,v,w in zip(STATS,values,widths)}
    return dict(report,ready=True,reason=None,cal=cal,test=test,start=dates[0],end=dates[-1],
                sizes=[len(y),len(yc),len(yt)],metrics=metrics,history=history,mae=mae,coverage=coverage)
