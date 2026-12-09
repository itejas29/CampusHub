from io import BytesIO
from unittest import TestCase, main
from unittest.mock import Mock, patch
from scanner_worker import process, handler, TAG


class ScannerWorker(TestCase):
    def record(self):
        return {'s3':{'bucket':{'name':'isolated-documents'},'object':{'key':'reports%2Fprivate.pdf','versionId':'version-1'}}}

    def storage(self):
        s3 = Mock()
        s3.get_object.return_value = {'Body':BytesIO(b'%PDF-1.7\nsynthetic')}
        s3.get_object_tagging.return_value = {'TagSet':[{'Key':'Keep','Value':'yes'}]}
        return s3

    def test_clean_and_threat_results_are_version_aware(self):
        for status in ['NO_THREATS_FOUND','THREATS_FOUND']:
            s3 = self.storage()
            with patch('scanner_worker.scan',return_value=status):
                self.assertEqual(process(s3,self.record(),'isolated-documents'),status)
            kwargs = s3.put_object_tagging.call_args.kwargs
            self.assertEqual(kwargs['VersionId'],'version-1')
            self.assertEqual(kwargs['Key'],'reports/private.pdf')
            self.assertIn({'Key':TAG,'Value':status},kwargs['Tagging']['TagSet'])
            self.assertIn({'Key':'Keep','Value':'yes'},kwargs['Tagging']['TagSet'])

    def test_scanner_failure_cannot_mark_content_clean(self):
        s3 = self.storage()
        with patch('scanner_worker.scan',side_effect=OSError),self.assertRaises(OSError):
            process(s3,self.record(),'isolated-documents')
        s3.put_object_tagging.assert_not_called()

    def test_foreign_bucket_is_rejected_before_any_read(self):
        s3 = self.storage()
        with self.assertRaises(ValueError):
            process(s3,self.record(),'another-bucket')
        s3.get_object.assert_not_called()

    def test_sqs_retries_only_the_failed_message(self):
        import json
        event={'Records':[{'eventSource':'aws:sqs','messageId':'clean','body':json.dumps({'Records':[self.record()]})},
                          {'eventSource':'aws:sqs','messageId':'retry','body':'invalid json'}]}
        with patch('boto3.client',return_value=self.storage()),patch('scanner_worker.scan',return_value='NO_THREATS_FOUND'),patch.dict('os.environ',{'DOCUMENTS_BUCKET':'isolated-documents'}):
            self.assertEqual(handler(event,None),{'batchItemFailures':[{'itemIdentifier':'retry'}]})

    def test_manual_rescan_tags_the_version_actually_read(self):
        s3=self.storage()
        s3.get_object.return_value['VersionId']='read-version'
        record=self.record()
        del record['s3']['object']['versionId']
        with patch('scanner_worker.scan',return_value='NO_THREATS_FOUND'):
            process(s3,record,'isolated-documents')
        self.assertEqual(s3.put_object_tagging.call_args.kwargs['VersionId'],'read-version')


if __name__ == '__main__':
    main()
