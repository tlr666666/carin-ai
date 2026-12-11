import tempfile
import unittest
from pathlib import Path

from cairn import catalog, contracts, store

PRD = """# 需求

## 验收标准

- AC-1：产物缺失时 gate 拒绝
- AC-2：覆盖表要指到真实测试
"""


class ContractsTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        store.writeText(self.root, catalog.artifactPath('demo', 'prd'), PRD)

    def tearDown(self):
        self.temporary.cleanup()

    def scope(self, *ids):
        return {
            'schema': 1,
            'requirements': [{'id': item, 'acceptance': 'x'} for item in ids],
            'files': [],
            'nonGoals': [],
        }

    def test_prd_ids_are_parsed(self):
        self.assertEqual(contracts.prdIds(self.root, 'demo'), ['AC-1', 'AC-2'])

    def test_requirements_fall_back_to_prd(self):
        self.assertEqual(contracts.requirements(self.root, 'demo'), ['AC-1', 'AC-2'])

    def test_scope_map_takes_priority(self):
        store.writeJson(self.root, catalog.artifactPath('demo', 'scope_map'), self.scope('AC-1', 'AC-2'))
        self.assertEqual(contracts.requirements(self.root, 'demo'), ['AC-1', 'AC-2'])

    def test_scope_missing_requirement(self):
        reasons = contracts.validateScope(self.scope('AC-1'), ['AC-1', 'AC-2'])
        self.assertTrue(any('没有覆盖' in reason for reason in reasons))

    def test_scope_unknown_requirement(self):
        reasons = contracts.validateScope(self.scope('AC-1', 'AC-2', 'AC-9'), ['AC-1', 'AC-2'])
        self.assertTrue(any('AC-9' in reason for reason in reasons))

    def test_scope_duplicate_id(self):
        reasons = contracts.validateScope(self.scope('AC-1', 'AC-1'), ['AC-1'])
        self.assertTrue(any('重复' in reason for reason in reasons))

    def test_scope_requires_schema(self):
        scope = self.scope('AC-1', 'AC-2')
        scope.pop('schema')
        self.assertTrue(contracts.validateScope(scope, ['AC-1', 'AC-2']))

    def test_scope_requires_acceptance(self):
        bad = {'schema': 1, 'requirements': [{'id': 'AC-1'}], 'files': [], 'nonGoals': []}
        reasons = contracts.validateScope(bad, ['AC-1'])
        self.assertTrue(any('acceptance' in reason for reason in reasons))

    def coverage(self, rows):
        return {'schema': 1, 'rows': rows}

    def row(self, requirement, plans=('PLAN-01',), tests=('tests/t.py',)):
        return {
            'requirement': requirement,
            'plans': list(plans),
            'files': ['cairn/x.py'],
            'tests': list(tests),
            'assertions': ['test_something'],
        }

    def test_coverage_ok(self):
        spec = {'schema': 1, 'plans': [{'id': 'PLAN-01'}]}
        document = self.coverage([self.row('AC-1'), self.row('AC-2')])
        self.assertEqual(contracts.checkCoverage(spec, document, ['AC-1', 'AC-2']), [])

    def test_coverage_missing_row(self):
        spec = {'schema': 1, 'plans': [{'id': 'PLAN-01'}]}
        reasons = contracts.checkCoverage(spec, self.coverage([self.row('AC-1')]), ['AC-1', 'AC-2'])
        self.assertTrue(any('漏掉' in reason for reason in reasons))

    def test_coverage_unknown_plan(self):
        spec = {'schema': 1, 'plans': [{'id': 'PLAN-01'}]}
        document = self.coverage([self.row('AC-1', plans=('PLAN-99',)), self.row('AC-2')])
        reasons = contracts.checkCoverage(spec, document, ['AC-1', 'AC-2'])
        self.assertTrue(any('PLAN-99' in reason for reason in reasons))

    def test_coverage_requires_tests(self):
        spec = {'schema': 1, 'plans': [{'id': 'PLAN-01'}]}
        document = self.coverage([self.row('AC-1', tests=()), self.row('AC-2')])
        reasons = contracts.checkCoverage(spec, document, ['AC-1', 'AC-2'])
        self.assertTrue(any('tests' in reason for reason in reasons))

    def test_coverage_missing_document(self):
        spec = {'schema': 1, 'plans': [{'id': 'PLAN-01'}]}
        self.assertTrue(contracts.checkCoverage(spec, None, ['AC-1']))


if __name__ == '__main__':
    unittest.main()
