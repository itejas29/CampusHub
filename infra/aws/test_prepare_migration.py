"""Deployment must migrate an existing demo database without reseeding it."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('prepare_migration', Path(__file__).with_name('prepare-migration.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class MigrationDefinitionTests(unittest.TestCase):
    def test_demo_seed_is_replaced_with_schema_only_command(self):
        source = {'family': 'campushub-demo-seed', 'taskRoleArn': 'demo-role',
                  'executionRoleArn': 'demo-execution', 'taskDefinitionArn': 'old-revision',
                  'status': 'ACTIVE', 'revision': 7,
                  'containerDefinitions': [{'name': 'seed', 'image': 'old',
                    'entryPoint': ['sh', '-ec'],
                    'command': ['alembic upgrade head && python -m app.seed.run'],
                    'environment': [{'name': 'SEED_ON_START', 'value': 'true'},
                                    {'name': 'POSTGRES_DB', 'value': 'campushub_demo'}]}]}
        result = module.prepare(source, 'new:image')
        container = result['containerDefinitions'][0]
        self.assertEqual(container['entryPoint'], ['python', '-m', 'ops.aws_migrate'])
        self.assertEqual(container['command'], ['--schema-only'])
        self.assertEqual(container['image'], 'new:image')
        self.assertEqual(result['taskRoleArn'], 'demo-role')
        self.assertEqual(container['environment'][0]['value'], 'false')
        self.assertEqual(container['environment'][1]['value'], 'campushub_demo')
        self.assertNotIn('revision', result)
        self.assertNotIn('status', result)
        self.assertNotIn('taskDefinitionArn', result)

    def test_ambiguous_container_definition_is_rejected(self):
        with self.assertRaises(ValueError):
            module.prepare({'containerDefinitions': [{}, {}]}, 'new:image')


if __name__ == '__main__':
    unittest.main()
