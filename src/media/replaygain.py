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
from subprocess import DEVNULL, run
from mutagen import File as mutagen_file
from mutagen.apev2 import APEv2, error as APEError
from shutil import which as shutil_which

class ReplayGain(object):

    def has_replaygain(self, filename, mutagen_info):
        """Return True if the file already carries a ReplayGain gain.

        Some formats expose the gain on the stream info. For MP3, the
        attribute exists but is None when the file has no tag, so its
        value matters, not only its presence.
        """
        gain = getattr(mutagen_info.info, 'track_gain', None)
        if gain is not None:
            return True

        tags = mutagen_info.tags
        if tags is not None:
            for key in ('REPLAYGAIN_TRACK_GAIN',
                        'TXXX:REPLAYGAIN_TRACK_GAIN'):
                try:
                    if tags[key]:
                        return True
                except (KeyError, TypeError):
                    pass

            try:
                if len(tags.getall('PRIV:PeakValue')) > 0:
                    return True
            except AttributeError:
                pass

        # mp3gain stores its ReplayGain values in an APEv2 tag, which
        # mutagen does not expose through MP3.tags.
        if filename.lower().endswith('.mp3'):
            try:
                return 'REPLAYGAIN_TRACK_GAIN' in APEv2(filename)
            except (APEError, OSError):
                pass

        return False

    def check_albums_needing_process(self, folder):
        fileregxp = re_compile(r'.+\.(flac|ogg|oga|mp3)$')

        process_albums = list()
        albums_format = {}
        for (dir_, rep, files) in walk(folder):
            for file_ in files:
                if fileregxp.match(file_):
                    filename = join(dir_, file_)
                    mutagen_info = mutagen_file(filename)
                    if mutagen_info is None:
                        continue

                    if not self.has_replaygain(filename, mutagen_info):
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
        """Analyze an album and return (success, error message)."""
        extension = albums_format[folder].lstrip('.')
        files = sorted(glob(join(glob_escape(folder), '*.' + extension)))
        if len(files) == 0:
            return True, ''

        if extension == 'flac':
            command = ['metaflac', '--add-replay-gain']
        elif extension in ('ogg', 'oga'):
            command = ['vorbisgain', '-a']
        else:
            # mp3gain changes the audio itself. -k lowers the gain instead
            # of asking about clipping, so the tool never waits for an
            # answer on stdin.
            command = ['mp3gain', '-a', '-k']

        result = run(command + files, cwd=folder, stdin=DEVNULL,
                     capture_output=True, text=True, check=False)

        if result.returncode != 0:
            details = (result.stderr or result.stdout).strip().splitlines()
            if details:
                return False, details[-1]
            return False, 'exit code %d' % result.returncode

        return True, ''
