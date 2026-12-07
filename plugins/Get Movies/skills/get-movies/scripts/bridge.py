"""Resumable JSON request/result protocol. Only the host performs external I/O.
Usage: python bridge.py < run.json. No network, no installed service required.
"""
import json,sys
from pathlib import Path
from orchestrator import recommendMovies,digest,Blocked,require
class NeedTool(Exception):
    def __init__(self,call): self.call=call
class HostProvider:
    def __init__(self,request,results):
        self.request=request; self.results=results; self.used=[]
    def call(self,operation,payload):
        call={'operation':operation,'payload':payload}
        call['id']=digest({'request':self.request,**call})
        cid=call['id']; self.used.append(cid)
        if cid not in self.results: raise NeedTool(call)
        response=self.results[cid]
        require(isinstance(response,dict) and response.get('id')==cid and response.get('operation')==operation,'BRIDGE_RESULT_MISMATCH')
        require(response.get('status')=='ok','TOOL_FAILED:'+operation+':'+str(response.get('error','unknown')))
        require(response.get('evidence'),'MISSING_TOOL_EVIDENCE:'+operation)
        require('result' in response,'MISSING_TOOL_RESULT:'+operation)
        return response['result']
    def load(self): return self.call('load_live_snapshot',{'request':self.request})
    def discover(self,r,s,round_no=1,seen=(),target=None):
        return self.call('discover_imdb_first',{'request':r,'round':round_no,'target':target or r['count']*s['config']['pool_multiplier'],'known_ids':sorted(set(s['history_ids'])|set(s['prior_ids'])|set(s['excluded_ids'])|set(seen))})
    def prepare_verify(self,pool,s,round_no=1,attempt=1,previous=None):
        # Small, replayable batches for strict content requests; save each receipt before continuing.
        size=5 if self.request.get('profanity')=='none' else len(pool)
        self.verified={}
        for start in range(0,len(pool),size):
            chunk=pool[start:start+size]
            ids={m['id'] for m in chunk}
            payload={'candidates':chunk,'rules':s.get('rules',{}),'snapshot_digest':digest(s),'request':self.request,'round':round_no,'attempt':attempt,'previous_diagnostics':{k:v for k,v in (previous or {}).items() if k in ids}}
            try:
                result=self.call('verify_candidates',payload)
                require(isinstance(result,dict) and set(result)==ids,'VERIFY_RESULT_KEYS')
                self.verified.update(result)
            except Blocked as exc:
                if not str(exc).startswith('TOOL_FAILED:'): raise
                # Retain earlier chunks; retry only failed candidates.
                self.verified.update({mid:{'status':'unresolved','code':str(exc),'sources':['bridge:recorded-tool-error']} for mid in ids})
    def verify(self,m,s): return self.verified[m['id']]
    def prepare_assess(self,verified,s,round_no=1):
        self.assessments=self.call('assess_candidates',{'candidates':verified,'weights':s['config']['weights'],'snapshot_digest':digest(s),'round':round_no})
        require(isinstance(self.assessments,dict) and set(self.assessments)=={m['id'] for m in verified},'ASSESS_RESULT_KEYS')
    def assess(self,m,s): return self.assessments[m['id']]
    def log(self,event): return self.call('write_and_readback_reference_log',event)

def run(envelope):
    try:
        request=envelope['request']; results=envelope.get('results',{}); require(isinstance(results,dict),'INVALID_RESULTS')
        p=HostProvider(request,results)
        try:
            result=recommendMovies(request,p)
            # Log blocked runs after successful dataset access, without retrying an uncertain successful-run log.
            if result.get('status')=='BLOCKED' and any(t.get('stage')=='load' for t in result.get('trace',[])) and result.get('stage')!='log':
                try:
                    receipt=p.log({'request':request,'outcome':'BLOCKED','stage':result.get('stage'),'error':result.get('error'),'trace':result.get('trace',[]),'diagnostics_digest':digest(result.get('diagnostics',[])),'counts':result.get('counts',{})})
                    require(receipt.get('readback_verified') is True and receipt.get('row_id'),'LOG_NOT_VERIFIED')
                    result['log']=receipt
                except Blocked as e: result['log_error']=str(e)
        except NeedTool as e: return {'status':'NEED_TOOL','release_authorized':False,'call':e.call,'consumed':p.used[:-1],'delivery':'FORBIDDEN: continue the requested tool call; no recommendations authorized'}
        if result.get('release_authorized') and set(results)!=set(p.used):
            return {'status':'BLOCKED','error':'UNEXPECTED_TOOL_RESULTS','release_authorized':False}
        return result
    except (Blocked,KeyError,TypeError,ValueError) as e:
        return {'status':'BLOCKED','error':str(e),'release_authorized':False}

def write_delivery(result, directory):
    """Only an authorized result may produce recommendation Markdown or controls."""
    directory=Path(directory); directory.mkdir(parents=True,exist_ok=True)
    for name in ('recommendations.md','controls.json'):
        (directory/name).unlink(missing_ok=True)
    status=result.get('status')
    if status=='VALIDATED_MARKDOWN_OUTPUT' and result.get('release_authorized') is True:
        response=result['response']; require(digest(response['markdown'])==response['markdown_digest'],'MARKDOWN_DIGEST_MISMATCH')
        (directory/'recommendations.md').write_text(response['markdown'],encoding='utf-8')
        (directory/'controls.json').write_text(json.dumps(response['controls'],ensure_ascii=False,indent=2),encoding='utf-8')
    (directory/'result.json').write_text(json.dumps(result,default=str,ensure_ascii=False,indent=2),encoding='utf-8')

def main():
    import argparse
    parser=argparse.ArgumentParser(); parser.add_argument('--state'); parser.add_argument('--output'); args=parser.parse_args()
    try:
        envelope=json.loads(Path(args.state).read_text()) if args.state else json.load(sys.stdin)
        result=run(envelope)
        if args.output: write_delivery(result,args.output)
        print(json.dumps(result,default=str,ensure_ascii=False))
    except (ValueError,TypeError,Blocked,OSError) as e: print(json.dumps({'status':'BLOCKED','error':str(e),'release_authorized':False}))
if __name__=='__main__': main()
