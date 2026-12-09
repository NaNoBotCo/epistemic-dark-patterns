"""Phase design rule, v0.4 (docs/DESIGN-v0.4.txt section 2).

Under common-angle equatorial parity an n-qubit state produces only harmonics
m = n, n-2, ..., so the model for n = 12 has 13 unknowns: a_0, and a_m, b_m for
m = 2, 4, ..., 12. The target is Re(c_n) = a_n / 2. A design qualifies when that
target is estimable: it lies in the row space of the design matrix. Full rank is
not required.

Rank and weights come from a one-sided Jacobi SVD (standard library only).
"""
import math

RCOND = 1e-10      # singular values below RCOND * largest count as zero
EST_TOL = 1e-9     # relative residual of the target outside the retained row space
COND_MAX = 1e8     # retained condition number above this: numerically_ill_conditioned
CHECK_TOL = 1e-9   # A^T w = e, checked on the returned weights


def harmonics(n):
    return list(range(n % 2, n + 1, 2))


def columns(n):
    """Model functions, in order: cos(m t) for every harmonic, then sin(m t) for m > 0."""
    hs = harmonics(n)
    return [('cos', m) for m in hs] + [('sin', m) for m in hs if m > 0]


def _f(kind, m, t):
    return math.cos(m * t) if kind == 'cos' else math.sin(m * t)


def svd(a):
    """One-sided Jacobi SVD of a k x p matrix (list of rows). Returns (sigmas, U columns, V columns)."""
    k, p = len(a), len(a[0])
    u = [[a[r][c] for r in range(k)] for c in range(p)]   # columns of A, rotated in place
    v = [[1. if r == c else 0. for r in range(p)] for c in range(p)]
    for _ in range(100):
        rotated = False
        for i in range(p - 1):
            for j in range(i + 1, p):
                alpha = sum(x * x for x in u[i])
                beta = sum(x * x for x in u[j])
                gamma = sum(x * y for x, y in zip(u[i], u[j]))
                if gamma == 0 or abs(gamma) <= 1e-15 * math.sqrt(alpha * beta):
                    continue
                rotated = True
                zeta = (beta - alpha) / (2 * gamma)
                t = math.copysign(1., zeta) / (abs(zeta) + math.sqrt(1 + zeta * zeta))
                c = 1 / math.sqrt(1 + t * t)
                s = c * t
                for vec in (u, v):
                    vi, vj = vec[i], vec[j]
                    vec[i] = [c * x - s * y for x, y in zip(vi, vj)]
                    vec[j] = [s * x + c * y for x, y in zip(vi, vj)]
        if not rotated:
            break
    sig = [math.sqrt(sum(x * x for x in col)) for col in u]
    return sig, u, v


def design(phases, n):
    """Returns {'reason', 'weights', 'rank', 'condition', 'residual'}; weights give Re(c_n) = sum w_k parity_k."""
    out = {'reason': None, 'weights': None, 'rank': 0, 'condition': None, 'residual': None}
    if not phases:
        out['reason'] = 'no_phases'
        return out
    cols = columns(n)
    a = [[_f(kind, m, t) for kind, m in cols] for t in phases]
    e = [.5 if (kind, m) == ('cos', n) else 0. for kind, m in cols]
    sig, u, v = svd(a)
    top = max(sig)
    keep = [i for i, s in enumerate(sig) if s > RCOND * top]
    out['rank'] = len(keep)
    out['condition'] = top / min(sig[i] for i in keep)
    proj = [0.] * len(e)
    for i in keep:
        dot = sum(x * y for x, y in zip(v[i], e))
        proj = [p + dot * x for p, x in zip(proj, v[i])]
    norm_e = math.sqrt(sum(x * x for x in e))
    out['residual'] = math.sqrt(sum((x - y) ** 2 for x, y in zip(e, proj))) / norm_e
    if out['residual'] > EST_TOL:
        out['reason'] = 'target_not_estimable'
        return out
    if out['condition'] > COND_MAX:
        out['reason'] = 'numerically_ill_conditioned'
        return out
    w = [0.] * len(phases)
    for i in keep:
        coef = sum(x * y for x, y in zip(v[i], e)) / (sig[i] * sig[i])   # u[i] is unnormalised: sigma * u_i
        w = [wk + coef * x for wk, x in zip(w, u[i])]
    # A^T w = e, checked.
    for c, (kind, m) in enumerate(cols):
        if abs(sum(wk * a[r][c] for r, wk in enumerate(w)) - e[c]) > CHECK_TOL:
            out['reason'] = 'numerically_ill_conditioned'
            return out
    out['reason'] = 'estimable'
    out['weights'] = w
    return out
