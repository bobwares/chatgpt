import json, tempfile, unittest
from pathlib import Path
from bridge import HostProvider, NeedTool, write_delivery
from orchestrator import Blocked,digest
from verification import validate_movie, terminal

class GateTests(unittest.TestCase):
    def setUp(self):
        self.request={'type':'movie','year':2026,'as_of':'2026-12-06','genre':'Comedy','profanity':'none'}
        self.movie=dict(id='tt0000001',title='Fixture',year=2026,type='movie',imdb_rating=7,content_rating='PG',runtime=90,genres=['Comedy'],director='Director',cast=['A','B'],synopsis='Fixture',sources=['fixture'],fit_reason='The underdog faces trouble. The pacing sustains interest. The characters develop naturally. The dialogue supports the story. The ending rewards attention.',director_url='https://www.imdb.com/name/nm0000001/',cast_urls=['https://www.imdb.com/name/nm0000002/','https://www.imdb.com/name/nm0000003/'],release_evidence={'date':'2026-01-01','sources':['fixture']},language_evidence={'primary_languages':['English'],'sources':['fixture']},credit_evidence={'lists':[{'provider':'IMDb','source':'fixture','scope':'full_cast','boundary_verified':True,'names':['A','B'],'reported_count':2}]},hard_rules_cleared=True,exclusion_evidence=['fixture'])
    def evidence(self,status):
        return {'status':status,'detail':'Test fixture only','scope':'dialogue','sources':['fixture']}
    def test_missing_profanity(self):
        with self.assertRaisesRegex(Blocked,'PROFANITY_UNVERIFIED'): validate_movie(self.movie,self.movie,self.request,{})
    def test_unknown_profanity(self):
        self.movie['profanity_evidence']=self.evidence('unknown')
        with self.assertRaisesRegex(Blocked,'PROFANITY_UNVERIFIED'): validate_movie(self.movie,self.movie,self.request,{})
    def test_profanity_present(self):
        self.movie['profanity_evidence']=self.evidence('present')
        with self.assertRaisesRegex(Blocked,'PROFANITY_PRESENT'): validate_movie(self.movie,self.movie,self.request,{})
        self.assertTrue(terminal('PROFANITY_PRESENT'))
    def test_wrong_genre(self):
        self.movie['genres']=['Drama']; self.movie['profanity_evidence']=self.evidence('none')
        with self.assertRaisesRegex(Blocked,'GENRE_MISMATCH'): validate_movie(self.movie,self.movie,self.request,{})
    def test_clean_passes(self):
        self.movie['profanity_evidence']=self.evidence('none'); self.assertEqual(validate_movie(self.movie,self.movie,self.request,{}),self.movie)
    def test_batch_replay(self):
        pool=[{'id':f'tt{i:07d}'} for i in range(12)]; snap={'rules':{}}; results={}; sizes=[]
        for i in range(4):
            p=HostProvider(self.request,results)
            try: p.prepare_verify(pool,snap); break
            except NeedTool as e:
                c=e.call; ids=[m['id'] for m in c['payload']['candidates']]; sizes.append(len(ids)); results[c['id']]={'id':c['id'],'operation':c['operation'],'status':'ok','evidence':['fixture'],'result':{mid:{'status':'unresolved'} for mid in ids}}
        self.assertEqual(sizes,[5,5,2]); self.assertEqual(len(p.verified),12)
    def test_delivery_gate_and_stale_cleanup(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d); md='# Fixture only'; release={'status':'VALIDATED_MARKDOWN_OUTPUT','release_authorized':True,'response':{'markdown':md,'markdown_digest':digest(md),'controls':[]}}
            write_delivery(release,path); self.assertEqual((path/'recommendations.md').read_text(),md)
            write_delivery({'status':'NEED_TOOL','release_authorized':False},path); self.assertFalse((path/'recommendations.md').exists()); self.assertFalse((path/'controls.json').exists()); self.assertEqual(json.loads((path/'result.json').read_text())['status'],'NEED_TOOL')
    def test_blocked_does_not_deliver(self):
        with tempfile.TemporaryDirectory() as d:
            write_delivery({'status':'BLOCKED','release_authorized':False},d); self.assertFalse((Path(d)/'recommendations.md').exists())
if __name__=='__main__': unittest.main()
