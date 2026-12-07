"""Validate and report observable trace, not hidden deliberation."""
import json,sys,collections
from normalize_results import normalize

def report(p):
    norm=normalize(p); pool=norm['candidate_pool']; decisions=p.get('decisions',{}); ids={c['id'] for c in pool}; issues=[]
    if set(decisions)-ids: issues.append('decisions for unknown candidates')
    counts=collections.Counter(); records=[]
    for c in pool:
        d=decisions.get(c['id']) or {'status':'unresolved','reason':'missing decision','stage':'trace'}
        st=d.get('status')
        if st not in {'rejected','unresolved','reserve','selected'}: raise ValueError('invalid disposition')
        if c['id'] not in decisions: issues.append('missing disposition: '+c['id'])
        if st in {'rejected','unresolved'} and not d.get('reason'): issues.append('missing reason: '+c['id'])
        if st in {'selected','reserve'} and not (c['imdb'] and d.get('hard_rules_cleared') is True and d.get('metadata_verified') is True and not c['identity_conflicts'] and (d.get('score') or {}).get('coverage',0)>=p.get('settings',{}).get('minimum_coverage',70)): issues.append('uncleared/unverified finalist or reserve: '+c['id'])
        counts[st]+=1; records.append({**c,'decision':d})
    for q in p['search_queries']:
        if not q.get('complete') or q.get('returned_count')!=len(q.get('results',[])) or q.get('status')!='ok': issues.append('incomplete query: '+str(q['id']))
    n=p['request']['count']; target=n*p.get('settings',{}).get('pool_multiplier',3)
    if len(pool)<target: issues.append('candidate pool below target')
    if counts['selected']!=n: issues.append('requested count not met')
    if not p.get('complete',False): issues.append('trace marked incomplete')
    if any(e.get('unresolved') for e in p.get('errors',[])): issues.append('unresolved execution errors')
    ranks=sorted((r for r in records if r['decision']['status'] in {'selected','reserve'}),key=lambda r:(-(r['decision'].get('score') or {}).get('earned_points',0),-(r['decision'].get('score') or {}).get('coverage',0),r['id']))
    if [r['id'] for r in ranks[:n]]!=[r['id'] for r in ranks if r['decision']['status']=='selected']: issues.append('selection differs from ranking')
    return {'request':p['request'],'settings':p.get('settings',{}),'criteria':p.get('criteria',[]),'planned_queries':p.get('planned_queries',[]),'search_queries':p['search_queries'],'counts':{k:v for k,v in norm.items() if k!='candidate_pool'}|{k:counts[k] for k in ('selected','reserve','rejected','unresolved')}|{'target_unique_candidates':target},'candidates':records,'rejection_counts_by_stage':dict(collections.Counter(r['decision'].get('stage','unknown') for r in records if r['decision']['status']=='rejected')),'ranked_ids':[r['id'] for r in ranks],'errors':p.get('errors',[]),'issues':issues,'complete':not issues}
if __name__=='__main__': print(json.dumps(report(json.load(sys.stdin)),indent=2))
