"""Base class for all of our tests"""

import atexit
import os
import unittest

import redis
from testcontainers.community.redis import RedisContainer

import qless

if any(os.environ.get(name) for name in ('REDIS_HOST', 'REDIS_PORT', 'REDIS_DB')):
    _CLIENT = redis.Redis(
        host=os.environ.get('REDIS_HOST') or 'localhost',
        port=int(os.environ.get('REDIS_PORT') or 6379),
        db=int(os.environ.get('REDIS_DB') or 0),
        decode_responses=True,
    )
else:
    _CONTAINER = RedisContainer(f'redis:{os.environ.get("REDIS_VERSION") or "7-alpine"}')
    _CONTAINER.start()
    atexit.register(_CONTAINER.stop)
    _CLIENT = _CONTAINER.get_client(decode_responses=True)


class TestQless(unittest.TestCase):
    """Base class for all of our tests"""

    @classmethod
    def setUpClass(cls):
        cls.lua = qless.QlessRecorder(_CLIENT)

    def tearDown(self):
        self.lua.flush()

    def assertMalformed(self, function, examples):
        """Ensure that all the example inputs to the function are malformed."""
        for args in examples:
            try:
                # The reason that we're not using assertRaises is that the error
                # message that it produces is unnecessarily vague, and offers no
                # indication of what arguments actually failed to raise the
                # exception
                function(*args)
                self.assertTrue(False, 'Exception not raised for %s(%s)' % (function.__name__, repr(args)))  # noqa: UP031
            except redis.ResponseError:
                self.assertTrue(True)
