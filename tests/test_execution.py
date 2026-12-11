import tempfile
import unittest
from pathlib import Path

from cairn import catalog, execution, store


def planItem(pid, wave=1, deps=(), files=('a.py',), requirements=('AC-1',)):
    return {
        'id': pid,
        'wave': wave,
        'title': 't',
        'requirements': list(requirements),
        'deps': list(deps),
        'files': list(files),
        'tests': ['unit'],
    }


class ExecutionTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        spec = {
            'schema': 1,
            'plans': [
                planItem('PLAN-01'),
                planItem('PLAN-02', wave=2, deps=('PLAN-01',), files=('b.py',), requirements=('AC-2',)),
            ],
        }
        store.writeJson(self.root, catalog.artifactPath('demo', 'plan_spec'), spec)

    def tearDown(self):
        self.temporary.cleanup()

    def test_prepare_creates_pending_entries(self):
        result = execution.prepare(self.root, 'demo')
        self.assertTrue(result['ok'])
        state = execution.load(self.root, 'demo')
        self.assertEqual(state['plans']['PLAN-01']['status'], 'pending')
        self.assertEqual(state['plans']['PLAN-01']['attempts'], 0)

    def test_prepare_is_idempotent(self):
        execution.prepare(self.root, 'demo')
        execution.schedule(self.root, 'demo', 'main', claim=True)
        execution.prepare(self.root, 'demo')
        self.assertEqual(execution.load(self.root, 'demo')['plans']['PLAN-01']['status'], 'running')

    def test_next_does_not_claim(self):
        execution.prepare(self.root, 'demo')
        result = execution.schedule(self.root, 'demo', 'main', claim=False)
        self.assertEqual([item['plan'] for item in result['assignments']], ['PLAN-01'])
        self.assertIsNone(execution.load(self.root, 'demo')['plans']['PLAN-01']['lease'])

    def test_dispatch_writes_lease_and_attempt(self):
        execution.prepare(self.root, 'demo')
        execution.schedule(self.root, 'demo', 'main', claim=True)
        record = execution.load(self.root, 'demo')['plans']['PLAN-01']
        self.assertEqual(record['status'], 'running')
        self.assertEqual(record['attempts'], 1)
        self.assertTrue(record['lease']['token'])
        self.assertEqual(record['lease']['owner'], 'main')
        self.assertEqual(record['lease']['files'], ['a.py'])

    def test_claimed_plan_is_not_reclaimable(self):
        execution.prepare(self.root, 'demo')
        execution.schedule(self.root, 'demo', 'main', claim=True)
        again = execution.schedule(self.root, 'demo', 'main', claim=True)
        self.assertEqual(again['assignments'], [])

    def test_dependency_blocks_until_done(self):
        execution.prepare(self.root, 'demo')
        result = execution.schedule(self.root, 'demo', 'main', limit=5, claim=False)
        plans = [item['plan'] for item in result['assignments']]
        self.assertIn('PLAN-01', plans)
        self.assertNotIn('PLAN-02', plans)

        state = execution.load(self.root, 'demo')
        state['plans']['PLAN-01']['status'] = 'done'
        execution.save(self.root, 'demo', state)
        after = execution.schedule(self.root, 'demo', 'main', limit=5, claim=False)
        self.assertIn('PLAN-02', [item['plan'] for item in after['assignments']])

    def test_attempt_limit_stops_claiming(self):
        execution.prepare(self.root, 'demo')
        state = execution.load(self.root, 'demo')
        state['plans']['PLAN-01']['status'] = 'failed'
        state['plans']['PLAN-01']['attempts'] = execution.MAX_ATTEMPTS
        execution.save(self.root, 'demo', state)
        result = execution.schedule(self.root, 'demo', 'main', claim=True)
        self.assertEqual(result['assignments'], [])

    def test_plan_filter(self):
        execution.prepare(self.root, 'demo')
        result = execution.schedule(self.root, 'demo', 'main', planId='PLAN-02')
        self.assertEqual(result['assignments'], [])

    def test_events_are_recorded(self):
        execution.prepare(self.root, 'demo')
        execution.schedule(self.root, 'demo', 'main', claim=True)
        events = execution.load(self.root, 'demo')['events']
        self.assertTrue(any(event['action'] == 'start' and event['plan'] == 'PLAN-01' for event in events))

    def test_invalid_limit_rejected(self):
        with self.assertRaises(ValueError):
            execution.schedule(self.root, 'demo', 'main', limit=99)


if __name__ == '__main__':
    unittest.main()
