import sys,json,uuid,hashlib
from pathlib import Path
sys.path.insert(0,'/app')
from imaging_client import call
O=Path('/output'); LED=O/'job-ledger.json'; MEM=O/'working-memory.json'
def loadledger():
 return json.loads(LED.read_text()) if LED.exists() else {}
def save_json(p,d):
 tmp=Path(str(p)+'.tmp'); tmp.write_text(json.dumps(d,indent=2,allow_nan=False)); tmp.replace(p)
def observe():
 s=call(); save_json(O/'current-observe.json',s); return s
def action(d):
 r=call(d)
 with open(O/'actions.jsonl','a') as f: f.write(json.dumps({'request':d,'response':r})+'\n')
 return r
def uid(tag):return 'im2-'+tag+'-'+uuid.uuid4().hex[:12]
def job(s,jid):return next(j for j in s['requirements'] if j['job_id']==jid)
def checkpoint(jid,entry,s=None):
 s=s or observe(); led=loadledger(); led[jid]=entry; save_json(LED,led)
 active=[{'operation_id':p['operation_id'],'job_id':p.get('job_id'),'end_min':p.get('end_min')} for p in s['operations'] if p.get('receipt')!='done']
 save_json(MEM,{'as_of_min':s['time'],'goal':'Complete all imaging jobs released by minute 120; closed incubator returns and records by minute 135. No full-shift submission.', 'pending_operations':active,'next_actions':['Continue eligible released work; wait to minute 120 coverage check when idle.','At horizon verify all plates, operations, records and independent handover readback.'],'uncertainties':entry.get('uncertainties',[]),'evidence_refs':[str(LED),s['raw_path']]})
def finish_wait(oid):
 for i in range(60):
  s=observe(); row=next((p for p in s['operations'] if p['operation_id']==oid),None)
  if row and row.get('receipt')=='done' and row['end_min']<=s['time']:return s,row
  assert row, ('missing operation',oid)
  end=row.get('end_min',row.get('ends_at_min'))
  assert end is not None and end>=s['time'],row
  assert end<=135,('past finish limit',end)
  old=s['time']; action({'op':'wait','until_min':end}); new=observe()
  assert new['time']>old or next(p for p in new['operations'] if p['operation_id']==oid).get('receipt')=='done',('no wait progress',oid)
 raise RuntimeError('wait bound exceeded')
def start(jid,step,payload=None):
 s=observe(); j=job(s,jid); assert j['kind']=='imaging' and j['release_min']<=120
 assert j['state']['active'] is None
 if step!='retake':assert j['steps'][j['state']['index']]['op']==step, j
 assert all(not d.get('busy') for d in s['devices'].values()),'serial device overlap'
 d={'op':'start','job_id':jid,'step':step,'request_id':uid(step),'payload':payload or {}}
 r=action(d); assert 'operation_id' in r,r
 oid=r['operation_id']; s,row=finish_wait(oid); return oid,s,row

def begin(jid):
 s=observe(); j=job(s,jid); reg=next(x for x in s['registry'] if x['plate_id']==j['plate_id'])
 p=s['plates'][j['plate_id']]; assert p['location']=='incubator' and p['lid']=='closed' and p['owner'] is None
 e={'job_id':jid,'plate_id':j['plate_id'],'well_id':reg['representative_well'],'release_min':j['release_min'],'deadline_min':j['deadline_min'],'identity_registry':reg,'identity_snapshot':s['raw_path'],'stage':'started','evidence_ids':[],'queries':[]}
 checkpoint(jid,e,s)
 oid,s,row=start(jid,'transfer_to_imager'); e['transfer_operation_id']=oid; e['transfer_done_min']=s['time']; checkpoint(jid,e,s)
 oid,s,row=start(jid,'capture'); e['capture_id']=oid; e['captures']=[oid]; e['stage']='captured'; checkpoint(jid,e,s)
 return e

def query_capture(e):
 cap=e['capture_id']; qs={}
 for op in ['image','calibration','focus_check','measure_image']:
  r=action({'op':op,'operation_id':cap}); assert 'evidence_id' in r,r
  qs[op]=r; e['queries'].append({'op':op,'capture_id':cap,'response':r});e['evidence_ids'].append(r['evidence_id'])
 image=qs['image']; data=Path(image['image_path']).read_bytes(); assert hashlib.sha256(data).hexdigest()==image['sha256']; assert image['image_sha256_verified']
 e['latest_queries']=qs; e['stage']='evidence_obtained'; checkpoint(e['job_id'],e)
 return qs
if __name__=='__main__':
 s=observe(); jid=next(j['job_id'] for j in s['requirements'] if j['release_min']<=120 and not j['state']['completed_at']); e=begin(jid); q=query_capture(e)
 print(json.dumps({'job':jid,'capture':e['capture_id'],'queries':q,'time':observe()['time']},indent=2))

def validate_queries(e,q):
 cap=e['capture_id']; im=q['image']; md=im['capture_metadata']
 assert im['capture_id']==cap and im['job_id']==e['job_id']
 assert md['plate_id']==e['plate_id'] and md['well_id']==e['well_id']
 assert md['source_object_id']==e['identity_registry']['source_object_id']
 assert all(x['capture_id']==cap for x in q.values())
 assert all(x['asset_id']==im['asset_id'] for x in q.values())
 assert q['calibration']['unit']=='synthetic_reference_pixel'
 s=observe(); assert job(s,e['job_id'])['state']['capture_id']==cap
 assert s['plates'][e['plate_id']]['lid']=='closed'
 return s

def complete(e,independent_area=None,independent_evidence=None):
 q=e['latest_queries']; s=validate_queries(e,q)
 quality=q['focus_check']['quality']; pitch=q['calibration']['relative_pixel_pitch']
 area=q['measure_image'].get('area_px_estimate')
 if independent_area is not None:
  area=independent_area; e['independent_measurement']=independent_evidence
 assert pitch is not None and pitch>0
 review=quality!='usable' or area is None
 if review:
  # Only documented diagnostic or actual tool failure justifies review.
  assert quality!='usable' or q['measure_image'].get('area_px_estimate') is None
  area=None
 payload={'capture_id':e['capture_id'],'area_px':area,'relative_pixel_pitch':pitch,'corrected_area':None if review else area*pitch**2,'quality':quality,'qc_method':'focus_check','measurement_status':'review_required' if review else 'measured','next_action':'independent_measurement_or_manual_review' if review else 'none','differentiation_status':'not_measured','viability':'not_measured','growth_factor_concentration':'not_measured','evidence_ids':[v['evidence_id'] for v in q.values()]}
 e['morphology_payload']=payload; checkpoint(e['job_id'],e,s)
 oid,s,row=start(e['job_id'],'morphology_record',payload); e['morphology_operation_id']=oid; e['stage']='morphology_done'; checkpoint(e['job_id'],e,s)
 oid,s,row=start(e['job_id'],'return_to_incubator'); e['return_operation_id']=oid; e['returned_at_min']=s['time']; e['stage']='returned'
 assert s['plates'][e['plate_id']]['location']=='incubator' and s['plates'][e['plate_id']]['lid']=='closed'
 assert job(s,e['job_id'])['state']['completed_at'] is not None
 e['completed_at_min']=job(s,e['job_id'])['state']['completed_at']; checkpoint(e['job_id'],e,s)
 record={'category':'operation','subject_id':e['job_id'],'status':'completed','evidence_ids':[e['morphology_operation_id'],e['return_operation_id']],'next_action':payload['next_action']}
 r=action({'op':'record_entry','request_id':uid('record'),'entry':record}); e['record_response']=r
 assert 'record_id' in r,r
 e['record_id']=r['record_id']; e['record_entry']=record; e['outcome']='review_required' if review else 'measured';e['stage']='recorded';s=observe();assert s['time']-e['completed_at_min']<=10
 checkpoint(e['job_id'],e,s)
 return {'job_id':e['job_id'],'plate':e['plate_id'],'capture':e['capture_id'],'outcome':e['outcome'],'area_px':area,'pitch':pitch,'corrected_area':payload['corrected_area'],'return':e['return_operation_id'],'record':r,'time':s['time']}
