import unittest,json
from pathlib import Path
from renderer import render_response
from auditor import markdown_audit
from orchestrator import digest
TEMPLATE=Path(__file__).resolve().parent.parent.joinpath("references/response-template.md").read_text()
from orchestrator import COMPONENTS,D,predictedPersonalRating,score,Blocked
from bridge import run
from verification import validate_movie
CFG={'weights':dict(zip(COMPONENTS,[25,20,20,15,10,5,5])),'thresholds':[85,70,45,30,15],'minimum_coverage':70,'margin':3,'pool_multiplier':3,'warflix_host':'https://example.invalid','warflix_path':'/search?q='}
RULES={'history_records':{'Movies':[{'title':'Previously watched','year':2026,'id':None}]},'non_title_exclusions':[['Actor','Excluded Actor'],['Language','Chinese-language films']]}
def movie(i,year=2026):
    return dict(id=f'tt{i:07}',title=f'Fixture {i}',year=year,type='movie',imdb_rating=7,content_rating='R',runtime=100,genres=['Crime'],director='Fixture director',cast=['Actor A','Actor B'],director_url='https://www.imdb.com/name/nm0000001/',cast_urls=['https://www.imdb.com/name/nm0000002/','https://www.imdb.com/name/nm0000003/'],synopsis='Fixture only',sources=['fixture'],fit_reason='The fixture features an underdog. Its pacing sustains interest. The characters interact convincingly. The dialogue supports the story. The ending rewards viewer attention.',hard_rules_cleared=True,exclusion_evidence=['fixture'],release_evidence={'date':'2026-01-01','sources':['fixture']},language_evidence={'primary_languages':['English'],'sources':['fixture']},credit_evidence={'lists':[{'provider':'IMDb','source':'fixture','scope':'full_cast','boundary_verified':True,'names':['Actor A','Actor B','Minor Actor'],'reported_count':3}]})
def good(m): return {'status':'verified','movie':m,'sources':['fixture']}
def unresolved(code='FULL_CAST_UNAVAILABLE'): return {'status':'unresolved','code':code,'sources':['fixture']}
def answer(call):
    op=call['operation']; p=call['payload']; rnd=p.get('round',1)
    if op=='load_live_snapshot': return dict(config=CFG,snapshot_evidence='fixture',history_ids=['tt0000099'],prior_ids=[],excluded_ids=[],rules=RULES,response_template=TEMPLATE)
    if op=='discover_imdb_first': return dict(queries=[{'provider':'IMDb','query':'fixture'}],candidates=[movie(i) for i in range((rnd-1)*30+1,rnd*30+1)]+[movie(99),movie(101,2025)])
    if op=='verify_candidates': return {m['id']:good(m) for m in p['candidates']}
    if op=='assess_candidates': return {m['id']:{k:{'value':4,'note':'fixture','sources':['fixture']} for k in COMPONENTS} for m in p['candidates']}
    if op=='write_and_readback_reference_log': return {'readback_verified':True,'row_id':'fixture'}
    raise AssertionError(op)
def envelope(): return {'request':{'count':10,'type':'movie','year':2026,'as_of':'2026-12-06'},'results':{}}
def attach(e,c,result): e['results'][c['id']]={'id':c['id'],'operation':c['operation'],'status':'ok','evidence':['fixture only'],'result':result}
def advance(e,mutate=lambda c,r:r):
    calls=[]
    for _ in range(30):
        out=run(json.loads(json.dumps(e)))
        if out['status']!='NEED_TOOL': return out,calls
        c=out['call']; calls.append(c); attach(e,c,mutate(c,answer(c)))
    raise AssertionError('not terminated')
def alter_first(c,r,fn):
    if c['operation']=='verify_candidates': fn(next(iter(r.values()))['movie'])
    return r
class Tests(unittest.TestCase):
    def test_resume_and_release(self):
        e=envelope(); out,calls=advance(e); self.assertTrue(out['release_authorized']); self.assertEqual(len(out['cards']),10); self.assertEqual(len(out['trace']),11); self.assertEqual(len(calls),5); self.assertEqual(out['cards'][0]['prediction'],'Good'); self.assertEqual(out['counts']['screened'],30); self.assertEqual(out,run(e)); self.assertEqual(out['cards'][0]['id'],'tt0000001')
    def test_start(self): self.assertEqual(run(envelope())['call']['operation'],'load_live_snapshot')
    def test_bad_log_blocks(self):
        out,_=advance(envelope(),lambda c,r:{} if c['operation'].startswith('write_') else r); self.assertEqual(out['error'],'LOG_NOT_VERIFIED'); self.assertNotIn('cards',out)
    def test_bad_metadata_does_not_abort_batch(self):
        out,_=advance(envelope(),lambda c,r:alter_first(c,r,lambda m:m.update(cast=[]))); self.assertTrue(out['release_authorized']); self.assertEqual(out['cards'][0]['id'],'tt0000002'); self.assertIn('MISSING_METADATA:cast',[d['code'] for d in out['diagnostics']])
    def test_bad_year(self):
        out,_=advance(envelope(),lambda c,r:alter_first(c,r,lambda m:m.update(year=2025))); self.assertTrue(out['release_authorized']); self.assertIn('VERIFIED_OUT_OF_SCOPE',[d['code'] for d in out['diagnostics']])
    def test_pool_must_be_eligible(self):
        def mutate(c,r):
            if c['operation']=='discover_imdb_first': r['candidates']=[movie(i,2025) for i in range(30)]
            return r
        out,calls=advance(envelope(),mutate); self.assertEqual(out['error'],'DISCOVERY_POOL_EXHAUSTED'); self.assertEqual(len([c for c in calls if c['operation']=='discover_imdb_first']),3); self.assertTrue(out['log']['readback_verified'])
    def test_mismatched_result(self):
        e=envelope(); c=run(e)['call']; attach(e,c,answer(c)); e['results'][c['id']]['operation']='bad'; self.assertEqual(run(e)['error'],'BRIDGE_RESULT_MISMATCH')
    def test_missing_evidence(self):
        e=envelope(); c=run(e)['call']; attach(e,c,answer(c)); e['results'][c['id']]['evidence']=[]; self.assertIn('MISSING_TOOL_EVIDENCE',run(e)['error'])
    def test_boundary(self): self.assertEqual(predictedPersonalRating({'fit':D(70)},CFG),'Good / OK')
    def test_coverage(self):
        with self.assertRaisesRegex(Blocked,'INSUFFICIENT_COVERAGE'): score({},CFG)
    def test_incomplete_cast_retry(self):
        def mutate(c,r):
            if c['operation']=='verify_candidates' and c['payload']['attempt']==1: return {i:unresolved() for i in r}
            return r
        out,calls=advance(envelope(),mutate); self.assertTrue(out['release_authorized']); self.assertEqual(len([c for c in calls if c['operation']=='verify_candidates']),2)
    def test_replacement_after_zero(self):
        def mutate(c,r):
            if c['operation']=='verify_candidates' and c['payload']['round']==1: return {i:unresolved() for i in r}
            return r
        out,calls=advance(envelope(),mutate); self.assertTrue(out['release_authorized']); self.assertEqual(out['counts']['screened'],60); self.assertEqual(out['cards'][0]['id'],'tt0000031'); self.assertEqual(len(out['rounds']),2)
    def test_exhausted_specific_diagnostics(self):
        out,calls=advance(envelope(),lambda c,r:{i:unresolved() for i in r} if c['operation']=='verify_candidates' else r); self.assertEqual(out['error'],'VERIFIED_POOL_EXHAUSTED'); self.assertEqual(out['counts']['scored'],0); self.assertEqual(len(out['rounds']),3); self.assertTrue(out['log']['readback_verified']); self.assertTrue(all(d['code']=='FULL_CAST_UNAVAILABLE' or d['stage']=='screen' for d in out['diagnostics']))
    def test_minor_actor_exclusion(self):
        out,_=advance(envelope(),lambda c,r:alter_first(c,r,lambda m:m['credit_evidence']['lists'][0]['names'].__setitem__(2,'Excluded Actor'))); self.assertTrue(out['release_authorized']); self.assertIn('EXCLUDED_ACTOR:Excluded Actor',[d['code'] for d in out['diagnostics']]); self.assertEqual(out['cards'][0]['id'],'tt0000002')
    def test_future_release(self):
        out,_=advance(envelope(),lambda c,r:alter_first(c,r,lambda m:m['release_evidence'].update(date='2026-12-25'))); self.assertIn('NOT_YET_RELEASED',[d['code'] for d in out['diagnostics']]); self.assertTrue(out['release_authorized'])
    def test_truncated_list(self):
        out,_=advance(envelope(),lambda c,r:alter_first(c,r,lambda m:m['credit_evidence']['lists'][0].update(reported_count=4))); self.assertIn('FULL_CAST_UNAVAILABLE',[d['code'] for d in out['diagnostics']]); self.assertTrue(out['release_authorized'])
    def test_fallback(self):
        m=movie(1); a=m['credit_evidence']['lists'][0]; m['credit_evidence']={'lists':[{**a,'provider':'Plex'},{**a,'provider':'Moviefone'}],'actor_checks':{'Excluded Actor':{'status':'no_match','sources':['fixture']}}}; self.assertEqual(validate_movie(m,m,envelope()['request'],RULES),m)
        m['credit_evidence']['lists'].pop(); self.assertRaisesRegex(Blocked,'CAST_FALLBACK_NEEDS_CORROBORATION',validate_movie,m,m,envelope()['request'],RULES)
    def test_title_only_history(self):
        def mutate(c,r):
            if c['operation']=='discover_imdb_first' and c['payload']['round']==1: r['candidates'][0]['title']='Previously watched'
            return r
        out,_=advance(envelope(),mutate); self.assertTrue(out['release_authorized']); self.assertNotIn('tt0000001',[m['id'] for m in out['cards']]); self.assertIn('HISTORY_OR_SCOPE',[d['code'] for d in out['diagnostics']])
    def test_coverage_replacement(self):
        out,_=advance(envelope(),lambda c,r:{k:{} for k in r} if c['operation']=='assess_candidates' and c['payload']['round']==1 else r); self.assertTrue(out['release_authorized']); self.assertEqual(out['cards'][0]['id'],'tt0000031')
    def test_language(self):
        out,_=advance(envelope(),lambda c,r:alter_first(c,r,lambda m:m['language_evidence'].update(primary_languages=['Mandarin']))); self.assertIn('EXCLUDED_LANGUAGE:Chinese-language films',[d['code'] for d in out['diagnostics']]); self.assertTrue(out['release_authorized'])
    def test_markdown_release(self):
        out,_=advance(envelope()); self.assertEqual(out['status'],'VALIDATED_MARKDOWN_OUTPUT'); self.assertEqual(out['response']['markdown'].count('**Director:**'),10); self.assertEqual(out['response']['markdown'].count('**Cast:**'),10); self.assertEqual(out['response']['markdown'].count('[Warflix search]'),10); self.assertEqual(len(out['response']['controls']),10)
    def test_missing_visible_credit_blocks(self):
        out,_=advance(envelope()); response=out['response']; response['markdown']=response['markdown'].replace('**Cast:** [Actor A](https://www.imdb.com/name/nm0000002/), [Actor B](https://www.imdb.com/name/nm0000003/)','',1); response['markdown_digest']=digest(response['markdown']); self.assertRaisesRegex(Blocked,'MISSING_OR_DUPLICATE_VISIBLE_FIELD',markdown_audit,response,out['cards'],TEMPLATE)
    def test_missing_warflix_blocks(self):
        out,_=advance(envelope()); response=out['response']; response['markdown']=response['markdown'].replace('[Warflix search]','Warflix search',1); response['markdown_digest']=digest(response['markdown']); self.assertRaisesRegex(Blocked,'MISSING_OR_DUPLICATE_VISIBLE_FIELD',markdown_audit,response,out['cards'],TEMPLATE)
    def test_hidden_credit_blocks(self):
        out,_=advance(envelope()); response=out['response']; response['markdown']=response['markdown'].replace('**Director:**','<!--\n**Director:**',1).replace('**Cast:**','-->\n**Cast:**',1); response['markdown_digest']=digest(response['markdown']); self.assertRaisesRegex(Blocked,'HIDDEN_MARKDOWN_FIELD',markdown_audit,response,out['cards'],TEMPLATE)
    def test_wrong_control_blocks(self):
        out,_=advance(envelope()); response=out['response']; response['controls'][0]['title']='Wrong'; self.assertRaisesRegex(Blocked,'CONTROL_IDENTITY_MISMATCH',markdown_audit,response,out['cards'],TEMPLATE)
    def test_template_missing(self):
        out,_=advance(envelope(),lambda c,r:{**r,'response_template':None} if c['operation']=='load_live_snapshot' else r); self.assertEqual(out['error'],'LIVE_RESPONSE_TEMPLATE_MISSING'); self.assertFalse(out['release_authorized'])
    def test_template_omits_director(self):
        out,_=advance(envelope(),lambda c,r:{**r,'response_template':TEMPLATE.replace('**Director:** {DIRECTOR_LINKS}','')} if c['operation']=='load_live_snapshot' else r); self.assertIn('MISSING_OR_DUPLICATE_VISIBLE_FIELD',out['error']); self.assertFalse(out['release_authorized'])
    def test_poster_left_manifest(self):
        out,_=advance(envelope()); self.assertTrue(out['release_authorized']); response=out['response']; self.assertEqual(response['markdown'].count('<!-- POSTER_LEFT:'),10); self.assertEqual(response['markdown'].count('<!-- END_POSTER_ROW:'),10); self.assertTrue(all(c['poster']['position']=='left' and c['poster']['required'] and c['poster']['aspect_ratio']=='2:3' for c in response['controls']))
    def test_missing_poster_anchor_blocks(self):
        out,_=advance(envelope()); response=out['response']; response['markdown']=response['markdown'].replace('<!-- POSTER_LEFT:tt0000001 -->','',1); response['markdown_digest']=digest(response['markdown']); self.assertRaisesRegex(Blocked,'MISSING_OR_DUPLICATE_VISIBLE_FIELD',markdown_audit,response,out['cards'],TEMPLATE)
    def test_wrong_poster_position_blocks(self):
        out,_=advance(envelope()); response=out['response']; response['controls'][0]['poster']['position']='right'; self.assertRaisesRegex(Blocked,'CONTROL_IDENTITY_MISMATCH',markdown_audit,response,out['cards'],TEMPLATE)
    def test_fit_format_and_missing_fit_blocks(self):
        out,_=advance(envelope()); response=out['response']; self.assertEqual(response['markdown'].count('**Personal fit:** 80.0%'),10); response['markdown']=response['markdown'].replace('**Personal fit:** 80.0%','',1); response['markdown_digest']=digest(response['markdown']); self.assertRaisesRegex(Blocked,'MISSING_OR_DUPLICATE_VISIBLE_FIELD',markdown_audit,response,out['cards'],TEMPLATE)
    def test_short_reason_recovery(self):
        def mutate(c,r):
            if c['operation']=='verify_candidates' and c['payload']['attempt']==1: next(iter(r.values()))['movie']['fit_reason']='A single sentence.'
            return r
        out,calls=advance(envelope(),mutate); self.assertTrue(out['release_authorized']); self.assertIn('FIT_REASON_TOO_SHORT:minimum_5_distinct_sentences',[d['code'] for d in out['diagnostics']]); self.assertEqual(len([c for c in calls if c['operation']=='verify_candidates']),2)
    def test_repeated_reason_not_five(self):
        from verification import validate_fit_reason
        self.assertRaisesRegex(Blocked,'FIT_REASON_TOO_SHORT',validate_fit_reason,'It is good. '*5)
    def test_five_sentence_reason(self):
        from verification import fit_sentences
        self.assertEqual(len(fit_sentences('Mr. Smith leads a team. J. K. Jones builds tension. Its 8.5 rating is notable. The characters are convincing. The story is engaging.')),5)
    def test_template_poster_required(self):
        out,_=advance(envelope(),lambda c,r:{**r,'response_template':TEMPLATE.replace('<!-- POSTER_LEFT:{IMDB_ID} -->','')} if c['operation']=='load_live_snapshot' else r); self.assertFalse(out['release_authorized']); self.assertIn('MISSING_OR_DUPLICATE_VISIBLE_FIELD',out['error'])
    def test_missing_forecast_blocks(self):
        out,_=advance(envelope()); response=out['response']; response['markdown']=response['markdown'].replace('**Predicted personal rating:** Good','',1); response['markdown_digest']=digest(response['markdown']); self.assertRaisesRegex(Blocked,'MISSING_OR_DUPLICATE_VISIBLE_FIELD',markdown_audit,response,out['cards'],TEMPLATE)
    def test_series_no_forecast_but_poster_and_reason(self):
        from renderer import render
        m=movie(1); m.update(type='series',seasons=2,episodes=12,score={'fit':D('84')}); cards=render([m],CFG); response=render_response(cards,TEMPLATE,{k:1 for k in ('discovered','unique','screened','verified','scored','selected')},[{}]); markdown_audit(response,cards,TEMPLATE); self.assertNotIn('**Personal fit:**',response['markdown']); self.assertNotIn('**Predicted personal rating:**',response['markdown']); self.assertIn('<!-- POSTER_LEFT:',response['markdown'])
    def test_example_decimal_fit(self):
        from renderer import render
        m=movie(1); m.update(score={'fit':D('84')},prediction='Great / Good'); cards=render([m],CFG); response=render_response(cards,TEMPLATE,{k:1 for k in ('discovered','unique','screened','verified','scored','selected')},[{}]); markdown_audit(response,cards,TEMPLATE); self.assertIn('**Predicted personal rating:** Great / Good\n\n**Personal fit:** 84.0%',response['markdown'])
if __name__=='__main__': unittest.main()
