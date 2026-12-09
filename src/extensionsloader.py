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

import logging
from importlib import import_module
from importlib.resources import files

log = logging.getLogger(__name__)

class ExtensionsLoader(object):
    def __init__(self):
        # All available signals
        self.signals = {
            ##########
            # GLOBAL #
            ##########

            'OnBluemindoStarted': list(),
            # When Bluemindo is starting.
            # Args: the main window

            'OnSongsTreeCreated': list(),
            # When the songs tree has been created.
            # Args: songs tree

            'OnBluemindoQuitted': list(),
            # When Bluemindo is exiting.

            'OnReplayGainEnabled': list(),
            # When the ReplayGain preference is turned on: measure the
            # library if it was not done yet.

            'OnFilterAlbumView': list(),
            # When a filter is set on the album view.

            ##########
            # PLAYER #
            ##########

            'AskPreviousSong': list(),
            # Sended to know what is the previous song.
            # REQUIRES 'OnPlayNewSong' or 'OnAbortPlayback' signal back!
            # Args: the current Song() object, or False when no song is played

            'AskNextSong': list(),
            # Sended to know what is the next song.
            # REQUIRES 'OnPlayNewSong' or 'OnAbortPlayback' signal back!
            # Args: the current Song() object, or False when no song is played

            'AskShuffleSong': list(),
            # Sended to know a random song.
            # REQUIRES 'OnPlayNewSong' signal back!

            ############
            # PLAYLIST #
            ############

            'OnSongQueued': list(),
            # When a new song is queued to the playlist.
            # Args: a Song() object

            'OnAlbumQueued': list(),
            # When a new album is queued to the playlist.
            # Args: an Album() object

            'SetRepeat': list(),
            # Ask the playlist to enable or disable repeat mode.
            # Args: a boolean

            'OnRepeatChanged': list(),
            # Repeat mode changed.
            # Args: a boolean

            ############
            # PLAYBACK #
            ############

            'HasStartedSong': list(),
            # Send information about the song that is played.
            # Args: a Song() object

            'OnPlayNewSong': list(),
            # Send the song to be played.
            # Args: a Song() object

            'OnPlayNewAlbum': list(),
            # Send the album to be played.
            # Args: an Album() object

            'OnAbortPlayback': list(),
            # Send to abort playback.

            'OnPlaybackStopped': list(),
            # Playback actually stopped (end of album, error, user stop).

            ####################
            # DBUS/API SIGNALS #
            ####################

            'OnPlayPressed': list(),
            # Send to request a play/pause action.

            'OnStopPressed': list(),
            # Send to request a stop button action.

            'OnNextPressed': list(),
            # Send to request a jump to next song.

            'OnPreviousPressed': list(),
            # Send to request a jump to previous song.
        }

        # Starting
        self.modules = []
        self.plugins = []
        self.conflist = {}
        self.is_in_config = False

    def load(self):
        """Load all modules"""
        for module_dir in sorted(files('bluemindo.modules').iterdir(),
                                 key=lambda item: item.name):
            # Get only modules without `.` or `__` as first characters
            name = module_dir.name.lower()
            if (not module_dir.is_dir() or name.startswith('.') or
                name.startswith('__')):
                continue

            try:
                module = import_module('bluemindo.modules.' + name)
                cls = getattr(module, name.capitalize())
                obj = cls(self)
            except Exception:
                log.exception('Module `%s` could not start.', name)
                continue

            self.modules.append(obj.module)

    def connect(self, signal, function):
        """Connect a signal with a module's function"""

        if signal in self.signals:
            self.signals[signal].append(function)
        else:
            log.warning("`%s` doesn't exist.", signal)

    def load_event(self, signal, args=None):
        """Load an event, call related functions"""

        if signal in self.signals:
            dct = self.signals[signal]
            for dct_ in dct:
                if args is not None:
                    dct_(args)
                else:
                    dct_()
        else:
            log.warning("`%s` doesn't exist.", signal)

    def get_extensions(self):
        self.modules.sort(key=lambda module: module['name'])
        return {'modules': self.modules}
