import copy
import unittest
from isolated_load import target_port


class LoadTargetSafety(unittest.TestCase):
    def safe(self):
        return {'Config': {'Labels': {'com.docker.compose.project': 'campushub-dev'},
            'Env': ['ENVIRONMENT=development', 'AWS_DATABASE_SECRET_ARN=',
                    'STORAGE_BACKEND=local', 'CAMPUSHUB_SEED_SYNTHETIC=1',
                    'DATABASE_URL=postgresql+psycopg://dev:dev@postgres/campushub_dev']},
            'NetworkSettings': {'Ports': {'8000/tcp': [{'HostIp': '127.0.0.1', 'HostPort': '8000'}]}}}

    def test_isolated_target_is_allowed(self):
        self.assertEqual(target_port(self.safe()), 8000)

    def test_live_configuration_is_refused(self):
        for unsafe in ['ENVIRONMENT=production', 'AWS_DATABASE_SECRET_ARN=arn:example',
                       'STORAGE_BACKEND=s3', 'CAMPUSHUB_SEED_SYNTHETIC=0',
                       'DATABASE_URL=postgresql://dev:dev@live.example/campushub_dev',
                       'DATABASE_URL=postgresql://dev:dev@postgres/live']:
            with self.subTest(unsafe=unsafe):
                target = self.safe()
                key = unsafe.split('=', 1)[0]
                target['Config']['Env'] = [v for v in target['Config']['Env'] if not v.startswith(key+'=')] + [unsafe]
                with self.assertRaises(ValueError):
                    target_port(target)

    def test_unrelated_project_and_public_binding_are_refused(self):
        target = self.safe()
        public = copy.deepcopy(target)
        public['NetworkSettings']['Ports']['8000/tcp'][0]['HostIp'] = '0.0.0.0'
        target['Config']['Labels']['com.docker.compose.project'] = 'campushub-live'
        for unsafe in (target, public):
            with self.assertRaises(ValueError):
                target_port(unsafe)


if __name__ == '__main__':
    unittest.main()
