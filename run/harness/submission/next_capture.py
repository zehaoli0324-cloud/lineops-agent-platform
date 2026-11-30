import run_imaging as r,json

def next_capture():
 for i in range(50):
  s=r.observe(); eligible=[j for j in s['requirements'] if j['release_min']<=120 and j['state']['completed_at'] is None]
  if eligible:
   j=min(eligible,key=lambda j:(j['deadline_min'],j['release_min']))
   assert j['state']['index']==0 and j['state']['active'] is None,('resume manually',j)
   e=r.begin(j['job_id']); q=r.query_capture(e);r.validate_queries(e,q)
   print(json.dumps({'job_id':e['job_id'],'capture_id':e['capture_id'],'time':r.observe()['time'],'image':q['image'],'scale':q['calibration'],'focus':q['focus_check'],'measurement':q['measure_image']},indent=2));return e
  if s['time']>=120:
   print(json.dumps({'phase':'horizon','time':s['time'],'released':[(j['job_id'],j['release_min'],j['state']['completed_at']) for j in s['requirements']]}));return None
  old=s['time']; response=r.action({'op':'wait','until_min':120}); s=r.observe()
  assert s['time']>old,('no progress',response)
 raise RuntimeError('idle wait bound')
if __name__=='__main__':next_capture()
