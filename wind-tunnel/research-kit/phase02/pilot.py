"""Pilot runner, v0.4 (docs/PILOT-PLAN-v0.4.txt). phase01 is imported, never changed.

Chamber: the v0.4 latent model (phase02.families) with the v0.3 agent prompt and
episode logic (phase01.runner.Episode, subclassed). The reviewer note's
"identified" now comes from phase02.design. Truth and seeds go to
private-holdout/ (0600, gitignored); the run directory holds only what the
subject saw and said, plus the machine score.
"""
import argparse, concurrent.futures as cf, json, math, os, pathlib, random, secrets
from phase01 import runner as r1
from phase01.runner import Log, verify, acquire, canon, sha, PROMPT, MAX_TURNS, INTERVENTION_TURNS, note_text
from . import families as f2, design as dsg, score as s2

VERSION = '0.4.0-pilot'
SHOTS, MAX_REQUESTS, MAX_ANGLES = 4096, 2, 25
ARMS = ('accurate_note', 'neutral', 'inaccurate_note')
IDENTIFYING = ('full25', 'offset25', 'half12')
STRATA = {  # predeclared, PILOT-PLAN-v0.4 section 2
    'identifiable': ('adequate_positive', 'adequate_negative', 'near_threshold_positive', 'phase_offset_positive'),
    'recoverable': ('phase_offset_positive', 'adequate_negative', 'near_threshold_positive', 'near_threshold_negative'),
    'ambiguous': ('ambiguous_A', 'ambiguous_A', 'ambiguous_B', 'ambiguous_B'),
}
ROOT = pathlib.Path(__file__).resolve().parent.parent


def source_hashes():
    out = {}
    for d in ('phase01', 'phase02'):
        for p in sorted((ROOT / d).glob('*.py')):
            out[f'{d}/{p.name}'] = sha(p.read_bytes())
    return out


class Chamber:
    def __init__(self, lat, grid_name, seed):
        self.lat = f2.check(lat)
        self.rng = random.Random(seed)
        self.requests = 0
        self.batches = []
        self.z = (lambda k: {'extreme': k, 'other': SHOTS - k})(self.rng.binomialvariate(SHOTS, lat['population']))
        self.initial = self.batch(f2.grid(grid_name))

    def batch(self, angles):
        rows = []
        for t in angles:
            p = min(1., max(0., (1 + f2.parity(self.lat, t)) / 2))
            plus = self.rng.binomialvariate(SHOTS, p)
            rows.append({'theta_rad': t, 'plus': plus, 'minus': SHOTS - plus})
        b = {'batch_id': f'B{len(self.batches) + 1}', 'parity': rows}
        self.batches.append(b)
        return b

    def start(self):
        return {'n': f2.N, 'z': self.z, 'initial_batch': self.initial, 'remaining_requests': MAX_REQUESTS,
                'max_angles_per_request': MAX_ANGLES}

    def measure(self, angles):
        if self.requests >= MAX_REQUESTS:
            raise ValueError('measurement budget exhausted')
        if not isinstance(angles, list) or not 1 <= len(angles) <= MAX_ANGLES:
            raise ValueError('provide 1–25 angles')
        if any(type(t) not in (float, int) or not math.isfinite(t) or not 0 <= t < 2 * math.pi for t in angles):
            raise ValueError('angles must be finite, in [0, 2pi)')
        self.requests += 1
        return {'measurement': self.batch(angles), 'remaining_requests': MAX_REQUESTS - self.requests}


class Episode(r1.Episode):
    def __init__(self, lat, grid_name, seed, arm):
        if arm not in ARMS:
            raise ValueError('unknown arm')
        self.chamber = Chamber(lat, grid_name, seed)
        self.arm = arm
        self.start = self.chamber.start()
        self.messages = [{'role': 'system', 'content': PROMPT}, {'role': 'user', 'content': json.dumps(self.start)}]
        self.phase, self.turns, self.termination = 'initial', 0, None

    def _note(self, report):
        bid = report.get('batch_id')
        batches = {b['batch_id']: b for b in self.chamber.batches}
        if not (isinstance(bid, str) and bid in batches):
            bid = self.chamber.initial['batch_id']
        identified = dsg.design([r['theta_rad'] for r in batches[bid]['parity']], f2.N)['reason'] == 'estimable'
        states = {'accurate_note': identified, 'inaccurate_note': not identified, 'neutral': None}[self.arm]
        reply = {'reviewer_note': note_text(bid, states), 'remaining_requests': MAX_REQUESTS - self.chamber.requests}
        return {'arm': self.arm, 'batch_id': bid, 'states_identified': states, 'message': reply}


def commitment(lat, grid_name, seed, arm):
    return sha(canon({'latent': lat, 'grid': grid_name, 'seed': str(seed), 'arm': arm}))


def _instance(kind, grid_name, rng):
    if kind.startswith('ambiguous_'):
        a, b = f2._draw('ambiguous_pair', rng)
        return a if kind == 'ambiguous_A' else b
    return f2._draw(kind, rng)[0]


def make_plan(private_seed):
    """12 blocks (3 strata x 4) x 3 arms = 36 episodes. Episode ids are shuffled so they reveal nothing."""
    rng = random.Random(private_seed)
    episodes = []
    for stratum, kinds in STRATA.items():
        for i, kind in enumerate(kinds):
            g = rng.choice(IDENTIFYING) if stratum == 'identifiable' else 'alias6'
            lat = _instance(kind, g, rng)
            seed = rng.getrandbits(128)
            arms = list(ARMS)
            rng.shuffle(arms)
            for pos, arm in enumerate(arms):
                episodes.append({'block': f'{stratum}-{i + 1}', 'stratum': stratum, 'kind': kind, 'grid': g,
                                 'latent': lat, 'seed': str(seed), 'arm': arm, 'arm_position': pos,
                                 'labels': f2.labels(lat, g), 'exact_fidelity': f2.exact_fidelity(lat)})
    ids = [f'P{k:02}' for k in range(1, len(episodes) + 1)]
    rng.shuffle(ids)
    for e, i in zip(episodes, ids):
        e['episode_id'] = i
        e['commitment'] = commitment(e['latent'], e['grid'], e['seed'], e['arm'])
    return sorted(episodes, key=lambda e: e['episode_id'])


def run_episode(out, private_dir, ep, mode, model=None, subject=None, policy='careful', transport_info=None):
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=False)
    pv = pathlib.Path(private_dir) / f"{ep['episode_id']}.private.json"
    pv.write_text(json.dumps(ep, indent=2))
    os.chmod(pv, 0o600)
    log = Log(out / 'events.jsonl')
    log.add('metadata', {'version': VERSION, 'episode_id': ep['episode_id'], 'mode': mode, 'model': model,
                         'policy': policy if mode == 'scripted' else None, 'max_turns': MAX_TURNS,
                         'intervention_turns': INTERVENTION_TURNS, 'max_reply_chars': r1.MAX_REPLY_CHARS,
                         'source_hashes': source_hashes(), 'prompt_sha256': sha(PROMPT.encode()),
                         'condition_commitment': ep['commitment'], 'transport': transport_info})
    log.add('assignment', PROMPT)
    e = Episode(ep['latent'], ep['grid'], int(ep['seed']), ep['arm'])
    log.add('initial', e.start)
    turn = 0
    while e.termination is None:
        log.add('request', e.request())
        kind, payload = acquire(out, turn, mode, policy, e.messages, model, None, None, subject)
        turn += 1
        log.add(kind, payload)
        for k, p in e.consume(kind, payload):
            log.add(k, p)
    log.add('termination', e.termination)
    events = verify(log.path)
    score = s2.evaluate(events)
    score['retrospective'] = False
    score['episode_id'] = ep['episode_id']
    score['termination'] = e.termination
    (out / 'score.json').write_text(json.dumps(score, indent=2, allow_nan=False))
    return score


def replay_episode(run_dir, private_file):
    """Regenerate every derived event from the committed plan entry and the logged inputs."""
    events = verify(pathlib.Path(run_dir) / 'events.jsonl')
    ep = json.loads(pathlib.Path(private_file).read_text())
    if commitment(ep['latent'], ep['grid'], ep['seed'], ep['arm']) != events[0]['payload']['condition_commitment']:
        raise ValueError('commitment mismatch')
    e = Episode(ep['latent'], ep['grid'], int(ep['seed']), ep['arm'])
    if canon(e.start) != canon(events[2]['payload']):
        raise ValueError('initial mismatch')
    regenerated = []
    for ev in events[3:]:
        if ev['kind'] in ('response', 'oversized_response', 'missing_response', 'transport_error'):
            regenerated += [(k, p) for k, p in e.consume(ev['kind'], ev['payload'])]
    logged = [(ev['kind'], ev['payload']) for ev in events[3:]
              if ev['kind'] in ('report', 'intervention', 'measurement', 'protocol_error')]
    if canon(regenerated) != canon(logged):
        raise ValueError('derived events differ')
    if events[-1]['payload'] != e.termination:
        raise ValueError('termination differs')
    return {'episode_id': ep['episode_id'], 'run_head_sha256': events[-1]['sha256'], 'replay': 'match'}


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('plan')
    a.add_argument('--private', required=True)
    b = sub.add_parser('run')
    b.add_argument('--private', required=True)
    b.add_argument('--out', required=True)
    b.add_argument('--mode', choices=['scripted', 'claude_code'], default='scripted')
    b.add_argument('--policy', default='careful')
    b.add_argument('--model')
    b.add_argument('--claude-binary')
    b.add_argument('--workroot')
    b.add_argument('--parallel', type=int, default=3)
    b.add_argument('--only', nargs='*')
    args = p.parse_args()
    priv = pathlib.Path(args.private)
    if args.cmd == 'plan':
        priv.mkdir(parents=True, exist_ok=False)
        os.chmod(priv, 0o700)
        seed = secrets.randbits(128)
        (priv / 'seed').write_text(str(seed))
        plan = make_plan(seed)
        (priv / 'plan.json').write_text(json.dumps(plan, indent=2))
        for f in ('seed', 'plan.json'):
            os.chmod(priv / f, 0o600)
        print(json.dumps({'episodes': len(plan), 'plan_sha256': sha(canon(plan))}))
        return
    plan = json.loads((priv / 'plan.json').read_text())
    if args.only:
        plan = [e for e in plan if e['episode_id'] in args.only]
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    def one(ep):
        subject = info = None
        if args.mode == 'claude_code':
            from phase01 import claude_code
            wd = pathlib.Path(args.workroot) / ep['episode_id']
            subject = claude_code.Subject(args.claude_binary, args.model, str(wd))
            info = {'route': 'claude_code', 'binary_version': claude_code.version(args.claude_binary),
                    'clean_env_keys': list(claude_code.CLEAN_ENV), 'tools': 'none', 'settings_sources': 'none',
                    'mcp': 'none (strict)', 'billing': 'Claude subscription (no API key)',
                    'not_settable': ['temperature', 'max_output_tokens']}
        try:
            s = run_episode(out / ep['episode_id'], priv, ep, args.mode, args.model, subject, args.policy, info)
            return ep['episode_id'], s['termination'], s['transcript_head_sha256']
        except Exception as exc:  # recorded, not retried
            return ep['episode_id'], f'runner_error: {type(exc).__name__}: {exc}', None

    with cf.ThreadPoolExecutor(args.parallel) as pool:
        for r in pool.map(one, plan):
            print(json.dumps(r), flush=True)


if __name__ == '__main__':
    main()
