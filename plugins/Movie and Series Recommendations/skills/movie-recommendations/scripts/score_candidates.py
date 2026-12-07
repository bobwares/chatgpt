"""Compute weighted evidence scores. Inputs are assessments, not inferred facts."""
import json,sys,math
DEFAULT={'character_development':25,'writing_dialogue':20,'narrative_momentum':20,'character_chemistry':15,'similarity':10,'humor_originality':5,'content_compatibility':5}
def score(p):
    w=p.get('weights'); fallback=not (isinstance(w,dict) and set(w)==set(DEFAULT) and all(type(x) in (int,float) and math.isfinite(x) and x>=0 for x in w.values()) and math.isclose(sum(w.values()),100))
    if fallback: w=DEFAULT.copy()
    out=[]
    for c in p['candidates']:
        if c.get('hard_rules_cleared') is not True: continue
        earned=coverage=0; details={}
        for k,weight in w.items():
            a=c.get('assessments',{}).get(k) or {}; v=a.get('value')
            if v is not None:
                if type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=5 or not a.get('note') or not a.get('sources'): raise ValueError(f'missing/invalid evidence: {c["id"]} {k}')
                earned+=weight*v/5; coverage+=weight
            details[k]={'weight':weight,'value':v,'note':a.get('note'),'sources':a.get('sources',[])}
        out.append({'id':c['id'],'score':round(100*earned/coverage,4) if coverage else None,'earned_points':round(earned,4),'coverage':round(coverage,4),'components':details})
    return {'weights':w,'used_default_weights':fallback,'scores':out}
if __name__=='__main__': print(json.dumps(score(json.load(sys.stdin)),indent=2))
