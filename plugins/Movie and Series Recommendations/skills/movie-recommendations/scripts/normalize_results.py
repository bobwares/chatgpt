"""Consolidate actual extracted title occurrences without merging conflicting identities."""
import json,sys,re,unicodedata

def norm(s): return ''.join(c for c in unicodedata.normalize('NFKD',str(s).casefold()) if c.isalnum())
def normalize(p):
    results=[r['id'] for q in p['search_queries'] for r in q.get('results',[])]
    if len(set(results))!=len(results): raise ValueError('duplicate result IDs')
    valid=set(results); pool={}; used=set()
    for o in p['occurrences']:
        rid=o['result_id']
        if rid not in valid: raise ValueError('unobserved result')
        used.add(rid); m=re.search(r'\btt\d{7,}\b',str(o.get('imdb','')),re.I)
        imdb=m.group().lower() if m else None
        if not o.get('title'): raise ValueError('missing title')
        k=imdb or 'provisional:'+':'.join(norm(o.get(f,'')) for f in ('title','year','type'))
        if k not in pool: pool[k]={'id':k,'title':o['title'],'year':o.get('year'),'type':o.get('type'),'imdb':imdb,'aliases':[],'result_ids':[],'occurrence_count':0,'identity_conflicts':[]}
        a=pool[k]; a['occurrence_count']+=1
        if rid not in a['result_ids']: a['result_ids'].append(rid)
        for alias in [o['title'],*o.get('aliases',[])]:
            if alias!=a['title'] and alias not in a['aliases']: a['aliases'].append(alias)
        for f in ('year','type'):
            if not a[f]: a[f]=o.get(f)
            elif o.get(f) and str(a[f])!=str(o[f]):
                conflict={'field':f,'value':o[f],'result_id':rid}
                if conflict not in a['identity_conflicts']: a['identity_conflicts'].append(conflict)
    return {'candidate_pool':list(pool.values()),'raw_visible_results':len(results),'occurrences':len(p['occurrences']),'unique_candidates':len(pool),'duplicate_occurrences':len(p['occurrences'])-len(pool),'unmapped_result_ids':[r for r in results if r not in used]}
if __name__=='__main__': print(json.dumps(normalize(json.load(sys.stdin)),indent=2))
