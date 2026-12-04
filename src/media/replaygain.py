# Bluemindo: Ergonomic and modern music player designed for audiophiles.
# Copyright (C) 2007-2026  Erwan Briand

# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation version 3 of the License.

# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.

# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

from re import compile as re_compile
from os.path import join
from glob import glob, escape as glob_escape
from os import walk
from subprocess import run
from mutagen import File as mutagen_file
from shutil import which as shutil_which

class ReplayGain(object):

    def check_albums_needing_process(self, folder):
        fileregxp = re_compile(r'.+\.(flac|ogg|oga|mp3)$')

        process_albums = list()
        albums_format = {}
        for (dir_, rep, files) in walk(folder):
            for file_ in files:
                if fileregxp.match(file_):
                    mutagen_info = mutagen_file(join(dir_, file_))
                    has_gain = False

                    try:
                        mutagen_info.info.track_gain
                        has_gain = True
                    except AttributeError:
                        pass

                    try:
                        mutagen_info['REPLAYGAIN_TRACK_GAIN'][0]
                        has_gain = True
                    except KeyError:
                        pass

                    try:
                        if len(mutagen_info.tags.getall('PRIV:PeakValue')) > 0:
                            has_gain = True
                    except AttributeError:
                        pass

                    if not has_gain:
                        process_albums.append(dir_)
                        albums_format[dir_] = file_[-4:]
                        break

        return process_albums, albums_format

    def has_missing_replaygain_utils(self):
        executables = ['metaflac', 'vorbisgain', 'mp3gain']
        missing = False

        for binexec in executables:
            if shutil_which(binexec) is None:
                missing = True

        return missing

    def process_album(self, folder, albums_format):
        extension = albums_format[folder].lstrip('.')
        files = sorted(glob(join(glob_escape(folder), '*.' + extension)))
        if len(files) == 0:
            return

        if extension == 'flac':
            command = ['metaflac', '--add-replay-gain']
        elif extension in ('ogg', 'oga'):
            command = ['vorbisgain', '-a']
        else:
            command = ['mp3gain', '-a']

        run(command + files, cwd=folder, check=False)
