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
from gettext import gettext as _, ngettext
from random import shuffle
from threading import Thread

from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango

from bluemindo.common.sqlite import SQLite
from bluemindo.common.functions import Functions
from bluemindo.common.activities import ActivityManager
from bluemindo.common.config import ConfigLoader
from bluemindo.common.deezer import Deezer
from bluemindo.modules.explorer.musicdb import MusicDatabase
from bluemindo.modules.playlist.playlists import Playlists

from bluemindo.models.song import Song
from bluemindo.models.album import Album

log = logging.getLogger(__name__)

from random import randrange

PLAYING_MARKER = '◎ '

# Empty entry used to draw a separator between the automatic and the
# user playlists in the chooser. Playlist names can never be empty.
PLAYLIST_SEPARATOR = ''


class PlaylistItem(GObject.Object):
    """A song or an album in the playlist."""

    __gtype_name__ = 'BluemindoPlaylistItem'

    title_markup = GObject.Property(type=str, default='')
    artist_markup = GObject.Property(type=str, default='')

    def __init__(self, icon, title_markup, artist_markup, info, filename,
                 identifier):
        super().__init__()
        self.icon = icon
        self.title_markup = title_markup
        self.artist_markup = artist_markup
        self.info = info
        self.filename = filename
        self.identifier = identifier


class Playlist:
    def __init__(self, extensionsloader):
        self.extensions = extensionsloader
        self.module = {'name': 'Playlist'}

        self.functions = Functions()
        self.userconf = ConfigLoader()
        self.activities = ActivityManager.get_default()

        self.config = {}
        rpt = self.userconf.config['Playlist']['repeat']
        self.config['repeat'] = bool(int(rpt))

        self.deezer = Deezer()
        self.playlists_mgmnt = Playlists()

        self.recent_songs = []
        self.playlist_content = {}
        self.playlist_identifier = 0
        self.playlist_current = None
        self.current_playlist_id = 0
        self.user_playlists = {}
        self.last_user_playlist = None
        self.songs_tree = {}

        self.playlist_length = 0
        self.playlist_info = ''

        self.similar_artists = []
        self.similar_songs = []
        self.is_in_similar_thread = False

        self.extensions.connect('OnBluemindoStarted', self.launch_playlist)
        self.extensions.connect('OnSongsTreeCreated', self.acquire_tree)
        self.extensions.connect('OnSongQueued', self.on_new_song_queued)
        self.extensions.connect('OnAlbumQueued', self.on_new_album_queued)
        self.extensions.connect('AskPreviousSong', self.ask_previous_song)
        self.extensions.connect('AskNextSong', self.ask_next_song)
        self.extensions.connect('HasStartedSong', self.song_started)
        self.extensions.connect('SetRepeat', self.set_repeat)

    # Acquire the songs tree
    def acquire_tree(self, st):
        self.songs_tree = st

    # Create the Playlist view
    def launch_playlist(self, window):
        self.window = window
        view = window.playlist_view

        # The list of songs and albums
        self.liststore = Gio.ListStore(item_type=PlaylistItem)
        self.liststore.connect('items-changed', self.row_modified)
        self.selection = Gtk.SingleSelection(model=self.liststore,
                                             autoselect=False,
                                             can_unselect=True)

        factory = Gtk.SignalListItemFactory()
        factory.connect('setup', self.on_setup_row)
        factory.connect('bind', self.on_bind_row)
        factory.connect('unbind', self.on_unbind_row)

        self.playlist_tree = Gtk.ListView(model=self.selection,
                                          factory=factory)
        self.playlist_tree.add_css_class('navigation-sidebar')
        self.playlist_tree.connect('activate', self.row_activated)

        keys = Gtk.EventControllerKey()
        keys.connect('key-pressed', self.key_pressed)
        self.playlist_tree.add_controller(keys)

        empty = Adw.StatusPage(icon_name='view-list-symbolic',
                               title=_('Empty playlist'),
                               description=_('Add songs and albums to listen '
                                             'to them in order.'))
        empty.add_css_class('compact')

        self.playlist_stack = Gtk.Stack()
        self.playlist_stack.add_named(empty, 'empty')
        self.playlist_stack.add_named(
            Gtk.ScrolledWindow(child=self.playlist_tree,
                               hscrollbar_policy=Gtk.PolicyType.NEVER),
            'playlist')
        view.set_content(self.playlist_stack)

        # Choose the playlist to show
        self.combolist = []
        self.combo_names = Gtk.StringList()
        self.combo_factory = Gtk.SignalListItemFactory()
        self.combo_factory.connect('setup', self.on_combo_item_setup)
        self.combo_factory.connect('bind', self.on_combo_item_bind)
        self.combo_factory.connect('unbind', self.on_combo_item_unbind)
        self.combobox = Gtk.DropDown(model=self.combo_names,
                                     list_factory=self.combo_factory,
                                     tooltip_text=_('Playlists'))
        self.combobox.add_css_class('flat')
        window.playlist_header.set_title_widget(self.combobox)
        window.playlist_header.set_show_title(True)

        self.combolist_append(0, _('Current'))
        self.combolist_append(1, _('Top 50 songs'))
        self.combolist_append(2, _('Top 10 albums'))

        playlists = self.playlists_mgmnt.get_playlists()

        if len(playlists) > 0:
            self.add_playlist_separator()
            item_id = 3

            playlists.sort(key=str.lower)
            for item in playlists:
                item_id += 1
                self.combolist_append(item_id, item)
                self.user_playlists[item_id] = item
                self.last_user_playlist = item_id

        self.combobox.set_selected(0)
        self.combobox.connect('notify::selected', self.on_combo_changed)

        # Shuffle and repeat
        self.shuffle_btn = Gtk.Button(icon_name='media-playlist-shuffle-symbolic',
                                      tooltip_text=_('Shuffle the playlist'))
        self.shuffle_btn.connect('clicked', self.shuffle_playlist)
        window.playlist_header.pack_end(self.shuffle_btn)

        self.repeat_btn = Gtk.ToggleButton(
            icon_name='media-playlist-repeat-symbolic',
            tooltip_text=_('Repeat the playlist'))
        if self.config['repeat']:
            self.repeat_btn.set_active(True)
        self.repeat_btn.connect('toggled', self.toggle, 'repeat')
        window.playlist_header.pack_end(self.repeat_btn)

        # Bottom bar: information, save and delete buttons
        bottom = Gtk.Box(spacing=6, margin_start=12, margin_end=6,
                         margin_top=6, margin_bottom=6)

        self.playlist_label = Gtk.Label(xalign=0, hexpand=True,
                                        ellipsize=Pango.EllipsizeMode.END)
        self.playlist_label.add_css_class('dim-label')
        bottom.append(self.playlist_label)

        # Save the playlist
        self.save_entry = Gtk.Entry(placeholder_text=_('Playlist name'))
        self.save_entry.connect('activate', self.save_playlist_button)
        self.save_btn = Gtk.Button(label=_('Save'))
        self.save_btn.add_css_class('suggested-action')
        self.save_btn.connect('clicked', self.save_playlist_button)
        save_box = Gtk.Box(spacing=6)
        save_box.append(self.save_entry)
        save_box.append(self.save_btn)
        self.save_pop = Gtk.Popover(child=save_box)

        self.tool_save = Gtk.MenuButton(icon_name='document-save-symbolic',
                                        tooltip_text=_('Save the playlist'),
                                        popover=self.save_pop)
        self.tool_save.add_css_class('flat')
        self.save_pop.connect('show', self.save_playlist)
        bottom.append(self.tool_save)

        # Clean the playlist, and maybe remove it
        lbl = Gtk.Label(label=_('Do you also want to remove the playlist?'))
        btn = Gtk.Button(label=_('Delete'))
        btn.add_css_class('destructive-action')
        btn.connect('clicked', self.delete_playlist)
        del_box = Gtk.Box(spacing=12)
        del_box.append(lbl)
        del_box.append(btn)
        self.clean_pop = Gtk.Popover(child=del_box)

        self.clean_btn = Gtk.Button(icon_name='edit-clear-all-symbolic',
                                    tooltip_text=_('Clear the playlist'))
        self.clean_btn.add_css_class('flat')
        self.clean_btn.connect('clicked', self.clean_wdg)
        self.clean_pop.set_parent(self.clean_btn)
        bottom.append(self.clean_btn)

        # Import a m3u/m3u8 playlist
        self.import_btn = Gtk.Button(icon_name='document-open-symbolic',
                                     tooltip_text=_('Import a playlist'))
        self.import_btn.add_css_class('flat')
        self.import_btn.connect('clicked', self.choose_playlist_to_import)
        bottom.append(self.import_btn)

        view.add_bottom_bar(bottom)

        self.clean_btn.set_sensitive(False)
        self.tool_save.set_sensitive(False)
        self.row_modified()

    def combolist_append(self, item_id, name):
        self.combolist.append(item_id)
        self.combo_names.append(name)

    def add_playlist_separator(self):
        """Insert the separator between automatic and user playlists."""
        self.combolist.insert(3, None)
        self.combo_names.splice(3, 0, [PLAYLIST_SEPARATOR])

    def remove_playlist_separator(self):
        if None not in self.combolist:
            return

        position = self.combolist.index(None)
        del self.combolist[position]
        self.combo_names.remove(position)

    def add_user_playlist(self, name):
        """Add a playlist to the chooser, in alphabetical order."""
        if self.last_user_playlist is None:
            self.last_user_playlist = 3

        self.last_user_playlist += 1
        item_id = self.last_user_playlist

        # The three generated playlists stay on top, then the separator.
        # User playlists are inserted at their place so the chooser
        # stays sorted when one is saved or imported while Bluemindo is
        # running.
        # Inserting an item before the selected one changes the selected
        # index: keep the current playlist selected and do not reload it.
        self.combobox.handler_block_by_func(self.on_combo_changed)
        try:
            if None not in self.combolist:
                self.add_playlist_separator()

            position = self.combolist.index(None) + 1
            while (position < len(self.combolist) and
                   self.combo_names.get_string(position).lower() <
                   name.lower()):
                position += 1

            self.combolist.insert(position, item_id)
            self.combo_names.splice(position, 0, [name])
            if self.current_playlist_id in self.combolist:
                self.combobox.set_selected(
                    self.combolist.index(self.current_playlist_id))
        finally:
            self.combobox.handler_unblock_by_func(self.on_combo_changed)

        self.user_playlists[item_id] = name
        return item_id

    def on_combo_item_setup(self, factory, list_item):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)

        content = Gtk.Box(spacing=6)
        label = Gtk.Label(xalign=0, hexpand=True)
        label.set_margin_start(12)
        label.set_margin_top(6)
        label.set_margin_bottom(6)
        content.append(label)

        # Keep the space for the check mark even when it is hidden, so
        # the playlist names stay aligned.
        check = Gtk.Image(icon_name='object-select-symbolic')
        check.set_margin_end(12)
        check.set_opacity(0)
        content.append(check)

        box.append(content)

        separator = Gtk.Separator()
        separator.add_css_class('playlist-separator')
        box.append(separator)

        list_item.set_child(box)

    def on_combo_item_bind(self, factory, list_item):
        content, separator = list(list_item.get_child())
        label, check = list(content)
        text = list_item.get_item().get_string()

        if hasattr(list_item, 'combo_selected_handler'):
            list_item.disconnect(list_item.combo_selected_handler)
            del list_item.combo_selected_handler

        if text == PLAYLIST_SEPARATOR:
            content.set_visible(False)
            separator.set_visible(True)
            list_item.set_selectable(False)
            list_item.set_focusable(False)
            list_item.set_activatable(False)
        else:
            content.set_visible(True)
            separator.set_visible(False)
            label.set_text(text)
            check.set_opacity(1 if list_item.get_selected() else 0)
            list_item.set_selectable(True)
            list_item.set_focusable(True)
            list_item.set_activatable(True)
            list_item.combo_selected_handler = list_item.connect(
                'notify::selected', self.on_combo_item_selected, check)

    def on_combo_item_unbind(self, factory, list_item):
        if hasattr(list_item, 'combo_selected_handler'):
            list_item.disconnect(list_item.combo_selected_handler)
            del list_item.combo_selected_handler

    @staticmethod
    def on_combo_item_selected(list_item, param, check):
        check.set_opacity(1 if list_item.get_selected() else 0)

    def on_setup_row(self, factory, list_item):
        box = Gtk.Box(spacing=8)
        box.add_css_class('playlist-row')
        icon = Gtk.Image(valign=Gtk.Align.CENTER)
        box.append(icon)

        # Two single-line labels: a long title or artist is ellipsized
        # according to the width of the sidebar instead of wrapping and
        # changing the height of the row.
        text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2,
                           hexpand=True)
        title = Gtk.Label(xalign=0, hexpand=True, use_markup=True,
                          ellipsize=Pango.EllipsizeMode.END,
                          single_line_mode=True)
        text_box.append(title)

        artist = Gtk.Label(xalign=0, hexpand=True, use_markup=True,
                           ellipsize=Pango.EllipsizeMode.END,
                           single_line_mode=True)
        text_box.append(artist)
        box.append(text_box)

        info = Gtk.Label(use_markup=True, valign=Gtk.Align.CENTER)
        info.add_css_class('dim-label')
        info.add_css_class('caption')
        box.append(info)

        # Drag and drop to reorder the playlist
        drag = Gtk.DragSource(actions=Gdk.DragAction.MOVE)
        drag.connect('prepare', self.on_drag_prepare, list_item)
        box.add_controller(drag)

        drop = Gtk.DropTarget.new(GObject.TYPE_INT, Gdk.DragAction.MOVE)
        drop.connect('drop', self.on_drop, list_item)
        box.add_controller(drop)

        list_item.set_child(box)

    def on_bind_row(self, factory, list_item):
        item = list_item.get_item()
        icon, text_box, info = list(list_item.get_child())
        title, artist = list(text_box)

        icon.set_from_icon_name(item.icon)
        info.set_markup(item.info)
        list_item.title_binding = item.bind_property(
            'title_markup', title, 'label', GObject.BindingFlags.SYNC_CREATE)
        list_item.artist_binding = item.bind_property(
            'artist_markup', artist, 'label', GObject.BindingFlags.SYNC_CREATE)

    def on_unbind_row(self, factory, list_item):
        list_item.title_binding.unbind()
        list_item.artist_binding.unbind()

    def on_drag_prepare(self, source, x, y, list_item):
        return Gdk.ContentProvider.new_for_value(list_item.get_position())

    def on_drop(self, target, value, x, y, list_item):
        origin = value
        total = self.liststore.get_n_items()
        destination = list_item.get_position()

        # The model can have changed while the drag was in progress: do
        # not trust either position blindly, otherwise GListStore.insert()
        # fails its assertion and the dragged item is lost.
        if (not isinstance(origin, int) or
                not isinstance(destination, int) or
                origin < 0 or destination < 0 or
                origin >= total or destination >= total or
                origin == destination):
            return False

        # The item is removed before being inserted again: when it comes
        # from above the drop target, the target has moved one row up.
        if origin < destination:
            destination -= 1

        item = self.liststore.get_item(origin)
        self.liststore.remove(origin)
        self.liststore.insert(destination, item)
        return True

    def toggle(self, widget, action):
        if action == 'repeat':
            self.config['repeat'] = widget.get_active()
            self.userconf.update_key('Playlist', 'repeat',
                                     str(int(self.config['repeat'])))
            self.extensions.load_event('OnRepeatChanged',
                                       self.config['repeat'])

    def set_repeat(self, value):
        """Enable or disable repeat mode, from MPRIS for instance."""
        value = bool(value)

        if hasattr(self, 'repeat_btn'):
            # The button updates the configuration and notifies through
            # its `toggled` handler.
            self.repeat_btn.set_active(value)
        elif value != self.config['repeat']:
            self.config['repeat'] = value
            self.userconf.update_key('Playlist', 'repeat', str(int(value)))
            self.extensions.load_event('OnRepeatChanged', value)

    def shuffle_playlist(self, wdg):
        items = list(self.liststore)
        shuffle(items)
        self.liststore.splice(0, len(items), items)

    def clean_wdg(self, widget):
        # Clean playlist
        self.clean()

        # Show popover
        if self.current_playlist_id > 3:
            self.clean_btn.set_sensitive(True)
            self.clean_pop.popup()

    def on_combo_changed(self, widget, param):
        position = widget.get_selected()

        if position == Gtk.INVALID_LIST_POSITION or position < 0:
            return

        item_id = self.combolist[position]

        # The separator is not a playlist: it must never replace the
        # current queue, even if it is reached with the keyboard.
        if item_id is None:
            target = self.current_playlist_id
            if target not in self.combolist:
                target = 0

            self.combobox.handler_block_by_func(self.on_combo_changed)
            try:
                self.combobox.set_selected(self.combolist.index(target))
            finally:
                self.combobox.handler_unblock_by_func(self.on_combo_changed)
            return

        # First, clean the playlist
        self.clean(None)

        # Second, populate the playlist
        if item_id > 0:
            self.populate(item_id)

        # Then, update playlist identifier
        self.current_playlist_id = item_id

        # Show delete/remove button if the playlist is from the user
        if item_id > 3:
            self.clean_btn.set_sensitive(True)
        else:
            self.clean_btn.set_sensitive(len(self.liststore) > 0)

    def row_modified(self, *args):
        total = len(self.liststore)

        length = 0
        for item in self.liststore:
            if item.identifier in self.playlist_content:
                element = self.playlist_content[item.identifier]

                try:
                    length += element.length
                except AttributeError:
                    for sng in element.tracks:
                        length += sng.length

        self.playlist_length = length
        time = self.functions.human_length(length, True).strip()

        if total > 0:
            self.playlist_info = (ngettext('%d item', '%d items', total) %
                                  total + ' · ' + time)
            self.playlist_stack.set_visible_child_name('playlist')
        else:
            self.playlist_info = ''
            self.playlist_stack.set_visible_child_name('empty')

        self.playlist_label.set_text(self.playlist_info)

    def row_activated(self, widget, position):
        item = self.liststore.get_item(position)

        # Get the founded element.
        item_identifier = item.identifier
        current_item = self.playlist_content[item_identifier]

        # The element is a song.
        if current_item.kind == 'song':
            self.playlist_current = [item, item_identifier, None]
            self.extensions.load_event('OnPlayNewSong', current_item)
        # The element is an album.
        else:
            self.extensions.load_event('OnAbortPlayback')
            sng = current_item.tracks[0]
            sng.rg_mode_guess = 'album'
            self.playlist_current = [item, item_identifier, 0]
            self.extensions.load_event('OnPlayNewSong', sng)

    def key_pressed(self, controller, keyval, keycode, state):
        if keyval in (Gdk.KEY_Delete, Gdk.KEY_KP_Delete, Gdk.KEY_BackSpace):
            # Delete an item from the playlist
            position = self.selection.get_selected()
            if position == Gtk.INVALID_LIST_POSITION:
                return False

            item = self.liststore.get_item(position)

            # Are we removing the currently playing item?
            if (self.playlist_current is not None and
                self.playlist_current[0] is item):
                self.playlist_current = None

            # Removal
            del self.playlist_content[item.identifier]
            self.liststore.remove(position)
            return True

        return False

    def clean(self, data=None):
        self.playlist_content = {}
        self.playlist_identifier = 0
        self.playlist_current = None
        self.liststore.remove_all()

        # Update GUI
        self.clean_btn.set_sensitive(False)
        self.tool_save.set_sensitive(False)

    def populate(self, playlist_id):
        if playlist_id in (1, 2):
            # Automatic playlists based on listening stats
            if playlist_id == 1:
                tb = 'stats_songs'
                lm = 50
            elif playlist_id == 2:
                tb = 'stats_albums'
                lm = 10

            result = []
            txt = ('select * from %s order by tracks desc limit %u' % (tb, lm))

            sql = SQLite()
            cur = sql.execute(txt)
            for sg in cur:
                result.append(sg)
            sql.close()

            for item in result:
                if playlist_id == 1:
                    sng = Song(filename=item[0])
                    if hasattr(sng, 'title'):
                        self.on_new_song_queued(sng)
                elif playlist_id == 2:
                    album_name = item[0]
                    album_artist = item[1]
                    if (album_artist in self.songs_tree and
                        album_name in self.songs_tree[album_artist]):
                        self.on_new_album_queued(Album(album_artist,
                                                       album_name,
                                                       self.songs_tree))
        elif playlist_id > 3:
            # User-created playlists
            user_plist = self.user_playlists[playlist_id]
            plist = self.playlists_mgmnt.load_playlist(user_plist)

            for item in plist:
                sng = Song(filename=item)
                if hasattr(sng, 'title'):
                    self.on_new_song_queued(sng)

    def delete_playlist(self, widget):
        self.clean_pop.popdown()

        if self.current_playlist_id > 3:
            user_plist = self.user_playlists[self.current_playlist_id]
            self.playlists_mgmnt.delete_playlist(user_plist)

            # Delete the playlist from the list
            del self.user_playlists[self.current_playlist_id]

            # Do not reload another playlist while the chooser changes
            self.combobox.handler_block_by_func(self.on_combo_changed)
            try:
                cblid = self.combolist.index(self.current_playlist_id)
                del self.combolist[cblid]
                self.combo_names.remove(cblid)

                if not self.user_playlists:
                    self.remove_playlist_separator()
            finally:
                self.combobox.handler_unblock_by_func(self.on_combo_changed)

            # Move back to "Current" playlist
            self.combobox.set_selected(0)
            if self.current_playlist_id != 0:
                # The chooser may already show Current without emitting
                # a change: reload it explicitly.
                self.on_combo_changed(self.combobox, None)

    def save_playlist_button(self, widget):
        user_entry = self.save_entry.get_text().strip()
        user_entry = user_entry.replace('\\', '-')
        user_entry = user_entry.replace('/', '-')
        user_entry = user_entry.replace('*', '-')
        user_entry = user_entry.replace('|', '-')

        if len(user_entry) > 0 and not user_entry.startswith('.'):
            rtn_value = self.playlists_mgmnt.create_new_playlist(user_entry)

            if rtn_value:
                self.save_pop.popdown()

                # Add playlist to GUI
                item_id = self.add_user_playlist(user_entry)

                # Write the playlist
                self.write_playlist(user_entry)

                # Select the new playlist, without reloading it
                self.current_playlist_id = item_id
                self.combobox.handler_block_by_func(self.on_combo_changed)
                self.combobox.set_selected(self.combolist.index(item_id))
                self.combobox.handler_unblock_by_func(self.on_combo_changed)
                self.clean_btn.set_sensitive(True)

    def save_playlist(self, popover):
        if self.current_playlist_id < 3:
            # Create a new playlist
            self.save_entry.set_text('')
            GLib.idle_add(self.save_entry.grab_focus)
        elif self.current_playlist_id > 3:
            # Update an existing playlist
            user_plist = self.user_playlists[self.current_playlist_id]
            self.write_playlist(user_plist)
            GLib.idle_add(self.save_pop.popdown)
            self.window.show_toast(_('Playlist saved.'))

    def write_playlist(self, user_plist):
        plist_content = []
        for item in self.liststore:
            plist_content.append(self.playlist_content[item.identifier])

        self.playlists_mgmnt.write_playlist(user_plist, plist_content)

    def choose_playlist_to_import(self, widget):
        """Ask the user for m3u/m3u8 files to import."""
        playlist_filter = Gtk.FileFilter(name=_('M3U playlists'))
        playlist_filter.add_suffix('m3u')
        playlist_filter.add_suffix('m3u8')

        dialog = Gtk.FileDialog(title=_('Import a playlist'),
                                accept_label=_('Import'),
                                default_filter=playlist_filter)
        dialog.open_multiple(self.window, None, self.on_playlist_import)

    def can_open_imported_playlist(self):
        """Whether the current queue can be replaced by an import.

        The "Current" queue is the only one that is not stored: keep it
        when it has items. The other playlists can be loaded again."""
        return (len(self.liststore) == 0 or
                self.current_playlist_id != 0)

    def on_playlist_import(self, dialog, result):
        try:
            files = dialog.open_multiple_finish(result)
        except GLib.Error:
            # Dialog cancelled
            return

        if files.get_n_items() == 0:
            return

        imported = []
        duplicates = []
        failed = 0
        missing = 0
        empty = 0
        errors = 0

        for index in range(files.get_n_items()):
            path = files.get_item(index).get_path()

            if path is None:
                failed += 1
                errors += 1
                continue

            try:
                name, _songs, absent, already = (
                    self.playlists_mgmnt.import_playlist(path))
            except OSError as exc:
                log.warning('Could not import the playlist %s: %s', path, exc)
                failed += 1
                errors += 1
                continue

            if name is not None:
                if already:
                    duplicates.append(name)
                else:
                    imported.append(name)
            else:
                failed += 1
                if absent:
                    missing += len(absent)
                else:
                    empty += 1

        # Add the imported playlists to the chooser. Opening one replaces
        # the current queue, so only do it when that queue can be
        # recovered: it is empty, or it is not the unsaved "Current" one.
        imported_ids = [self.add_user_playlist(name) for name in imported]
        if imported_ids and self.can_open_imported_playlist():
            self.combobox.set_selected(
                self.combolist.index(imported_ids[0]))
        elif (duplicates and not failed and
              self.can_open_imported_playlist()):
            # Already imported: show it rather than leaving the user
            # without any feedback.
            for item_id, name in self.user_playlists.items():
                if name == duplicates[0] and item_id in self.combolist:
                    self.combobox.set_selected(
                        self.combolist.index(item_id))
                    break

        self.show_import_result(imported, duplicates, failed, missing, empty,
                                errors)

    def show_import_result(self, imported, duplicates, failed, missing, empty,
                           errors):
        """Report the result of the import in a toast at the bottom."""
        if imported and not failed:
            self.window.show_toast(
                ngettext('%d playlist imported.',
                         '%d playlists imported.',
                         len(imported)) % len(imported))
            return

        if imported:
            message = ngettext('{0} playlist imported, {1} failed.',
                               '{0} playlists imported, {1} failed.',
                               len(imported)).format(len(imported), failed)
            if missing:
                message += ' ' + ngettext(
                    '%d file is missing.', '%d files are missing.',
                    missing) % missing
            self.window.show_toast(message, timeout=8)
            return

        if duplicates and not failed:
            self.window.show_toast(
                ngettext('%d playlist already imported.',
                         '%d playlists already imported.',
                         len(duplicates)) % len(duplicates))
            return

        reasons = []
        if missing:
            reasons.append(ngettext('%d file is missing',
                                    '%d files are missing',
                                    missing) % missing)
        if empty:
            reasons.append(ngettext('%d playlist is empty',
                                    '%d playlists are empty',
                                    empty) % empty)
        if errors:
            reasons.append(ngettext('%d playlist could not be imported',
                                    '%d playlists could not be imported',
                                    errors) % errors)

        if reasons:
            message = _('Import failed: {0}.').format(', '.join(reasons))
        else:
            message = _('Import failed.')

        self.window.show_toast(message, timeout=8)

    def on_new_item_in_playlist(self):
        # Update GUI
        self.clean_btn.set_sensitive(True)
        self.tool_save.set_sensitive(True)

        # Reveal the playlist so the new item is visible
        self.window.show_playlist_button.set_active(True)

    def on_new_song_queued(self, song_info):
        title = song_info.title
        artist = song_info.artist
        filename = song_info.filename
        length = self.functions.human_length(song_info.length)

        self.playlist_content[self.playlist_identifier] = song_info
        self.liststore.append(PlaylistItem(
            'audio-x-generic-symbolic',
            '<b>' + GLib.markup_escape_text(title) + '</b>',
            GLib.markup_escape_text(artist),
            length, filename, self.playlist_identifier))
        self.playlist_identifier += 1

        self.on_new_item_in_playlist()

    def on_new_album_queued(self, album_info):
        artist = album_info.artist
        album = album_info.name
        songs_count = str(len(album_info.tracks)) + ' ♫'

        self.playlist_content[self.playlist_identifier] = album_info
        self.liststore.append(PlaylistItem(
            'media-optical-symbolic',
            '<b>' + GLib.markup_escape_text(album) + '</b>',
            GLib.markup_escape_text(artist),
            songs_count, '[album]', self.playlist_identifier))
        self.playlist_identifier += 1

        self.on_new_item_in_playlist()

    def ask_next_song(self, current_song):
        self.ask_for_a_song(True, current_song)

    def ask_previous_song(self, current_song):
        self.ask_for_a_song(False, current_song)

    def ask_for_a_song(self, next=True, current_song=None):
        def walk_in_playlist(current_item, next=True):
            base_item = current_item
            if current_item is None:
                # Find first song.
                item = self.liststore.get_item(0)
            else:
                found, path_int = self.liststore.find(current_item)
                max_id = len(self.liststore) - 1

                if not found:
                    # The current item has been removed from the playlist
                    item = self.liststore.get_item(0)
                    base_item = None
                elif next:
                    # Find next song.
                    if (path_int + 1 <= max_id): # There is a song to launch!
                        item = self.liststore.get_item(path_int + 1)
                    else: # There is no song to launch!
                        if not self.config['repeat']:
                            self.extensions.load_event('OnAbortPlayback')
                            return
                        else:
                            item = self.liststore.get_item(0)
                else:
                    # Find previous song.
                    if (path_int - 1 >= 0): # There is a song to launch.
                        item = self.liststore.get_item(path_int - 1)
                    else: # There is no song to launch!
                        if not self.config['repeat']:
                            self.extensions.load_event('OnAbortPlayback')
                            return
                        else:
                            item = self.liststore.get_item(max_id)

            # Get the founded element.
            item_identifier = item.identifier
            current_item_data = self.playlist_content[item_identifier]

            def launch_founded_item(item_identifier, item, current_item_data):
                # The element is a song.
                if current_item_data.kind == 'song':
                    self.playlist_current = [item, item_identifier, None]
                    self.extensions.load_event('OnPlayNewSong',
                                               current_item_data)
                # The element is an album.
                else:
                    sng = current_item_data.tracks[0]
                    sng.rg_mode_guess = 'album'
                    self.playlist_current = [item, item_identifier, 0]
                    self.extensions.load_event('OnPlayNewSong', sng)

            # Are we currently listening from an album?
            if base_item is not None:
                kind = self.playlist_content[self.playlist_current[1]].kind

                if kind == 'album':
                    base_item_identifier = base_item.identifier
                    tracks = self.playlist_content[self.playlist_current[1]].tracks
                    max_sng = len(tracks) - 1

                    if next:
                        if self.playlist_current[2] < max_sng:
                            item_in_album = self.playlist_current[2] + 1
                        else:
                            return launch_founded_item(item_identifier, item,
                                                       current_item_data)
                    else:
                        if self.playlist_current[2] - 1 > -1:
                            item_in_album = self.playlist_current[2] - 1
                        else:
                            return launch_founded_item(item_identifier, item,
                                                       current_item_data)

                    sng = self.playlist_content[base_item_identifier].tracks[item_in_album]
                    sng.rg_mode_guess = 'album'
                    self.playlist_current = [base_item, base_item_identifier,
                                             item_in_album]
                    self.extensions.load_event('OnPlayNewSong', sng)
                    return

            launch_founded_item(item_identifier, item, current_item_data)

        if len(self.playlist_content) == 0:
            # Read the preferences now: they can be changed while
            # Bluemindo is running.
            drunk = bool(int(self.userconf.config['Player']['drunk_mode']))
            drunk_mode = self.userconf.config['Player']['drunk_mode_type']

            # Playlist is empty.
            if not drunk:
                # Drunk mode disabled: abort playback.
                self.extensions.load_event('OnAbortPlayback')
            else:
                # Drunk mode enabled.
                if drunk_mode == 'random':
                    # Random mode: seek for a random song.
                    self.extensions.load_event('AskShuffleSong')
                elif drunk_mode == 'similar':
                    # Similar mode: seek for a similar song.
                    if len(self.similar_songs) > 0:
                        index = randrange(len(self.similar_songs))
                        song = self.similar_songs[index]

                        mdb = MusicDatabase(None)
                        songs_list = mdb.load_from_artist_and_title(song[0],
                                                                    song[1])

                        if len(songs_list) > 0:
                            index = randrange(len(songs_list))
                            song = songs_list[index]

                            sng = Song(filename=song[0])
                            log.debug('[SIMILAR] Playing the song %s', sng.title)
                            self.extensions.load_event('OnPlayNewSong', sng)
                            return

                    # No similar song, seek for a song from a similar artist
                    if len(self.similar_artists) == 0:
                        # No similar song founded: seek for any one.
                        self.extensions.load_event('AskShuffleSong')
                        return

                    # Choose one song in the list of similar artists
                    index = randrange(len(self.similar_artists))
                    artist = self.similar_artists[index]

                    mdb = MusicDatabase(None)
                    songs_list = mdb.load_from_artist(artist)
                    if len(songs_list) > 1:
                        index = randrange(len(songs_list))
                        song = songs_list[index]

                        sng = Song(filename=song[8])
                        log.debug('[SIMILAR] Playing a song from %s', sng.artist)
                        self.extensions.load_event('OnPlayNewSong', sng)
                    else:
                        self.extensions.load_event('AskShuffleSong')
        else:
            # Playlist is not empty, walk in it!
            if self.playlist_current is None:
                # Currently no current item in playlist, choose the first one!
                walk_in_playlist(None)
            else:
                # The current playling song is in the playlist!
                if next:
                    walk_in_playlist(self.playlist_current[0])
                else:
                    walk_in_playlist(self.playlist_current[0], False)

    def song_started(self, song):
        self.recent_songs.append((song.artist, song.title))
        if len(self.recent_songs) > 50:
            self.recent_songs.pop(0)

        # First, try to download a few similar songs or artists
        if self.userconf.config['Player']['drunk_mode_type'] == 'similar':
            def download_similars():
                mdb = MusicDatabase(None)

                # First, check if there is a similar song
                sng = self.deezer.get_similar_songs(song.artist, song.title)

                similar_songs = []
                for track in sng:
                    local = mdb.resolve_song(track[0], track[1])
                    if local is None:
                        continue
                    _, local_artist, local_title = local
                    # Keep local spellings: they are what the rest of the
                    # playlist code expects when it loads a song.
                    if ((local_artist, local_title) not in self.recent_songs and
                            (local_artist, local_title) not in similar_songs):
                        similar_songs.append((local_artist, local_title))

                similar_artists = []
                if len(similar_songs) == 0:
                    # If we haven't found anything, we search for an artist
                    art = self.deezer.get_similar_artists(song.artist)

                    for artist in art:
                        local = mdb.resolve_artist(artist)
                        if (local and local != song.artist and
                                local not in similar_artists):
                            similar_artists.append(local)

                def store_similars():
                    self.similar_songs = similar_songs
                    if len(similar_songs) == 0:
                        self.similar_artists = similar_artists
                    self.is_in_similar_thread = False
                    return False

                GLib.idle_add(store_similars)

            if not self.is_in_similar_thread:
                self.is_in_similar_thread = True
                activity = self.activities.start(
                    _('Looking for similar songs'),
                    detail=song.title + ' — ' + song.artist)

                def run_similars():
                    try:
                        download_similars()
                    finally:
                        self.activities.finish(activity)

                thread = Thread(group=None, target=run_similars,
                                name='similars', args=(), daemon=True)
                thread.start()

        # Second, update statistics for this song
        song.increment_statistics()
        alb = Album(song.artist, song.album, self.songs_tree)
        if hasattr(alb, 'name'):
            alb.increment_statistics()

        # Then, highlight currently playing song/album if it's in playlist
        for item in self.liststore:
            if item.title_markup.startswith(PLAYING_MARKER):
                item.title_markup = item.title_markup[len(PLAYING_MARKER):]

        if self.playlist_current is not None:
            # Currently playing item is in the playlist
            item = self.playlist_current[0]
            if not item.title_markup.startswith(PLAYING_MARKER):
                item.title_markup = PLAYING_MARKER + item.title_markup
