"""Only parse bounded data from fixed upstreams. Never execute downloaded code."""
import hashlib
import json
import os
import re
import urllib.request
import time
from urllib.error import URLError

from ams_map import ams_ceiling
from hekate_map import parse_map

HEKATE = 'CTCaer/hekate'  # historical clients and firmware support evidence
SC = 'easyworld/hekate'
AMS = 'Atmosphere-NX/Atmosphere'
NX = 'easyworld/NXBoot'
REPOS = [AMS, HEKATE, NX]
NAMES = ['Atmosphere', 'Hekate', 'NX Boot']


def require(value, msg):
    if not value:
        raise ValueError(msg)


def read(url, limit, api=False):
    headers = {'User-Agent': 'NXBoot-Database', 'Accept-Encoding': 'identity'}
    request=urllib.request.Request(url,headers=headers)
    if api:
        request.add_unredirected_header('Authorization','Bearer '+os.environ['GH_TOKEN'])
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request,timeout=20) as f:
                require(f.geturl().startswith('https://'), 'insecure response')
                data=f.read(limit+1)
                require(0<len(data)<=limit,'invalid response length')
                return data
        except URLError:
            if attempt==2:
                raise
            time.sleep(1+attempt)


def api(repo, path):
    return json.loads(read('https://api.github.com/repos/'+repo+'/'+path, 4_000_000, True))


def commit(repo, ref):
    sha=api(repo, 'commits/'+ref)['sha']
    require(re.fullmatch('[a-f0-9]{40}',sha),'invalid commit')
    return sha


def source(repo, sha, path):
    return read('https://raw.githubusercontent.com/'+repo+'/'+sha+'/'+path, 1_000_000).decode('utf-8-sig')


def version(s):
    require(re.fullmatch(r'(?:0|[1-9][0-9]{0,2})(?:\.(?:0|[1-9][0-9]{0,2})){2}',s),'invalid version')
    v=tuple(map(int,s.split('.')))
    require(max(v)<256 and any(v),'unsupported version')
    return v


def latest(i, *, simplified=False):
    require(not simplified or i==1,'invalid locale slot')
    repo=SC if simplified else REPOS[i]
    if i==2:
        releases=api(repo,'releases?per_page=50')
        obj=max((r for r in releases if not r['draft'] and re.fullmatch(r'v[0-9]+\.[0-9]+\.[0-9]+',r['tag_name'])),
                key=lambda r:version(r['tag_name'][1:]))
    else:
        obj=api(repo,'releases/latest')
    require(not obj['draft'] and (i==2 or not obj['prerelease']),'not a release')
    tag=obj['tag_name']
    v=tag.removeprefix('v')
    version(v)
    require(tag==(v if i==0 else 'v'+v),'unexpected tag')
    prefix=['atmosphere-'+v+'-','hekate_ctcaer_'+v+'_Nyx_','NXBoot-'+v+'-GUI.zip'][i]
    asset,=[x for x in obj['assets'] if x['name'].startswith(prefix) and x['name'].endswith('_sc.zip' if simplified else '.zip')]
    name=asset['name']
    if simplified:
        require(re.fullmatch(re.escape(prefix)+r'[0-9]+\.[0-9]+\.[0-9]+_sc\.zip',name),'invalid Simplified Chinese asset')
    require(re.fullmatch(r'[A-Za-z0-9.+_-]+',name) and (i!=2 or name==prefix),'invalid asset name')
    url='https://github.com/'+repo+'/releases/download/'+tag+'/'+name
    require(asset['browser_download_url'].replace('%2B','+')==url and len(url)<256,'invalid asset location')
    require(65536<=asset['size']<=8388608 and re.fullmatch('sha256:[a-f0-9]{64}',asset['digest']),'missing size or SHA')
    return dict(version=v,url=url,size=asset['size'],digest=asset['digest']),obj.get('body') or ''


def evidence(i, item, body, builds):
    v=item['version']
    require(not re.search(r'(?i)(?:dropped|removed|drops|ends?) support for (?:older |HOS |firmware )?[0-9]|no longer supports? (?:HOS |firmware )?[0-9]|minimum (?:supported |required )?(?:HOS|firmware)',body),'possible support floor change')
    if i==1:
        matches=re.findall(r'(?im)^[#* \t]*Latest HOS supported:\s*([0-9]+\.[0-9]+\.[0-9]+)[.* \t\r]*$',body)
        require(len(matches)==1,'missing unique HOS ceiling')
        hi=matches[0]
        sha=commit(HEKATE,'v'+v)
        paths=('bootloader/hos/pkg1.c','nyx/nyx_gui/hos/pkg1.c','bootloader/hos/pkg2_patches.inl')
        texts=[source(HEKATE,sha,p) for p in paths]
        mapped=parse_map(*texts,hi,builds)
        require(mapped[0][1]=='1.0.0','Hekate minimum changed')
        return mapped,hi,sha
    match=re.fullmatch(r'atmosphere-'+re.escape(v)+r'-master-([a-f0-9]{7,40})\+[^/]+\.zip',item['url'].split('/')[-1])
    require(match,'missing build commit')
    sha=commit(AMS,match[1])
    require(sha.startswith(match[1]),'unexpected build SHA')
    tag_sha=commit(AMS,v)
    if sha!=tag_sha:
        relation=api(AMS,'compare/'+tag_sha+'...'+sha)
        require(relation['status']=='ahead' and relation['behind_by']==0,'build not based on release tag')
    header=source(AMS,sha,'libraries/libvapours/include/vapours/ams/ams_api_version.h')
    data=read(item['url'],item['size'])
    require(len(data)==item['size'] and item['digest']=='sha256:'+hashlib.sha256(data).hexdigest(),'incorrect release digest')
    return builds,ams_ceiling(header,data,v,sha,body),sha
