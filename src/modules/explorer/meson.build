blueprints += custom_target('explorer-blueprints',
  input: files(
    'albumpopover.blp',
    'artistpage.blp',
  ),
  output: [
    'albumpopover.ui',
    'artistpage.ui',
  ],
  command: [blueprint_compiler, 'batch-compile', '@OUTDIR@',
            '@CURRENT_SOURCE_DIR@', '@INPUT@'],
)
