moduledir = pkgdatadir / 'bluemindo'

blueprints = custom_target('blueprints',
  input: files(
    'window.blp',
    'modules/explorer/albumpopover.blp',
  ),
  output: '.',
  command: [find_program('blueprint-compiler'), 'batch-compile',
            '@OUTPUT@', '@CURRENT_SOURCE_DIR@', '@INPUT@'],
)

gnome.compile_resources('bluemindo',
  'bluemindo.gresource.xml',
  gresource_bundle: true,
  install: true,
  install_dir: pkgdatadir,
  dependencies: blueprints,
)

python_installation = python.find_installation('python3')

conf = configuration_data()
conf.set('PYTHON', python_installation.full_path())
conf.set('VERSION', meson.project_version())
conf.set('APPLICATION_ID', application_id)
conf.set('localedir', get_option('prefix') / get_option('localedir'))
conf.set('pkgdatadir', pkgdatadir)

configure_file(
  input: 'bluemindo.in',
  output: 'bluemindo',
  configuration: conf,
  install: true,
  install_dir: get_option('bindir'),
  install_mode: 'r-xr-xr-x',
)

install_data(
  '__init__.py',
  'main.py',
  'window.py',
  'extensionsloader.py',
  'common/__init__.py',
  'common/config.py',
  'common/functions.py',
  'common/sqlite.py',
  'common/webservices.py',
  'media/__init__.py',
  'media/gstreamer.py',
  'media/replaygain.py',
  'models/__init__.py',
  'models/album.py',
  'models/song.py',
  'modules/__init__.py',
  'modules/explorer/__init__.py',
  'modules/explorer/albumpopover.py',
  'modules/explorer/albumsview.py',
  'modules/explorer/configuration.py',
  'modules/explorer/filter.py',
  'modules/explorer/musicdb.py',
  'modules/explorer/search.py',
  'modules/player/__init__.py',
  'modules/player/lyrics.py',
  'modules/player/mpris.py',
  'modules/playlist/__init__.py',
  'modules/playlist/playlists.py',
  install_dir: moduledir,
  preserve_path: true,
)
