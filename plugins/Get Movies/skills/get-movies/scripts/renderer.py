"""Render static Markdown from the live Drive template and an independent UI manifest."""
import re
from urllib.parse import quote_plus, urlsplit
from orchestrator import CHOICES, require, digest, number
from verification import validate_fit_reason

TOKEN=re.compile(r'\{([A-Z][A-Z0-9_]*)\}')

def plain(value):
    # Neutralize Markdown markup and line breaks in untrusted provider strings.
    s=' '.join(str(value).split())
    return re.sub(r'([\\`*_\[\]<>#{}|])',r'\\\1',s)

def url(value):
    value=str(value); p=urlsplit(value)
    require(p.scheme=='https' and p.netloc and not p.username and not p.password and not re.search(r'[\s()<>\\]',value),'UNSAFE_RENDER_URL')
    return value

def person(name,link=None):
    return '['+plain(name)+']('+url(link or 'https://www.imdb.com/find/?q='+quote_plus(name))+')'

def directors(m):
    # Prefer individually verified names. Older snapshots use one combined credit.
    names=m.get('director_names') or re.split(r'\s+and\s+|\s*;\s*',m['director'])
    require(isinstance(names,list) and all(isinstance(n,str) and n.strip() for n in names),'INVALID_DIRECTOR_NAMES')
    links=m.get('director_urls') or ([m['director_url']] if len(names)==1 else [None]*len(names))
    require(len(names)==len(links),'DIRECTOR_URL_COUNT')
    return ', '.join(person(n,l) for n,l in zip(names,links))

def section(template,name):
    start='<!-- BEGIN '+name+' -->'; end='<!-- END '+name+' -->'
    require(template.count(start)==1 and template.count(end)==1,'TEMPLATE_SECTION:'+name)
    before,after=template.split(start); body,rest=after.split(end)
    require(body.strip(),'EMPTY_TEMPLATE_SECTION:'+name)
    return body.strip()

def fill(template,values):
    keys=set(TOKEN.findall(template)); require(keys<=values.keys(),'UNSUPPORTED_TEMPLATE_PLACEHOLDER')
    return TOKEN.sub(lambda match:str(values[match.group(1)]),template)

def render(selected,config):
    return [{**m,'imdb_url':'https://www.imdb.com/title/'+m['id']+'/', 'warflix_url':config['warflix_host']+config['warflix_path']+quote_plus(m['title'].lower()),'rating_control':{'id':m['id'],'choices':list(CHOICES),'default':'Not rated','review':True,'submit':True,'mode':'host-submit-required'}} for m in selected]

def card_values(m,i):
    is_movie=m['type']=='movie'
    validate_fit_reason(m['fit_reason'])
    forecast=('**Predicted personal rating:** '+plain(m['prediction'])+'\n\n') if is_movie else ''
    personal_fit=(f"**Personal fit:** {number(str(m['score']['fit'])):.1f}%\n\n") if is_movie else ''
    return {'NUMBER':i,'TITLE':plain(m['title']),'IMDB_TITLE_URL':url(m['imdb_url']),'YEAR':plain(m['year']),
      'IMDB_RATING':plain(m['imdb_rating']),'MPA_OR_TV_RATING':plain(m['content_rating']),'RUNTIME':plain(m['runtime'])+(' min' if isinstance(m['runtime'],(int,float)) else ''),
      'GENRES':', '.join(plain(x) for x in m['genres']),'SERIES_ONLY_METADATA': '' if is_movie else ' · **Seasons:** '+plain(m['seasons'])+' · **Episodes:** '+plain(m['episodes']),
      'MOVIE_ONLY_FORECAST':forecast,'MOVIE_ONLY_PERSONAL_FIT':personal_fit,'TWO_TO_THREE_SENTENCE_SPOILER_FREE_SYNOPSIS':plain(m['synopsis']),
      'AT_LEAST_FIVE_SENTENCES_SPECIFIC_TO_VIEWER_PREFERENCES':plain(m['fit_reason']),'DIRECTOR_LINKS':directors(m),
      'CAST_LINKS':', '.join(person(n,l) for n,l in zip(m['cast'],m['cast_urls'])),'WARFLIX_SEARCH_URL':url(m['warflix_url']),'IMDB_ID':m['id']}

def validate_template(template):
    require(isinstance(template,str) and template.strip(),'LIVE_RESPONSE_TEMPLATE_MISSING')
    header=section(template,'RESPONSE HEADER'); body=section(template,'REPEATABLE RECOMMENDATION CARD'); footer=section(template,'RESPONSE FOOTER')
    require(set(TOKEN.findall(header))=={'N','RECOMMENDATION_KIND','EXECUTION_REPORT'},'INVALID_TEMPLATE_HEADER')
    required={'NUMBER','TITLE','IMDB_TITLE_URL','YEAR','IMDB_RATING','MPA_OR_TV_RATING','RUNTIME','GENRES','SERIES_ONLY_METADATA','MOVIE_ONLY_FORECAST','MOVIE_ONLY_PERSONAL_FIT','TWO_TO_THREE_SENTENCE_SPOILER_FREE_SYNOPSIS','AT_LEAST_FIVE_SENTENCES_SPECIFIC_TO_VIEWER_PREFERENCES','DIRECTOR_LINKS','CAST_LINKS','WARFLIX_SEARCH_URL','IMDB_ID'}
    require(set(TOKEN.findall(body))==required,'MISSING_OR_DUPLICATE_VISIBLE_FIELD:TEMPLATE')
    require(set(TOKEN.findall(footer))=={'SHORT_STATUS_LINE'},'INVALID_TEMPLATE_FOOTER')
    for line in ('<!-- POSTER_LEFT:{IMDB_ID} -->','<!-- END_POSTER_ROW:{IMDB_ID} -->','{MOVIE_ONLY_FORECAST}{MOVIE_ONLY_PERSONAL_FIT}{TWO_TO_THREE_SENTENCE_SPOILER_FREE_SYNOPSIS}',"**Why you'll like it:** {AT_LEAST_FIVE_SENTENCES_SPECIFIC_TO_VIEWER_PREFERENCES}",'**Director:** {DIRECTOR_LINKS}','**Cast:** {CAST_LINKS}','[IMDb details]({IMDB_TITLE_URL}) · [Warflix search]({WARFLIX_SEARCH_URL})','<!-- RATING_FORM:{IMDB_ID} -->'):
        require(body.splitlines().count(line)==1,'MISSING_OR_DUPLICATE_VISIBLE_FIELD:TEMPLATE')
    return True

def render_response(cards,template,counts,rounds):
    validate_template(template)
    header=section(template,'RESPONSE HEADER'); card_template=section(template,'REPEATABLE RECOMMENDATION CARD'); footer=section(template,'RESPONSE FOOTER')
    kind='Movie' if all(m['type']=='movie' for m in cards) else 'Series' if all(m['type']=='series' for m in cards) else 'Movie and Series'
    report='| Stage | Actual count |\n|---|---:|\n'+'\n'.join(f'| {label} | {counts[key]} |' for key,label in [('discovered','Discovered'),('unique','Unique'),('screened','Screened'),('verified','Verified'),('scored','Scored'),('selected','Selected')])+f'\n\nDiscovery rounds: {len(rounds)}.'
    body=fill(header,{'N':len(cards),'RECOMMENDATION_KIND':kind,'EXECUTION_REPORT':report})
    blocks=[fill(card_template,card_values(m,i)) for i,m in enumerate(cards,1)]
    status='Python checks the emitted Markdown and poster/control manifest. Reference Log receipt is reported separately after readback. Client rendering is not independently audited.'
    text='\n\n'.join([body,*blocks,fill(footer,{'SHORT_STATUS_LINE':status})])+'\n'
    controls=[{**m['rating_control'],'title':m['title'],'year':m['year'],'type':m['type'],'imdb_url':m['imdb_url'],'anchor':'<!-- RATING_FORM:'+m['id']+' -->','poster_query':m['title']+' '+str(m['year'])+' official poster','poster':{'id':m['id'],'position':'left','aspect_ratio':'2:3','width_px':120,'required':True,'start_anchor':'<!-- POSTER_LEFT:'+m['id']+' -->','end_anchor':'<!-- END_POSTER_ROW:'+m['id']+' -->'},'review_label':'Your review','submit_label':'Submit'} for m in cards]
    return {'markdown':text,'controls':controls,'template_digest':digest(template),'markdown_digest':digest(text)}
