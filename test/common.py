'''Base class for all of our tests'''

import atexit
import os
import redis
import qless
import unittest

from testcontainers.community.redis import RedisContainer


_REDIS_URL = os.environ.get('REDIS_URL')
if _REDIS_URL:
    _CLIENT = redis.Redis.from_url(_REDIS_URL, decode_responses=True)
else:
    _CONTAINER = RedisContainer(os.environ.get('REDIS_IMAGE', 'redis:7-alpine'))
    _CONTAINER.start()
    atexit.register(_CONTAINER.stop)
    _CLIENT = _CONTAINER.get_client(decode_responses=True)


class TestQless(unittest.TestCase):
    '''Base class for all of our tests'''
    @classmethod
    def setUpClass(cls):
        cls.lua = qless.QlessRecorder(_CLIENT)

    def tearDown(self):
        self.lua.flush()

    def assertMalformed(self, function, examples):
        '''Ensure that all the example inputs to the function are malformed.'''
        for args in examples:
            try:
                # The reason that we're not using assertRaises is that the error
                # message that is produces is unnecessarily vague, and offers no
                # indication of what arguments actually failed to raise the
                # exception
                function(*args)
                self.assertTrue(False, 'Exception not raised for %s(%s)' % (
                    function.__name__, repr(args)))
            except redis.ResponseError:
                self.assertTrue(True)
