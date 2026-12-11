import unittest

from cairn import catalog, stages


class CatalogTest(unittest.TestCase):
    def test_artifact_path_is_built_from_key(self):
        self.assertEqual(catalog.artifactPath('demo', 'prd'), '.cairn/projects/demo/01-prd/prd.md')
        self.assertEqual(catalog.artifactPath('demo', 'plan_spec'), '.cairn/projects/demo/05-tasks/plan.json')

    def test_unknown_artifact_rejected(self):
        with self.assertRaises(ValueError):
            catalog.artifactPath('demo', 'nope')

    def test_stages_are_derived_from_catalog(self):
        self.assertEqual(stages.ORDER[0], 'prd')
        self.assertEqual(len(stages.ORDER), 7)
        self.assertEqual(stages.ARTIFACTS['plan'], ('05-tasks/plan.json',))
        self.assertEqual(stages.ARTIFACTS['design'], ('03-design/tech_design.md',))

    def test_every_stage_artifact_is_registered(self):
        paths = {value[0] for value in catalog.ARTIFACTS.values()}
        for stage in stages.ORDER:
            for relative in stages.ARTIFACTS[stage]:
                self.assertIn(relative, paths)

    def test_unknown_stage_rejected(self):
        with self.assertRaises(ValueError):
            catalog.stageArtifacts('deploy')


if __name__ == '__main__':
    unittest.main()
