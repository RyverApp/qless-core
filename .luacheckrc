std = 'lua51'
max_line_length = 120

exclude_files = {
  'qless.lua',
  'qless-lib.lua',
}

globals = {
  'Qless',
  'QlessQueue',
  'QlessWorker',
  'QlessJob',
  'QlessRecurringJob',
  'QlessResource',
  'Set',
  'extend_table',
  'hmset',
}

read_globals = {
  'redis',
  'cjson',
  'KEYS',
  'ARGV',
}

unused_args = false
