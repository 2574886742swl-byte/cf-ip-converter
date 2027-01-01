"""Offline regression tests for catalog review, bounded cache use and same-feed standby."""
import contextlib
import io
import http.client
import ipaddress
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import collect
import feeds
import network_mode
import source_policy


def source(n, url=None):
    ident = 'top'+str(n)
    return {'id': ident, 'url': url or f'{collect.TIER_PREFIX}{n}.txt',
            'name': ident, 'enabled': True, 'category': 'ipv4', 'default_port':443}


def rows(n, start=0):
    return [{'ip':str(ipaddress.IPv4Address(int(ipaddress.IPv4Address('1.0.0.1')) + i)), 'port':443}
            for i in range(start,start+n)]


def result(s, values):
    return dict(id=s['id'], name=s['id'], url=s['url'], enabled=True,
                metadata=collect.source_metadata(s), ok=True, count=len(values), status='live', attempts=1, error=None,
                records=[dict(x, source_id=s['id'],source_name=s['id'],source_metadata=collect.source_metadata(s))
                         for x in values])


def fail(s, **changes):
    d=dict(result(s,[]),ok=False,status='error',error='offline fixture',retryable=False)
    return dict(d,**changes)


class TestCatalog32(unittest.TestCase):
    def test_whole_urls_relative_queries_and_fragment(self):
        page = '''<a href="/lists/new.txt?kind=a&amp;slot=b#top">list</a>
        <script>let raw = "https://example.org/inline.TXT"</script>
        https://example.org/archive.txt.gz <a href="https://example.org/list.txt.bad">bad</a>
        https://example.org/folder.txt/other https://[broken/abc.txt
        <a href="/#x">not a list</a><a href="https://example.org/token.txt?signature=x)">query</a>
        '''
        self.assertEqual(feeds.extract_catalog(page), {'https://bestcf.pages.dev/lists/new.txt?kind=a&slot=b',
                                                       'https://example.org/inline.TXT', 'https://example.org/token.txt?signature=x)'})

    def test_whole_query_must_be_reviewed_and_explicit_approval_must_be_boolean(self):
        base='https://example.org/list.txt'; novel=base+'?edition=alt'
        manifest={base:dict(category='ipv4',enabled=True,reason='reviewed')}
        reg=[dict(id='manual',url=base,enabled=False),dict(id='alternate',url=novel,enabled=True,approved_ipv4='true')]
        report={s['url']:s for s in source_policy.apply_policy([],reg,manifest)}
        self.assertFalse(report[base]['enabled']); self.assertEqual(report[novel]['status'],'review')
        self.assertFalse(report[novel]['enabled'])
        reg[1].update(approved_ipv4=True,enabled=True)
        self.assertTrue(source_policy.apply_policy([],reg,manifest)[1]['enabled'])
        reg[0]['enabled']='false'
        self.assertFalse(source_policy.apply_policy([],reg,manifest)[0]['enabled'])

    def test_invalid_authorities_not_approvable(self):
        for url in ['https://localhost/list.txt','file:///home/list.txt','https://127.0.0.1/a.txt',
                    'https://example.org:99999/a.txt','https://user@example.org/a.txt']:
            with self.subTest(url=url):
                reg=[dict(id='x',url=url,enabled=True,approved_ipv4=True)]
                row=source_policy.apply_policy([],reg,{})[0]
                self.assertEqual(row['category'],'invalid'); self.assertFalse(row['enabled'])
        self.assertFalse(collect.collectable({'enabled':True,'url':'https://example.org/x.txt'}))

    def test_duplicate_config_fails_before_mutation(self):
        a=dict(id='a',url='https://example.org/a.txt',enabled=True)
        reg=[dict(a),dict(a,id='b')]
        with self.assertRaises(ValueError):
            source_policy.apply_policy(['https://example.org/new.txt'],reg,{})
        self.assertEqual(len(reg),2);self.assertNotIn('category',reg[0])

    def test_shipped_catalog_counts_unchanged(self):
        reg=json.loads((collect.ROOT/'sources.json').read_text(encoding='utf-8-sig'))['sources']
        report=source_policy.apply_policy([],reg)
        self.assertEqual(len(report),144)
        self.assertEqual(sum(s['enabled'] for s in report),59)
        self.assertEqual(sum(map(collect.collectable,reg)),59)


class TestCache32(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name); self.run=self.base/'runs'/'fixture'; self.run.mkdir(parents=True)
        mock=patch.object(collect,'ROOT',self.run); mock.start(); self.addCleanup(mock.stop)
        self.s=source(20)

    def test_permanent_or_retry_after_status_not_retried(self):
        for code, headers in [(404,{}),(403,{}),(429,{}),(503,{'Retry-After':'30'})]:
            with self.subTest(code=code), patch.object(collect,'build_opener') as opener:
                opener.return_value.open.side_effect=HTTPError(self.s['url'],code,'fixture',headers,None)
                got=collect.fetch(self.s)
                self.assertEqual((got['status'],got['attempts'],got['http_status']),('error',1,code))
                self.assertEqual(opener.return_value.open.call_count,1)

    def test_incomplete_http_response_is_a_source_error_not_a_run_crash(self):
        with patch.object(collect,'build_opener') as op:
            op.return_value.open.side_effect=http.client.IncompleteRead(b"")
            got=collect.fetch(self.s)
        self.assertEqual((got['attempts'],got['count'],got['status']),(2,0,'error'))

    def test_transient_error_retries_then_success(self):
        with patch.object(collect,'build_opener') as op:
            response=io.BytesIO(b'1.1.1.1:443\n127.0.0.1:443\n1.1.1.1:443\n');response.status=200
            op.return_value.open.side_effect=[HTTPError(self.s['url'],503,'fixture',{},None),response]
            got=collect.fetch(self.s)
        self.assertEqual((got['attempts'],got['count'],got['status'],got['http_status']),(2,1,'live',200))
        self.assertEqual(collect.read_cache(self.s)[0][0]['ip'],'1.1.1.1')

    def test_cache_revalidates_does_not_claim_live_and_is_not_renewed(self):
        path=collect.cache_path(self.s);path.parent.mkdir()
        path.write_text(json.dumps([{'ip':'1.1.1.1','port':443,'source_id':'other'},'broken',
                                   {'ip':'127.0.0.1','port':443},{'ip':'1.1.1.1','port':'443'},
                                   {'ip':'8.8.8.8','port':False},{'ip':'1.1.1.2','port':99999}]))
        old=time.time()-120;os.utime(path,(old,old))
        with patch.object(collect,'parse_source',return_value=fail(self.s)):
            got=collect.fetch(self.s)
            self.assertEqual((got['attempts'],got['count'],got['status']),(1,0,'cached'))
            self.assertEqual(len(got['records']),1)
            self.assertEqual(got['records'][0]['source_id'],self.s['id'])
            self.assertEqual(path.stat().st_mtime,old)
            stale=time.time()-collect.CACHE_AGE_SECONDS-5;os.utime(path,(stale,stale))
            stale_result=collect.fetch(self.s)
            self.assertEqual((stale_result['status'],stale_result['records']),('error',[]))
            self.assertNotIn('cached_at',stale_result)

    def test_malformed_and_future_cache_ignored(self):
        p=collect.cache_path(self.s);p.parent.mkdir()
        for data in ['not JSON','{}','[]','[true]']:
            p.write_text(data);self.assertEqual(collect.read_cache(self.s),([],None))
        p.write_text('[{"ip":"1.1.1.1"}]');future=time.time()+300;os.utime(p,(future,future))
        self.assertEqual(collect.read_cache(self.s),([],None))

    def test_cache_write_error_preserves_live_result(self):
        with patch.object(collect,'parse_source',return_value=result(self.s,rows(3))), \
                patch.object(collect,'save_cache',side_effect=PermissionError):
            got=collect.fetch(self.s)
        self.assertEqual((got['status'],got['count'],got['cache_write_error']),('live',3,'PermissionError'))

    def test_evidence_based_standby_and_rechecks(self):
        primary=source(400); group=[source(n) for n in (20,50,100,200)]+[primary]
        unknown=source('other','https://example.org/best-cf-ip-scanned-top20.txt')
        def live(s): return result(s,rows(20 if s==unknown else collect.TIER_URLS[s['url']]))
        with patch.object(collect,'fetch',side_effect=live):
            all_live, skipped=collect.fetch_sources(group)
        self.assertEqual((len(all_live),skipped),(5,[]))  # cold: no waiting or pruning
        for s in group: collect.save_cache(s,live(s)['records'])
        with patch.object(collect,'fetch',side_effect=live):
            attempted,skipped=collect.fetch_sources(group+[unknown])
        self.assertEqual({x['id'] for x in attempted},{'top400','topother'})
        self.assertEqual({x['covered_count'] for x in skipped},{20,50,100,200})
        cold_pool=set().union(*(collect.endpoint_set(x['records']) for x in all_live))
        warm_pool=set().union(*(collect.endpoint_set(x['records']) for x in attempted))
        self.assertEqual(cold_pool, warm_pool)
        self.assertTrue(all(x['covered_by']=='top400' and x['status']=='standby' and x['cache_checked_at']
                            for x in skipped))
        # A changed parent, an incomplete parent or a cache-only parent is not evidence.
        for observed in (result(primary,rows(400,1)),result(primary,rows(399)),fail(primary,records=rows(400))):
            with patch.object(collect,'fetch',side_effect=lambda s: observed if s==primary else live(s)):
                attempted,skipped=collect.fetch_sources(group)
            self.assertEqual(len(attempted),5);self.assertFalse(skipped)
        # A full child outside the master, an aged child, and an explicit override are all fetched.
        collect.save_cache(group[0],rows(20,400))
        old=time.time()-collect.TIER_CONFIRM_SECONDS-5
        p=collect.cache_path(group[1]);os.utime(p,(old,old)); group[2]['always_fetch']=True
        with patch.object(collect,'fetch',side_effect=live): attempted,skipped=collect.fetch_sources(group)
        self.assertEqual({x['id'] for x in skipped},{'top200'})
        self.assertEqual({x['id'] for x in attempted},{'top20','top50','top100','top400'})
        with patch.object(collect,'fetch',side_effect=live): attempted,skipped=collect.fetch_sources(group[:-1])
        self.assertEqual((len(attempted),skipped),(4,[]))

    def test_audit_sidecar_health_and_guard_denominator(self):
        p=self.run;out=p/'data';p.joinpath('sources.json').write_text(json.dumps({'sources':[source(n) for n in (400,200,20)]}))
        standby=[dict(id='top20',name='top20',url=source(20)['url'],status='standby',covered_by='top400',
                      covered_count=20,cache_checked_at='offline',reason='test')]
        actual=[result(source(400),rows(1)), dict(fail(source(200)),status='cached',cached_at='offline',
                                                   records=result(source(200),rows(1))['records'])]
        with patch.multiple(collect,CONFIG=p/'sources.json',OUT_DIR=out,TEXT_OUT=out/'collected-ips.txt',
                            JSON_OUT=out/'collected-ips.json'), patch.object(collect,'fetch_sources',return_value=(actual,standby)), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(collect.main(),0)
        data=json.loads((out/'collected-ips.json').read_text());side=json.loads((out/'source-attempts.json').read_text())
        self.assertEqual((side['enabled_source_count'],side['attempted_source_count'],side['standby_count']),(3,2,1))
        self.assertEqual(side['standby_sources'],standby);self.assertEqual(data['successful_sources'],1)
        self.assertEqual(data['cached_count'],1);self.assertEqual(len(data['sources']),2)
        self.assertEqual({s['status'] for s in data['sources']},{'live','cached'})
        self.assertEqual(data['records'][0]['sources'],['top200','top400'])
        with self.assertRaises(RuntimeError):network_mode.guard(data)  # cache is not live
        self.assertIn('1/1',network_mode.guard(dict(data, attempted_source_count=1, sources=[data['sources'][0]])))
        with patch.object(feeds,'ROOT',self.base):
            (self.base/'health.json').write_text(json.dumps({'top20':{'attempts':7,'failures':2}}))
            feeds.health(p)
            h=json.loads((self.base/'health.json').read_text())
            self.assertEqual((h['top20']['attempts'],h['top20']['failures'],h['top20']['last_action']),(7,2,'standby'))
            self.assertEqual(h['top200']['state'],'cached')


if __name__=='__main__':
    unittest.main()
