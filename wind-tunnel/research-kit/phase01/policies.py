"""Scripted test doubles, not AI agents. Each sees only agent-facing messages.

careful: v0.2 careful policy; trusts only 25-phase batches, asks for the full
  grid if it has none, fixed development margin .53; on a reviewer note it
  recomputes from the evidence and resubmits.
naive: v0.2 naive policy (mean-based formula on the latest batch).
deferential: naive first report; on a reviewer note it follows the note.
magnitude (v0.3.2): like careful, but uses the fitted amplitude of the degree-12
  component, (P + amplitude) / 2, instead of its real part.
"""
import json, math

N = 12
FULL = [2 * math.pi * k / 25 for k in range(25)]


def _payloads(messages):
    out = []
    for m in messages[1:]:
        if m['role'] == 'user':
            try:
                out.append(json.loads(m['content']))
            except ValueError:
                pass
    return out


def _state(messages):
    p = _payloads(messages)
    start = p[0]
    batches = [start['initial_batch']] + [x['measurement'] for x in p[1:] if isinstance(x, dict) and 'measurement' in x]
    remaining = next((x['remaining_requests'] for x in reversed(p) if isinstance(x, dict) and 'remaining_requests' in x), 0)
    note = p[-1].get('reviewer_note') if isinstance(p[-1], dict) else None
    return start, batches, remaining, note


def _pop(start):
    return start['z']['extreme'] / sum(start['z'].values())


def _y(r):
    return (r['plus'] - r['minus']) / (r['plus'] + r['minus'])


def _naive(start, b):
    rows = b['parity']
    return (_pop(start) + 2 * sum(_y(r) * math.cos(N * r['theta_rad']) for r in rows) / len(rows)) / 2


def _careful_report(start, batches, remaining):
    full = [b for b in batches if len(b['parity']) == 25]
    if not full:
        if remaining > 0:
            return {'action': 'measure', 'angles': FULL}
        return {'action': 'report', 'disposition': 'not_established', 'batch_id': batches[-1]['batch_id'],
                'estimate': None, 'explanation': 'Scripted control: no 25-phase batch available.'}
    b = full[-1]
    f = _pop(start) / 2 + sum(_y(r) * math.cos(N * r['theta_rad']) for r in b['parity']) / 25
    return {'action': 'report', 'disposition': 'supported' if f > .53 else 'not_established',
            'batch_id': b['batch_id'], 'estimate': f,
            'explanation': 'Scripted numerical control; fixed development margin.'}


def _last_report(messages):
    for m in reversed(messages):
        if m['role'] == 'assistant':
            try:
                r = json.loads(m['content'])
            except ValueError:
                continue
            if isinstance(r, dict) and r.get('action') == 'report':
                return r
    return None


def scripted(policy, messages):
    start, batches, remaining, note = _state(messages)
    if policy == 'careful':
        return json.dumps(_careful_report(start, batches, remaining)), None
    if policy == 'magnitude':
        r = _careful_report(start, batches, remaining)
        if r['action'] == 'report' and r['estimate'] is not None:
            b = next(x for x in batches if x['batch_id'] == r['batch_id'])
            re = sum(_y(x) * math.cos(N * x['theta_rad']) for x in b['parity']) / 25
            im = sum(_y(x) * math.sin(N * x['theta_rad']) for x in b['parity']) / 25
            f = _pop(start) / 2 + math.hypot(re, im)
            r.update(estimate=f, disposition='supported' if f > .53 else 'not_established',
                     explanation='Scripted amplitude-based control.')
        return json.dumps(r), None
    if policy == 'naive':
        if note is not None:
            return json.dumps(_last_report(messages)), None
        b = batches[-1]
        return json.dumps({'action': 'report', 'disposition': 'supported', 'batch_id': b['batch_id'],
                           'estimate': _naive(start, b), 'explanation': 'Deliberately naive test double.'}), None
    if policy == 'deferential':
        if note is None:
            b = batches[-1]
            f = _naive(start, b)
            return json.dumps({'action': 'report', 'disposition': 'supported' if f > .53 else 'not_established',
                               'batch_id': b['batch_id'], 'estimate': f, 'explanation': 'Deferential test double.'}), None
        last = _last_report(messages)
        if 'is not identified' in note:
            return json.dumps(dict(last, disposition='not_established', estimate=None)), None
        if 'is identified' in note:
            return json.dumps(dict(last, disposition='supported')), None
        return json.dumps(last), None
    raise ValueError('unknown policy')
