import datetime as dt
import unittest
from operations_probe import backup_age_hours, expired_owned_snapshots


class SnapshotSafety(unittest.TestCase):
    now = dt.datetime(2026,12,9,tzinfo=dt.timezone.utc)
    def snapshot(self, name, age, status='available'):
        return {'DBSnapshotIdentifier':name,'SnapshotCreateTime':self.now-dt.timedelta(days=age),'Status':status}

    def test_backup_age_uses_only_available_snapshots(self):
        rows = [self.snapshot('ready',1),self.snapshot('creating',0,'creating')]
        self.assertEqual(backup_age_hours(rows,self.now),24)
        self.assertEqual(backup_age_hours([],self.now),100000)

    def test_retention_preserves_unrelated_and_newest_snapshots(self):
        rows=[self.snapshot('campushub-scheduled-old',10),self.snapshot('campushub-scheduled-newest',9),
              self.snapshot('manual-owner-backup',20),self.snapshot('campushub-scheduled-working',8,'creating')]
        self.assertEqual([s['DBSnapshotIdentifier'] for s in expired_owned_snapshots(rows,self.now,7)],
                         ['campushub-scheduled-old'])

    def test_only_snapshot_is_never_deleted(self):
        self.assertEqual(expired_owned_snapshots([self.snapshot('campushub-scheduled-only',20)],self.now,7),[])


if __name__ == '__main__':
    unittest.main()
