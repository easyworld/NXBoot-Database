import copy
import unittest
from unittest.mock import patch
from upstream import REPOS
from refresh import refresh

BASE={'revision':7,'components':[['Atmosphere','1.1.0','1.0.0','2.0.0'],['Hekate','6.3.0','1.0.0','2.0.0']],
      'builds':[['20180101','1.0.0','1.0.0'],['20210101','2.0.0','2.0.0']]}
OLD={repo:{'version':v,'verified_commit':'1'*40} for repo,v in zip(REPOS,['1.1.0','6.3.0','0.10.0'])}


class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.candidate=[dict(version=v,url='fixture',size=123456,digest='dummy') for v in ['1.2.0','6.4.0','0.11.0']]
        def fetch(i):
            return self.candidate[i].copy(),''
        def verify(i,item,body,builds):
            if i==0:
                return builds,'2.1.0','2'*40
            return [builds[0],['20210101','2.0.0','2.1.0']],'2.1.0','3'*40
        self.enterContext(patch('refresh.latest',side_effect=fetch))
        self.enterContext(patch('refresh.evidence',side_effect=verify))

    def test_one_revision_idempotent(self):
        out,view,errors=refresh(BASE,OLD)
        self.assertEqual((errors,out['revision'],len(out['components'])),([],8,4))
        self.assertEqual(out['builds'][-1][-1],'2.1.0')
        self.assertEqual(refresh(out,view),(out,view,[]))
        self.assertEqual(refresh(out,view,force=True),(out,view,[]))

    def test_ambiguous_builds_and_rollback_do_not_block_nx(self):
        self.candidate[0]={'version':'1.0.0'}
        with patch('refresh.evidence',side_effect=ValueError):
            out,view,errors=refresh(BASE,OLD)
        self.assertEqual(out,BASE)
        self.assertEqual(len(errors),2)
        self.assertEqual(view[REPOS[2]]['version'],'0.11.0')
        for repo in REPOS[:2]:
            self.assertEqual(view[repo],OLD[repo])

    def test_same_tag_new_digest_quarantined(self):
        old=copy.deepcopy(OLD)
        self.candidate[0].update(version='1.1.0',digest='changed')
        old[REPOS[0]].update(url='fixture',size=123456,digest='old')
        rules,view,errors=refresh(BASE,old)
        self.assertEqual(view[REPOS[0]],old[REPOS[0]])
        self.assertEqual(len(errors),1)
        self.assertEqual(rules['revision'],8)
        self.assertEqual(len(rules['components']),3)
        self.assertEqual(BASE['builds'][-1][-1],'2.0.0')
