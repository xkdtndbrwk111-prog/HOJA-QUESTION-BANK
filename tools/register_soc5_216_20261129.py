#!/usr/bin/env python3
"""Reconstruct canonical effective archives from the teacher-reviewed data and exact image bytes.
The original candidate ZIP digests are recorded; source-only audit files are not reconstructed."""
import base64,collections,copy,hashlib,io,json,pathlib,re,zipfile
R=pathlib.Path('.')
def sha(b):return hashlib.sha256(b).hexdigest()
def jb(x):return (json.dumps(x,ensure_ascii=False,indent=2)+'\n').encode()
def compact(x):return json.dumps(x,ensure_ascii=False,separators=(',',':')).replace('</','<\\/')
def read(p):return json.loads(p.read_bytes())
def write(p,x):p.write_bytes(jb(x))
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def pack(d):
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for n,b in sorted(d.items()):
            i=zipfile.ZipInfo(n,(2026,11,29,0,0,0));i.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(i,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    return out.getvalue()
data={}
inputs={'review-data.js':'45686e560b748e86a4c857b82881ed99fde9f14a9aaa795b8ffef318a3fb5bb0','unit-meta.js':'857468beccdf74494c0de75212d7dc535ab3153cb2d550917fada9ba4d2840d2','render-tags.js':'5046c77d38264b81b68ffdabcb898552dd1b4ec7f886c7d581596b3ab2e5ecb1'}
parts={}
for f,digest in inputs.items():
    raw=(R/'workflow/soc5-216-input'/f).read_bytes().rstrip(b'\r\n')
    assert sha(raw)==digest,(f,sha(raw),digest)
    parts[f]=raw.decode()
s='\n'.join(parts.values())
def extract(name):
    m=re.search(r'\bconst\s+'+name+r'\s*=\s*',s);assert m,name
    return json.JSONDecoder().raw_decode(s[m.end():])[0]
qs=extract('DATA_CONCISE');assert qs==extract('DATA_ORIGINAL')
images=extract('IMAGES');tags=extract('HOJA_RENDER_TAGS')
assert len(qs)==216 and len(images)==26 and len(tags)==216
data['review-data.js']=(qs,images,tags)
specs=[
 ('review-data.js','soc5-2-common-u1-1-prehistoric','1-1','선사 시대와 고조선 사람들의 생활 모습',46,4,11,7,'503010c3c39c880301bdd756945077ce7f0dc90ead95c38d0470936c07889375'),
 ('review-data.js','soc5-2-common-u1-2-ancient','1-2','고대 사람들의 생활 모습',57,4,8,6,'83bb2ef282c367cdbaab92784d2e8ad3aab0c907684d4cbd1e4094035830f9a1'),
 ('review-data.js','soc5-2-common-u1-3-goryeo','1-3','고려 시대 사회 모습과 사람들의 생활 모습',52,3,8,6,'0f61e22cc446f4836a13005a39a90dde680bce2da291a28e4dda65bf98c9128d'),
 ('review-data.js','soc5-2-common-u2-1-joseon','2-1','조선 시대의 유교 문화',61,3,8,7,'2ff565598c5053f5323ec339bc2d2d4cdebb61a1f26e6dd7eaa647f4a0963abd')
]
reports=[]
for key,old,number,title,count,rev,iq,assets,original_sha in specs:
    cid=f'soc5-s2-u{number}-common';uid='s5u'+number.replace('-','')
    qs,images,tags=data[key]
    src=[q for q in qs if q['questionId'].startswith(old+':')]
    assert len(src)==count and len({q['questionId'] for q in src})==count
    out=[];effective=[];newtags={};used={};imgfiles={};fixed={}
    for o in src:
        q=copy.deepcopy(o);local=q['localId'];assert q['questionId']==old+':'+local
        q['id']=uid+':'+local;q['questionId']=cid+':'+local;q['unit']=uid
        group=q.get('group')
        if group:
            assert group.startswith(old+':')
            q['group']=cid+group[len(old):]
        assert not q.get('dialogue') and not any(c.get('image') for c in q['choices'])
        t=copy.deepcopy(tags[o['questionId']]);t['questionId']=q['id']
        t['layout']['preferredLayout']='C' if q.get('image') else 'A'
        if q.get('image'):
            srcpath=q['image'].removeprefix(old+'/')
            assert srcpath.startswith('assets/') and o['image'] in images
            uri=images[o['image']];assert uri.startswith('data:image/webp;base64,')
            raw=base64.b64decode(uri.split(',',1)[1],validate=True)
            assert raw[:4]==b'RIFF' and raw[8:12]==b'WEBP'
            imgfiles['effective/'+srcpath]=raw
            q['image']=cid+'/'+srcpath;used[q['image']]=uri
            t['layout']['rendererHint']='split'
            t['layout']['teacherLayoutLock']=True
            t['layout']['teacherPreference']='C'
            fixed[q['questionId']]={'family':'C','rendererHint':'split'}
            for im in t.get('images',[]):
                if im.get('asset')==o['image']:im['asset']=q['image']
            q['layoutHint']='C'
        else:
            t['layout']['rendererHint']=None
            q['layoutHint']=None
        q['renderTags']=t
        newtags[q['id']]=t
        c={'questionId':q['questionId'],'type':q['type'],'content':[{'kind':'text','text':q['prompt']}],
           'answer':q['answer'],'explanation':q['explanation'],
           'provenance':{'inputFormat':'assessment-rebuild-v0.1.2','commonBasis':q.get('source',''),'conceptTopic':t.get('topic',''),'reviewDataId':o['questionId'],'sourceCandidateSha256':original_sha}}
        if q.get('image'):
            c['content'].append({'kind':'image','src':srcpath,'alt':q['imageAlt']})
            if srcpath.startswith('assets/real_'):
                credits={
                    'assets/real_stone_knife.webp':('국립중앙박물관 신수895, 반달돌칼','https://www.museum.go.kr/MUSEUM/contents/M0502000000.do?relicId=20907&schM=view'),
                    'assets/real_bronze_dagger.webp':('국립중앙박물관 신수3094, 요령식 동검','https://www.museum.go.kr/MUSEUM/contents/M0502000000.do?relicId=2040&schM=view'),
                    'assets/real_plain_pottery.webp':('국립중앙박물관 신수11556, 송국리형 토기','https://www.museum.go.kr/MUSEUM/contents/M0502000000.do?relicId=172946&schM=view'),
                    'assets/real_dolmen.webp':('한국학중앙연구원 한국민족문화대백과사전, 강화 부근리 지석묘 중 18번 고인돌 정면','https://encykorea.aks.ac.kr/Article/E0001531'),
                    'assets/real_celadon.webp':('간송미술문화재단 워터마크 표시','https://archive.sb.go.kr/item/3500'),
                    'assets/real_bulguksa.webp':('사용자 제공 불국사 및 석굴암 사진 (두 패널)',''),
                    'assets/real_iron_armor.webp':('사용자 제공 사진; 원본 후보 가야 출토 식별번호 미확인',''),
                    'assets/real_sundial.webp':('사용자 제공 사진; 원본 후보 복제품 여부 미확인',''),
                    'assets/real_rain_gauge.webp':('사용자 제공 사진; 원본 후보 복제품 여부 미확인','')}
                credit,url=credits.get(srcpath,('사용자 제공 사진',''))
                c['provenance']['mediaSource']={'asset':srcpath,'credit':credit,'url':url or None,'teacherApproval':'APPROVED_2026-11-29','independentAudit':'NOT_PERFORMED'}
        if q['type']=='MCQ':
            assert len(q['choices'])==4 and q['answer']['choiceId'] in [x['id'] for x in q['choices']]
            c['choices']=[{'id':x['id'],'content':[{'kind':'text','text':x['text']}]} for x in q['choices']]
        elif q['type']=='OX':assert type(q['answer']['value']) is bool and not q['choices']
        elif q['type']=='SHORT':
            assert q['answer']['text'] and not q['choices']
            c['acceptedAnswers']=q['accepted']
        else:raise ValueError(q['type'])
        if group:c['groupId']=q['group']
        assert c['explanation']==o['explanation'] and c['answer']==o['answer'] and c['content'][0]['text']==o['prompt']
        effective.append(c);out.append(q)
    assert len(fixed)==iq and len(imgfiles)==assets,(cid,len(fixed),len(imgfiles))
    # Only ID namespace and explicit image layout change. No prompt, answer, option, explanation, source or image content changes.
    fulltitle=f'초등 사회 5-2 {number}. {title} (2종 공통)'
    release=cid+'-teacher-20261129-r1'
    cart={'schemaVersion':'qb1-draft.1','cartridgeId':cid,'revision':rev+1,'title':fulltitle,
          'metadata':{'grade':5,'semester':2,'subject':'사회','publisher':'공통(천재 김정인·비상 설규주 형성평가 재구성)','unit':number,'unitNumber':int(number[0]),'unitTitle':title,'status':'approved'},
          'reviewStatus':'teacher_approved','questions':effective}
    meta={uid:{'label':'5학년 '+number,'title':title,'count':count}}
    html=('<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>'+fulltitle+'</title></head><body><script>\n'+
          '\n'.join('const '+k+'='+compact(v)+';' for k,v in [('DATA_ORIGINAL',out),('DATA_CONCISE',out),('IMAGES',used),('HOJA_RENDER_TAGS',newtags),('UNIT_META',meta)])+'\n</script></body></html>\n').encode()
    rights='TEACHER_CONFIRMED_ALL_SOURCES_NOT_INDEPENDENTLY_AUDITED'
    approval={'teacherApproval':'APPROVED','approvalDate':'2026-11-29','cartridgeId':cid,'title':fulltitle,'releaseId':release,
              'scope':'teacher-approved review text, answer, choices, group, images and left-right layout','gameDeployment':'NOT_DEPLOYED',
              'sourceCandidateSha256':original_sha,'sourceReviewDataSha256':inputs[key],'publicMediaRights':rights,
              'note':'Reconstructed from exact approved reviewer data. Original candidate ZIP was independently compared locally (all question/answer/choice/explanation/group/accepted/image/alt fields equal); source-only candidate audit records were not transferred. Teacher explicitly confirmed all image sources and approved use on 2026-11-29. No independent rights clearance or live game test claimed.'}
    d={'effective/cartridge.json':jb(cart),'presentation/renderer-data.html':html,'presentation/layout-preferences.json':jb({'schemaVersion':'hoja-layout-preferences-v1','fixed':fixed}),
       'release/approval.json':jb(approval),**imgfiles}
    d['release/file-manifest.json']=jb({'files':{n:{'sha256':sha(b),'bytes':len(b)} for n,b in d.items()}})
    z=pack(d)
    with zipfile.ZipFile(io.BytesIO(z)) as f:
        assert f.testzip() is None
        assert all(f.read(n)==b for n,b in d.items())
    path=R/'approved/social/grade5/semester2'/cid;path.mkdir(parents=True,exist_ok=False)
    archive=cid+'-teacher-approved-20261129-r1.zip';(path/archive).write_bytes(z)
    types=dict(collections.Counter(x['type'] for x in effective))
    unit={'id':cid,'releaseId':release,'teacherApproval':'APPROVED','approvalDate':'2026-11-29','gameDeployment':'NOT_DEPLOYED','sourceRevision':rev,'effectiveRevision':rev+1,'questions':count,'types':types,'assets':assets,
          'archive':archive,'archiveBytes':len(z),'archiveSha256':sha(z),'gitBlobSha':blob(z),'sourceCandidateSha256':original_sha,'sourceReviewDataSha256':inputs[key],
          'effectiveCartridge':'effective/cartridge.json','effectiveAssets':'effective/assets/','reviewedPresentation':'presentation/renderer-data.html','reviewedPresentationSha256':sha(html),'approvedLayout':'presentation/layout-preferences.json','publicMediaRights':rights,'liveGameTest':'NOT_RUN'}
    write(path/'manifest.json',unit)
    solo=len({q.get('group') or q['id'] for q in out if q['type']!='SHORT'})
    team=len({q.get('group') or q['id'] for q in out})
    assert solo>=25 and team>=solo
    reports.append({'id':cid,'title':title,'questions':count,'types':types,'assets':assets,'imageQuestionsSplit':iq,'soloEffective':solo,'teamEffective':team,'archiveSha256':sha(z),'sourceCandidateSha256':original_sha})
    print('APPROVED',cid,count,solo,team,iq,sha(z))
p=R/'approved/catalog.json';cat=read(p);assert cat['summary']['approvedUnits']==34 and cat['summary']['approvedQuestions']==1195
cat['updatedAt']='2026-11-29';cat['summary']['approvedUnits']=38;cat['summary']['approvedQuestions']=1411;cat['summary']['social']=673
social=cat['subjects']['social'];social['units']=14;social['questions']=673
social['paths'] += ['social/grade5/semester2/'+x['id']+'/' for x in reports];write(p,cat)
p=R/'workflow/state.json';state=read(p);state['registeredApproved']={'units':38,'questions':1411};state['teacherApprovedIncludingUnregistered']={'units':38,'questions':1411};state['lastUpdated']='2026-11-29'
rp='workflow/soc5-216-approval-report.json'
state['workstreams'].append({'id':'social-grade5-216','name':'사회 5-2 1-1~2-1 216문항','status':'APPROVED_GITHUB_REGISTERED','entry':rp,'evidence':[rp]+['approved/social/grade5/semester2/'+r['id']+'/manifest.json' for r in reports],'facts':['교사 승인 4단원 216문항; 검수 데이터와 원래 ZIP의 학생용 문항 데이터 전수 일치','이미지 26종, 그림 문제 35개 C 좌우 고정'], 'next':['정본 런타임 재생성 및 독립 렌더링 시험','교사 출처 확인 승인 기록, 활성 카탈로그 발행']})
write(p,state)
report={'status':'APPROVED_SOURCE_RECONSTRUCTED','teacherApproval':'APPROVED','approvalDate':'2026-11-29','sourceReviewDataSha256':inputs,'originalCandidateStudentFieldComparison':'216/216 matched locally','sourceAuditFiles':'not transferred; candidate ZIP digests retained','units':reports,'questions':216,'assets':26,'imageQuestionsSplit':35,'actualBrowser':'NOT_RUN','publicMediaRights':'Teacher confirmed all sources; independent audit not performed','runtime':'NOT_YET_BUILT'}
write(R/rp,report)
assert sum(x['questions'] for x in reports)==216 and sum(x['assets'] for x in reports)==26 and sum(x['imageQuestionsSplit'] for x in reports)==35
print('SOC5_CANONICAL_PASS 216 26 35')
