"""Resolve independently. Signed inputs remain unchanged on ambiguous upstream data."""
import copy
import json
import os
import struct
from pathlib import Path
from upstream import NX,REPOS,NAMES,latest,evidence,version,require


def read_baseline(root):
    old=json.loads((root/'catalog.json').read_text())
    require(set(old)=={'serial','revision',*REPOS},'unexpected catalog repositories')
    raw=(root/'catalog.bin').read_bytes()
    magic,serial,size,count=struct.unpack_from('<4sIII',raw)
    require(magic==b'NXC1' and serial==old['serial'] and count==3
            and len(raw)==904+size+64,'invalid previous catalog')
    number,length,digest,field=struct.unpack_from('<II32s256s',raw,16+2*296)
    require(number>0 and number%256==0,'invalid NX Boot version')
    v=f'{number>>24}.{number>>16&255}.{number>>8&255}'
    url=f'https://github.com/{NX}/releases/download/v{v}/NXBoot-{v}-GUI.zip'
    item=old[NX]
    require(item['version']==v and item['url']==url and field.rstrip(b'\0')==url.encode()
            and item['size']==length and item['digest']=='sha256:'+digest.hex(),
            'invalid NX Boot release baseline')
    return old


def refresh(baseline, old, force=False):
    rules=copy.deepcopy(baseline)
    entries={}
    errors=[]
    for i,repo in enumerate(REPOS):
        prior=old[repo]
        try:
            item,body=latest(i)
            v=item['version']
            if prior:
                same=all(prior.get(k)==item[k] for k in ('version','size','url','digest'))
                require(same or version(v)>version(prior['version']),'changed asset or rollback')
                if same and (i==2 or (not force and prior.get('verified_commit'))):
                    entries[repo]=prior
                    continue
            if i<2:
                rows,hi,sha=evidence(i,item,body,rules['builds'])
                rules_for=[r for r in rules['components'] if r[0]==NAMES[i]]
                last=max(rules_for,key=lambda r:version(r[1]))
                require(version(hi)>=version(last[3]),'support regressed')
                require(version(hi)[0]<=version(last[3])[0]+1,'unexpected HOS jump')
                known=next((r for r in rules_for if r[1]==v),None)
                if known:
                    require(known[3]==hi,'existing support rule conflicts with upstream')
                    floor=known[2]
                else:
                    require(version(v)>version(last[1]),'older release')
                    require(len(rows)+len(rules['components'])+1<=224 and len(rules['components'])<128,'database at capacity')
                    floor=last[2]
                    rules['components'].append([NAMES[i],v,floor,hi])
                rules['builds']=rows
                item.update(verified_commit=sha,compatibility=[floor,hi])
            entries[repo]=item
        except Exception as exc:
            # Do not write arbitrary upstream strings or credentials to Actions logs.
            errors.append(NAMES[i]+' ('+type(exc).__name__+')')
            entries[repo]=prior
    if rules!=baseline:
        rules['revision']+=1
    return rules,entries,errors


def main():
    old=read_baseline(Path('.'))
    baseline=json.loads(Path('rules.json').read_text())
    rules,entries,errors=refresh(baseline,old,os.getenv('GITHUB_EVENT_NAME')!='schedule')
    report=[]
    for i,repo in enumerate(REPOS):
        item=entries[repo]
        if item:
            report.append(NAMES[i]+' '+item['version']+' '+str(item.get('compatibility','')))
    report.append('Database '+str(rules['revision'])+', '+str(len(rules['builds']))+' builds')
    for err in errors:
        print('::warning::Kept previous release for '+err)
        report.append('Check failed. Kept last verified version for '+err)
    print('\n'.join(report))
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:
            f.write('\n\n'.join(report)+'\n')
    Path('plan.json').write_text(json.dumps(dict(rules=rules,entries=entries,errors=errors)))


if __name__=='__main__':
    main()
