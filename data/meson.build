desktop_file = i18n.merge_file(
  input: configure_file(
    input: application_id + '.desktop.in',
    output: application_id + '.desktop.in',
    configuration: {'APPLICATION_ID': application_id},
  ),
  output: application_id + '.desktop',
  type: 'desktop',
  po_dir: '../po',
  install: true,
  install_dir: get_option('datadir') / 'applications',
)

desktop_utils = find_program('desktop-file-validate', required: false)
if desktop_utils.found()
  test('Validate desktop file', desktop_utils, args: [desktop_file])
endif

metainfo_file = i18n.merge_file(
  input: configure_file(
    input: application_id + '.metainfo.xml.in',
    output: application_id + '.metainfo.xml.in',
    configuration: {'APPLICATION_ID': application_id},
  ),
  output: application_id + '.metainfo.xml',
  po_dir: '../po',
  install: true,
  install_dir: get_option('datadir') / 'metainfo',
)

appstreamcli = find_program('appstreamcli', required: false)
if appstreamcli.found()
  test('Validate metainfo file', appstreamcli,
    args: ['validate', '--no-net', '--explain', metainfo_file])
endif

install_subdir('icons/hicolor', install_dir: get_option('datadir') / 'icons')

install_man('bluemindo.1')
