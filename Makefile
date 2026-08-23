all: qless.lua qless-lib.lua

qless-lib.lua: base.lua set.lua config.lua job.lua queue.lua recurring.lua worker.lua resource.lua
	echo "-- Current SHA: `git rev-parse HEAD`" > qless-lib.lua
	echo "-- This is a generated file" >> qless-lib.lua
	cat base.lua set.lua config.lua job.lua queue.lua recurring.lua worker.lua resource.lua >> qless-lib.lua

qless.lua: qless-lib.lua api.lua
	# Cat these files out, but remove all the comments from the source
	echo "-- Current SHA: `git rev-parse HEAD`" > qless.lua
	echo "-- This is a generated file" >> qless.lua
	cat qless-lib.lua api.lua | \
		grep -Ev '^[[:space:]]*--[^\[]' | \
		grep -Ev '^--$$' >> qless.lua

.PHONY: clean format check test

clean:
	rm -rf qless.lua qless-lib.lua

format:
	stylua .
	ruff format .

check:
	stylua --check .
	ruff format --check .
	luacheck .
	ruff check .
	typos

.venv/bin/activate: requirements.txt
	python3 -m venv .venv
	.venv/bin/pip install -q -r requirements.txt
	touch .venv/bin/activate

test: qless.lua .venv/bin/activate
	.venv/bin/python -m unittest discover -s test -p 'test_*.py' -v
