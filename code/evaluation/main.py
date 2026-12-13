from pathlib import Path
import csv,json,sys
ROOT=Path(__file__).resolve().parents[2]; DATA=ROOT/'dataset'; OUT=ROOT/'output.csv'
req=list(csv.DictReader(open(DATA/'marketing_requests.csv',encoding='utf-8-sig',newline='')))
rows=list(csv.DictReader(open(OUT,encoding='utf-8-sig',newline='')))
expected=['case_id','allocations_json','unallocated_budget_usd','decision_metrics_json','creative_recommendations_json','comparisons_json','evidence_refs_json','rationale']
errors=[]
if len(rows)!=len(req): errors.append(f'row count {len(rows)} != requests {len(req)}')
if rows and list(rows[0])!=expected: errors.append('header mismatch')
reqmap={x['case_id']:x for x in req}
if len({x['case_id'] for x in rows})!=len(rows): errors.append('duplicate case_id')
# Load scope eligibility/caps.
import sqlite3
c=sqlite3.connect(DATA/'case_scopes.sqlite'); sm={x[0]:x[1:] for x in c.execute('select scope_id,case_id,eligible,max_spend_usd from case_scopes')};c.close()
for i,row in enumerate(rows,2):
 cid=row.get('case_id')
 if cid not in reqmap: errors.append(f'line {i}: unknown case {cid}');continue
 try:
  budget=float(reqmap[cid]['budget_usd']); alloc=json.loads(row['allocations_json']); metrics=json.loads(row['decision_metrics_json']); cr=json.loads(row['creative_recommendations_json']); cmp=json.loads(row['comparisons_json']); ev=json.loads(row['evidence_refs_json']); left=float(row['unallocated_budget_usd'])
  if not all(isinstance(x,list) for x in [alloc,metrics,cr,cmp,ev]): errors.append(f'{cid}: JSON fields must be arrays')
  total=sum(float(a['allocation_usd']) for a in alloc)
  if abs(total+left-budget)>0.011: errors.append(f'{cid}: budget does not reconcile')
  if left < -0.001 or total > budget+0.001: errors.append(f'{cid}: budget exceeded')
  for a in alloc:
   sid=a['scope']['scope_id']; meta=sm.get(sid)
   if not meta or meta[0]!=cid or int(meta[1] or 0)!=1: errors.append(f'{cid}: ineligible/foreign scope {sid}')
   elif meta[2] is not None and float(a['allocation_usd'])>float(meta[2])+0.001: errors.append(f'{cid}: scope cap exceeded {sid}')
 except Exception as e: errors.append(f'{cid}: parse/validation error: {e}')
print(f'Validated {len(rows)} rows against {len(req)} requests; errors={len(errors)}')
for e in errors[:100]: print('ERROR',e)
if errors: sys.exit(1)
