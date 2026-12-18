"""Build deterministic signed data using Python 3 and OpenSSL 3."""
import os, re, json, struct, subprocess, tempfile, urllib.request
from pathlib import Path
from hashlib import sha256

def check(ok):
    if not ok:
        raise ValueError("Invalid or regressing catalog data")

def ver(s):
    check(re.fullmatch(r'\d{1,3}\.\d{1,3}\.\d{1,3}',s,re.ASCII))
    v = int.from_bytes(bytes(map(int,s.split('.')))+b'\0','big')
    check(v>0)
    return v

def sign(data):
    with tempfile.TemporaryDirectory() as d:
        key, msg, sig = [Path(d)/x for x in ('key','msg','sig')]
        key.write_text(os.environ['CATALOG_KEY'])
        msg.write_bytes(data)
        subprocess.run(['openssl','pkeyutl','-sign','-rawin','-inkey',key,'-in',msg,'-out',sig],check=True)
        subprocess.run(['openssl','pkeyutl','-verify','-pubin','-inkey','publisher.pem','-rawin','-in',msg,'-sigfile',sig],check=True)
        return data+sig.read_bytes()

def database(m):
    b,r=m['builds'],m['components']
    check(0<len(b)<=96 and 0<len(r)<=128 and 0<m['revision']<2**31)
    check(len({d for d,_,_ in b})==len(b)==len({ver(lo) for _,lo,_ in b}))
    check(len({(kind,ver(v)) for kind,v,_,_ in r})==len(r))
    out=struct.pack('<4sIII',b'NXD1',m['revision'],len(b),len(r))
    for d,lo,hi in b:
        check(re.fullmatch('[0-9]{8}',d) and ver(lo)<=ver(hi))
        out+=struct.pack('<8sII',d.encode(),ver(lo),ver(hi))
    for kind,v,lo,hi in r:
        check(ver(lo)<=ver(hi))
        out+=struct.pack('<IIII',['Atmosphere','Hekate'].index(kind),ver(v),ver(lo),ver(hi))
    return sign(out)

repos=['Atmosphere-NX/Atmosphere','CTCaer/hekate','easyworld/NXBoot-Releases']
def release(i):
    repo=repos[i]
    suffix='?per_page=30' if i==2 else '/latest'
    req=urllib.request.Request('https://api.github.com/repos/'+repo+'/releases'+suffix,
        headers={'Authorization':'Bearer '+os.environ['GH_TOKEN'],'User-Agent':'NXBoot-Database'})
    with urllib.request.urlopen(req,timeout=25) as resp:
        obj=json.load(resp)
    if i==2:
        items=[a for a in obj if not a['draft'] and re.fullmatch(r'v\d+\.\d+\.\d+',a['tag_name'])]
        if not items:
            return bytes(296),None
        obj=max(items,key=lambda a:ver(a['tag_name'][1:]))
    check(not obj['draft'] and (i==2 or not obj['prerelease']))
    tag=obj['tag_name']
    version=tag.removeprefix('v')
    value=ver(version)
    prefix=['atmosphere-'+version+'-','hekate_ctcaer_'+version+'_Nyx_','NXBoot-'+version+'-GUI.zip'][i]
    a,=[x for x in obj['assets'] if x['name'].startswith(prefix) and x['name'].endswith('.zip')]
    check(re.fullmatch(r'[A-Za-z0-9.+_-]+',a['name']) and (i!=2 or a['name']==prefix))
    url='https://github.com/'+repo+'/releases/download/'+tag+'/'+a['name']
    check(a['browser_download_url'].replace('%2B','+')==url and len(url)<256 and 65536<=a['size']<=8388608)
    check(re.fullmatch('sha256:[a-f0-9]{64}',a['digest']))
    item=dict(version=version,url=url,size=a['size'],digest=a['digest'])
    if i<2:
        pattern=[r'support (?:was )?added for (\d+\.\d+\.\d+)',r'latest HOS supported:\s*(\d+\.\d+\.\d+)'][i]
        mentions=re.findall(pattern,obj.get('body') or '',re.I)
        item['upstream_hint']=max(mentions,key=ver,default=None)
    return struct.pack('<II32s256s',value,a['size'],bytes.fromhex(a['digest'][7:]),url.encode()),item

def main():
    rules=json.loads(Path('rules.json').read_text())
    db=database(rules)
    dest=Path('catalog.bin')
    old=dest.read_bytes() if dest.exists() else b''
    serial=0
    records=b''
    view={'revision':rules['revision']}
    for i,repo in enumerate(repos):
        slot,item=release(i)
        if old:
            prior=old[16+i*296:312+i*296]
            check(slot==prior or int.from_bytes(slot[:4],'little')>int.from_bytes(prior[:4],'little'))
        records+=slot
        if item and i<2:
            item['compatibility']=next((x[2:] for x in rules['components'] if x[0]==['Atmosphere','Hekate'][i] and x[1]==item['version']),'unknown')
        view[repo]=item
    if old:
        serial=struct.unpack_from('<I',old,4)[0]
        check(db==old[904:-64] or rules['revision']>struct.unpack_from('<I',old,908)[0])
        if old[16:-64]==records+db and json.loads(Path('catalog.json').read_text())==dict(serial=serial,**view):
            print('No release or rule changes')
            return
    data=sign(struct.pack('<4sIII',b'NXC1',serial+1,len(db),3)+records+db)
    check(len(data)<=5120)
    dest.write_bytes(data)
    Path('compat.db').write_bytes(db)
    Path('catalog.json').write_text(json.dumps(dict(serial=serial+1,**view),indent=2)+'\n')
    print('Published catalog',serial+1,sha256(data).hexdigest())
if __name__=='__main__':
    main()

