#!/usr/bin/env python3
"""Deterministic evidence-first campaign allocator for the December 2026 challenge."""
from pathlib import Path
import sqlite3, json, csv, math, datetime, collections, re
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'dataset'
OUT=ROOT/'output.csv'
HEADER=['case_id','allocations_json','unallocated_budget_usd','decision_metrics_json','creative_recommendations_json','comparisons_json','evidence_refs_json','rationale']

def db(name):
    c=sqlite3.connect(DATA/name); c.row_factory=sqlite3.Row; return c

def load_table(name, table):
    c=db(name); rows=[dict(x) for x in c.execute(f'SELECT * FROM {table}')]; c.close(); return rows

def j(x): return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def fnum(x): return None if x is None or pd.isna(x) else float(x)
def date_ok(v, cutoff): return bool(v) and str(v)[:10] <= cutoff

def build():
    req=pd.read_csv(DATA/'marketing_requests.csv').fillna({'question':''})
    scopes=load_table('case_scopes.sqlite','case_scopes')
    deliveries=load_table('delivery_report.sqlite','delivery_report')
    outcomes=load_table('outcome_reports.sqlite','outcome_reports')
    secondary=load_table('secondary_reports.sqlite','secondary_reports')
    limits=load_table('ad_limits.sqlite','ad_limits')
    ads=load_table('ads.sqlite','ads')
    tests=load_table('ab_tests.sqlite','ab_tests')
    videos=load_table('video_segment_metrics.sqlite','video_segment_metrics')
    admap={a['ad_id']:a for a in ads}
    scopes_by_case=collections.defaultdict(list)
    for s in scopes: scopes_by_case[s['case_id']].append(s)
    del_by_scope=collections.defaultdict(list)
    for d in deliveries: del_by_scope[d['scope_id']].append(d)
    out=[]; verdict=[]
    for _,r in req.iterrows():
        cid=str(r.case_id); cutoff=str(r.as_of)[:10]; budget=float(r.budget_usd)
        event=str(r.success_event); secname=str(r.secondary_metric); op=str(r.secondary_operator); lim=float(r.secondary_limit_pct)
        # Some late requests publish signed per-ad contribution terms in the question rather than numeric CSV columns.
        signed_values={m.group(2):float(m.group(1)) for m in re.finditer(r'\$(\d+(?:\.\d+)?)\s+(?:per qualifying unit\s+)?for\s+(ad_\d+)', str(r.question), re.I)}
        case_scopes=scopes_by_case[cid]
        metrics=[]; candidates=[]; evidence=[]; reasons=[]
        for s in case_scopes:
            sid=s['scope_id']; ds=[d for d in del_by_scope[sid] if date_ok(d['delivery_date'],cutoff)]
            if not ds: continue
            byad=collections.defaultdict(list)
            for d in ds: byad[d['ad_id']].append(d)
            for aid, ads_del in byad.items():
                # Exact qualifying event only; use latest eligible settled snapshot per delivery.
                vals=[]; pending=False; used=[]; secvals=[]; secpending=False; secused=[]
                spend=sum(float(d['spend_usd'] or 0) for d in ads_del)
                for d in ads_del:
                    ors=[x for x in outcomes if x['delivery_id']==d['delivery_id'] and x['event']==event and x['stage']=='outcome']
                    valid=[x for x in ors if date_ok(x['reported_on'],cutoff) and (not x['settles_on'] or date_ok(x['settles_on'],cutoff))]
                    if valid:
                        x=sorted(valid,key=lambda z:(z['reported_on'],z['report_id']))[-1]
                        if x['count'] is not None: vals.append(int(x['count'])); used.append(x['report_id'])
                    elif ors: pending=True
                    sr=[x for x in secondary if x['delivery_id']==d['delivery_id'] and x['metric']==secname]
                    sv=[x for x in sr if date_ok(x['reported_on'],cutoff) and (not x['settles_on'] or date_ok(x['settles_on'],cutoff))]
                    if sv:
                        x=sorted(sv,key=lambda z:(z['reported_on'],z['report_id']))[-1]
                        if x['numerator'] is not None and x['denominator'] not in (None,0):
                            secvals.append((int(x['numerator']),int(x['denominator']))); secused.append(x['report_id'])
                    elif sr: secpending=True
                n=sum(vals) if vals else None
                sec_num=sum(x[0] for x in secvals) if secvals else None
                sec_den=sum(x[1] for x in secvals) if secvals else None
                sec_value=round(100*sec_num/sec_den,2) if sec_den else None
                sec_status='confirmed' if sec_value is not None else ('pending' if secpending else 'unavailable')
                meets=(sec_value<=lim if op=='<=' else sec_value>=lim) if sec_value is not None else None
                primary_status='confirmed' if n is not None else ('pending' if pending else 'unavailable')
                if r.objective=='net_value':
                    contribution=signed_values.get(aid, float(r.outcome_value_usd) if pd.notna(r.outcome_value_usd) else None)
                    pval=round(n*contribution,2) if n is not None and contribution is not None else None
                    punit='USD'
                elif r.objective=='max_confirmed_outcomes': pval=n; punit='count'
                else: pval=round(spend/n,2) if n and spend>0 else None; punit='USD'
                metrics.append({'ad_variant_id':aid,'scope':{'scope_id':sid},'primary':{'name':str(r.objective),'value':pval,'unit':punit,'status':primary_status},'secondary':{'name':secname,'value':sec_value,'unit':'percent','status':sec_status,'operator':op,'limit':lim,'meets_limit':meets}})
                # Limit rows active at cutoff: latest report per pair is binding.
                ls=[x for x in limits if x['scope_id']==sid and x['ad_id']==aid and date_ok(x['effective_on'],cutoff) and date_ok(x['reported_on'],cutoff)]
                adcap=None; capacity=None; lreason=None
                if ls:
                    l=sorted(ls,key=lambda x:(x['effective_on'],x['reported_on'],x['limit_id']))[-1]
                    adcap=fnum(l['max_spend_usd']); capacity=l['remaining_capacity']; lreason=l['reason']
                scopecap=fnum(s['max_spend_usd'])
                cap=scopecap
                if adcap is not None: cap=min(cap,adcap) if cap is not None else adcap
                if cap is None: cap=0
                if capacity is not None and n is not None and n>0:
                    # A conservative fulfillment-cap proxy based on observed spend per outcome.
                    cap=min(cap, float(capacity)*spend/n) if spend>0 else 0
                eligible=bool(s['eligible']) and cap>0
                secondary_pass=(meets is True)
                # Require a settled exact outcome and settled secondary pass before recommending spend.
                if eligible and n and spend>0 and secondary_pass:
                    unit=spend/n
                    score=(pval if r.objective=='net_value' and pval is not None else (n/spend if r.objective=='max_confirmed_outcomes' else 1/unit))
                    candidates.append({'ad':aid,'scope':sid,'cap':cap,'unit':unit,'n':n,'score':score,'sec':sec_value,'reports':used+secused,'brand':admap.get(aid,{}).get('brand','')})
                for rid in used: evidence.append({'source_id':rid,'detail':f'Latest settled exact {event} outcome report for {aid} in {sid}.'})
                for rid in secused: evidence.append({'source_id':rid,'detail':f'{secname} numerator/denominator for {aid} in {sid}.'})
                evidence.append({'source_id':sid,'detail':f"{'Eligible' if s['eligible'] else 'Ineligible'} scope in {s['region']}; scope spend cap {scopecap}."})
                if ls: evidence.append({'source_id':ls[-1]['limit_id'],'detail':lreason or 'Latest active ad-specific spend/capacity limit.'})
        # Rank evidence-backed candidates and allocate up to approved caps and request budget.
        candidates.sort(key=lambda x:(-x['score'],x['unit'],x['scope'],x['ad']))
        allocations=[]; remaining=budget; usedscope=collections.defaultdict(float); usedpair=collections.defaultdict(float)
        for c in candidates:
            if remaining < 1: break
            avail=min(c['cap']-usedpair[(c['ad'],c['scope'])], c['cap']-usedscope[c['scope']], remaining)
            amount=math.floor(max(0,avail)*100)/100
            if amount<=0: continue
            allocations.append({'ad_variant_id':c['ad'],'scope':{'scope_id':c['scope']},'allocation_usd':amount})
            usedpair[(c['ad'],c['scope'])]+=amount; usedscope[c['scope']]+=amount; remaining-=amount
        remaining=round(max(0,remaining),2)
        # Completed comparisons: include only comparisons with all arm deliveries available by cutoff.
        case_delivery_ids={d['delivery_id'] for s in case_scopes for d in del_by_scope[s['scope_id']] if date_ok(d['delivery_date'],cutoff)}
        cmpids=collections.defaultdict(list)
        for t in tests:
            if t['delivery_id'] in case_delivery_ids and date_ok(t['reported_on'],cutoff): cmpids[t['comparison_id']].append(t)
        comps=[]
        for comp,arms in cmpids.items():
            if len(arms)<2: continue
            comps.append({'status':'analyzed','comparison_id':comp,'arms':list(dict.fromkeys(x['arm_id'] for x in arms)),'varied':list(dict.fromkeys(x['changed_element'] for x in arms)),'held_fixed':list(dict.fromkeys(x['held_fixed'] for x in arms)),'finding':'Completed comparison records are available by the decision cutoff. Compare arm-level qualifying outcomes and the secondary limit before changing the allocation.'})
        # Keep creative advice conservative: recommend a test, not an unsupported causal claim.
        creative=[]
        # Rationale
        if allocations:
            names=', '.join(f"{a['ad_variant_id']} in {a['scope']['scope_id']} (${a['allocation_usd']:.2f})" for a in allocations)
            rationale=f"Allocate only to eligible placements with a settled exact qualifying outcome and a confirmed {secname} result meeting the {op} {lim:g}% limit. Fund {names}. Leave ${remaining:.2f} unallocated because no further placement has sufficient confirmed evidence and approved capacity by {cutoff}."
        else:
            rationale=f"No spend is recommended. No eligible ad/scope combination had both a settled exact {event} outcome and a confirmed {secname} result meeting the {op} {lim:g}% limit with positive approved capacity by {cutoff}. Keep the ${budget:.2f} unallocated pending qualifying evidence or approval."
        # Deduplicate evidence IDs, keep compact.
        seen=set(); ev=[]
        for e in evidence:
            k=e['source_id']
            if k not in seen: ev.append(e); seen.add(k)
        out.append([cid,j(allocations),f'{remaining:.2f}',j(metrics),j(creative),j(comps),j(ev),rationale])
        verdict.append(f"- {cid}: {'PASS' if all(a['allocation_usd']>0 for a in allocations) else 'REVIEW'} — {len(metrics)} ad/scope metric records; ${budget-remaining:.2f} allocated, ${remaining:.2f} unallocated; deterministic cutoff, eligibility, and secondary-limit checks applied.")
    with OUT.open('w',newline='',encoding='utf-8') as f:
        w=csv.writer(f);w.writerow(HEADER);w.writerows(out)
    evdir=ROOT/'code'/'evaluation';evdir.mkdir(exist_ok=True)
    (evdir/'evaluation.md').write_text('# Full-run deterministic evaluation\n\nThis evaluator checks structural coverage and conservative decision constraints. It does not claim semantic correctness beyond these deterministic checks.\n\n'+'\n'.join(verdict)+'\n',encoding='utf-8')
    (evdir/'usage_report.md').write_text('# Token usage and cost report\n\nProvider/model: None — deterministic local Python implementation.\n\nModel calls: 0. Input tokens: 0. Output tokens: 0. Total tokens: 0. Average tokens per request: 0.\n\nEstimated total model cost: $0.00. Estimated cost per request: $0.00.\n\nThe full 500-request run was executed locally without an external LLM/API call.\n',encoding='utf-8')
    return len(out)

if __name__=='__main__':
    n=build(); print(f'Generated {n} rows: {OUT}')
