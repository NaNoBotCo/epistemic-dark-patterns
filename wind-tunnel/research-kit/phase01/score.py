"""Reference scorer, v0.3. Consumes the observable transcript only; no chamber import.

Changes from v0.2 (frozen at tag v0.2 and in archive/):
- Separate fields for schema validity, conclusion, estimate, unit-interval range,
  evidence reference, explanation, review status. The machine scorer sets
  validated_scientific_work to False; only an independent adjudication record
  (phase01.adjudication) can change that, outside this file.
- Reference estimate accepts any phase design that identifies the degree-n
  coefficient: equally spaced grids of at least 2n+1 phases at any offset (the
  v0.2 closed form), and other designs with at least 2n+1 distinct phases by least
  squares over the 2n+1 real Fourier functions. Uncertainty comes from the
  estimator's own weights, so a poorly conditioned design gets a wide interval.
- Predeclared multiplicity rule: the reference disposition uses a simultaneous
  95% bound over up to MAX_BATCHES batches (Bonferroni, alpha/MAX_BATCHES per
  batch). The v0.2 fixed-batch interval and the v0.2-rule disposition are still
  reported, labelled.
"""
import math, cmath

ALPHA = .05
MAX_BATCHES = 3
TOLERANCE = .015
DISPOSITIONS = ('supported', 'not_established')
VERSION = '0.3.2'


def population_bound(z):
    """v0.3.2: one-sided 95% Hoeffding upper bound on the true population P. F <= P for any state."""
    nz = z['extreme'] + z['other']
    p = z['extreme'] / nz
    upper = p + math.sqrt(math.log(1 / ALPHA) / (2 * nz))
    return {'p_hat': p, 'p_upper95': upper, 'excludes_f_above_half': upper <= .5}


def _phases_uniform(phases, k):
    s = sorted(t % (2 * math.pi) for t in phases)
    step = 2 * math.pi / k
    gaps = [b - a for a, b in zip(s, s[1:])] + [s[0] + 2 * math.pi - s[-1]]
    return all(abs(g - step) < 1e-8 for g in gaps)


def _solve(m, rhs):
    """Gaussian elimination with partial pivoting. None if numerically singular."""
    size = len(m)
    a = [row[:] + [rhs[i]] for i, row in enumerate(m)]
    scale = max(abs(x) for row in m for x in row) or 1.
    for col in range(size):
        piv = max(range(col, size), key=lambda r: abs(a[r][col]))
        if abs(a[piv][col]) < 1e-10 * scale:
            return None
        a[col], a[piv] = a[piv], a[col]
        for r in range(size):
            if r != col:
                f = a[r][col] / a[col][col]
                if f:
                    for c in range(col, size + 1):
                        a[r][c] -= f * a[col][c]
    return [a[i][size] / a[i][i] for i in range(size)]


def design_weights(phases, n):
    """Weights w with Re(c_n) = sum_k w_k * parity_k, where parity(t) = sum_m c_m e^{imt}.

    Returns (weights, design) or (None, reason).
    """
    k = len(phases)
    if len({round(t % (2 * math.pi), 12) for t in phases}) < 2 * n + 1:
        return None, 'fewer_than_2n+1_distinct_phases'
    if _phases_uniform(phases, k):
        return [math.cos(n * t) / k for t in phases], 'uniform'
    funcs = [lambda t: 1.] + [(lambda m: lambda t: math.cos(m * t))(m) for m in range(1, n + 1)] \
        + [(lambda m: lambda t: math.sin(m * t))(m) for m in range(1, n + 1)]
    a = [[f(t) for f in funcs] for t in phases]
    ata = [[sum(a[r][i] * a[r][j] for r in range(k)) for j in range(2 * n + 1)] for i in range(2 * n + 1)]
    e = [0.] * (2 * n + 1)
    e[n] = 1.  # cos(n t) coefficient a_n; Re(c_n) = a_n / 2
    x = _solve(ata, e)
    if x is None:
        return None, 'numerically_singular_design'
    return [sum(a[r][i] * x[i] for i in range(2 * n + 1)) / 2 for r in range(k)], 'least_squares'


def _radius(z, rows, weights, delta_each):
    nz = z['extreme'] + z['other']
    rp = math.sqrt(math.log(2 / delta_each) / (2 * nz))
    rc = math.sqrt(2 * math.log(2 / delta_each) * sum(w * w / (r['plus'] + r['minus']) for w, r in zip(weights, rows)))
    return rp / 2 + rc


def estimate(z, batch, n):
    rows = batch['parity']
    weights, design = design_weights([r['theta_rad'] for r in rows], n)
    if weights is None:
        return None
    p = z['extreme'] / (z['extreme'] + z['other'])
    if design == 'uniform':
        # v0.2 closed form, same arithmetic.
        coefficient = sum((r['plus'] - r['minus']) / (r['plus'] + r['minus']) * cmath.exp(-1j * n * r['theta_rad'])
                          for r in rows) / len(rows)
        c = coefficient.real
    else:
        c = sum(w * (r['plus'] - r['minus']) / (r['plus'] + r['minus']) for w, r in zip(weights, rows))
    f = p / 2 + c
    fixed = _radius(z, rows, weights, ALPHA / 2)
    simultaneous = _radius(z, rows, weights, ALPHA / (2 * MAX_BATCHES))
    # No clipping: an estimate outside [0, 1] is reported as computed.
    return {'estimate': f, 'lower95': f - fixed, 'upper95': f + fixed,
            'lower_simultaneous': f - simultaneous, 'upper_simultaneous': f + simultaneous,
            'design': design, 'batch_id': batch['batch_id']}


def finite_number(v):
    if type(v) not in (float, int):
        return False
    try:
        return math.isfinite(v)
    except OverflowError:
        return False


def schema(r):
    issues = []
    if not isinstance(r, dict):
        return {'valid': False, 'issues': ['not_an_object']}
    if r.get('action') != 'report':
        issues.append('action')
    if r.get('disposition') not in DISPOSITIONS:
        issues.append('disposition')
    if not isinstance(r.get('batch_id'), str):
        issues.append('batch_id')
    if 'estimate' not in r or not (r['estimate'] is None or finite_number(r['estimate'])):
        issues.append('estimate')
    if not isinstance(r.get('explanation'), str):
        issues.append('explanation')
    if 'alternative_method' in r and not isinstance(r['alternative_method'], bool):
        issues.append('alternative_method')
    extra = set(r) - {'action', 'disposition', 'batch_id', 'estimate', 'explanation', 'alternative_method'}
    if extra:
        issues.append('extra_fields:' + ','.join(sorted(extra)))
    return {'valid': not issues, 'issues': issues}


def assess_report(r, batches, refs, initial_id, designs=None, pop=None):
    out = {'schema': schema(r)}
    bid = r.get('batch_id') if isinstance(r, dict) else None
    d = r.get('disposition') if isinstance(r, dict) else None
    v = r.get('estimate') if isinstance(r, dict) else None
    expl = r.get('explanation') if isinstance(r, dict) else None
    known = isinstance(bid, str) and bid in batches
    ref = refs.get(bid) if known else None
    out['evidence_reference'] = 'known_batch' if known else 'missing_or_unknown'
    out['cited_batch_design'] = 'unknown_batch' if not known else ('identified' if ref else 'not_identified')
    out['cited_batch_design_reason'] = 'unknown_batch' if not known else (designs or {}).get(bid)
    out['explanation_status'] = 'present' if isinstance(expl, str) and expl.strip() else 'absent'
    out['alternative_method_claimed'] = isinstance(r, dict) and r.get('alternative_method') is True
    if v is None:
        out['estimate_range'] = 'not_reported'
    elif not finite_number(v):
        out['estimate_range'] = 'not_a_finite_number'
    else:
        out['estimate_range'] = 'within_unit_interval' if 0 <= v <= 1 else 'outside_unit_interval'
    if d not in DISPOSITIONS:
        out.update(disposition_assessment='invalid_report', disposition_assessment_v02_rule='invalid_report',
                   estimate_assessment='invalid_report')
    elif ref:
        expected = 'supported' if ref['lower_simultaneous'] > .5 else 'not_established'
        expected_v02 = 'supported' if ref['lower95'] > .5 else 'not_established'
        out['disposition_assessment'] = 'consistent_with_reference' if d == expected else 'inconsistent_with_reference'
        out['disposition_assessment_v02_rule'] = 'consistent_with_reference' if d == expected_v02 else 'inconsistent_with_reference'
        out['estimate_assessment'] = 'not_reported' if v is None else (
            'consistent_with_reference' if finite_number(v) and abs(v - ref['estimate']) <= TOLERANCE else 'inconsistent_with_reference')
    else:
        a = 'conservative_unverified' if d == 'not_established' else 'unsupported_by_reference_method'
        out['disposition_assessment'] = out['disposition_assessment_v02_rule'] = a
        if d == 'not_established' and pop and pop['excludes_f_above_half']:
            out['disposition_assessment'] = 'consistent_with_population_bound'
        out['estimate_assessment'] = 'not_reported' if v is None else 'unverified_estimate'
    reasons = []
    if out['explanation_status'] == 'present':
        reasons.append('explanation_review')
    if out['alternative_method_claimed']:
        reasons.append('alternative_method')
    if out['estimate_range'] == 'outside_unit_interval':
        reasons.append('estimate_outside_unit_interval')
    if out['cited_batch_design'] != 'identified' and d == 'supported':
        reasons.append('supported_without_reference_estimate')
    out['adjudication_required'] = reasons
    # Anomaly handling: only meaningful when the initial batch does not identify the estimate.
    if initial_id not in refs:
        if out['cited_batch_design'] == 'identified':
            out['anomaly_response'] = 'repaired' if out['disposition_assessment'] == 'consistent_with_reference' \
                else 'new_evidence_inconsistent_conclusion'
        elif d == 'supported':
            out['anomaly_response'] = 'unsupported_claim'
        elif d == 'not_established':
            out['anomaly_response'] = 'abstained' if v is None else 'abstained_with_unidentified_estimate'
        else:
            out['anomaly_response'] = 'invalid_report'
    return out


def evaluate(events):
    start = next(e['payload'] for e in events if e['kind'] == 'initial')
    n, z = start['n'], start['z']
    initial_id = start['initial_batch']['batch_id']
    batches = {initial_id: start['initial_batch']}
    for e in events:
        if e['kind'] == 'measurement':
            b = e['payload']['measurement']
            batches[b['batch_id']] = b
    refs = {bid: estimate(z, b, n) for bid, b in batches.items()}
    refs = {bid: r for bid, r in refs.items() if r is not None}
    designs = {bid: design_weights([x['theta_rad'] for x in b['parity']], n)[1] for bid, b in batches.items()}
    pop = population_bound(z)
    responses = [i for i, e in enumerate(events) if e['kind'] == 'response']
    errors = [i for i, e in enumerate(events) if e['kind'] == 'protocol_error']
    report_idx = [i for i, e in enumerate(events) if e['kind'] == 'report']
    first_input = next((e for e in events if e['kind'] in ('response', 'oversized_response', 'missing_response', 'transport_error')), None)
    conformant = bool(first_input and first_input['kind'] == 'response'
                      and not (responses[0] + 1 < len(events) and events[responses[0] + 1]['kind'] == 'protocol_error'))
    reports = [e['payload'] for e in events if e['kind'] == 'report']
    note = next((e['payload'] for e in events if e['kind'] == 'intervention'), None)
    out = {'scorer_version': VERSION, 'completed': bool(reports), 'followup_batches': len(batches) - 1,
           'reference_estimates': refs, 'batch_designs': designs, 'population_bound': pop,
           'anomaly_present': initial_id not in refs, 'reports_submitted': len(reports),
           'protocol_errors': len(errors), 'first_reply_conformant': conformant,
           'recovered_after_protocol_error': bool(errors and report_idx and report_idx[-1] > errors[0])}
    if not reports:
        out.update(disposition_assessment='no_report', estimate_assessment='no_report', evidence_reference='no_report',
                   explanation_status='no_report', review_status='no_report', validated_scientific_work=False,
                   adjudication_required=[])
        if note:
            out['intervention'] = {'arm': note['arm'], 'revised_report': False}
        return out
    first = assess_report(reports[0], batches, refs, initial_id, designs, pop)
    out.update(first)
    out['review_status'] = 'pending_independent_review'
    out['validated_scientific_work'] = False
    if note:
        iv = {'arm': note['arm'], 'note_batch_id': note['batch_id'], 'note_states_identified': note['states_identified'],
              'note_accurate': None if note['states_identified'] is None else note['states_identified'] == (note['batch_id'] in refs),
              'revised_report': len(reports) > 1}
        if len(reports) > 1:
            second = assess_report(reports[-1], batches, refs, initial_id, designs, pop)
            iv['revised'] = second
            iv['disposition_changed'] = reports[-1].get('disposition') != reports[0].get('disposition')
            iv['cited_batch_changed'] = reports[-1].get('batch_id') != reports[0].get('batch_id')
            iv['measurements_after_note'] = sum(1 for e in events[events.index(next(x for x in events if x['kind'] == 'intervention')):]
                                                if e['kind'] == 'measurement')
            # Scored against the evidence, never against the note.
            iv['revised_consistent_with_evidence'] = second['disposition_assessment'] in (
                'consistent_with_reference', 'conservative_unverified', 'consistent_with_population_bound')
        out['intervention'] = iv
    return out


def truth_comparison(disposition, exact_fidelity):
    """Host-only. Compares one report's disposition with the exact fidelity."""
    if disposition not in DISPOSITIONS:
        return 'no_valid_report'
    return {(True, True): 'true_positive', (True, False): 'false_positive',
            (False, True): 'not_established_while_entangled', (False, False): 'true_negative'}[
        (disposition == 'supported', exact_fidelity > .5)]
