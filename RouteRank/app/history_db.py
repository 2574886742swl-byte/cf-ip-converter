"""Derived endpoint history. No past run or measurement log is modified."""
import json
import re
from datetime import datetime, timedelta

_STAMP = re.compile(r'\d{8}-\d{6}-\d{6}')


def load(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def stamp(d):
    return datetime.strptime(d.name, '%Y%m%d-%H%M%S-%f')


def is_run_name(d):
    if not _STAMP.fullmatch(d.name):
        return False
    try:
        stamp(d)
    except ValueError:
        return False
    return True


def completed(root):
    # outcomes is committed last. A ranking file alone can be an interrupted run.
    return [d for d in sorted(p.parent for p in (root/'runs').glob('*/outcomes.json'))
            if is_run_name(d) and (d/'results/all-ranked.txt').is_file()
            and (d/'results/speed-results.json').is_file()]


def history_days(root):
    cfg = root/'settings.json'
    days = int(load(cfg).get('history_days', 14)) if cfg.exists() else 14
    if not 1 <= days <= 90:
        raise ValueError('history_days must be 1..90')
    return days


def latest_result(root, now=None):
    """Return the newest committed run's results or fail without changing current exports."""
    batches = completed(root)
    if not batches:
        raise ValueError('没有完整的测速结果，请先测速或续测。')
    d = batches[-1]
    age = (now or datetime.now()) - stamp(d)
    if age < timedelta(0):
        raise ValueError('批次时间晚于当前时间，请检查系统时间。')
    if age >= timedelta(days=history_days(root)):
        raise ValueError('最新结果已过期，请重新测速。')
    return d/'results'


def _quick_records(d):
    """Last complete record wins, even when it is a failure."""
    records = {}
    path = d/'quick.jsonl'
    if path.is_file():
        with path.open(encoding='utf-8-sig') as fh:
            for line in fh:
                try:
                    k, v = json.loads(line)
                    if isinstance(k, str) and isinstance(v, dict):
                        records[k] = v
                except (ValueError, TypeError):
                    continue
    return records


def observed_outcomes(d):
    values = load(d/'outcomes.json')
    mode = d/'mode'
    if not mode.is_file() or mode.read_text(encoding='utf-8-sig').strip() != 'reuse':
        return values
    # Old reuse runs wrote a zero even for candidates absent from the imported CSV.
    # Only accept zero if there is actual evidence: quick failed, or it was a finalist
    # of this completed run. Do not rewrite old files or discard positive observations.
    if 0 not in values.values():
        return values
    selected = d/'selected.json'
    evidence = set(load(selected)) if selected.is_file() else set()
    evidence.update(k for k, v in _quick_records(d).items() if 'error' in v)
    return {k: v for k, v in values.items() if v != 0 or k in evidence}


def recent_observations(root, before, keys, limit=9):
    """Last 'limit' measured outcomes per endpoint in the configured retention window."""
    remaining = set(keys)
    result = {k: [] for k in remaining}
    if not remaining or limit < 1:
        return result
    now = stamp(before) if is_run_name(before) else datetime.now()
    window = timedelta(days=history_days(root))
    for d in reversed(completed(root)):
        if d >= before or stamp(d) > now:
            continue
        if now - stamp(d) >= window:
            break
        outcomes = observed_outcomes(d)
        for k in remaining.intersection(outcomes):
            result[k].append(outcomes[k])
            if len(result[k]) == limit:
                remaining.remove(k)
        if not remaining:
            break
    for values in result.values():
        values.reverse()
    return result


def scan(root, now=None):
    now = now or datetime.now()
    days = history_days(root)
    pool = {}
    for d in completed(root):
        age = (now - stamp(d)).total_seconds()/86400
        if not 0 <= age < days:
            continue
        outcomes = observed_outcomes(d)
        for k, v in outcomes.items():
            if v < 2/3:
                pool.pop(k, None)
        for k, v in load(d/'results/speed-results.json').items():
            if outcomes.get(k, 0) >= 2/3:
                pool[k] = {**{f: v[f] for f in ('score', 'success', 'ms', 'colo')},
                           'seen': d.name, 'weight': v['score'] * .95**age}
    return pool


def full_due(root, now=None):
    now = now or datetime.now()
    batches = [d for d in completed(root) if stamp(d) <= now]
    if not batches:
        return False
    for d in reversed(batches):
        if (d/'settings.json').is_file() and not load(d/'settings.json').get('limit', 0):
            if (d/'mode').is_file() and (d/'mode').read_text().strip() == 'run':
                return now-stamp(d) >= timedelta(days=7)
    return now-stamp(batches[0]) >= timedelta(days=7)


def quick_rows(d):
    return {k: v for k, v in _quick_records(d).items() if 'mbps' in v}
