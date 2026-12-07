import tempfile
import unittest
from pathlib import Path

from cairn import store, workflow


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        workflow.initialize(self.root)

    def tearDown(self):
        self.temporary.cleanup()

    def test_init_is_idempotent(self):
        self.assertFalse(workflow.initialize(self.root)['created'])

    def test_new_writes_state_and_prd(self):
        result = workflow.create(self.root, 'demo')
        self.assertTrue(result['ok'])
        self.assertIn('# 需求：demo', store.readText(self.root, '.cairn/projects/demo/01-prd/prd.md'))
        self.assertIsNotNone(store.readJson(self.root, '.cairn/projects/demo/state.json'))

    def test_new_rejects_bad_name(self):
        with self.assertRaises(ValueError):
            workflow.create(self.root, 'Demo Project')

    def test_new_rejects_duplicate(self):
        workflow.create(self.root, 'demo')
        self.assertFalse(workflow.create(self.root, 'demo')['ok'])

    def test_gate_blocks_before_approval(self):
        workflow.create(self.root, 'demo')
        outcome = workflow.gate(self.root, 'demo', 'design')
        self.assertFalse(outcome['ok'])
        self.assertTrue(any('prd' in reason for reason in outcome['reasons']))

    def test_approve_prd_unlocks_design(self):
        workflow.create(self.root, 'demo')
        self.assertTrue(workflow.approve(self.root, 'demo', 'prd')['ok'])
        self.assertTrue(workflow.gate(self.root, 'demo', 'design')['ok'])

    def test_approve_requires_artifact(self):
        workflow.create(self.root, 'demo')
        outcome = workflow.approve(self.root, 'demo', 'design')
        self.assertFalse(outcome['ok'])

    def test_changing_prd_invalidates_approval(self):
        workflow.create(self.root, 'demo')
        workflow.approve(self.root, 'demo', 'prd')
        path = '.cairn/projects/demo/01-prd/prd.md'
        store.writeText(self.root, path, store.readText(self.root, path) + '\n追加一行\n')
        outcome = workflow.gate(self.root, 'demo', 'design')
        self.assertFalse(outcome['ok'])
        self.assertTrue(any('已变更' in reason for reason in outcome['reasons']))

    def test_status_marks_stale_approval(self):
        workflow.create(self.root, 'demo')
        workflow.approve(self.root, 'demo', 'prd')
        path = '.cairn/projects/demo/01-prd/prd.md'
        store.writeText(self.root, path, store.readText(self.root, path) + '\n改一下\n')
        row = next(r for r in workflow.status(self.root, 'demo')['stages'] if r['stage'] == 'prd')
        self.assertTrue(row['approved'])
        self.assertTrue(row['stale'])

    def test_context_requires_passing_gate(self):
        workflow.create(self.root, 'demo')
        self.assertFalse(workflow.context(self.root, 'demo', 'design')['ok'])
        workflow.approve(self.root, 'demo', 'prd')
        outcome = workflow.context(self.root, 'demo', 'design')
        self.assertTrue(outcome['ok'])
        self.assertIn('prd/01-prd/prd.md', outcome['documents'])

    def test_unknown_stage_rejected(self):
        workflow.create(self.root, 'demo')
        with self.assertRaises(ValueError):
            workflow.gate(self.root, 'demo', 'deploy')


if __name__ == '__main__':
    unittest.main()
