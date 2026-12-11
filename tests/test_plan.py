import tempfile
import unittest
from pathlib import Path

from cairn import plan, store, workflow

REQUIREMENTS = ('AC-1', 'AC-2')


def make(pid='PLAN-01', wave=1, files=('src/a.py',), requirements=('AC-1',), deps=()):
    return {
        'id': pid,
        'wave': wave,
        'title': 't',
        'requirements': list(requirements),
        'deps': list(deps),
        'files': list(files),
    }


def graph(*plans):
    return {'schema': 1, 'plans': list(plans)}


class PlanUnitTest(unittest.TestCase):
    def test_valid_graph_has_no_reasons(self):
        spec = graph(
            make(),
            make('PLAN-02', wave=2, files=('src/b.py',), requirements=('AC-2',), deps=('PLAN-01',)),
        )
        self.assertEqual(plan.validate(spec, REQUIREMENTS), [])

    def test_duplicate_id(self):
        spec = graph(make(), make(files=('src/b.py',)))
        reasons = plan.validate(spec, REQUIREMENTS)
        self.assertTrue(any('重复' in reason for reason in reasons))

    def test_bad_id_format(self):
        spec = graph(make(pid='PLAN-1'))
        reasons = plan.validate(spec, REQUIREMENTS)
        self.assertTrue(any('id 非法' in reason for reason in reasons))

    def test_wave_must_be_positive(self):
        spec = graph(make(wave=0))
        reasons = plan.validate(spec, REQUIREMENTS)
        self.assertTrue(any('wave' in reason for reason in reasons))

    def test_unknown_dependency(self):
        spec = graph(make(deps=('PLAN-99',)))
        reasons = plan.validate(spec, REQUIREMENTS)
        self.assertTrue(any('PLAN-99' in reason for reason in reasons))

    def test_dependency_must_be_in_earlier_wave(self):
        spec = graph(
            make('PLAN-01', wave=2),
            make('PLAN-02', wave=2, files=('src/b.py',), requirements=('AC-2',), deps=('PLAN-01',)),
        )
        reasons = plan.validate(spec, REQUIREMENTS)
        self.assertTrue(any('更早的 wave' in reason for reason in reasons))

    def test_same_wave_file_conflict(self):
        spec = graph(
            make('PLAN-01'),
            make('PLAN-02', files=('src/a.py',), requirements=('AC-2',)),
        )
        reasons = plan.validate(spec, REQUIREMENTS)
        self.assertTrue(any('同时属于' in reason for reason in reasons))

    def test_empty_requirements(self):
        spec = graph(make(requirements=()))
        reasons = plan.validate(spec, REQUIREMENTS)
        self.assertTrue(any('requirements 必须是非空数组' in reason for reason in reasons))

    def test_requirement_not_declared(self):
        spec = graph(make(requirements=('AC-9',)))
        reasons = plan.validate(spec, REQUIREMENTS)
        self.assertTrue(any('AC-9' in reason for reason in reasons))
        self.assertTrue(any('没有任何 Plan 覆盖' in reason for reason in reasons))

    def test_uncovered_requirement(self):
        spec = graph(make())
        reasons = plan.validate(spec, REQUIREMENTS)
        self.assertTrue(any('AC-2' in reason and '覆盖' in reason for reason in reasons))

    def test_cycle_is_reported(self):
        spec = graph(
            make('PLAN-01', deps=('PLAN-02',)),
            make('PLAN-02', files=('src/b.py',), requirements=('AC-2',), deps=('PLAN-01',)),
        )
        reasons = plan.validate(spec, REQUIREMENTS)
        self.assertTrue(any('成环' in reason for reason in reasons))

    def test_waves_grouping_is_sorted(self):
        spec = graph(
            make('PLAN-01', wave=2),
            make('PLAN-02', wave=1, files=('src/b.py',), requirements=('AC-2',)),
        )
        self.assertEqual(plan.waves(spec), {1: ['PLAN-02'], 2: ['PLAN-01']})

    def test_schema_and_plans_required(self):
        self.assertTrue(plan.validate({'plans': []}, REQUIREMENTS))
        self.assertTrue(plan.validate({'schema': 1, 'plans': []}, REQUIREMENTS))


class PlanIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        workflow.initialize(self.root)
        workflow.create(self.root, 'demo')
        store.writeText(self.root, '.cairn/projects/demo/03-design/tech_design.md', '# 方案\n')
        workflow.approve(self.root, 'demo', 'design')

    def tearDown(self):
        self.temporary.cleanup()

    def write(self, spec):
        store.writeJson(self.root, '.cairn/projects/demo/05-tasks/plan.json', spec)

    def test_approve_plan_rejects_invalid_graph(self):
        self.write(graph(make()))
        outcome = workflow.approve(self.root, 'demo', 'plan')
        self.assertFalse(outcome['ok'])
        self.assertTrue(any('AC-2' in reason for reason in outcome['reasons']))

    def test_approve_plan_accepts_valid_graph(self):
        self.write(graph(
            make(),
            make('PLAN-02', wave=2, files=('src/b.py',), requirements=('AC-2',), deps=('PLAN-01',)),
        ))
        self.assertTrue(workflow.approve(self.root, 'demo', 'plan')['ok'])

    def test_gate_build_reports_plan_problems(self):
        self.write(graph(make()))
        outcome = workflow.gate(self.root, 'demo', 'build')
        self.assertFalse(outcome['ok'])
        self.assertTrue(any('AC-2' in reason for reason in outcome['reasons']))

    def test_requirement_ids_come_from_scope_map(self):
        store.writeJson(self.root, '.cairn/projects/demo/04-scope/scope_map.json', {
            'schema': 1,
            'requirements': [{'id': 'AC-7', 'acceptance': '范围地图优先'}],
        })
        self.assertEqual(plan.requirementIds(self.root, 'demo'), ['AC-7'])


if __name__ == '__main__':
    unittest.main()
