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

from os.path import join, isfile

from gi.repository import Gio, GLib

from bluemindo.common.config import ConfigLoader
from bluemindo.common.functions import Functions

config = ConfigLoader()
functions = Functions()

OBJECT_PATH = '/org/mpris/MediaPlayer2'
INTERFACE_NAME = 'org.mpris.MediaPlayer2'
INTERFACE_P_NAME = 'org.mpris.MediaPlayer2.Player'

INTROSPECTION = """
<node>
  <interface name="org.mpris.MediaPlayer2">
    <method name="Raise"/>
    <method name="Quit"/>
    <property name="CanQuit" type="b" access="read"/>
    <property name="CanRaise" type="b" access="read"/>
    <property name="HasTrackList" type="b" access="read"/>
    <property name="Identity" type="s" access="read"/>
    <property name="DesktopEntry" type="s" access="read"/>
    <property name="SupportedUriSchemes" type="as" access="read"/>
    <property name="SupportedMimeTypes" type="as" access="read"/>
  </interface>
  <interface name="org.mpris.MediaPlayer2.Player">
    <method name="Next"/>
    <method name="Previous"/>
    <method name="Pause"/>
    <method name="PlayPause"/>
    <method name="Stop"/>
    <method name="Play"/>
    <method name="Seek">
      <arg direction="in" name="Offset" type="x"/>
    </method>
    <method name="SetPosition">
      <arg direction="in" name="TrackId" type="o"/>
      <arg direction="in" name="Position" type="x"/>
    </method>
    <signal name="Seeked">
      <arg name="Position" type="x"/>
    </signal>
    <property name="PlaybackStatus" type="s" access="read"/>
    <property name="LoopStatus" type="s" access="readwrite"/>
    <property name="Rate" type="d" access="read"/>
    <property name="Metadata" type="a{sv}" access="read"/>
    <property name="Volume" type="d" access="readwrite"/>
    <property name="Position" type="x" access="read"/>
    <property name="MinimumRate" type="d" access="read"/>
    <property name="MaximumRate" type="d" access="read"/>
    <property name="CanGoNext" type="b" access="read"/>
    <property name="CanGoPrevious" type="b" access="read"/>
    <property name="CanPlay" type="b" access="read"/>
    <property name="CanPause" type="b" access="read"/>
    <property name="CanSeek" type="b" access="read"/>
    <property name="CanControl" type="b" access="read"/>
  </interface>
</node>
"""


class MPRIS:
    """Let the desktop control Bluemindo (MPRIS 2 D-Bus interface)."""

    def __init__(self, application, extensions, player):
        self.application = application
        self.extensions = extensions
        self.player = player

        self.playing = 'Stopped'
        self.song = None
        self.connection = None

        node_info = Gio.DBusNodeInfo.new_for_xml(INTROSPECTION)
        self.interfaces = {iface.name: iface for iface in node_info.interfaces}

        Gio.bus_own_name(Gio.BusType.SESSION,
                         'org.mpris.MediaPlayer2.Bluemindo',
                         Gio.BusNameOwnerFlags.NONE,
                         self.on_bus_acquired, None, None)

        def update_data(song):
            self.song = song
            self.playing = 'Playing'
            self.launch_dbus_signal(INTERFACE_P_NAME, ['PlaybackStatus',
                                                       'Metadata'])

        def play_pressed():
            status = self.player.gst.getstatus()
            if status == 'PAUSED':
                self.playing = 'Paused'
            elif status == 'PLAYING':
                self.playing = 'Playing'

            self.launch_dbus_signal(INTERFACE_P_NAME, ['PlaybackStatus'])

        self.extensions.connect('HasStartedSong', update_data)
        self.extensions.connect('OnPlayPressed', play_pressed)
        self.extensions.connect('OnPlaybackStopped', self.on_playback_stopped)
        self.extensions.connect('OnRepeatChanged', self.on_repeat_changed)

    def on_playback_stopped(self):
        """Mirror a real stop (end of album, error, user stop)."""
        self.playing = 'Stopped'
        self.song = None

        self.launch_dbus_signal(INTERFACE_P_NAME, ['PlaybackStatus',
                                                   'Metadata'])
    def on_bus_acquired(self, connection, name):
        self.connection = connection
        for iface in self.interfaces.values():
            connection.register_object(OBJECT_PATH, iface,
                                       self.on_method_call,
                                       self.on_get_property,
                                       self.on_set_property)

    # Methods

    def on_method_call(self, connection, sender, path, interface, method,
                       parameters, invocation):
        signals = {'PlayPause': 'OnPlayPressed',
                   'Stop': 'OnStopPressed',
                   'Next': 'OnNextPressed',
                   'Previous': 'OnPreviousPressed'}

        if method == 'Raise':
            GLib.idle_add(self.application.activate)
        elif method == 'Quit':
            GLib.idle_add(self.application.quit_bluemindo)
        elif method in signals:
            GLib.idle_add(self.extensions.load_event, signals[method])
        elif method == 'Play' and self.playing == 'Paused':
            GLib.idle_add(self.extensions.load_event, 'OnPlayPressed')
        elif method == 'Pause' and self.playing == 'Playing':
            GLib.idle_add(self.extensions.load_event, 'OnPlayPressed')
        elif method == 'Seek' and self.song is not None:
            offset = parameters.unpack()[0]
            position = self.get_position() + offset
            self.seek(max(0, position))
        elif method == 'SetPosition' and self.song is not None:
            track_id, position = parameters.unpack()
            # The specification says to ignore the request when the track
            # id is not the track being played.
            if track_id == self.get_track_id():
                self.seek(position)

        invocation.return_value(None)

    def seek(self, position):
        """Seek to a position, in microseconds."""
        self.player.gst.seek(position / 1000000)
        if self.connection is not None:
            self.connection.emit_signal(None, OBJECT_PATH, INTERFACE_P_NAME,
                                        'Seeked',
                                        GLib.Variant('(x)', (int(position),)))

    def get_position(self):
        """Return the position in the current song, in microseconds."""
        if self.song is None:
            return 0
        return self.player.gst.getposition() // 1000

    # Properties

    def get_properties(self, interface):
        if interface == INTERFACE_NAME:
            return {
                'CanQuit': GLib.Variant('b', True),
                'CanRaise': GLib.Variant('b', True),
                'HasTrackList': GLib.Variant('b', False),
                'Identity': GLib.Variant('s', 'Bluemindo'),
                'DesktopEntry': GLib.Variant(
                    's', self.application.get_application_id()),
                'SupportedUriSchemes': GLib.Variant('as', ['file']),
                'SupportedMimeTypes': GLib.Variant(
                    'as', ['audio/flac', 'audio/ogg', 'audio/mpeg']),
            }

        has_song = self.song is not None
        repeat = bool(int(config.config['Playlist']['repeat']))

        return {
            'PlaybackStatus': GLib.Variant('s', self.playing),
            'LoopStatus': GLib.Variant('s',
                                       'Playlist' if repeat else 'None'),
            'Rate': GLib.Variant('d', 1.0),
            'Metadata': GLib.Variant('a{sv}', self.get_metadata()),
            'Volume': GLib.Variant('d', self.get_volume()),
            'Position': GLib.Variant('x', self.get_position()),
            'MinimumRate': GLib.Variant('d', 1.0),
            'MaximumRate': GLib.Variant('d', 1.0),
            'CanGoNext': GLib.Variant('b', has_song),
            'CanGoPrevious': GLib.Variant('b', has_song),
            'CanPlay': GLib.Variant('b', True),
            'CanPause': GLib.Variant('b', True),
            'CanSeek': GLib.Variant('b', has_song),
            'CanControl': GLib.Variant('b', True),
        }

    def get_volume(self):
        """Return the volume of the pipeline, from 0.0 to 1.0."""
        player = self.player.gst.getplayer()
        if player is None:
            return 1.0
        return float(player.get_property('volume'))

    def on_set_property(self, connection, sender, path, interface, prop,
                        value):
        """Handle the writable MPRIS properties."""
        if interface != INTERFACE_P_NAME:
            return False

        if prop == 'Volume':
            player = self.player.gst.getplayer()
            if player is None:
                return False

            volume = max(0.0, min(1.0, float(value.unpack())))
            player.set_property('volume', volume)
            self.launch_dbus_signal(INTERFACE_P_NAME, ['Volume'])
            return True

        if prop == 'LoopStatus':
            status = value.unpack()
            if status not in ('None', 'Playlist'):
                # Bluemindo has no repeat-one mode
                return False

            self.extensions.load_event('SetRepeat', status == 'Playlist')
            return True

        return False

    def on_repeat_changed(self, value):
        if self.connection is not None:
            self.launch_dbus_signal(INTERFACE_P_NAME, ['LoopStatus'])

    def on_get_property(self, connection, sender, path, interface, prop):
        return self.get_properties(interface).get(prop)

    def launch_dbus_signal(self, interface, props):
        if self.connection is None:
            return

        values = self.get_properties(interface)
        changed = {prop: values[prop] for prop in props}

        self.connection.emit_signal(
            None, OBJECT_PATH, 'org.freedesktop.DBus.Properties',
            'PropertiesChanged',
            GLib.Variant('(sa{sv}as)', (interface, changed, [])))

    def get_track_id(self):
        if self.song is None:
            return '/org/mpris/MediaPlayer2/TrackList/NoTrack'

        return ('/fr/erwanbriand/Bluemindo/Track/' +
                functions.get_hash(self.song.filename, 'track'))

    def get_metadata(self):
        if self.song is None:
            return {'mpris:trackid': GLib.Variant(
                'o', '/org/mpris/MediaPlayer2/TrackList/NoTrack')}

        song = self.song
        metadata = {
            'mpris:trackid': GLib.Variant('o', self.get_track_id()),
            'xesam:album': GLib.Variant('s', song.album),
            'xesam:albumArtist': GLib.Variant('as', [song.artist]),
            'xesam:artist': GLib.Variant('as', [song.artist]),
            'xesam:title': GLib.Variant('s', song.title),
            'xesam:url': GLib.Variant(
                's', Gio.File.new_for_path(song.filename).get_uri()),
        }

        if song.length:
            metadata['mpris:length'] = GLib.Variant(
                'x', int(song.length * 1000000))

        try:
            metadata['xesam:trackNumber'] = GLib.Variant(
                'i', int(str(song.track).split('/')[0]))
        except ValueError:
            pass

        if song.genre:
            metadata['xesam:genre'] = GLib.Variant('as', [song.genre])
        if song.comment:
            metadata['xesam:comment'] = GLib.Variant('as', [song.comment])

        cover = join(config.datadir, 'modules', 'player', 'covers',
                     functions.get_hash(song.album, song.artist))
        if isfile(cover):
            metadata['mpris:artUrl'] = GLib.Variant(
                's', Gio.File.new_for_path(cover).get_uri())

        return metadata
