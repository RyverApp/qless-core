Qless Core
==========
[![CI](https://github.com/RyverApp/qless-core/actions/workflows/ci.yml/badge.svg)](https://github.com/RyverApp/qless-core/actions/workflows/ci.yml)

Qless is a Redis-based job queue. This is its core: the Lua scripts that run inside
Redis and do most of the work. To use Qless in an application, you probably want one
of the clients instead:

- [go-qless](https://github.com/RyverApp/go-qless)
- [qless-php](https://github.com/RyverApp/qless-php)
- [qless-py](https://github.com/RyverApp/qless-py)

All code is contained in a single unified, object-oriented Lua script. This also
allows you to build on top of the Qless core library __within your own Lua
scripts__ through composition.

Building
--------
For ease of development, we've broken this unified file into several smaller
submodules that are concatenated together into a `qless.lua` script. These are:

- `base.lua` -- forward declarations and some uncategorized functions
- `set.lua` -- a small ordered-set helper class
- `config.lua` -- all configuration interactions
- `job.lua` -- the regular job class
- `queue.lua` -- the queue class
- `recurring.lua` -- the recurring job class
- `worker.lua` -- manage available workers
- `resource.lua` -- the resource class
- `api.lua` -- exposing the interfaces that the clients invoke, it's a very
	thin wrapper around these classes

In order to build up the `qless.lua` script, we've included a simple `Makefile`
though all it does is cat these files out in a particular order:

```bash
make qless.lua
```

If you'd like to use _just_ the core library within your Lua script, you can
get a Lua script that contains all the classes, but none of the wrapping layer
that the Qless clients use:

```bash
make qless-lib.lua
```

Testing
-------
The tests are written in Python. To run them, you will need Python 3 and Docker:

```bash
make test
```

The tests start their own Redis container. To test against another version of
Redis, supply an image tag in the `REDIS_VERSION` environment variable:

```bash
make test REDIS_VERSION=8-alpine
```

If you'd prefer to use another Redis server, supply any of the `REDIS_HOST`,
`REDIS_PORT` and `REDIS_DB` environment variables. They default to `localhost`,
`6379` and `0`. The tests will flush the database:

```bash
make test REDIS_HOST=localhost REDIS_DB=9
```

To check code style, lint and spelling, you will need
[StyLua](https://github.com/JohnnyMorganz/StyLua),
[luacheck](https://github.com/lunarmodules/luacheck),
[ruff](https://docs.astral.sh/ruff/) and
[typos](https://github.com/crate-ci/typos):

```bash
make check
```

Conventions
===========

No `KEYS`
---------
For just about all operations there's no way to determine a priori which Redis
keys will be touched, so the scripts don't declare them. Pass everything as
`ARGV`; supplying any `KEYS` is an error.

Time, Time Everywhere
---------------------
To ease the client logic, every command now takes a timestamp with it. In many
cases this argument is ignored, but it is still required in order to make a
valid call. This requirement only comes through in the exposed script API, but
not in the class interface. At the class function level, only the functions
which require the `now` argument list it.

Documentation
-------------
The documentation of the code is present in each of the modules, but it is
excluded from the production code to reduce the weight of it.

Features and Philosophy
=======================

Locking
-------
A worker is given an exclusive lock on a piece of work when it is given
that piece of work. That lock may be renewed periodically so long as it's
before the provided 'heartbeat' timestamp. Likewise, it may be completed.

If a worker attempts to heartbeat a job, it may optionally provide an updated
JSON blob to describe the job.

When a node attempts to heartbeat, the Lua script checks to see if the
node attempting to renew the lock is the same node that currently owns the
lock. If so, then the lock's expiration is pushed back accordingly,
and the updated expiration returned. If not, an exception is raised and the
worker should yield.

Stats
-----
Qless also collects statistics for job wait time (time popped - time put),
and job completion time (time completed - time popped). By 'statistics',
I mean average, variance, count and a histogram. Stats for the number of
failures and retries for a given queue are also available.

Stats are grouped by day. In the case of job wait time, its stats are
aggregated on the day when the job was popped. In the case of completion time,
they are grouped by the day it was completed.

Tracking
--------
Jobs can be tracked, which just means that they are accessible and displayable.
This can be useful if you just want to keep tabs on the progress of jobs
through the pipeline. All the currently-tracked jobs are stored in a sorted
set, `ql:tracked`.

Failures
--------
Failures are stored in such a way that we can quickly summarize the number of
failures of a given type, but also which items have succumbed to that type of
failure. With that in mind, there is a Redis set, `ql:failures` whose members
are the names of the various failure lists. Each type of failure then has its
own list of instance ids that encountered such a failure. For example, we
might have:

```
ql:failures
=============
upload error
widget failure

ql:f:upload error
==================
deadbeef
...
```

Worker Data
-----------
We'll keep a sorted set of workers sorted by the last time they had any
activity. We'll store this set at `ql:workers`.

In addition to this list, we'll keep a set of the jids that a worker currently
has locks for at `ql:w:<worker>:jobs`. This should be sorted by the time when
we last saw a heartbeat (or pop) for that worker from that job.

Job Data Deletion
-----------------
We should delete data about completed jobs periodically. We should prune both
by the policies for the maximum number of retained completed jobs, and by the
maximum age for retained jobs. To accomplish this, we'll use a sorted list to
keep track of which items should be expired. This list should be stored in the
key `ql:completed`


Configuration Options
=====================
The configuration should go in the key `ql:config`, and here are some of the
configuration options that `qless` is meant to support:

1. `heartbeat` (60) --
	The default heartbeat in seconds for queues
1. `grace-period` (10) --
	How many seconds after a lock expires before the job is actually
	invalidated and handed to another worker
1. `jobs-history-count` (50k) --
	How many jobs to keep data for after they're completed
1. `jobs-history` (7 * 24 * 60 * 60) --
	How many seconds to keep jobs after they're completed
1. `<queue name>-heartbeat` --
	The heartbeat interval (in seconds) for a particular queue
1. `max-worker-age` --
    How long before workers are considered disappeared
1. `<queue>-max-concurrency` --
	The maximum number of jobs that can be running in a queue. If this number
	is reduced, it does not impact any currently-running jobs
1. `max-job-history` --
	The maximum number of items in a job's history. This can be used to help
	control the size of long-running jobs' history

Stats are never expired.


Internal Redis Structure
========================
This section stands to speak to the internal structure and naming conventions.

Jobs
----
Each job is stored primarily in a key `ql:j:<jid>`, a Redis hash, which
contains most of the keys that describe the job. A set (possibly empty)
of jids on which this job depends is stored in `ql:j:<jid>-dependencies`.
A set (also possibly empty) of jids that rely on the completion of this
job is stored in `ql:j:<jid>-dependents`. For example, `ql:j:<jid>`:

```
{
	# This is the same id as identifies it in the key. It should be
	# a hex value of a uuid
	'jid'         : 'deadbeef...',

	# This is a 'klass' identifier. Clients may choose to ignore it,
	# or use it as a language-specific identifier for determining
	# what code to run. For instance, it might be 'foo.bar.FooJob'
	'klass'       : '...',

	# This is the priority of the job -- higher means more priority.
	# The default is 0
	'priority'    : 0,

	# This is the user data associated with the job. (JSON blob)
	'data'        : '{"hello": "how are you"}',

	# A JSON array of tags associated with this job
	'tags'        : '["testing", "experimental"]',

	# The worker ID of the worker that owns it. Currently the worker
	# id is <hostname>-<pid>
	'worker'      : 'ec2-...-4925',

	# This is the time when it must next check in
	'expires'     : 1352375209,

	# The current state of the job: 'waiting', 'running', 'stalled',
	# 'scheduled', 'depends', 'failed' or 'complete'
	'state'       : 'waiting',

	# The queue that it's associated with. An empty string if complete
	'queue'       : 'example',

	# The maximum number of retries this job is allowed per queue
	'retries'     : 3,
	# The number of retries remaining
	'remaining'   : 3,

	# A JSON array of the ids of resources this job must hold a lock on to run
	'resources'   : '[...]',

	# The jid of the recurring job that spawned this job, if any
	'spawned_from_jid': 'deadbeef...',

	# A JSON blob of arbitrary data returned by a completed job
	'result_data' : '{}',

	# Minimum number of seconds between successive runs against the same
	# throttled resource
	'throttle_interval': 0,
}
```

A list of all the things that have happened to a job, kept separately in
the list key `ql:j:<jid>-history`. Each entry has the keys 'what' and 'when',
but it may also have arbitrary keys associated with it:

```
[
	{
		'what'  : 'popped',
		'when'  : 1352075209,
		...
	}, {
		...
	}
]
```

Recurring Jobs
--------------
Each recurring job is stored in a Redis hash, `ql:r:<jid>`. The jobs it spawns
are regular jobs with the jid `<jid>-<count>`.

Resources
---------
A resource limits how many jobs can hold it at once. It consists of three parts:

1. `ql:rs:<rid>` -- hash of the resource's `rid` and `max`, the number of jobs
    that can hold a lock on it
1. `ql:rs:<rid>-locks` -- set of the jids that hold a lock
1. `ql:rs:<rid>-pending` -- sorted set (by priority) of the jids waiting for a
    lock

The set of all known resources is maintained at `ql:resources`.

Queues
------
A queue is a priority queue and consists of five parts:

1. `ql:q:<name>-scheduled` -- sorted set of all scheduled job ids
1. `ql:q:<name>-work` -- sorted set (by priority) of all jobs waiting
1. `ql:q:<name>-locks` -- sorted set of job locks and expirations
1. `ql:q:<name>-depends` -- sorted set of jobs in a queue, but waiting on
    other jobs
1. `ql:q:<name>-recur` -- sorted set of recurring jobs and when they next run

The names of all paused queues are kept in the set `ql:paused_queues`.

When looking for a unit of work, the client should first choose from the
next expired lock. If none are expired, then we should next make sure that
any jobs that should now be considered eligible (the scheduled time is in
the past) are then inserted into the work queue. A sorted set of all the
known queues is maintained at `ql:queues`. Currently we're keeping it
sorted based on the time when we first saw the queue, but that's a little
bit at odds with only keeping queues around while they're being used.

When a job is completed, it removes itself as a dependency of all the jobs
that depend on it. If it was the last job that a job depended on, it is then
inserted into the queue's work.

Stats
-----
Stats are grouped by day and queue. The day portion of the stats key is
an integer timestamp of midnight for that day:

```
<day> = time - (time % (24 * 60 * 60))
```

Stats are stored under two hashes: `ql:s:wait:<day>:<queue>` and
`ql:s:run:<day>:<queue>` respectively. Each has the keys:

- `total` -- The total number of data points contained
- `mean` -- The current mean value
- `vk` -- Not the actual variance, but a number that can be used to both numerically
	stable-ly find the variance, and compute it in a
	[streaming fashion](http://www.johndcook.com/standard_deviation.html)
- `s1`, `s2`, ..., -- second-resolution histogram counts for the first minute
- `m1`, `m2`, ..., -- minute-resolution for the first hour
- `h1`, `h2`, ..., -- hour-resolution for the first day
- `d1`, `d2`, ..., -- day-resolution for the rest

This is also another hash, `ql:s:stats:<day>:<queue>` with keys:

- `failures` -- This is how many failures there have been. If a job is run
	twice and fails repeatedly, this is incremented twice.
- `failed`   -- This is how many are currently failed
- `retries`  -- This is how many jobs we've had to retry

Tags
----
All jobs store a JSON array of the tags that are associated with it. In
addition, the keys `ql:t:<tag>` store a sorted set of all the jobs associated
with that particular tag. The score of each jid in that tag is the time when
that tag was added to that job. When jobs are tagged a second time with an
existing tag, then it's a no-op.


Implementing Clients
====================
There are a few nuanced aspects of implementing bindings for your particular
language that are worth bringing up. The canonical example for bindings should
be the [Python](https://github.com/RyverApp/qless-py),
[PHP](https://github.com/RyverApp/qless-php) and
[Go](https://github.com/RyverApp/go-qless) bindings.

Structure
---------
We recommend committing a copy of the generated `qless.lua` to your bindings. Its
header records the last `qless-core` commit that changed the Lua sources.

Testing
-------
The majority of tests are implemented in `qless-core`, and so your bindings
should merely test that they provide sensible access to the functionality. This
should include a notion of `queues`, `workers`, `jobs`, etc.

Running the Worker
------------------
If your language supports dynamic importing of code, and in particular if a
class can be imported deterministically from a string identifier, then you
should include a worker executable with your release. For example, in Python,
given the class `foo.Job`, that string is enough to know what module to import.
As such, a worker binary can just be given a list of queues, a number (and
perhaps type) of workers, wait intervals, etc., and then can import all the
code required to perform work.

Timestamps
----------
Jobs with identical priorities are popped in the order they were inserted. The
caveat is that it's only true to the precision of the timestamps your bindings
provide. For example, if you provide timestamps to the second granularity, then
jobs with the same priority inserted in the same second can be popped in any
order. Timestamps at the thousandths of a second granularity will maintain this
property better. While for most applications it's likely not important, it is
something to be aware of when writing language bindings.

Filesystem Access
-----------------
It's intended to be a common use case that bindings provide a worker script or
binary that runs several worker subprocesses. These should run with their
working directory as a sandbox.

Forking Model
-------------
There are a couple of philosophies regarding how to best fork processes to do
work. Certainly, there should be a parent process that manages child processes,
if for no other reason than to ensure that child workers are well-behaved. But
how exactly the child processes work is less clear. We encourage you to make all
models available in your client:

- __Fork once for each job__ -- This has the added benefit of containing
	potential issues like resource leaks, but it comes at the potentially high
	cost of forking once for each job.
- __Fork long-running processes__ -- Forking long-running processes means that
	you will likely to be able to saturate the CPUs on a machine more easily,
	and reduces the cost per job of forking.
- __Coroutines in long-running processes__ -- Especially for I/O-bound processes
	this is handy, since you can keep the number of processes relatively small
	and still get good I/O parallelism.

Each style of worker should be able to listen for worker-specific `lock_lost`,
`canceled` and `put` events, each of which can signal that a worker has lost
its right to process a job. If that's discovered, a parent process could take
the opportunity to stop the child worker that's currently running that job (if
it exists). While `qless` ensures correct behavior when taking action on jobs
where a lock has been lost, this is an opportunity to gain efficiency.

Queue Popping Order
-------------------
Workers are allowed (and encouraged) to pop off of more than one queue. But
then we get into the problem of what order they should be polled. Workers
should support two modes of popping: ordered and round-robin. Consider queues
`A`, `B`, and `C` with job counts:

	A: 5
	B: 2
	C: 3

In an ordered version, the order in which the queues are specified has
significance in the order in which jobs are popped. For example, if our queued
were ordered `C, B, A` in the worker, we'd pop jobs off:

	C, C, C, B, B, A, A, A, A, A

In the round-robin implementation, a worker pops off a job from each queue as
it progresses through all queues:

	C, B, A, C, B, A, C, A, A, A


Internal Style Guide
====================
These aren't meant to be stringent, but just to keep myself sane so that when
moving between different chunks of code that it's all formatted similarly, and
the same variable names have the same meaning.

1. Parameter sanitization should be performed as early as possible. This
	includes making use of `assert` and `error` based on the number and type
	of arguments.
1. Job ids should be referred to as `jid`, both internally and in the clients.
1. Failure types should be described with `group`. I'm not terribly thrilled
	with the term, but I thought it was better than 'kind.' After spending
	some time with a Thesaurus, I didn't find anything that appealed to me more
1. Job types should be described as `klass` (nod to Resque), because both
	'type' and 'class' are commonly used in languages.
