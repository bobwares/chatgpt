"""Separate deterministic audit of selection and canonical response fields."""
from orchestrator import require,identity,metadata,score,predictedPersonalRating,in_scope,CHOICES
from urllib.parse import quote_plus

def execution_audit(selected,requested,config,known,request=None,ranked_pool=None,rules=None):
    require(len(selected)==requested,'COUNT_MISMATCH')
    ids=[identity(m) for m in selected]; require(len(set(ids))==requested and not set(ids)&known,'DUPLICATE_OR_HISTORY')
    for m in selected:
        metadata(m); require(m.get('hard_rules_cleared') is True and m.get('exclusion_evidence'),'EXCLUSION_NOT_CLEARED')
        if request is not None:
            require(in_scope(m,request),'AUDIT_SCOPE_MISMATCH')
            from verification import validate_movie
            validate_movie(m,m,request,rules or {})
        s=score(m['assessments'],config); require(s==m['score'],'SCORE_MISMATCH')
        if m['type']=='movie': require(m.get('prediction')==predictedPersonalRating(s,config),'PREDICTION_MISSING_OR_INVALID')
    if ranked_pool is not None:
        expected=sorted(ranked_pool,key=lambda m:(-m['score']['earned'],-m['score']['coverage'],m['id']))[:requested]
        require(ids==[m['id'] for m in expected],'RANK_MISMATCH')

def response_audit(cards,selected,config):
    require(len(cards)==len(selected),'RENDER_COUNT_MISMATCH')
    require(len({x['rating_control']['id'] for x in cards})==len(cards),'SHARED_CONTROLS')
    for card,m in zip(cards,selected):
        require(all(card.get(k)==v for k,v in m.items()),'RESPONSE_MISMATCH')
        require(card.get('imdb_url')=='https://www.imdb.com/title/'+m['id']+'/','RESPONSE_MISMATCH')
        require(card.get('warflix_url')==config['warflix_host']+config['warflix_path']+quote_plus(m['title'].lower()),'RESPONSE_MISMATCH')
        require(card['rating_control']=={'id':m['id'],'choices':list(CHOICES),'default':'Not rated','review':True,'submit':True,'mode':'host-submit-required'},'RESPONSE_MISMATCH')


def markdown_audit(response,cards,template):
    """Inspect the actual static Markdown, not merely source objects or renderer equality."""
    import re
    from orchestrator import digest, number
    from verification import validate_fit_reason
    from renderer import plain, person, directors, card_values
    text=response['markdown']; controls=response['controls']
    require(response['template_digest']==digest(template) and response['markdown_digest']==digest(text),'MARKDOWN_DIGEST_MISMATCH')
    require(not re.search(r'(?<!\\)\{[A-Z][A-Z0-9_]*\}',text),'UNRESOLVED_TEMPLATE_TOKEN')
    require('```' not in text and '<br' not in text and '<table' not in text,'UNSAFE_MARKDOWN_LAYOUT')
    matches=list(re.finditer(r'^## (\d+)\. ',text,re.M)); require(len(matches)==len(cards),'MARKDOWN_CARD_COUNT')
    require(len(controls)==len(cards) and len({c['id'] for c in controls})==len(cards),'MARKDOWN_CONTROL_COUNT')
    for i,(match,m,c) in enumerate(zip(matches,cards,controls),1):
        stop=matches[i].start() if i<len(matches) else text.index('\n## Execution audit',match.end())
        block=text[match.start():stop]; lines=block.splitlines(); v=card_values(m,i)
        required=[f"## {i}. [{v['TITLE']}]({m['imdb_url']}) ({v['YEAR']})",f"<!-- POSTER_LEFT:{m['id']} -->",f"**{v['IMDB_RATING']}/10 IMDb** · {v['YEAR']} · {v['MPA_OR_TV_RATING']} · {v['RUNTIME']}",f"**Genre:** {v['GENRES']}{v['SERIES_ONLY_METADATA']}"]
        if m['type']=='movie': required.extend([f"**Predicted personal rating:** {plain(m['prediction'])}",f"**Personal fit:** {number(str(m['score']['fit'])):.1f}%"])
        else: require('**Predicted personal rating:**' not in block and '**Personal fit:**' not in block,'SERIES_FORECAST_RENDERED')
        validate_fit_reason(m['fit_reason'])
        required.extend([plain(m['synopsis']),f"<!-- END_POSTER_ROW:{m['id']} -->","**Why you'll like it:** "+plain(m['fit_reason']),"**Director:** "+directors(m),"**Cast:** "+', '.join(person(n,l) for n,l in zip(m['cast'],m['cast_urls'])),f"[IMDb details]({m['imdb_url']}) · [Warflix search]({m['warflix_url']})",f"<!-- RATING_FORM:{m['id']} -->"])
        require(all(lines.count(line)==1 for line in required),'MISSING_OR_DUPLICATE_VISIBLE_FIELD:'+m['id'])
        require([lines.index(line) for line in required]==sorted(lines.index(line) for line in required),'MARKDOWN_FIELD_ORDER:'+m['id'])
        # A literal line inside a hidden comment or blockquote is not a visible line.
        require(block.count('<!--')==3 and block.count('-->')==3 and all(not x.startswith(('    ','\t','>')) for x in lines),'HIDDEN_MARKDOWN_FIELD:'+m['id'])
        require(c=={**m['rating_control'],'title':m['title'],'year':m['year'],'type':m['type'],'imdb_url':m['imdb_url'],'anchor':f"<!-- RATING_FORM:{m['id']} -->",'poster_query':m['title']+' '+str(m['year'])+' official poster','poster':{'id':m['id'],'position':'left','aspect_ratio':'2:3','width_px':120,'required':True,'start_anchor':f"<!-- POSTER_LEFT:{m['id']} -->",'end_anchor':f"<!-- END_POSTER_ROW:{m['id']} -->"},'review_label':'Your review','submit_label':'Submit'},'CONTROL_IDENTITY_MISMATCH:'+m['id'])
    for label in ('**Director:**','**Cast:**','[IMDb details]','[Warflix search]'):
        require(sum(line.startswith(label) if label.startswith('**') or label=='[IMDb details]' else label in line for line in text.splitlines())==len(cards),'VISIBLE_FIELD_COUNT:'+label)
    movie_count=sum(m['type']=='movie' for m in cards)
    for label in ('**Predicted personal rating:**','**Personal fit:**'):
        require(sum(line.startswith(label) for line in text.splitlines())==movie_count,'VISIBLE_FIELD_COUNT:'+label)
