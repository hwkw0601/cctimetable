"""Convert the captured weekly booking rows into local timetable entries.
No network access; only reads the supplied source_compact.txt.
"""
import json, re, hashlib, itertools, collections, pathlib
P=pathlib.Path(__file__).resolve().parent
DAYS='월화수목금토일'
CAMPUS=None; room=None; groups=[]; coverage=[]
for line in (P/'source_compact.txt').read_text(encoding='utf-8').splitlines():
    if line.startswith('@'):
        CAMPUS=line[1:]; continue
    if line.startswith('#'):
        b,r,n=line[1:].split('|');room=(CAMPUS,b,r);coverage.append({'campus':CAMPUS,'building':b,'room':r,'booking_rows':int(n),'status':'조회 완료' if int(n) else '정규강의 표시 없음'});continue
    name, tokens=line.split('\t'); events=[]
    for t in tokens.split(','):
        assert re.fullmatch(r'[0-6][0-9]{8}',t),t
        d=int(t[0]); sh,sm,eh,em=map(int,(t[1:3],t[3:5],t[5:7],t[7:9]));a=sh*60+sm;z=eh*60+em;assert 0<=a<z<=1440,t
        events.append((d,a,z))
    assert len(events)==len(set(events)),(room,name)
    groups.append((room,name,sorted(events)))
assert len(coverage)==87 and len(groups)==273
assert sum(c['booking_rows'] for c in coverage)==sum(len(x[2]) for x in groups)==878

def fmt(m):return f'{m//60:02d}:{m%60:02d}'
def blocks(events):
    res=[]
    for d,a,b in sorted(events):
        if res and d==res[-1][0] and a<=res[-1][2]+10:
            d0,a0,b0=res[-1];res[-1]=(d0,a0,max(b0,b))
        else:res.append((d,a,b))
    return res

def unique_partition(e):
    # Only derive a provisional section when the conventional two-day
    # 3-period patterns can cover all source rows uniquely.
    if len(e)<6 or len(e)%3 or not all(a%60==0 and b==a+50 for d,a,b in e): return None
    sets=[]
    for i,j,k in itertools.combinations(range(len(e)),3):
        v=[e[i],e[j],e[k]]; ds=collections.Counter(x[0] for x in v)
        if sorted(ds.values())!=[1,2]: continue
        same=[x for x in v if ds[x[0]]==2];other=next(x for x in v if ds[x[0]]==1)
        if abs(same[0][0]-other[0])!=2 or same[1][1]-same[0][1]!=60:continue
        if other[1] not in (same[0][1],same[1][1]):continue
        sets.append(frozenset((i,j,k)))
    byidx=collections.defaultdict(list)
    for s in sets:
        for i in s:byidx[i].append(s)
    solutions=[]
    def solve(rem,chosen):
        if len(solutions)>1:return
        if not rem:solutions.append(chosen[:]);return
        i=min(rem,key=lambda x:sum(s<=rem for s in byidx[x]))
        for s in byidx[i]:
            if s<=rem:solve(rem-s,chosen+[s])
    solve(frozenset(range(len(e))),[])
    if len(solutions)==1:return [sorted(e[i] for i in s) for s in solutions[0]]
    return None

def split_records(e):
    bs=blocks(e); count=collections.Counter(d for d,a,b in bs)
    if len(e)<=4 and max(count.values())<=1:return [(e,'과목명·강의실 기준 묶음')]
    if all(d==e[0][0] for d,a,b in e) and len(bs)==1:return [(e,'같은 날 연속 시간')]
    p=unique_partition(e)
    if p:return [(x,'요일·교시 패턴으로 가분반 구분 (검증 필요)') for x in p]
    # Ambiguous records: preserve each uninterrupted meeting, don't assume
    # these are separate official sections or merge disconnected meetings.
    return [([x for x in e if x[0]==d and a<=x[1] and x[2]<=b],'분반 불명 · 개별 시간 블록 (다른 요일의 수업과 같은 분반일 수 있음)') for d,a,b in bs]

courses=[]; raw=[]
for (camp,b,r),name,e in groups:
    room=f'{b} {r}'
    for d,a,z in e:raw.append({'campus':camp,'building':b,'room':room,'name':name,'date':f'2027-03-{d+8:02d}','day':DAYS[d],'start':fmt(a),'end':fmt(z),'type':'강의(정규)'})
    parts=split_records(e)
    for p,why in parts:
        p=sorted(p); meetings=[{'d':DAYS[d],'start':fmt(a),'end':fmt(z)} for d,a,z in blocks(p)]
        code='SOW3109-01-00' if name=='사회복지자료분석론' and b=='연희관' and r=='027-1' else ''
        slots=[{'d':m['d'],'p':list(range(max(0,int(m['start'][:2])-8),max(0,(int(m['end'][:2])*60+int(m['end'][3:])+59)//60-8)))} for m in meetings]
        time=' / '.join(f"{m['d']} {m['start']}–{m['end']}" for m in meetings)
        cid=hashlib.sha256((camp+'|'+room+'|'+name+'|'+time).encode()).hexdigest()[:16]
        notes=f'공간대관현황 2027.03.08–14 · {why}. 정식 수강편람과 다를 수 있음.'
        courses.append({'id':'SP27-'+cid,'y':'','code':code,'cr':'','name':name,'prof':'','time':time,'slots':slots,'meetings':meetings,'room':room,'campus':camp,'building':b,'lang':'','notes':notes,'group':'','tentative':True,'source_rows':len(p),'grouping':why})
assert sum(c['source_rows'] for c in courses)==878
assert len(courses)==len({x['id'] for x in courses})
courses.sort(key=lambda c:(c['campus'],c['building'],c['name'].casefold(),c['time'],c['room']))
(P/'data.js').write_text('/* 개인 수강계획용 · 2027-03-08~14 대관현황 표본 · 미확정 */\nconst COURSES = '+json.dumps(courses,ensure_ascii=False,separators=(',',':'))+';\n',encoding='utf-8')
(P/'courses-2027.json').write_text(json.dumps(courses,ensure_ascii=False,indent=2),encoding='utf-8')
(P/'raw-bookings.json').write_text(json.dumps(raw,ensure_ascii=False,indent=2),encoding='utf-8')
coverage_summary={'week':'2027-03-08~2027-03-14','rooms':coverage,'unqueried':['진리관A 전체','자유관A 전체','종합관 전체'],'excluded':['대우관 본관: 토의실 218–225, 415(국제회의실), 418(학생면담실), 607(교수회의실), B130(각당헌)','진리관B 101(전시라운지)'],'reason':'진리관 B 26개 수업 공간 확인 완료. 진리관 A·자유관 A·종합관은 이번 추가 조회 범위에 포함하지 않음.','booking_rows':len(raw),'course_room_groups':len(groups),'selectable_entries':len(courses)}
(P/'coverage.json').write_text(json.dumps(coverage_summary,ensure_ascii=False,indent=2),encoding='utf-8')
print('Validated',len(raw),'raw rows;',len(courses),'selectable entries;',len(coverage),'spaces;',collections.Counter(c['grouping'] for c in courses))
