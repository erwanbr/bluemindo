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
import math
from threading import Event

import gi
gi.require_version('Gst', '1.0')

from gi.repository import Gst
from mutagen import File as mutagen_file
from mutagen.apev2 import APEv2, error as APEError

from bluemindo.common.sqlite import SQLite

log = logging.getLogger(__name__)

# Reference loudness used by ReplayGain, in dB
REFERENCE_LEVEL = 89.0

# Maximum time spent on a single file, in seconds
ANALYSIS_TIMEOUT = 120

TRACK_GAIN = 'replaygain-track-gain'
TRACK_PEAK = 'replaygain-track-peak'


def parse_gain(value):
    """Return a ReplayGain value ("-7.50 dB") as a float, or None."""
    if value is None:
        return None

    try:
        text = str(value).replace('−', '-').replace(',', '.')
        return float(text.split()[0])
    except (ValueError, IndexError):
        return None


class ReplayGain:
    """Read, measure and apply ReplayGain without touching the files."""

    def __init__(self):
        Gst.init(None)

    # ------------------------------------------------------------------
    # Tags already written in the files
    # ------------------------------------------------------------------
    def _tag_values(self, filename):
        values = {}

        info = mutagen_file(filename)
        if info is None:
            return values

        tags = info.tags
        if tags is not None:
            try:
                for key in tags.keys():
                    try:
                        value = tags[key]
                    except (KeyError, TypeError, IndexError):
                        continue

                    if isinstance(value, list):
                        value = value[0] if value else ''

                    values[str(key).upper()] = str(value)
            except AttributeError:
                pass

        # mp3gain stores its ReplayGain values in an APEv2 tag
        try:
            for key, value in APEv2(filename).items():
                values[str(key).upper()] = str(value)
        except (APEError, OSError):
            pass

        return values

    @staticmethod
    def _find(values, name):
        for key, value in values.items():
            if key == name or key.endswith(name):
                return value
        return None

    def read_tags(self, filename):
        """Return the gain stored in the file tags, or None."""
        try:
            values = self._tag_values(filename)
        except Exception:
            log.exception('Could not read the tags of %s', filename)
            return None

        gain = parse_gain(self._find(values, 'REPLAYGAIN_TRACK_GAIN'))
        if gain is None:
            return None

        return {
            'gain': gain,
            'peak': parse_gain(self._find(values, 'REPLAYGAIN_TRACK_PEAK')),
        }

    # ------------------------------------------------------------------
    # Measurement with GStreamer
    # ------------------------------------------------------------------
    def analyze(self, filename):
        """Measure the track gain with rganalysis, without writing anything."""
        try:
            pipeline = Gst.parse_launch(
                'filesrc name=source ! decodebin ! audioconvert ! '
                'rganalysis ! fakesink sync=false')
        except Exception:
            return None

        pipeline.get_by_name('source').set_property('location', filename)
        bus = pipeline.get_bus()

        gain = None
        peak = None

        pipeline.set_state(Gst.State.PLAYING)
        try:
            while True:
                message = bus.timed_pop_filtered(
                    ANALYSIS_TIMEOUT * Gst.SECOND,
                    Gst.MessageType.TAG | Gst.MessageType.EOS |
                    Gst.MessageType.ERROR)

                if message is None:
                    break

                if message.type == Gst.MessageType.TAG:
                    tags = message.parse_tag()
                    success, value = tags.get_double(TRACK_GAIN)
                    if success:
                        gain = value
                    success, value = tags.get_double(TRACK_PEAK)
                    if success:
                        peak = value
                elif message.type in (Gst.MessageType.EOS,
                                      Gst.MessageType.ERROR):
                    break
        finally:
            pipeline.set_state(Gst.State.NULL)

        if gain is None:
            return None

        return {'gain': gain, 'peak': peak}

    # ------------------------------------------------------------------
    # Database
    # ------------------------------------------------------------------
    def store(self, filename, gain, peak, source):
        sqlite = SQLite()
        sqlite.execute(
            'insert or replace into replaygain '
            '(filename, gain, peak, source) values (:file, :gain, :peak, '
            ':source)',
            {'file': filename, 'gain': gain, 'peak': peak,
             'source': source})
        sqlite.close()

    def store_album(self, artist, album, gain, peak):
        sqlite = SQLite()
        sqlite.execute(
            'insert or replace into replaygain_album '
            '(artist, album, gain, peak) values (:artist, :album, :gain, '
            ':peak)',
            {'artist': artist, 'album': album, 'gain': gain, 'peak': peak})
        sqlite.close()

    def gain_for(self, filename, artist, album, mode):
        """Return the gain to apply to a song, in dB."""
        sqlite = SQLite()
        track = sqlite.execute(
            'select gain, peak from replaygain where filename=:file',
            {'file': filename}).fetchone()
        album_row = sqlite.execute(
            'select gain, peak from replaygain_album '
            'where artist=:artist and album=:album',
            {'artist': artist, 'album': album}).fetchone()
        sqlite.close()

        gain = peak = None
        if mode == 'album' and album_row is not None:
            gain, peak = album_row
        elif track is not None:
            gain, peak = track
        elif album_row is not None:
            gain, peak = album_row

        if gain is None:
            return 0.0

        return self.peak_limited(gain, peak)

    @staticmethod
    def peak_limited(gain, peak):
        """Limit a positive gain so that the track cannot clip."""
        if gain is None:
            return 0.0

        if peak is not None and peak > 0:
            max_gain = -20.0 * math.log10(peak)
            if gain > max_gain:
                gain = max_gain

        return gain

    @staticmethod
    def album_values(entries):
        """Compute the album gain from (gain, peak, duration) entries."""
        total = sum(duration for _, _, duration in entries
                    if duration and duration > 0)
        if total <= 0:
            return None, None

        energy = 0.0
        peak = None

        for gain, track_peak, duration in entries:
            if gain is None or not duration or duration <= 0:
                continue

            loudness = REFERENCE_LEVEL - gain
            energy += (10.0 ** (loudness / 10.0)) * duration

            if track_peak is not None:
                if peak is None or track_peak > peak:
                    peak = track_peak

        if energy <= 0:
            return None, None

        loudness = 10.0 * math.log10(energy / total)
        return REFERENCE_LEVEL - loudness, peak


class ReplayGainAnalysis:
    """Measure the ReplayGain values of the library, in the background.

    Files that already carry tags are read, the others are decoded with
    rganalysis. Nothing is written in the music folder: the values go to
    the Bluemindo database.
    """

    def __init__(self):
        self.rg = ReplayGain()
        self.stop = Event()

    def _rows(self):
        sqlite = SQLite()
        rows = sqlite.execute(
            'select artist, album, filename, length from songs '
            'order by artist, album').fetchall()
        sqlite.close()
        return rows

    def _stored(self):
        sqlite = SQLite()
        tracks = {}
        for filename, gain, peak in sqlite.execute(
                'select filename, gain, peak from replaygain'):
            tracks[filename] = (gain, peak)

        albums = {(artist, album) for artist, album in sqlite.execute(
            'select artist, album from replaygain_album')}
        sqlite.close()
        return tracks, albums

    def missing_count(self):
        sqlite = SQLite()
        count = sqlite.execute(
            'select count(*) from songs where filename not in '
            '(select filename from replaygain)').fetchone()[0]
        sqlite.close()
        return count

    def run(self, progress=None):
        rows = self._rows()
        stored, albums_done = self._stored()

        groups = {}
        for artist, album, filename, length in rows:
            groups.setdefault((artist, album), []).append((filename, length))

        missing = sum(1 for tracks in groups.values()
                      for filename, _ in tracks if filename not in stored)

        if missing == 0:
            return 0

        if progress is not None:
            progress(0, missing)

        done = 0

        for (artist, album), tracks in groups.items():
            if self.stop.is_set():
                return done

            if ((artist, album) in albums_done and
                    all(filename in stored for filename, _ in tracks)):
                continue

            entries = []

            for filename, length in tracks:
                if filename in stored:
                    gain, peak = stored[filename]
                else:
                    if self.stop.is_set():
                        return done

                    try:
                        values = self.rg.read_tags(filename)
                        source = 'tag'
                        if values is None:
                            values = self.rg.analyze(filename)
                            source = 'analysis'
                    except Exception:
                        log.exception('Could not analyse %s', filename)
                        values = None

                    if values is None:
                        self.rg.store(filename, None, None, 'error')
                        gain = peak = None
                    else:
                        gain, peak = values['gain'], values['peak']
                        self.rg.store(filename, gain, peak, source)

                    stored[filename] = (gain, peak)
                    done += 1

                    if progress is not None:
                        progress(done, missing)

                entries.append((gain, peak, length))

            album_gain, album_peak = self.rg.album_values(entries)
            self.rg.store_album(artist, album, album_gain, album_peak)

        return done
