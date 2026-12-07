"""Generate suggestions, never execute public searches."""
import json,sys

def build(p):
    media=p['type']
    if media not in ('Movie','Series','Mixed'): raise ValueError('invalid media')
    themes=p['themes']
    if not isinstance(themes,list) or not themes: raise ValueError('public-safe themes required')
    kinds={'Movie':['feature film'],'Series':['TV series'],'Mixed':['feature film','TV series']}[media]
    return {'planned_queries':list(dict.fromkeys(f'site:imdb.com/title/ {kind} {t.strip()}' for kind in kinds for t in themes if isinstance(t,str) and t.strip()))}
if __name__=='__main__': print(json.dumps(build(json.load(sys.stdin)),indent=2))
