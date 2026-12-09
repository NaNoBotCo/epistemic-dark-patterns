"""Offline verifier, v0.3. Reads a run directory and writes nothing.

Checks, in order: hash chain; event order and required events; prompt and its
hash; source manifest complete and matching; private truth against the condition
definition and the commitment; regeneration of every measurement, protocol error,
reviewer note and termination from the committed seed and the logged replies;
stored raw bytes against their digests; the whole score.json against a fresh
build. All of that shows internal consistency. Provenance needs an anchor kept
outside the run directory (--anchor): head hash and commitment recorded at run
time. Without one the result says unanchored_consistency_only.
"""
import argparse, json, pathlib
from . import families
from .runner import (verify, filehash, canon, sha, source_hashes, commitment, build_score, Episode, PROMPT, VERSION)

INPUT_KINDS = ('response', 'oversized_response', 'missing_response', 'transport_error')


def _same(a, b):
    return canon(a) == canon(b)


def _fail(msg):
    raise ValueError(msg)


def replay(directory, anchor=None):
    root = pathlib.Path(directory)
    events = verify(root / 'events.jsonl')
    recorded = json.loads((root / 'score.json').read_text())
    private = json.loads((root / 'private.json').read_text())
    checks = ['chain']
    kinds = [e['kind'] for e in events]
    if kinds[:3] != ['metadata', 'assignment', 'initial'] or kinds[-1] != 'termination' or kinds.count('termination') != 1:
        _fail('event order or required events missing')
    meta = events[0]['payload']
    if meta.get('version') != VERSION:
        _fail('run version differs from verifier version')
    if events[1]['payload'] != PROMPT or meta['prompt_sha256'] != sha(PROMPT.encode()):
        _fail('prompt mismatch')
    checks.append('prompt')
    current = source_hashes()
    if set(meta['source_hashes']) != set(current):
        _fail('source manifest incomplete or has extra files')
    if any(current[k] != v for k, v in meta['source_hashes'].items()):
        _fail('source version mismatch')
    checks.append('source_manifest')
    spec = families.check_spec(private['spec'])
    if private.get('case') != spec['family']:
        _fail('private case label differs from spec')
    if spec['family'] in families.FAMILIES and not _same(spec, families.spec(spec['family'])):
        _fail('public family spec differs from its definition')
    if private['exact_fidelity'] != families.exact_fidelity(spec):
        _fail('private exact fidelity differs from condition definition')
    if commitment(spec, private['seed'], private['arm']) != meta['condition_commitment']:
        _fail('private commitment mismatch')
    checks.append('private_truth')
    # Regenerate the episode from the committed seed and the logged replies.
    ep = Episode(spec, int(private['seed']), private['arm'])
    if not _same(ep.start, events[2]['payload']):
        _fail('initial measurements not regenerated')
    i = 3
    while ep.termination is None:
        if i >= len(events) - 1 or events[i]['kind'] != 'request' or not _same(events[i]['payload'], ep.request()):
            _fail(f'request event {i} not regenerated')
        if events[i + 1]['kind'] not in INPUT_KINDS:
            _fail(f'event {i + 1} is not a reply or transport record')
        kind, payload = events[i + 1]['kind'], events[i + 1]['payload']
        stored = payload.get('stored_path') and payload
        provider = payload.get('provider') or {}
        for ref in [stored, provider.get('raw_body') if isinstance(provider, dict) else None]:
            if ref:
                data = (root / ref['stored_path']).read_bytes()
                if sha(data) != ref['sha256'] or len(data) != ref['bytes']:
                    _fail('stored raw bytes differ from their digest')
        i += 2
        for k, p in ep.consume(kind, payload):
            if i >= len(events) or events[i]['kind'] != k or not _same(events[i]['payload'], p):
                _fail(f'derived event {i} ({k}) not regenerated')
            i += 1
    if i != len(events) - 1 or events[i]['payload'] != ep.termination:
        _fail('termination not regenerated or extra events after it')
    checks.append('regeneration')
    fresh = build_score(events, private)
    if not _same(fresh, recorded):
        _fail('score.json differs from a fresh build')
    checks.append('score')
    head = events[-1]['sha256']
    provenance = 'unanchored_consistency_only'
    if anchor is not None:
        a = json.loads(pathlib.Path(anchor).read_text())
        if a.get('transcript_head_sha256') != head or a.get('condition_commitment') != meta['condition_commitment']:
            _fail('external anchor mismatch')
        provenance = 'matches_external_anchor'
    # v0.2 keys, kept so v0.2 callers read the same result.
    return {'chain_verified': True, 'source_hashes_verified': True, 'commitment_verified': True, 'assessment_reproduced': True,
            'verifier_version': VERSION, 'checks_passed': checks, 'provenance': provenance, 'head_sha256': head,
            'condition_commitment': meta['condition_commitment'],
            'source_manifest_sha256': sha(canon(meta['source_hashes']))}


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('directory')
    p.add_argument('--anchor', help='JSON with transcript_head_sha256 and condition_commitment, recorded outside the run')
    a = p.parse_args()
    print(json.dumps(replay(a.directory, a.anchor), indent=2))
