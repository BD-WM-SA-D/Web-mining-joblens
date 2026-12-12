from pathlib import Path
import subprocess, csv, io, tarfile, json, statistics as stats, sys, ast, math
from collections import defaultdict
import numpy as np
out=Path(__file__).resolve().parent
root=Path(subprocess.check_output(['git','rev-parse','--show-toplevel'],text=True).strip())
sys.path.insert(0,str(root))
from service.preference import rerank
ref='c4abc50'
buf=subprocess.check_output(['git','archive','--format=tar',ref,'runs'])
groups=defaultdict(list)
with tarfile.open(fileobj=io.BytesIO(buf)) as tf:
    for m in tf:
        if not (m.isfile() and m.name.count('/')==1 and '-wm2-' in m.name and '-test-' in m.name): continue
        d=json.load(tf.extractfile(m))
        if d['data']['eval_set']!='skill_test1': continue
        groups[(m.name[5:15],d['method'],d['data']['ids_sha256'],d['data']['n_items'])].append(d)
with (out/'wm2-runs.csv').open('w',newline='',encoding='utf-8-sig') as f:
    w=csv.writer(f);w.writerow(['date','variant','n','seeds','precision','recall','f1_mean','f1_sd_sample','f1_by_seed','ids_sha256','training_sets','revisions'])
    for (date,method,sha,n),ds in sorted(groups.items()):
        ds.sort(key=lambda d:d['seed'])
        vals=[d['metrics']['f1'] for d in ds]
        avg=[round(stats.mean(d['metrics'][k] for d in ds),6) for k in ('precision','recall','f1')]
        print(date,method,n,sha[:7],avg,vals)
        w.writerow([date,method,n,' '.join(str(d['seed']) for d in ds),*avg,round(stats.stdev(vals),6) if len(vals)>1 else '',str(vals),sha,str(sorted(set(str((d.get('train') or {}).get('data')) for d in ds))),str(sorted(set(str(d['repro']['git_commit']) for d in ds)))])
# Isolate the local pure scoring functions so this audit can run without the ML stack or data.
tree=ast.parse((root/'tinix/reco.py').read_text(encoding='utf-8'))
defs=[n for n in tree.body if getattr(n,'name','') in ('metrics','GeoPay','topk') or isinstance(n,ast.Assign) and getattr(n.targets[0],'id','') in ('K','PAY_FLOOR')]
exec(compile(ast.Module(defs,type_ignores=[]),'tinix/reco.py','exec'))
geo=GeoPay([['HN'],['HCM'],[],['HN']],[False]*4,np.array([13.,17.,np.nan,14.]))
assert geo.pay_ok(20).tolist()==[False,True,True,True]
assert geo.prov_ok('HN').tolist()==[True,False,True,True]
assert metrics(np.arange(11),{10})['mrr']==0
print('GeoPay L3 with HN and expected pay 20M:',(geo.pay_ok(20)&geo.prov_ok('HN')).tolist())
rows=[]
for w in (0,.01,.015,.016,.05,.10,.20,.30,.50):
    for label,bens in [('true',{'B':{'dao_tao':['Training']}}),('missing',{}),('swapped',{'A':{'dao_tao':['Training']}})]:
        result=rerank({'A':2+2/2/10,'B':2+2/3/10},['dao_tao'],bens,weight=w)
        rows.append([w,label,result['A'],result['B'],max(result,key=result.get)])
assert rows[6][-1]=='A' and rows[9][-1]=='B'
with (out/'demo-sensitivity.csv').open('w',newline='',encoding='utf-8-sig') as f:
    w=csv.writer(f);w.writerow(['weight','training_evidence','assistant_A','creator_B','first']);w.writerows(rows)
print('27 synthetic scoring checks. No real-world evaluation implied.')
