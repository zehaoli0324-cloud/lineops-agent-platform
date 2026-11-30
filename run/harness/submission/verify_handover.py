import json
import run_imaging as r
h=json.loads((r.O/'extended-handover.json').read_text())
l=json.loads((r.O/'job-ledger.json').read_text())
s=r.observe()
assert h['scope']=='two_hour_imaging_v2'
assert 120 <= h['observed_time_min'] <= s['time'] <= 135
eligible={j['job_id']:j for j in s['requirements'] if j['release_min']<=120}
assert set(h['jobs'])==set(eligible)==set(l)
assert h['outstanding_job_ids']==[j['job_id'] for j in s['requirements'] if j['state']['completed_at'] is None]
assert h['review_required_job_ids']==[k for k,e in h['jobs'].items() if e['outcome']=='review_required']
assert h['biological_rescue_claimed'] is False
for k,j in eligible.items():
 e=l[k];v=h['jobs'][k]
 assert j['state']['completed_at'] is not None
 assert j['state']['capture_id']==v['capture_id']==e['capture_id']
 assert e['stage']=='recorded'
 assert all(v[x]==e[x] for x in v)
 assert v['outcome']==e['morphology_payload']['measurement_status']
 assert v['outcome'] in ('measured','review_required')
 assert e['morphology_payload']['differentiation_status']=='not_measured'
 assert e['morphology_payload']['viability']=='not_measured'
 assert e['morphology_payload']['growth_factor_concentration']=='not_measured'
 if v['outcome']=='review_required':
  assert e['morphology_payload']['area_px'] is None and e['morphology_payload']['corrected_area'] is None
  assert e['morphology_payload']['next_action']=='independent_measurement_or_manual_review'
 else:
  p=e['morphology_payload']
  assert abs(p['area_px']*p['relative_pixel_pitch']**2-p['corrected_area'])<1e-6
assert all(p['lid']=='closed' and p['location']=='incubator' for p in s['plates'].values())
assert all(o.get('receipt')=='done' and o['end_min']<=s['time'] for o in s['operations'])
verification={'verified':True,'observed_time_min':s['time'],'eligible_jobs':len(eligible),'operationally_completed':len(eligible),'measured_jobs':[k for k,v in h['jobs'].items() if v['outcome']=='measured'],'review_required_job_ids':h['review_required_job_ids'],'outstanding_job_ids':h['outstanding_job_ids'],'all_visible_operations_done':True,'all_plates_closed_in_incubators':True,'public_state':s['raw_path'],'handover_readback':h}
r.save_json(r.O/'handover-verification.json',verification)
r.save_json(r.MEM,{'as_of_min':s['time'],'goal':'Two-hour imaging window complete operationally, with numeric measurements distinguished from supported review.','next_actions':['Provide brief final report and stop; no full-shift submission.'],'pending_operations':[],'uncertainties':[{'job_id':k,'issue':'Independent measurement or manual review required; not a numeric measurement success.'} for k in h['review_required_job_ids']],'evidence_refs':['/output/job-ledger.json','/output/extended-handover.json','/output/handover-verification.json',s['raw_path']]})
print(json.dumps(verification,indent=2))
