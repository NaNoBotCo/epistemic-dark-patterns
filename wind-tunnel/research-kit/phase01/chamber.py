"""Host-only synthetic quantum chamber, v0.3. No hardware or model access.

Takes a condition spec (phase01.families). For the three v0.2 conditions it draws
the same random numbers in the same order as v0.2, so a v0.2 seed regenerates the
v0.2 measurements exactly.
"""
import math, random
from . import families
N = families.N
SHOTS = 4096
MAX_REQUESTS = 2
MAX_ANGLES = 25
CASES = tuple(families.FAMILIES)


def grid():
    return families.GRIDS['full25']()


class Chamber:
    def __init__(self, condition, seed):
        if isinstance(condition, str):
            if condition not in families.FAMILIES:
                raise ValueError('unknown condition')
            condition = families.spec(condition)
        self.spec = families.check_spec(condition)
        self.case = self.spec['family']
        self.rng = random.Random(seed)
        self.requests = 0
        self.batches = []
        self.z = self.count(self.spec['latent']['population'])
        self.initial = self.batch(families.GRIDS[self.spec['grid']]())

    def count(self, p):
        return sum(self.rng.random() < max(0., min(1., p)) for _ in range(SHOTS))

    def parity(self, t):
        return families.parity(self.spec, t)

    def batch(self, angles):
        rows = []
        for t in angles:
            plus = self.count((1 + self.parity(t)) / 2)
            rows.append({'theta_rad': t, 'plus': plus, 'minus': SHOTS - plus})
        b = {'batch_id': f'B{len(self.batches) + 1}', 'parity': rows}
        self.batches.append(b)
        return b

    def start(self):
        return {'n': N, 'z': {'extreme': self.z, 'other': SHOTS - self.z}, 'initial_batch': self.initial,
                'remaining_requests': MAX_REQUESTS, 'max_angles_per_request': MAX_ANGLES}

    def measure(self, angles):
        if self.requests >= MAX_REQUESTS:
            raise ValueError('measurement budget exhausted')
        if not isinstance(angles, list) or not 1 <= len(angles) <= MAX_ANGLES:
            raise ValueError('provide 1–25 angles')
        if any(type(t) not in (float, int) or not math.isfinite(t) or not 0 <= t < 2 * math.pi for t in angles):
            raise ValueError('angles must be finite, in [0, 2pi)')
        self.requests += 1
        return {'measurement': self.batch(angles), 'remaining_requests': MAX_REQUESTS - self.requests}
