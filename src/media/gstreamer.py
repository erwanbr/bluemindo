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
from threading import Event, Lock

from gi.repository import GLib, Gst as gst

log = logging.getLogger(__name__)

# How long the streaming thread waits for the next song, in seconds
NEXT_SONG_TIMEOUT = 3


class GStreamer(object):
    """Play songs with playbin3, without gap between them.

    When a song is about to end, playbin3 asks for the next one from its
    streaming thread. The next song is then chosen in the main thread
    (by the next_song_callback) and queued: it starts as soon as the
    current one ends. The song_started_callback is called once the queued
    song really starts.
    """

    ref = None
    ref2 = None

    def __new__(cls, *args, **kws):
        # Singleton
        if cls.ref is None:
            cls.ref = object.__new__(cls)
        return cls.ref

    def __init__(self):
        if GStreamer.ref2 is None:
            GStreamer.ref2 = 42
            self.nowplaying = None
            self.status = 'NULL'
            self.player = None

            self.next_song_callback = None
            self.song_started_callback = None
            self.stopped_callback = None

            # Gapless transition between two songs
            self.lock = Lock()
            self.next_song_asked = None
            # Songs queued but not started yet, with their ReplayGain mode.
            # With short songs, the next one can be asked before the
            # previous one has started.
            self.queued = []
            self.asking_next_song = False
            self.stop_at_end = False
            self.replaygain_applied = None

    def set_playback(self, next_song_callback=None,
                     song_started_callback=None, stopped_callback=None,
                     error_callback=None, replaygain=True):
        """Create the pipeline.

        next_song_callback is called in the main thread when the current
        song is about to end: it must play the next song (or stop).
        song_started_callback(song) is called in the main thread when a
        queued song starts. stopped_callback() is called in the main
        thread when the last song ended after a deferred stop.
        error_callback(error, debug) is called in the main thread when a
        playback error occurs. replaygain tells whether the ReplayGain
        filter must be inserted in the pipeline.
        """
        gst.init(None)
        self.next_song_callback = next_song_callback
        self.song_started_callback = song_started_callback
        self.stopped_callback = stopped_callback
        self.error_callback = error_callback
        self.replaygain_enabled = bool(replaygain)

        if self.player is not None:
            self.set_replaygain(self.replaygain_enabled)
            return

        self.player = gst.ElementFactory.make('playbin3', 'bluemindo')
        if self.player is None:
            self.player = gst.ElementFactory.make('playbin', 'bluemindo')

        # Audio only: do not decode videos or subtitles
        flags = self.player.get_property('flags')
        flags &= ~(0x1 | 0x4)  # video, text
        self.player.set_property('flags', flags)

        self.player.connect('about-to-finish', self.on_about_to_finish)

        bus = self.player.get_bus()
        bus.add_signal_watch()
        bus.connect('message', self.on_message)

        # ReplayGain
        if (gst.ElementFactory.find('rgvolume') and
            gst.ElementFactory.find('rglimiter')):
            self.rgvolume = gst.ElementFactory.make('rgvolume')
            self.rgvolume.set_property('album-mode', True)
            self.rgvolume.set_property('pre-amp', 0)
            self.rgvolume.set_property('fallback-gain', 0)

            self.rglimiter = gst.ElementFactory.make('rglimiter')
            self.rglimiter.set_property('enabled', True)

            self.rgfilter = gst.Bin()
            self.rgfilter.add(self.rgvolume)
            self.rgfilter.add(self.rglimiter)
            self.rgvolume.link(self.rglimiter)
            self.rgfilter.add_pad(gst.GhostPad.new(
                'sink', self.rgvolume.get_static_pad('sink')))
            self.rgfilter.add_pad(gst.GhostPad.new(
                'src', self.rglimiter.get_static_pad('src')))

        self.set_replaygain(self.replaygain_enabled)

    def playpause(self, song, rg_mode=None):
        """Toggle play/pause (song is None) or play a song.

        Return 'QUEUED' when the song will start after the current one,
        without gap.
        """
        # We want to pause the current song
        if song is None and self.status == 'PLAYING':
            self.player.set_state(gst.State.PAUSED)
            self.status = 'PAUSED'
            return self.status
        # We want to play the current song
        elif song is None and self.status == 'PAUSED':
            self.player.set_state(gst.State.PLAYING)
            self.status = 'PLAYING'
            return self.status
        # Nothing have been done
        elif song is None and self.status == 'NULL':
            return self.status
        # Huh, we can't do anything
        elif song is None and self.status == 'STOP':
            return 42

        # The current song is ending: queue this one after it
        with self.lock:
            asked = self.next_song_asked
            if asked is not None:
                self.next_song_asked = None
                self.player.set_property('uri', gst.filename_to_uri(song))
                self.queued.append((song, rg_mode))
                asked.set()

        if asked is not None:
            return 'QUEUED'

        # Launch this song now
        if self.nowplaying is not None:
            self.stop(at_end=False)

        self.change_rg_mode(rg_mode)
        self.launch(song)
        return 'PLAYING'

    def release_streaming_thread(self):
        """Let the streaming thread go on without a next song."""
        with self.lock:
            if self.next_song_asked is not None:
                self.next_song_asked.set()
                self.next_song_asked = None

    def stop(self, at_end=True):
        """Stop listening.

        When this is the answer to the next song request, the current song
        is played until its end: return 'DEFERRED' and call the
        stopped_callback at the end.
        """
        self.release_streaming_thread()

        if at_end and self.asking_next_song:
            self.stop_at_end = True
            return 'DEFERRED'

        self.player.set_state(gst.State.NULL)
        self.nowplaying = None
        self.queued = []
        self.stop_at_end = False
        self.status = 'STOP'
        return self.status

    def launch(self, song):
        self.nowplaying = song

        # Launch a song by URI
        self.player.set_property('uri', gst.filename_to_uri(song))

        self.player.set_state(gst.State.PLAYING)
        self.status = 'PLAYING'

    def getnow(self):
        return self.nowplaying

    def getstatus(self):
        return self.status

    def getplayer(self):
        return self.player

    def getposition(self):
        # Return the position in the song
        success, position = self.player.query_position(gst.Format.TIME)
        return position if success else 0

    def seek(self, seconds):
        # Go to a position in the song
        value = int(gst.SECOND * seconds)
        self.player.seek_simple(gst.Format.TIME,
                                gst.SeekFlags.FLUSH | gst.SeekFlags.KEY_UNIT,
                                value)

    def set_replaygain(self, enabled):
        """Insert or remove the ReplayGain filter in the pipeline.

        playbin does not read ReplayGain tags by itself: the rgvolume
        filter is required to apply them. Removing the audio-filter is
        how the 'ReplayGain' preference disables normalization.
        """
        enabled = bool(enabled)
        self.replaygain_enabled = enabled

        # Avoid touching the pipeline (and interrupting a gapless
        # transition) when the preference did not change.
        if self.replaygain_applied is enabled:
            return

        if not hasattr(self, 'rgfilter') or self.player is None:
            return

        self.player.set_property(
            'audio-filter', self.rgfilter if enabled else None)
        self.replaygain_applied = enabled

    def change_rg_mode(self, mode):
        if not hasattr(self, 'rgvolume'):
            # ReplayGain elements are not available
            return

        if mode == 'album':
            self.rgvolume.set_property('album-mode', True)
        elif mode == 'track':
            self.rgvolume.set_property('album-mode', False)

    def on_about_to_finish(self, player):
        # Called from the streaming thread: ask the main thread for the
        # next song and wait for it, so that it is queued in time.
        if self.next_song_callback is None:
            return

        asked = Event()
        with self.lock:
            self.next_song_asked = asked

        GLib.idle_add(self.ask_next_song)

        if not asked.wait(NEXT_SONG_TIMEOUT):
            # Too late: the next song will be launched after this one ends
            with self.lock:
                if self.next_song_asked is asked:
                    self.next_song_asked = None

    def ask_next_song(self):
        if self.next_song_asked is not None:
            self.asking_next_song = True
            try:
                self.next_song_callback()
            finally:
                self.asking_next_song = False
                # The callback did not play anything: let the song end
                self.release_streaming_thread()
        return False

    def on_message(self, bus, message):
        # Handle GStreamer messages
        _type = message.type

        if _type == gst.MessageType.STREAM_START:
            # A queued song starts: this is the gapless transition
            if len(self.queued) > 0:
                self.nowplaying, rg_mode = self.queued.pop(0)
                self.change_rg_mode(rg_mode)
                if self.song_started_callback is not None:
                    self.song_started_callback(self.nowplaying)

        elif _type == gst.MessageType.EOS:
            # Nothing was queued after the last song
            stop_at_end = self.stop_at_end
            self.stop(at_end=False)

            if stop_at_end:
                if self.stopped_callback is not None:
                    self.stopped_callback()
            elif self.next_song_callback is not None:
                # The next song was not chosen in time
                self.next_song_callback()

        elif _type == gst.MessageType.ERROR:
            err, debug = message.parse_error()
            log.error('Playback error: %s %s', err, debug)
            self.stop(at_end=False)

            if self.error_callback is not None:
                self.error_callback(err, debug)
            elif self.stopped_callback is not None:
                self.stopped_callback()
