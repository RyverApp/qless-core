"""Test all the tracking"""

import redis
from common import TestQless


class TestTrack(TestQless):
    """Test our tracking abilities"""

    def test_malformed(self):
        """Enumerate all the ways that it can be malformed"""
        self.assertMalformed(self.lua, [('track', 0, 'track'), ('track', 0, 'untrack'), ('track', 0, 'foo')])

    def test_track(self):
        '''Can track a job and it appears in "track"'''
        self.lua('put', 0, 'worker', 'queue', 'jid', 'klass', {}, 0)
        self.lua('track', 0, 'track', 'jid')
        self.assertEqual(
            self.lua('track', 0),
            {
                'jobs': [
                    {
                        'retries': 5,
                        'jid': 'jid',
                        'tracked': True,
                        'tags': {},
                        'worker': '',
                        'expires': 0,
                        'priority': 0,
                        'queue': 'queue',
                        'failure': {},
                        'state': 'waiting',
                        'dependencies': {},
                        'klass': 'klass',
                        'dependents': {},
                        'data': '{}',
                        'remaining': 5,
                        'resources': {},
                        'result_data': {},
                        'interval': 0,
                        'spawned_from_jid': False,
                        'history': [{'q': 'queue', 'what': 'put', 'when': 0}],
                    }
                ],
                'expired': {},
            },
        )

    def test_untrack(self):
        """We can stop tracking a job"""
        self.lua('put', 0, 'worker', 'queue', 'jid', 'klass', {}, 0)
        self.lua('track', 0, 'track', 'jid')
        self.lua('track', 0, 'untrack', 'jid')
        self.assertEqual(self.lua('track', 0), {'jobs': {}, 'expired': {}})

    def test_track_nonexistent(self):
        """Tracking nonexistent jobs raises an error"""
        self.assertRaisesRegex(redis.ResponseError, r'does not exist', self.lua, 'track', 0, 'track', 'jid')

    def test_jobs_tracked(self):
        """Jobs know when they're tracked"""
        self.lua('put', 0, 'worker', 'queue', 'jid', 'klass', {}, 0)
        self.lua('track', 0, 'track', 'jid')
        self.assertEqual(self.lua('get', 0, 'jid')['tracked'], True)

    def test_jobs_untracked(self):
        """Jobs know when they're not tracked"""
        self.lua('put', 0, 'worker', 'queue', 'jid', 'klass', {}, 0)
        self.assertEqual(self.lua('get', 0, 'jid')['tracked'], False)

    def test_pruned_on_expiry(self):
        """Tracked jobs drop out of ql:tracked once expired from history"""
        self.lua('config.set', 0, 'jobs-history', 100)
        self.lua('put', 0, 'worker', 'queue', 'jid', 'klass', {}, 0)
        self.lua('track', 0, 'track', 'jid')
        self.lua('pop', 0, 'queue', 'worker', 10)
        self.lua('complete', 0, 'jid', 'worker', 'queue', {})
        self.assertEqual(self.lua('track', 99)['jobs'][0]['jid'], 'jid')
        # Complete another job well past the history window to trigger cleanup
        self.lua('put', 101, 'worker', 'queue', 'foo', 'klass', {}, 0)
        self.lua('pop', 101, 'queue', 'worker', 10)
        self.lua('complete', 101, 'foo', 'worker', 'queue', {})
        tracked = self.lua('track', 101)
        self.assertEqual(tracked['jobs'], {})
        self.assertEqual(tracked['expired'], {})

    def test_pruned_on_history_count(self):
        """Tracked jobs drop out of ql:tracked once pushed out of history by newer jobs"""
        self.lua('config.set', 0, 'jobs-history-count', 1)
        for jid in ('jid-1', 'jid-2'):
            self.lua('put', 0, 'worker', 'queue', jid, 'klass', {}, 0)
            self.lua('track', 0, 'track', jid)
        self.lua('pop', 0, 'queue', 'worker', 10)
        self.lua('complete', 1, 'jid-1', 'worker', 'queue', {})
        self.lua('complete', 2, 'jid-2', 'worker', 'queue', {})
        tracked = self.lua('track', 2)
        self.assertEqual([job['jid'] for job in tracked['jobs']], ['jid-2'])
        self.assertEqual(tracked['expired'], {})

    def test_not_pruned_before_expiry(self):
        """Unfinished jobs stay tracked, however long ago tracking started"""
        self.lua('config.set', 0, 'jobs-history', 100)
        self.lua('put', 0, 'worker', 'other', 'jid', 'klass', {}, 0)
        self.lua('track', 0, 'track', 'jid')
        # Complete another job well past the history window to trigger cleanup
        self.lua('put', 101, 'worker', 'queue', 'foo', 'klass', {}, 0)
        self.lua('pop', 101, 'queue', 'worker', 10)
        self.lua('complete', 101, 'foo', 'worker', 'queue', {})
        self.assertEqual(self.lua('get', 101, 'jid')['tracked'], True)
