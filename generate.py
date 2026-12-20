"""Build deterministic signed data using Python 3 and OpenSSL 3."""
import os, re, json, struct, subprocess, tempfile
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

repos=['Atmosphere-NX/Atmosphere','CTCaer/hekate','easyworld/NXBoot']
def main():
    plan=json.loads(Path('plan.json').read_text())
    rules=plan['rules']
    db=database(rules)
    dest=Path('catalog.bin')
    old=dest.read_bytes()
    serial=struct.unpack_from('<I',old,4)[0]
    records=b''
    view={'revision':rules['revision']}
    for i,repo in enumerate(repos):
        item=plan['entries'][repo]
        v=item['version']
        tag=v if i==0 else 'v'+v
        url=item['url']
        prefix='https://github.com/'+repo+'/releases/download/'+tag+'/'
        check(len(url)<256 and url.startswith(prefix) and re.fullmatch(r'[A-Za-z0-9.+_-]+\.zip',url[len(prefix):]))
        if i==2:
            check(url==prefix+'NXBoot-'+v+'-GUI.zip')
        check(65536<=item['size']<=8388608 and re.fullmatch('sha256:[a-f0-9]{64}',item['digest']))
        slot=struct.pack('<II32s256s',ver(v),item['size'],bytes.fromhex(item['digest'][7:]),url.encode())
        prior=old[16+i*296:312+i*296]
        check(slot==prior or ver(v)>int.from_bytes(prior[:4],'little'))
        if i<2:
            name=['Atmosphere','Hekate'][i]
            rule=next((r[2:] for r in rules['components'] if r[:2]==[name,v]),None)
            check(rule==item.get('compatibility'))
            if slot!=prior:
                check(rule and re.fullmatch('[0-9a-f]{40}',item['verified_commit']))
        records+=slot
        view[repo]=item
    check(db==old[904:-64] or rules['revision']>struct.unpack_from('<I',old,908)[0])
    if old[16:-64]==records+db and json.loads(Path('catalog.json').read_text())==dict(serial=serial,**view):
        print('No release or rule changes')
        return
    data=sign(struct.pack('<4sIII',b'NXC1',serial+1,len(db),3)+records+db)
    check(len(data)<=5120)
    dest.write_bytes(data)
    Path('compat.db').write_bytes(db)
    Path('rules.json').write_text(json.dumps(rules,indent=2)+'\n')
    Path('catalog.json').write_text(json.dumps(dict(serial=serial+1,**view),indent=2)+'\n')
    print('Built signed catalog',serial+1,sha256(data).hexdigest())

if __name__=='__main__':
    main()
