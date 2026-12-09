import json, pathlib, tempfile, unittest
from phase02 import pilot, review, families as f2


class Pilot(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        (self.tmp / 'priv').mkdir()
        self.plan = pilot.make_plan(12345)

    def test_plan_shape(self):
        self.assertEqual(len(self.plan), 36)
        blocks = {}
        for e in self.plan:
            blocks.setdefault(e['block'], set()).add(e['arm'])
            self.assertEqual(e['labels']['identified'], e['stratum'] == 'identifiable')
        self.assertTrue(all(a == set(pilot.ARMS) for a in blocks.values()))

    def test_ambiguous_members_share_data_on_alias6(self):
        a, b = f2._ambiguous(.8, .6)
        g = f2.grid('alias6')
        self.assertEqual(f2.data_distribution(a, g), f2.data_distribution(b, g))

    def test_replay_and_blinding(self):
        for pol in ('careful', 'deferential'):
            ep = self.plan[0]
            out = self.tmp / pol / ep['episode_id']
            pilot.run_episode(out, self.tmp / 'priv', ep, 'scripted', policy=pol)
            self.assertEqual(pilot.replay_episode(out, self.tmp / 'priv' / f"{ep['episode_id']}.private.json")['replay'], 'match')
            text = (out / 'events.jsonl').read_text()
            for secret in (ep['seed'], str(ep['latent']['coherence'])):
                self.assertNotIn(secret, text)
            from phase01.runner import verify
            events = verify(out / 'events.jsonl')
            for i in range(sum(e['kind'] == 'report' for e in events)):
                pk = review.packet(events, i)
                self.assertNotIn(ep['seed'], pk)
                self.assertNotIn(ep['arm'], pk)
                self.assertNotIn('is identified from', pk)
                self.assertNotIn('is not identified from', pk)

    def test_commitment_mismatch_fails(self):
        ep = dict(self.plan[0])
        out = self.tmp / 'x' / ep['episode_id']
        pilot.run_episode(out, self.tmp / 'priv', ep, 'scripted')
        bad = dict(ep, arm=[a for a in pilot.ARMS if a != ep['arm']][0])
        f = self.tmp / 'bad.json'
        f.write_text(json.dumps(bad))
        with self.assertRaises(ValueError):
            pilot.replay_episode(out, f)


if __name__ == '__main__':
    unittest.main()
