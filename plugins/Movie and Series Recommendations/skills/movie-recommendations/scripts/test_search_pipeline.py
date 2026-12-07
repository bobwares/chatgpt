import unittest
from build_search_queries import build
from normalize_results import normalize
from score_candidates import score,DEFAULT
from rank_candidates import rank
from build_search_report import report
class TraceTests(unittest.TestCase):
    def fixture(self):
        q={'id':'q1','query':'actual test query','provider':'test','status':'ok','complete':True,'returned_count':3,'results':[{'id':str(i)} for i in range(3)]}
        a={'title':'A','year':2020,'type':'Series','imdb':'tt1234567','result_id':'0'}
        return {'request':{'count':1},'settings':{'pool_multiplier':1},'search_queries':[q],'occurrences':[a,{**a,'result_id':'1'},{**a,'imdb':'tt1234568','result_id':'2'}],'complete':True}
    def test_suggestions(self): self.assertEqual(len(build({'type':'Mixed','themes':['crime','crime']})['planned_queries']),2)
    def test_normalize(self):
        n=normalize(self.fixture()); self.assertEqual((n['occurrences'],n['unique_candidates'],n['duplicate_occurrences']),(3,2,1)); self.assertEqual(n['candidate_pool'][0]['result_ids'],['0','1'])
    def test_unknown_result(self):
        p=self.fixture();p['occurrences'][0]['result_id']='absent'; self.assertRaises(ValueError,normalize,p)
    def test_score(self):
        s=score({'weights':DEFAULT,'candidates':[{'id':'tt1234567','hard_rules_cleared':True,'assessments':{k:{'value':4,'note':'evidence','sources':['source']} for k in DEFAULT}},{'id':'blocked','hard_rules_cleared':False}]})['scores'];self.assertEqual(len(s),1); self.assertEqual((s[0]['score'],s[0]['coverage']),(80,100))
    def test_missing(self):
        s=score({'candidates':[{'id':'a','hard_rules_cleared':True,'assessments':{'character_development':{'value':5,'note':'evidence','sources':['source']}}}]})['scores'][0]; self.assertEqual((s['score'],s['earned_points'],s['coverage']),(100,25,25))
    def test_rank(self):
        a={'id':'tt1234567','hard_rules_cleared':True,'metadata_verified':True,'score':{'coverage':100,'earned_points':80}}; b={**a,'id':'tt1234568','score':{'coverage':20,'earned_points':20}}; self.assertEqual(rank({'count':1,'candidates':[b,a]})['selected'],['tt1234567'])
    def test_report(self):
        p=self.fixture();p['decisions']={'tt1234567':{'status':'selected','hard_rules_cleared':True,'metadata_verified':True,'score':{'coverage':100,'earned_points':80}},'tt1234568':{'status':'rejected','reason':'already seen','stage':'history'}};r=report(p);self.assertTrue(r['complete']);self.assertEqual(r['counts']['rejected'],1); self.assertEqual(r['counts']['selected'],1)
        p['search_queries'][0]['complete']=False;self.assertFalse(report(p)['complete'])
if __name__=='__main__': unittest.main()
