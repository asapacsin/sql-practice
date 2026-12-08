"""Independent Python business-rule oracle; never imported by the learner CLI."""
from collections import defaultdict,Counter
from datetime import date
from decimal import Decimal
import re
from dataset import data,REFERENCE

def expected(n,seed):
    d=data(seed)
    deps=dict(d['departments']); es={x[0]:x for x in d['employees']}
    ls=defaultdict(list); apps=defaultdict(list); salaries=defaultdict(list)
    for eid,l,p in d['languages']: ls[eid].append((l,p))
    for a in d['applications']: apps[a[1]].append(a)
    for eid,when,sal in d['salary_history']:
        if when<=str(REFERENCE): salaries[eid].append((when,Decimal(sal)))
    customers={x[0]:x for x in d['customers']}; hotels={x[0]:x for x in d['hotels']}; jobs={x[0]:x for x in d['jobs']}
    bookings=defaultdict(list)
    for b in d['bookings']: bookings[b[1]].append(b)
    def age(e):
        if e[2] is None: return None
        born=date.fromisoformat(e[2]); return REFERENCE.year-born.year-((REFERENCE.month,REFERENCE.day)<(born.month,born.day))
    def fluent(eid,lang): return (lang,'Fluent') in ls[eid]
    def bilingual(eid): return fluent(eid,'English') and fluent(eid,'Japanese')
    def current(eid): return max(salaries[eid])[1] if salaries[eid] else None
    rows=[]
    if n==1:
        rows=[(e[0],e[1],age(e),deps[e[3]]) for e in es.values() if deps.get(e[3])=='IT' and age(e) is not None and age(e)>=25 and bilingual(e[0])]
    elif n==2:
        rows=[(e[0],e[1],age(e)) for e in es.values() if age(e)==25]
    elif n==3:
        rows=[(e[0],e[1],deps.get(e[3])) for e in es.values()]
    elif n==4:
        rows=[(e[0],e[1],age(e)) for e in es.values() if e[2] and e[2][5:]=='12-07']
    elif n==5:
        rows=[(e[0],e[1],date.fromisoformat(e[2]) if e[2] else None,e[3]) for e in es.values() if e[2] is None or e[3] is None]
    elif n==6:
        rows=[e[:2] for e in es.values() if fluent(e[0],'English')]
    elif n==7:
        rows=list({(e[0],e[1],l,p) for e in es.values() if deps.get(e[3])=='IT' for l,p in ls[e[0]] if l is not None})
    elif n==8:
        rows=[(e[0],e[1],deps.get(e[3]),len({l for l,p in ls[e[0]] if l is not None})) for e in es.values()]
    elif n==9:
        rows=[(a[0],es[a[1]][1],jobs[a[2]][1],deps.get(jobs[a[2]][2])) for a in d['applications'] if a[4]=='accepted']
    elif n==10:
        rows=[(b[0],customers[b[1]][1],hotels[b[2]][1],(date.fromisoformat(b[4])-date.fromisoformat(b[3])).days) for b in d['bookings'] if b[5]=='completed']
    elif n==11:
        rows=[(did,name,sum(e[3]==did and fluent(e[0],'English') for e in es.values())) for did,name in deps.items()]
    elif n==12:
        pairs=Counter((a[1],a[2]) for a in d['applications'])
        rows=[(eid,es[eid][1],jid,jobs[jid][1],count) for (eid,jid),count in pairs.items() if count>=2]
    elif n==13:
        rows=[e[:2] for e in es.values() if bilingual(e[0])]
    elif n==14:
        rows=[e[:2] for e in es.values() if fluent(e[0],'English') and ('Japanese','Basic') in ls[e[0]]]
    elif n==15:
        for e in es.values():
            count=len({l for l,p in ls[e[0]] if p=='Fluent' and l is not None})
            if count==2: rows.append((e[0],e[1],count))
    elif n==16:
        rows=[(*key,count) for key,count in Counter(d['languages']).items() if count>1]
    elif n==17:
        rows=[(did,name,sum(e[3]==did and bilingual(e[0]) for e in es.values())) for did,name in deps.items()]
    elif n==18:
        for hid,name,city in hotels.values():
            bs=[b for b in d['bookings'] if b[2]==hid]
            rows.append((hid,name,sum(Decimal(b[6] or 0) for b in bs if b[5]=='completed'),sum(b[5]=='completed' for b in bs),sum(b[5]=='cancelled' for b in bs)))
    elif n==19:
        rows=[e[:2] for e in es.values() if fluent(e[0],'English') and not fluent(e[0],'Japanese')]
    elif n==20:
        rows=[(e[0],e[1],deps.get(e[3])) for e in es.values() if not ls[e[0]]]
    elif n==21:
        rows=[e[:2] for e in es.values() if ls[e[0]] and all(p=='Fluent' for l,p in ls[e[0]])]
    elif n==22:
        for cid,name,city in customers.values():
            cities={hotels[b[2]][2] for b in bookings[cid] if b[5]=='completed'}
            if {'Taipei','Tokyo'}<=cities and not any(b[5]=='cancelled' for b in bookings[cid]): rows.append((cid,name))
    elif n==23:
        for e in es.values():
            ages=[age(peer) for peer in es.values() if peer[3]==e[3] and age(peer) is not None]
            if e[3] is not None and age(e) is not None and age(e)*len(ages)>sum(ages): rows.append((e[0],e[1],age(e),deps[e[3]]))
    elif n==24:
        for e in es.values():
            if any(a[4]=='rejected' and b[4]=='accepted' and a[2]==b[2] and a[3]<b[3] for a in apps[e[0]] for b in apps[e[0]]): rows.append(e[:2])
    elif n==25:
        pairs=defaultdict(list)
        for a in d['applications']: pairs[(a[1],a[2])].append(a)
        for (eid,jid),records in pairs.items():
            a=max(records,key=lambda a:(a[3],a[0])); rows.append((eid,jid,a[0],a[4],date.fromisoformat(a[3])))
    elif n==26:
        for e in es.values():
            if e[3] is None or current(e[0]) is None: continue
            bands=sorted({current(peer[0]) for peer in es.values() if peer[3]==e[3] and current(peer[0]) is not None},reverse=True)
            rank=bands.index(current(e[0]))+1
            if rank<=2: rows.append((e[0],e[1],e[3],current(e[0]),rank))
    elif n in (27,28):
        for cid,bs in bookings.items():
            total=Decimal(0); previous=None
            for b in sorted([b for b in bs if b[5]=='completed'],key=lambda b:(b[3],b[0])):
                ci=date.fromisoformat(b[3]); total+=Decimal(b[6] or 0)
                if n==27: rows.append((cid,b[0],ci,Decimal(b[6]) if b[6] is not None else None,total))
                else: rows.append((cid,b[0],ci,previous,(ci-previous).days if previous else None))
                previous=date.fromisoformat(b[4])
    elif n==29:
        elig=[e for e in es.values() if e[3] is not None and age(e) is not None and 25<=age(e)<=30 and bilingual(e[0])]
        rows=[(e[0],e[1],age(e),e[3],deps[e[3]]) for e in elig if age(e)==max(age(peer) for peer in elig if peer[3]==e[3])]
    elif n==30:
        rows=[(e[0],e[1],age(e),current(e[0]),len({a[2] for a in apps[e[0]] if a[4]=='accepted'})) for e in es.values() if deps.get(e[3])=='IT' and age(e) is not None and 25<=age(e)<=30 and bilingual(e[0])]
    elif n==31:
        rows=[(cid,text,None if text is None else ('******' if re.fullmatch(r'[0-9]{6}',text) else '******(*)' if re.fullmatch(r'[0-9]{6}\([0-9]\)',text) else text)) for cid,text in d['masking_cases']]
    return rows
