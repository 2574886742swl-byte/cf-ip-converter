"""Offline regression coverage for incremental ranking, retention and safe exports."""
import contextlib
import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import local
from export_ips import export
from history_db import completed, full_due, latest_result, recent_observations, scan

A, B, C, D, E = ('1.1.1.1:443', '1.0.0.1:443', '8.8.8.8:443',
                  '8.8.4.4:443', '9.9.9.9:443')
FMT = '%Y%m%d-%H%M%S-%f'


def put(p, value):
    p.write_text(json.dumps(value), encoding='utf8')


def batch(root, at, outcomes, mode='run', limit=192):
    d = root/'runs'/at.strftime(FMT)
    out = d/'results'
    out.mkdir(parents=True)
    (d/'mode').write_text(mode, encoding='ascii')
    put(d/'settings.json', {'limit': limit})
    rows = {k: dict(score=80, success=v, ms=20, colo='NRT', stability=.9,
                    mbps=20, body_samples=3) for k, v in outcomes.items() if v >= 2/3}
    put(out/'speed-results.json', rows)
    for n in ('all-ranked.txt', 'top10.txt'):
        (out/n).write_text(''.join(k+'\n' for k in rows), encoding='utf8')
    put(d/'outcomes.json', outcomes)
    return d


class RankingHistoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.now = datetime.now()
        put(self.root/'settings.json', {'history_days': 14, 'verify': False})

    def test_reuse_only_genuine_observations_reach_score_and_pool(self):
        root, now = self.root, self.now
        batch(root, now-timedelta(days=1), dict.fromkeys((A,B,C,D,E), 1))
        d = root/'runs'/(now-timedelta(seconds=2)).strftime(FMT)
        d.mkdir()
        (d/'mode').write_text('reuse')
        # Simulate a resumed selection. A absent from source CSV; E deferred.
        put(d/'selected.json', [C,D])
        pool = dict.fromkeys((A,B,C,D,E))
        ok = {k: dict(ms=1,colo='NRT',region='JP') for k in (B,C,D,E)}
        cfg = dict(quick_bytes=16384, quick_workers=1, workers=1, bytes=131072,
                   rounds=3, limit=2, rotation=0, deep=0)
        def measure(k, size):
            if k == B or (k == D and size == cfg['bytes']):
                return {'error': 'timeout'}
            return {'mbps': 10, 'ttfb': 12, 'colo': 'NRT'}
        with patch.object(local,'ROOT',root), patch.object(local,'RUNS',root/'runs'), \
             patch.object(local,'measure',side_effect=measure) as probe, \
             contextlib.redirect_stdout(io.StringIO()):
            local.rank(d, pool, ok, cfg)
            calls = [args for args, kwargs in probe.call_args_list]
            self.assertEqual(len(calls), 4+2*3)
            self.assertNotIn((A,cfg['quick_bytes']), calls)
            self.assertNotIn((E,cfg['bytes']), calls)
            local.rank(d, pool, ok, cfg)
            self.assertEqual(probe.call_count, len(calls), 'resume must not re-probe')
        self.assertEqual(json.loads((d/'outcomes.json').read_text()), {B:0,C:1,D:0})
        self.assertEqual((d/'deferred.txt').read_text().splitlines(), [E])
        self.assertEqual(set(scan(root)), {A,C,E})
        rows = json.loads((d/'results/speed-results.json').read_text())
        self.assertEqual(rows[C]['history_runs'], 1)
        with zipfile.ZipFile(root/'BestCF-IP.zip') as z:
            self.assertEqual({s.partition('#')[0] for s in z.read('all.txt').decode().splitlines()}, {A,C,E})
            self.assertEqual({s.partition('#')[0] for s in z.read('latest.txt').decode().splitlines()}, {C})

    def test_read_old_reuse_zeros_without_changing_any_record(self):
        root, now = self.root, self.now
        batch(root, now-timedelta(days=3), dict.fromkeys((A,B,C,D),1))
        old = batch(root, now-timedelta(days=2), {A:0,B:0,C:0,D:1}, 'reuse')
        put(old/'selected.json', [C,D])
        (old/'quick.jsonl').write_text(json.dumps([B,{'error':'timeout'}])+'\n'+'{broken',encoding='utf8')
        original = (old/'outcomes.json').read_bytes()
        self.assertEqual(set(scan(root,now)), {A,D})
        before = root/'runs'/now.strftime(FMT)
        history = recent_observations(root, before, [A,B,C,D])
        self.assertEqual(history, {A:[1], B:[1,0], C:[1,0], D:[1,1]})
        self.assertEqual(original, (old/'outcomes.json').read_bytes())
        batch(root, now-timedelta(days=1), {C:1})
        self.assertEqual(set(scan(root,now)), {A,C,D}, 'later successful retest may restore a route')

    def test_last_nine_actual_observations_with_ttl_not_last_nine_global_runs(self):
        root, now = self.root, self.now
        before = root/'runs'/now.strftime(FMT)
        batch(root, now-timedelta(days=14), {A:1,E:1})  # exactly expired
        batch(root, now-timedelta(days=4), {B:2/3})
        values = ([1, 2/3, 1/3]*4)[:11]
        for i, v in enumerate(values):
            batch(root, now-timedelta(days=3)+timedelta(minutes=i), {A:v,C:1})
        for i in range(12):
            batch(root, now-timedelta(days=1)+timedelta(minutes=i), {C:1})
        broken = batch(root, now-timedelta(hours=1), {A:0,B:0,C:1})
        (broken/'results/speed-results.json').unlink()
        h = recent_observations(root, before, [A,B,C,E])
        self.assertEqual(h, {A:values[-9:], B:[2/3], C:[1]*9, E:[]})
        original = scan(root,now)
        self.assertNotIn(E, original)
        self.assertIn(B, original)

    def test_old_or_partial_cannot_replace_archives_and_subscribe_skips_partial(self):
        root, now = self.root, self.now
        old = batch(root, now-timedelta(days=2), {A:1,B:1})
        current = batch(root, now-timedelta(days=1), {A:0,B:1})
        partial = batch(root, now-timedelta(minutes=1), {A:1})
        (partial/'outcomes.json').unlink()
        self.assertEqual(latest_result(root), current/'results')
        with contextlib.redirect_stdout(io.StringIO()):
            export(current/'results',root)
        file = root/'BestCF-IP.zip'
        saved = file.read_bytes()
        sidecar = root/'export-provenance.json'
        proof = sidecar.read_bytes()
        self.assertEqual(json.loads(proof),
                         dict(run=current.name,sha256=hashlib.sha256(saved).hexdigest()))
        with zipfile.ZipFile(file) as z:
            self.assertEqual([s.partition('#')[0] for s in z.read('all.txt').decode().splitlines()], [B])
        for refused in (old, partial):
            with self.assertRaises(ValueError):
                export(refused/'results',root)
            self.assertEqual(file.read_bytes(), saved)
            self.assertEqual(sidecar.read_bytes(), proof)
        (root/'active.txt').write_text(old.name)
        with patch.object(local,'ROOT',root),patch.object(local,'RUNS',root/'runs'), \
             patch.object(local,'generate') as gen,patch.object(local,'measure') as probe:
            local.main('subscribe')
            gen.assert_called_once_with(current/'results')
            with self.assertRaises(ValueError):
                local.main('resume')
            probe.assert_not_called()
        self.assertEqual(file.read_bytes(),saved)
        self.assertEqual(sidecar.read_bytes(),proof)

    def test_export_provenance_tracks_latest_even_if_qualified_sets_are_identical(self):
        root, now=self.root,self.now
        first=batch(root,now-timedelta(days=2),{A:1,B:1})
        with contextlib.redirect_stdout(io.StringIO()):
            export(first/'results',root)
        sidecar=root/'export-provenance.json'
        self.assertEqual(json.loads(sidecar.read_text())['run'],first.name)
        second=batch(root,now-timedelta(days=1),{B:1,A:1})
        with contextlib.redirect_stdout(io.StringIO()):
            export(second/'results',root)
        archive=root/'BestCF-IP.zip'
        self.assertEqual(json.loads(sidecar.read_text()),
                         dict(run=second.name,sha256=hashlib.sha256(archive.read_bytes()).hexdigest()))
        with zipfile.ZipFile(archive) as z:
            self.assertNotIn(sidecar.name,z.namelist())
            self.assertEqual({s.partition('#')[0] for s in z.read('latest.txt').decode().splitlines()}, {A,B})
        self.assertFalse(sidecar.with_suffix('.json.tmp').exists())

    def test_lookalike_date_and_incomplete_full_cannot_postpone_weekly(self):
        root, now = self.root, self.now
        first = batch(root, now-timedelta(days=8), {A:1})
        pending = batch(root, now-timedelta(days=1), {A:1}, limit=0)
        (pending/'results/speed-results.json').unlink()
        false_date = batch(root, now-timedelta(hours=2), {A:1}, limit=0)
        false_date.rename(false_date.with_name('20279999-123456-123456'))
        self.assertEqual(completed(root), [first])
        self.assertTrue(full_due(root, now))
        with self.assertRaises(ValueError):
            latest_result(root, now-timedelta(days=9))
        with self.assertRaises(ValueError):
            latest_result(root, now+timedelta(days=6))
        full = batch(root, now-timedelta(hours=1), {A:1}, limit=0)
        self.assertFalse(full_due(root, now))
        self.assertEqual(latest_result(root,now), full/'results')


if __name__ == '__main__':
    unittest.main()
