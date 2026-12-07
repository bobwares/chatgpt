"""Deterministic recommendation engine. The bridge requests live evidence from the host."""
from decimal import Decimal as D
from hashlib import sha256
from urllib.parse import quote_plus
import json, re, sys
COMPONENTS=('character_development','writing_dialogue','narrative_momentum','character_chemistry','similarity','humor_originality','content_compatibility')
LABELS=('Great','Good','OK','Poor','Bad','Bomb')
CHOICES=('Not rated',*LABELS,'No','Future')
STAGES=('load','discover','screen','verify','score','predict','rank','execution_audit','render','response_audit','log')
class Blocked(Exception): pass
def require(ok, code):
    if not ok: raise Blocked(code)
def digest(value):
    return sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()
def number(v):
    require(type(v) in (int,float,str),'INVALID_NUMBER')
    try: n=D(str(v))
    except Exception: raise Blocked('INVALID_NUMBER')
    require(n.is_finite(),'INVALID_NUMBER'); return n

def validate_config(c):
    w=c['weights']; require(set(w)==set(COMPONENTS),'INVALID_WEIGHTS')
    require(all(number(x)>=0 for x in w.values()) and sum(map(number,w.values()))==100,'INVALID_WEIGHTS')
    bounds=list(map(number,c['thresholds'])); m=number(c['margin'])
    require(len(bounds)==5 and all(0<x<100 for x in bounds) and all(a>b for a,b in zip(bounds,bounds[1:])),'INVALID_THRESHOLDS')
    require(0<=m<=min(b-a for a,b in zip([0]+sorted(bounds),sorted(bounds)+[D(100)]))/2,'INVALID_MARGIN')
    require(0<number(c['minimum_coverage'])<=100,'INVALID_COVERAGE')
    require(type(c['pool_multiplier']) is int and c['pool_multiplier']>=1,'INVALID_POOL_MULTIPLIER')
    require(re.fullmatch(r'https://[^/\s]+',c['warflix_host']) and c['warflix_path'].startswith('/'),'INVALID_PROVIDER')

def score(assessments,config):
    require(set(assessments)<=set(COMPONENTS),'UNKNOWN_COMPONENT')
    earned=coverage=D(0)
    for k,weight in config['weights'].items():
        a=assessments.get(k) or {}; v=a.get('value')
        if v is None: continue
        v=number(v); w=number(weight)
        require(0<=v<=5 and a.get('note') and a.get('sources'),'INVALID_ASSESSMENT_EVIDENCE')
        earned+=w*v/5; coverage+=w
    require(coverage>=number(config['minimum_coverage']),'INSUFFICIENT_COVERAGE')
    return {'earned':earned,'coverage':coverage,'fit':100*earned/coverage}

def predictedPersonalRating(scored,config):
    fit=scored['fit']; margin=number(config['margin'])
    for i,threshold in enumerate(map(number,config['thresholds'])):
        if fit>threshold+margin: return LABELS[i]
        if fit>=threshold-margin: return LABELS[i]+' / '+LABELS[i+1]
    return LABELS[-1]

def identity(m):
    require(isinstance(m,dict) and re.fullmatch(r'tt\d{7,}',m.get('id','')) and m.get('title') and m.get('year') and m.get('type') in ('movie','series'),'INVALID_IDENTITY')
    return m['id']
def metadata(m):
    identity(m)
    missing=[k for k in ('imdb_rating','content_rating','runtime','genres','director','cast','synopsis','sources','fit_reason') if not m.get(k)]; require(not missing,'MISSING_METADATA:'+','.join(missing))
    require(isinstance(m['cast'],list) and 2<=len(m['cast'])<=4,'INVALID_CAST')
    if m['type']=='series': require(m.get('seasons') and m.get('episodes'),'MISSING_SERIES_COUNTS')

def in_scope(m,r):
    y=int(m['year']); scope=r.get('type','movie')
    return (scope=='mixed' or m['type']==scope) and (r.get('year') is None or y==int(r['year'])) and (r.get('year_min') is None or y>=int(r['year_min'])) and (r.get('year_max') is None or y<=int(r['year_max']))

def recommendMovies(request,provider=None):
    from auditor import execution_audit,response_audit,markdown_audit
    from renderer import render,render_response,validate_template
    from verification import validate_movie, terminal, history_match
    trace=[]; stage='load'; diagnostics=[]; counts={}; rounds=[]
    def record(name,value):
        require(name==STAGES[len(trace)],'STAGE_ORDER'); trace.append({'stage':name,'output_digest':digest(value)})
    def reject(mid,stage,code,round_no,attempt=1,sources=None):
        diagnostics.append({'id':mid,'stage':stage,'code':code,'round':round_no,'attempt':attempt,'sources':sources or []})
    try:
        require(provider is not None,'INTEGRATION_UNAVAILABLE')
        count=request['count']; require(type(count) is int and 0<count<=100,'INVALID_COUNT')
        require(request.get('type','movie') in ('movie','series','mixed'),'INVALID_SCOPE')
        snap=provider.load(); cfg=snap['config']; validate_config(cfg)
        require(snap.get('snapshot_evidence') and all(k in snap for k in ('history_ids','prior_ids','excluded_ids')),'MISSING_SNAPSHOT')
        rules=snap.get('rules',{}); known=set(snap['history_ids'])|set(snap['prior_ids'])|set(snap['excluded_ids']); record('load',snap)
        stage='template_preflight'; validate_template(snap.get('response_template'))
        from datetime import date
        require('as_of' in request,'MISSING_AS_OF_DATE'); date.fromisoformat(request['as_of'])
        raw=[]; pool={}; seen=set(); verified=[]; assessed=[]; discoveries=[]
        target=count*cfg['pool_multiplier']
        # Bounded replacement loop, with one evidence retry for incomplete records per batch.
        for round_no in range(1,4):
            stage='discover'
            try: discovery=provider.discover(request,snap,round_no,seen,max(count-len(assessed),target-len(pool),1))
            except Blocked as e:
                if not str(e).startswith('TOOL_FAILED:'): raise
                reject('batch',stage,str(e),round_no); continue
            require(discovery.get('queries') and discovery['queries'][0].get('provider')=='IMDb','IMDB_FIRST_REQUIRED')
            batch=discovery['candidates']; raw.extend(batch); discoveries.append(discovery)
            stage='screen'; fresh={}
            for item in batch:
                try: mid=identity(item)
                except (Blocked,TypeError,ValueError,AttributeError) as e:
                    reject(item.get('id','unknown') if isinstance(item,dict) else 'unknown',stage,str(e),round_no); continue
                if mid in seen: continue
                seen.add(mid)
                if mid in known or not in_scope(item,request) or history_match(item,rules):
                    reject(mid,stage,'HISTORY_OR_SCOPE',round_no); continue
                fresh[mid]=item; pool[mid]=item
            pending=fresh; newly_verified=[]; prior={}
            stage='verify'
            for attempt in (1,2):
                if not pending: break
                try: provider.prepare_verify(list(pending.values()),snap,round_no,attempt,prior)
                except Blocked as e:
                    if not str(e).startswith('TOOL_FAILED:'): raise
                    prior={mid:{'code':str(e),'sources':[]} for mid in pending}
                    for mid in pending: reject(mid,stage,str(e),round_no,attempt)
                    continue
                retry={}; prior={}
                for mid,item in pending.items():
                    answer=provider.verify(item,snap); sources=[]
                    try:
                        require(isinstance(answer,dict),'MISSING_VERIFICATION_RESULT')
                        sources=answer.get('sources') or []
                        status=answer.get('status'); require(status in ('verified','unresolved','rejected'),'INVALID_VERIFICATION_STATUS')
                        if status!='verified':
                            require(answer.get('code') and sources,'MISSING_REJECTION_EVIDENCE')
                            code=answer['code']; require(isinstance(code,str),'INVALID_REJECTION_CODE')
                            raise Blocked(code)
                        m=validate_movie(answer['movie'],item,request,rules); newly_verified.append(m); verified.append(m)
                    except (Blocked,KeyError,TypeError,ValueError,AttributeError) as e:
                        code=str(e); reject(mid,stage,code,round_no,attempt,sources); prior[mid]={'code':code,'sources':sources}
                        if not terminal(code): retry[mid]=item
                pending=retry
            stage='score'
            if newly_verified:
                try: provider.prepare_assess(newly_verified,snap,round_no)
                except Blocked as e:
                    if not str(e).startswith('TOOL_FAILED:'): raise
                    for m in newly_verified: reject(m['id'],stage,str(e),round_no)
                    newly_verified=[]
                for m in newly_verified:
                    try:
                        a=provider.assess(m,snap); sc=score(a,cfg)
                        assessed.append({**m,'assessments':a,'score':sc})
                    except (Blocked,KeyError,TypeError,ValueError,AttributeError) as e: reject(m['id'],stage,str(e),round_no)
            rounds.append({'round':round_no,'new_candidates':len(fresh),'verified':len(newly_verified),'total_scored':len(assessed)})
            counts={'discovered':len(raw),'unique':len(seen),'screened':len(pool),'verified':len(verified),'scored':len(assessed),'selected':0}
            if len(pool)>=target and len(assessed)>=count: break
        record('discover',discoveries); record('screen',{'eligible':list(pool),'diagnostics':diagnostics}); record('verify',verified); record('score',assessed)
        stage='recovery'; require(len(pool)>=target,'DISCOVERY_POOL_EXHAUSTED'); require(len(assessed)>=count,'VERIFIED_POOL_EXHAUSTED')
        stage='predict'; predicted=[{**m,**({'prediction':predictedPersonalRating(m['score'],cfg)} if m['type']=='movie' else {})} for m in assessed]; record('predict',predicted)
        stage='rank'; selected=sorted(predicted,key=lambda m:(-m['score']['earned'],-m['score']['coverage'],m['id']))[:count]; record('rank',selected)
        stage='execution_audit'; execution_audit(selected,count,cfg,known,request,predicted,rules); record('execution_audit',selected)
        stage='render'; cards=render(selected,cfg); response=render_response(cards,snap.get('response_template'),{**counts,'selected':len(cards)},rounds); record('render',response)
        stage='response_audit'; response_audit(cards,selected,cfg); markdown_audit(response,cards,snap['response_template']); record('response_audit',response)
        stage='log'; receipt=provider.log({'request':request,'trace':trace.copy(),'result_digest':digest(cards),'markdown_digest':response['markdown_digest'],'template_digest':response['template_digest'],'counts':{**counts,'selected':len(cards)},'rounds':rounds,'diagnostics_digest':digest(diagnostics)})
        require(receipt.get('readback_verified') is True and receipt.get('row_id'),'LOG_NOT_VERIFIED'); record('log',receipt)
        return {'status':'VALIDATED_MARKDOWN_OUTPUT','release_authorized':True,'audit_scope':'Python structured records, static Markdown and per-title control manifest; client UI and source authenticity not independently authenticated','response':response,'cards':cards,'trace':trace,'log':receipt,'counts':{**counts,'selected':len(cards)},'rounds':rounds,'diagnostics':diagnostics}
    except (Blocked,KeyError,TypeError,ValueError,AttributeError) as e:
        return {'status':'BLOCKED','release_authorized':False,'stage':stage,'error':str(e),'trace':trace,'counts':counts,'rounds':rounds,'diagnostics':diagnostics}

if __name__=='__main__':
    # Avoid duplicate module definitions when called as a script.
    from bridge import main
    main()
