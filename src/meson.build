pkgdatadir = get_option('prefix') / get_option('datadir') / meson.project_name()
moduledir = pkgdatadir / 'maniculos'
gnome = import('gnome')

gnome.compile_resources('maniculos',
  'maniculos.gresource.xml',
  gresource_bundle: true,
  install: true,
  install_dir: pkgdatadir,
)

python = import('python')

conf = configuration_data()
conf.set('PYTHON', python.find_installation('python3').full_path())
conf.set('VERSION', meson.project_version())
conf.set('localedir', get_option('prefix') / get_option('localedir'))
conf.set('pkgdatadir', pkgdatadir)

configure_file(
  input: 'maniculos.in',
  output: 'maniculos',
  configuration: conf,
  install: true,
  install_dir: get_option('bindir'),
  install_mode: 'rwxr-xr-x'
)

maniculos_sources = [
  '__init__.py',
  'main.py',
  'window.py',
  'canvas.py',
  'imageio.py',
  'document.py',
  'annotations.py',
  'redact.py',
  'geometry.py',
]

install_data(maniculos_sources, install_dir: moduledir)
