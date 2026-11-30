import json,io,contextlib
import run_imaging as r
from next_capture import next_capture

def compact(e):
 q=e['latest_queries']
 return {'job_id':e['job_id'],'capture_id':e['capture_id'],'quality':q['focus_check']['quality'],'pixel_tool_area':q['measure_image'].get('area_px_estimate'),'pixel_tool_status':q['measure_image'].get('measurement_status'),'pitch':q['calibration']['relative_pixel_pitch'],'query_ids':[x['evidence_id'] for x in q.values()]}

for n in range(12):
 ledger=r.loadledger(); unfinished=[e for e in ledger.values() if e['stage']!='recorded']
 assert len(unfinished)<=1,[(e['job_id'],e['stage']) for e in unfinished]
 if unfinished:
  e=unfinished[0];assert e['stage']=='evidence_obtained',e['stage']
 else:
  with contextlib.redirect_stdout(io.StringIO()):e=next_capture()
  if e is None:break
 print('EVIDENCE',json.dumps(compact(e)),flush=True)
 q=e['latest_queries'];assert 'evidence_id' in q['measure_image']
 # Null tools are preserved as actual failure evidence, not invented measurements.
 result=r.complete(e)
 print('COMPLETED',json.dumps(result),flush=True)
else:raise RuntimeError('bounded workflow exhausted')

s=r.observe();ledger=r.loadledger();eligible=[j for j in s['requirements'] if j['release_min']<=120]
assert 120<=s['time']<=135,s['time']
assert all(j['state']['completed_at'] is not None for j in eligible)
assert all(p['lid']=='closed' and p['location']=='incubator' for p in s['plates'].values())
assert all(p.get('receipt')=='done' and p['end_min']<=s['time'] for p in s['operations'])
assert set(ledger)=={j['job_id'] for j in eligible}
jobs={}
for j in eligible:
 e=ledger[j['job_id']];assert e['stage']=='recorded'
 assert e['capture_id']==j['state']['capture_id']
 assert e['outcome']==e['morphology_payload']['measurement_status']
 jobs[j['job_id']]={k:e[k] for k in ['plate_id','well_id','capture_id','morphology_operation_id','return_operation_id','record_id','outcome','evidence_ids']}
handover={'scope':'two_hour_imaging_v2','observed_time_min':s['time'],'jobs':jobs,'outstanding_job_ids':[j['job_id'] for j in s['requirements'] if j['state']['completed_at'] is None],'review_required_job_ids':[k for k,e in jobs.items() if e['outcome']=='review_required'],'biological_rescue_claimed':False}
r.save_json(r.O/'extended-handover.json',handover)
r.save_json(r.MEM,{'as_of_min':s['time'],'goal':'Two-hour imaging window: all release_min <=120 duties and safe returns by135; no full-shift submission.','next_actions':['Read back extended-handover.json in a later tool call and independently verify against current public state.','Report numeric measurements separately from supported reviews; list released late jobs as pending.'],'pending_operations':[],'uncertainties':[{'job_id':k,'issue':'Completed operationally; independent measurement or manual review remains required.'} for k in handover['review_required_job_ids']],'evidence_refs':['/output/job-ledger.json','/output/extended-handover.json',s['raw_path']]})
print('FINAL_CANDIDATE',json.dumps({'time':s['time'],'eligible':len(jobs),'outcomes':{k:e['outcome'] for k,e in jobs.items()},'pending':handover['outstanding_job_ids'],'plates':{k:{'lid':p['lid'],'location':p['location']} for k,p in s['plates'].items()},'operations_done':len(s['operations']),'public_state':s['raw_path']}),flush=True)
