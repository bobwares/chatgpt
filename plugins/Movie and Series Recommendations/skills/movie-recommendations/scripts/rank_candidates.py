"""Rank verified and cleared candidates deterministically."""
import json,sys,re

def rank(p):
    threshold=p.get('minimum_coverage',70); n=p['count']
    if type(n)!=int or n<1 or not 0<=threshold<=100: raise ValueError('invalid ranking settings')
    seen=set(); eligible=[]; blocked=[]
    for c in p['candidates']:
        k=c['id']; s=c.get('score') or {}
        if k in seen: raise ValueError('duplicate candidate ID')
        seen.add(k)
        if re.fullmatch(r'tt\d{7,}',k) and c.get('hard_rules_cleared') is True and c.get('metadata_verified') is True and s.get('coverage',0)>=threshold and s.get('earned_points') is not None: eligible.append(c)
        else: blocked.append(k)
    eligible.sort(key=lambda c:(-c['score']['earned_points'],-c['score']['coverage'],c['id']))
    ids=[c['id'] for c in eligible]
    return {'ranked_ids':ids,'selected':ids[:n],'reserve':ids[n:],'blocked':blocked,'shortfall':max(0,n-len(ids))}
if __name__=='__main__': print(json.dumps(rank(json.load(sys.stdin)),indent=2))
