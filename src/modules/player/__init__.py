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

import json
import logging
from gettext import gettext as _
from os.path import join, isfile, exists
from os import remove as os_remove
from threading import Thread
from time import monotonic

from gi.repository import Adw, GLib, Graphene, Gtk, Pango

from bluemindo.common.activities import ActivityManager
from bluemindo.common.functions import Functions, default_cover, load_texture
from bluemindo.common.history import ListeningHistory
from bluemindo.common.config import ConfigLoader
from bluemindo.media.gstreamer import GStreamer
from bluemindo.media.replaygain import ReplayGain
from bluemindo.modules.player.lyrics import LyricsDownloader, synced_line_at
from bluemindo.modules.player.mpris import MPRIS
from bluemindo.widgets import CoverPicture

log = logging.getLogger(__name__)
activities = ActivityManager.get_default()


class Player:
    def __init__(self, extensionsloader):
        self.extensions = extensionsloader
        self.module = {'name': 'Player'}
        self.config = {}

        self.functions = Functions()
        self.userconf = ConfigLoader()
        self.replaygain = ReplayGain()

        self.lyrics_downloader = LyricsDownloader()
        self.current_song = False
        self.current_album = False
        self.scale_timer_id = None

        # The song heard: current_song is already the next one when the
        # next song is queued (gapless playback)
        self.playing_song = False

        # Listening history: the row of the song heard and the time spent
        # listening to it, pauses excluded
        self.history = ListeningHistory()
        self.history_row = None
        self.history_listened = 0.0
        self.history_saved = 0.0
        self.history_tick = None

        def start_playback(window):
            # Create GStreamer instance
            self.gst = GStreamer()
            self.gst.set_playback(
                self.next_pressed,
                self.on_queued_song_started,
                self.on_abort_playback,
                self.on_playback_error,
                bool(int(self.userconf.config['Player']['replaygain'])))
            self.gst.stop()
            self.queued_songs = []

            self.current_song = False
            self.current_album = False

            self.window = window
            self.btn_playpause = window.play_button

            # Create the player bar
            self.create_player_bar()

            # Remote control by the desktop (MPRIS)
            self.mpris = MPRIS(window.get_application(), self.extensions,
                               self)

        # Acquire the songs tree
        def acquire_tree(st):
            self.songs_tree = st

        self.extensions.connect('OnSongsTreeCreated', acquire_tree)
        self.extensions.connect('OnBluemindoStarted', start_playback)
        self.extensions.connect('OnPlayNewSong', self.on_play_new_song_asked)
        self.extensions.connect('OnPlayNewAlbum', self.on_play_new_album)
        self.extensions.connect('OnAbortPlayback', self.on_abort_playback)
        self.extensions.connect('OnBluemindoQuitted', self.finish_history)

        self.extensions.connect('OnPlayPressed', self.play_pressed)
        self.extensions.connect('OnStopPressed', self.stop_pressed)
        self.extensions.connect('OnNextPressed', self.next_pressed)
        self.extensions.connect('OnPreviousPressed', self.previous_pressed)

    def create_player_bar(self):
        bar = self.window.bottom_bar

        # Cover button, showing the player popover
        self.player_button_img = CoverPicture(paintable=default_cover(),
                                              width_request=40,
                                              height_request=40)
        self.player_button_img.add_css_class('album-cover')

        self.player_event = Gtk.MenuButton(child=self.player_button_img,
                                           tooltip_text=_('Lyrics'))
        self.player_event.add_css_class('flat')
        self.player_event.add_css_class('cover-button')
        self.player_event.set_sensitive(False)
        bar.append(self.player_event)

        # Title and artist
        labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                         valign=Gtk.Align.CENTER, width_request=120)
        self.player_title = Gtk.Label(xalign=0, max_width_chars=28,
                                      ellipsize=Pango.EllipsizeMode.END)
        self.player_title.add_css_class('heading')
        labels.append(self.player_title)
        self.player_artist = Gtk.Label(xalign=0, max_width_chars=28,
                                       ellipsize=Pango.EllipsizeMode.END)
        self.player_artist.add_css_class('dim-label')
        labels.append(self.player_artist)
        bar.append(labels)

        # Position in the song
        self.player_sca = Gtk.Scale(hexpand=True, draw_value=False)
        self.player_sca.connect('change-value', self.on_change_value)
        self.player_sca.set_sensitive(False)
        bar.append(self.player_sca)

        self.player_scalab = Gtk.Label(label='00:00', width_chars=5)
        self.player_scalab.add_css_class('numeric')
        self.player_scalab.add_css_class('dim-label')
        bar.append(self.player_scalab)

        # Create the player popover
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                      margin_top=6, margin_bottom=6, margin_start=6,
                      margin_end=6, width_request=360)

        self.player_img = CoverPicture(width_request=200, height_request=200,
                                       content_fit=Gtk.ContentFit.CONTAIN)
        self.player_img.add_css_class('album-cover')
        box.append(self.player_img)

        self.player_popup_title = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER)
        self.player_popup_title.add_css_class('title-3')
        box.append(self.player_popup_title)
        self.player_popup_album = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER)
        box.append(self.player_popup_album)
        self.player_popup_artist = Gtk.Label(
            wrap=True, justify=Gtk.Justification.CENTER)
        self.player_popup_artist.add_css_class('dim-label')
        self.player_popup_artist_btn = Gtk.Button(
            child=self.player_popup_artist, halign=Gtk.Align.CENTER,
            tooltip_text=_('Show the artist'),
            action_name='win.show-artist')
        # The action takes a string target; give it an initial one to
        # avoid a GTK warning when the popover is realized. The real
        # target is set in show_player().
        self.player_popup_artist_btn.set_action_target_value(
            GLib.Variant('s', ''))
        self.player_popup_artist_btn.add_css_class('flat')
        self.player_popup_artist_btn.connect(
            'clicked', lambda wdg: self.player_pop.popdown())
        box.append(self.player_popup_artist_btn)

        self.lyrics_stack = Gtk.Stack(vexpand=True, height_request=300)
        lyrics_tview = Gtk.TextView(editable=False, cursor_visible=False,
                                    wrap_mode=Gtk.WrapMode.WORD,
                                    left_margin=6, right_margin=6)
        self.lyrics_buffer = lyrics_tview.get_buffer()
        self.lyrics_stack.add_named(Gtk.ScrolledWindow(child=lyrics_tview),
                                    'lyrics')

        # Synced lyrics (karaoke): one row per line, the line sung is
        # highlighted and kept in the middle; a click on a line seeks there
        self.synced_list = Gtk.ListBox(
            selection_mode=Gtk.SelectionMode.NONE)
        self.synced_list.add_css_class('synced-lyrics')
        self.synced_list.update_property([Gtk.AccessibleProperty.LABEL],
                                         [_('Synced lyrics')])
        self.synced_list.connect('row-activated',
                                 self.on_synced_line_activated)
        self.synced_scroll = Gtk.ScrolledWindow(
            child=self.synced_list,
            hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.lyrics_stack.add_named(self.synced_scroll, 'synced')
        self.synced_rows = []
        self.synced_lines = []
        self.synced_song = None
        self.synced_current = -1
        self.synced_needs_scroll = False
        self.synced_animation = None
        self.synced_timer_id = None
        self.lyrics_wait = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                                   spacing=12, valign=Gtk.Align.CENTER)
        self.lyrics_wait.append(Adw.Spinner())
        lyrics_lbl = Gtk.Label(label=_('Looking for lyrics…'))
        lyrics_lbl.add_css_class('dim-label')
        self.lyrics_wait.append(lyrics_lbl)
        self.lyrics_stack.add_named(self.lyrics_wait, 'wait')
        no_lyrics = Gtk.Label(label=_('No lyrics found.'))
        no_lyrics.add_css_class('dim-label')
        self.lyrics_stack.add_named(no_lyrics, 'none')
        self.lyrics_searched = None
        box.append(self.lyrics_stack)

        self.player_pop = Gtk.Popover(child=box)
        self.player_pop.connect('show', self.show_player)
        self.player_pop.connect('closed', self.on_player_closed)
        self.player_event.set_popover(self.player_pop)

        # The now-playing bar is only shown when something is playing.
        bar.set_visible(False)

    def item_in_album(self):
        """Return the position of the current song in the current album."""
        a = -1
        item_in_album = 0
        for sng in self.current_album.tracks:
            a += 1
            if sng.filename == self.current_song.filename:
                item_in_album = a
        return item_in_album

    def previous_pressed(self, wdg=None):
        if self.current_album:
            # We are listening an album: move to previous song
            item_in_album = self.item_in_album()

            if item_in_album > 0:
                self.on_play_new_song(self.current_album.tracks[item_in_album - 1])
            else:
                self.stop_pressed(None)
        else:
            # We were a listening to a single song, try to ask another one
            self.extensions.load_event('AskPreviousSong', self.current_song)

    def stop_pressed(self, wdg=None):
        self.count_listening()

        # Aborting playback (at the end of the song if it is ending)
        if self.gst.stop() == 'DEFERRED':
            return

        self.finish_history()

        # Update global vars
        self.current_song = False
        self.playing_song = False
        self.current_album = False
        self.queued_songs = []

        # Update file
        current_playing = join(self.userconf.datadir, 'current-playing')
        if exists(current_playing):
            os_remove(current_playing)

        # Update user interface
        self.window.bottom_bar.set_visible(False)
        self.btn_playpause.set_icon_name('media-playback-start-symbolic')
        self.btn_playpause.set_tooltip_text(_('Play'))

        self.window.window_title.set_subtitle('')
        self.player_title.set_text('')
        self.player_artist.set_text('')
        self.player_scalab.set_text('00:00')
        self.player_sca.set_value(0)

        self.player_button_img.set_paintable(default_cover())
        self.player_button_img.set_label('')
        self.player_event.set_sensitive(False)
        self.player_sca.set_sensitive(False)

        if self.scale_timer_id is not None:
            GLib.source_remove(self.scale_timer_id)
            self.scale_timer_id = None

        # Notify the extensions (MPRIS in particular) that playback
        # really stopped.
        self.extensions.load_event('OnPlaybackStopped')

    def on_playback_error(self, error, debug=''):
        """Reset the player when GStreamer cannot play a song."""
        log.error('[PLAYER] Playback error: %s %s', error, debug)
        self.stop_pressed(None)
        self.window.show_toast(
            _('Cannot play this song: {0}').format(
                GLib.markup_escape_text(str(error))), timeout=8)

    def play_pressed(self, wdg=None):
        # Get GStreamer status, don't do anything if playser is stopped
        first_state = self.gst.getstatus()
        if first_state == 'STOP':
            return

        # Toggles play/pause
        self.gst.playpause(None)
        new_state = self.gst.getstatus()

        # Update user interface
        if new_state == 'PAUSED':
            self.btn_playpause.set_icon_name('media-playback-start-symbolic')
            self.btn_playpause.set_tooltip_text(_('Play'))
        else:
            self.btn_playpause.set_icon_name('media-playback-pause-symbolic')
            self.btn_playpause.set_tooltip_text(_('Pause'))

    def next_pressed(self, wdg=None):
        if self.current_album:
            # We are listening an album: move to next song
            album_items = len(self.current_album.tracks) - 1
            item_in_album = self.item_in_album()

            if item_in_album < album_items:
                self.on_play_new_song(self.current_album.tracks[item_in_album + 1])
            else:
                self.stop_pressed(None)
        else:
            # We were a listening to a single song, try to ask another one
            self.extensions.load_event('AskNextSong', self.current_song)

    def on_abort_playback(self):
        self.stop_pressed(None)

    def on_play_new_song_asked(self, song):
        # A song from the playlist (its albums included), the search or the
        # drunk mode: the playlist walks the albums by itself.
        if getattr(song, 'rg_mode_guess', None) == 'album':
            self.current_album = False
        self.on_play_new_song(song)

    def on_play_new_song(self, song):
        # The preference can be changed while Bluemindo is running.
        self.gst.set_replaygain(
            bool(int(self.userconf.config['Player']['replaygain'])))

        # Whether the song belongs to the current album is independent
        # from the ReplayGain setting: keep the playback state coherent
        # even when the preference is forced to 'album' or 'track'.
        if (hasattr(song, 'rg_mode_guess') and
                song.rg_mode_guess == 'album'):
            self.current_album = False
            guessed_mode = 'album'
        elif not self.current_album:
            guessed_mode = 'track'
        elif song in self.current_album.tracks:
            guessed_mode = 'album'
        else:
            self.current_album = False
            guessed_mode = 'track'

        # ReplayGain mode: auto uses the guess above, while 'album' and
        # 'track' are explicit choices from the preferences.
        rg_setting = self.userconf.config['Player']['replaygain_mode']
        if rg_setting in ('album', 'track'):
            rg_mode = rg_setting
        else:
            rg_mode = guessed_mode

        # The gain is measured during the scan and stored in the
        # database: the music files are never modified.
        gain_db = self.replaygain.gain_for(
            song.filename, song.artist, song.album, rg_mode)

        # Play the song, right now or after the current one (gapless)
        status = self.gst.playpause(song.filename, gain_db)

        # Update global vars
        self.current_song = song

        if status == 'QUEUED':
            # The user interface is updated when the song starts
            self.queued_songs.append(song)
        else:
            self.queued_songs = []
            self.song_started(song)

    def on_queued_song_started(self, filename):
        if len(self.queued_songs) > 0:
            song = self.queued_songs.pop(0)
            if song.filename == filename:
                self.song_started(song)

    def start_history(self, song):
        """Record a song that starts in the listening history."""
        self.history_listened = 0.0
        self.history_saved = 0.0
        self.history_tick = monotonic()
        try:
            self.history_row = self.history.start(song)
        except Exception:
            # The history must never stop the music
            log.exception('Could not record %s in the history',
                          song.filename)
            self.history_row = None

    def count_listening(self):
        """Add the time heard since the last call to the current song."""
        now = monotonic()
        if (self.history_row is not None and self.history_tick is not None
                and self.gst.getstatus() == 'PLAYING'):
            # A long gap is a suspended computer, not music heard
            self.history_listened += min(now - self.history_tick, 2.0)
        self.history_tick = now

        # Save from time to time, in case Bluemindo does not quit cleanly
        if self.history_listened - self.history_saved >= 15:
            self.save_history()

    def save_history(self):
        if self.history_row is None:
            return
        try:
            self.history.update(self.history_row, self.history_listened)
            self.history_saved = self.history_listened
        except Exception:
            log.exception('Could not update the listening history')

    def finish_history(self):
        """Save the listening time of the song that ends."""
        if self.history_row is None:
            return
        self.count_listening()
        self.save_history()
        self.history_row = None
        self.history_tick = None

    def song_started(self, song):
        # The previous song ends here (gapless playback included)
        self.finish_history()
        self.start_history(song)

        self.playing_song = song

        # Update user interface
        self.window.bottom_bar.set_visible(True)
        self.btn_playpause.set_icon_name('media-playback-pause-symbolic')
        self.btn_playpause.set_tooltip_text(_('Pause'))

        title = song.title
        artist = song.artist
        album = song.album

        self.window.window_title.set_subtitle(title + ' - ' + artist)
        self.player_title.set_text(title)
        self.player_artist.set_text(artist)

        bdir = join(self.userconf.datadir, 'modules', 'player', 'covers')
        cover = join(bdir, self.functions.get_hash(album, artist))
        texture = load_texture(cover, 200, 200) if isfile(cover) else None

        self.player_button_img.set_paintable(texture or default_cover())
        self.player_img.set_paintable(texture or default_cover())
        self.player_button_img.set_label(title)
        self.player_img.set_label(title + ' — ' + artist)
        self.player_event.set_sensitive(True)

        # Update file: a JSON document, so that titles containing " - "
        # are not ambiguous when --current reads them back.
        current_playing = join(self.userconf.datadir, 'current-playing')
        with open(current_playing, 'w', encoding='utf-8') as file_:
            json.dump({'title': title, 'artist': artist, 'album': album},
                      file_)

        # Create the scale
        self.player_sca.set_sensitive(True)
        self.player_sca.set_range(0, float(song.length))
        if self.scale_timer_id is None:
            self.scale_timer_id = GLib.timeout_add(500, self.scale_timer)

        # Download lyrics
        self.lyrics_searched = None

        lyrics_activity = activities.start(
            _('Looking for lyrics'), detail=title + ' — ' + artist)

        def download_lyrics():
            try:
                self.lyrics_downloader.get_lyrics(
                    title, artist, album=album, duration=song.length)
                self.lyrics_searched = song.filename
                GLib.idle_add(self.update_lyrics)
            except Exception:
                # A lyrics provider must never crash its thread and leave a
                # traceback in the console; the player keeps working.
                log.exception('Could not download lyrics for %s',
                              song.filename)
                self.lyrics_searched = song.filename
                GLib.idle_add(self.update_lyrics)
            finally:
                activities.finish(lyrics_activity)

        thread = Thread(group=None, target=download_lyrics, name='lyrics',
                        daemon=True)
        thread.start()

        # Keep the player popover up to date
        if self.player_pop.get_visible():
            self.show_player(self.player_pop)

        # Send notification to extensions about this new song
        self.extensions.load_event('HasStartedSong', song)

    def on_play_new_album(self, album):
        self.current_album = album
        self.on_play_new_song(album.tracks[0])

    def show_player(self, popover):
        # Show the lyrics
        title = self.playing_song.title
        artist = self.playing_song.artist
        album = self.playing_song.album

        self.player_popup_title.set_text(title)
        self.player_popup_album.set_markup(
            '<i>' + GLib.markup_escape_text(album) + '</i>')
        self.player_popup_artist.set_text(artist)
        self.player_popup_artist_btn.set_action_target_value(
            GLib.Variant('s', artist))

        self.update_lyrics()

        # Follow the song in the synced lyrics while the popover is open
        self.synced_needs_scroll = True
        if self.synced_timer_id is None:
            self.synced_timer_id = GLib.timeout_add(100, self.synced_timer)

    def on_player_closed(self, popover):
        if self.synced_timer_id is not None:
            GLib.source_remove(self.synced_timer_id)
            self.synced_timer_id = None

    def update_lyrics(self):
        if not self.playing_song:
            return False

        title = self.playing_song.title
        artist = self.playing_song.artist
        lyrics = self.lyrics_downloader.get_lyrics(title, artist, True)
        synced = None
        if lyrics is not None:
            synced = self.lyrics_downloader.get_synced_lyrics(title, artist)

        # Show only the widgets needed
        if synced:
            if self.synced_song != self.playing_song.filename:
                self.set_synced_lyrics(synced)
                self.synced_song = self.playing_song.filename
            self.lyrics_stack.set_visible_child_name('synced')
            self.lyrics_buffer.set_text(lyrics)
        elif lyrics is not None:
            self.lyrics_stack.set_visible_child_name('lyrics')
            self.lyrics_buffer.set_text(lyrics)
        elif self.lyrics_searched == self.playing_song.filename:
            self.lyrics_stack.set_visible_child_name('none')
            self.lyrics_buffer.set_text('')
        else:
            self.lyrics_stack.set_visible_child_name('wait')
            self.lyrics_buffer.set_text('')

        return False

    def set_synced_lyrics(self, lines):
        """Fill the synced lyrics view with (seconds, text) lines."""
        self.synced_list.remove_all()
        self.synced_rows = []
        self.synced_lines = lines
        self.synced_current = -1
        self.synced_needs_scroll = True

        for time, text in lines:
            # An empty line is an instrumental break
            label = Gtk.Label(label=text or '♪', wrap=True,
                              wrap_mode=Pango.WrapMode.WORD_CHAR,
                              justify=Gtk.Justification.CENTER,
                              xalign=0.5)
            row = Gtk.ListBoxRow(
                child=label,
                tooltip_text=self.functions.human_length(int(time)))
            row.lyrics_time = time
            self.synced_list.append(row)
            self.synced_rows.append(row)

    def synced_timer(self):
        if (self.playing_song and
                self.lyrics_stack.get_visible_child_name() == 'synced'):
            position = self.gst.getposition() / 1000000000
            self.update_synced_line(position)
        return True

    def update_synced_line(self, position):
        """Highlight the line sung at a position (seconds)."""
        index = synced_line_at(self.synced_lines, position)

        if index != self.synced_current:
            if 0 <= self.synced_current < len(self.synced_rows):
                self.synced_rows[self.synced_current].remove_css_class(
                    'current')
            self.synced_current = index
            if index >= 0:
                self.synced_rows[index].add_css_class('current')
            self.scroll_to_synced_line(animate=True)
        elif self.synced_needs_scroll:
            # The popover was just opened: jump to the line sung
            self.scroll_to_synced_line(animate=False)

    def scroll_to_synced_line(self, animate):
        """Keep the line sung in the middle of the lyrics."""
        if not self.synced_rows:
            return
        row = self.synced_rows[max(self.synced_current, 0)]
        success, point = row.compute_point(self.synced_list,
                                           Graphene.Point())
        height = row.get_height()
        if not success or height <= 0:
            # Not allocated yet: try again on the next tick
            self.synced_needs_scroll = True
            return
        self.synced_needs_scroll = False

        adjustment = self.synced_scroll.get_vadjustment()
        page = adjustment.get_page_size()
        target = point.y + height / 2 - page / 2
        target = max(adjustment.get_lower(),
                     min(target, adjustment.get_upper() - page))

        if self.synced_animation is not None:
            self.synced_animation.skip()
            self.synced_animation = None

        if not animate:
            adjustment.set_value(target)
            return

        # Adwaita disables the animation when the user asked for less
        # motion
        self.synced_animation = Adw.TimedAnimation(
            widget=self.synced_scroll,
            value_from=adjustment.get_value(), value_to=target,
            duration=300,
            target=Adw.PropertyAnimationTarget.new(adjustment, 'value'))
        self.synced_animation.play()

    def on_synced_line_activated(self, listbox, row):
        """Seek to the line clicked in the synced lyrics."""
        if not self.playing_song:
            return
        seconds = row.lyrics_time
        self.gst.seek(seconds)
        self.player_sca.set_value(int(seconds))
        self.player_scalab.set_text(self.functions.human_length(
            int(seconds)))
        self.update_synced_line(seconds)

    def scale_timer(self):
        self.count_listening()
        position = int(self.gst.getposition() / 1000000000)
        self.player_scalab.set_text(self.functions.human_length(position))
        self.player_sca.set_value(position)
        return True

    def on_change_value(self, widget, scroll, value):
        seconds = int(value)
        self.gst.seek(seconds)
        return False
