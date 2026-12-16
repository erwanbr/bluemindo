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

from gettext import gettext as _, ngettext
from threading import Event, Thread
from os.path import join, isfile, exists
from unicodedata import normalize as unicode_normalize, combining

from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango

from bluemindo.common.activities import ActivityManager
from bluemindo.common.functions import Functions, default_cover, load_texture
from bluemindo.common.config import ConfigLoader
from bluemindo.common.deezer import Deezer

from bluemindo.models.song import Song
from bluemindo.models.album import Album

from bluemindo.modules.explorer.artistpage import ArtistPage
from bluemindo.widgets import CoverPicture

ARTIST = 'blm.!ARTIST!'


def search_key(text):
    """Normalize a string for case- and accent-insensitive search."""
    text = unicode_normalize('NFKD', str(text))
    text = ''.join(char for char in text if not combining(char))
    return text.casefold()


class CompletionItem(GObject.Object):
    """An artist, an album or a song proposed while searching."""

    __gtype_name__ = 'BluemindoCompletionItem'

    def __init__(self, name, markup, infos, icon, picture, add,
                 add_a='', add_b=''):
        super().__init__()
        self.name = name
        self.markup = markup
        self.infos = infos
        self.icon = icon
        self.picture = picture
        self.add = add
        self.add_a = add_a
        self.add_b = add_b


class CompletionEntry:
    """A lightweight searchable entry; no GTK object per item."""

    __slots__ = ('kind', 'name', 'key', 'extra', 'picture', 'add',
                 'add_a', 'add_b', 'count', 'length')

    def __init__(self, kind, name, key, extra='', picture=None, add='',
                 add_a='', add_b='', count=0, length=0):
        self.kind = kind
        self.name = name
        self.key = key
        self.extra = extra
        self.picture = picture
        self.add = add
        self.add_a = add_a
        self.add_b = add_b
        self.count = count
        self.length = length


class Search:
    def __init__(self, window, aview, extensions):
        self.window = window
        self.extensions = extensions

        self.aview = aview
        self.albumview = aview.albumview

        self.functions = Functions()
        self.userconf = ConfigLoader()

        self.filter_class = None
        self.filter_buttons = []
        self.pictures = {}
        self.completion_index = []
        self.download_stops = []
        self.activities = ActivityManager.get_default()
        self.default_picture = default_cover()
        self.songs_tree = {}

        self.albumview_window = self.aview.wdw_albumview
        # Pages of artists
        window.navigation_view.connect('popped', self.on_navigation_popped)

        show_artist = Gio.SimpleAction.new('show-artist',
                                           GLib.VariantType.new('s'))
        show_artist.connect('activate', lambda action, value:
                            self.show_artist_page(value.get_string()))
        window.add_action(show_artist)

        searchentry = self.window.search_entry
        self.searchentry = searchentry

        # Create the autocompletion popover
        self.completion_model = Gio.ListStore(item_type=CompletionItem)

        factory = Gtk.SignalListItemFactory()
        factory.connect('setup', self.on_setup_completion)
        factory.connect('bind', self.on_bind_completion)

        self.completion_selection = Gtk.SingleSelection(
            model=self.completion_model)
        self.completion_view = Gtk.ListView(
            model=self.completion_selection,
            factory=factory, single_click_activate=True)
        self.completion_view.add_css_class('navigation-sidebar')
        self.completion_view.connect('activate', self.on_completion_activate)

        self.completion = Gtk.Popover(
            autohide=False, has_arrow=False, position=Gtk.PositionType.TOP,
            halign=Gtk.Align.START,
            child=Gtk.ScrolledWindow(child=self.completion_view,
                                     hscrollbar_policy=Gtk.PolicyType.NEVER,
                                     propagate_natural_height=True,
                                     max_content_height=420,
                                     min_content_width=420))
        self.completion.add_css_class('menu')
        self.completion.set_parent(searchentry)

        keys = Gtk.EventControllerKey()
        keys.connect('key-pressed', self.on_entry_key_pressed)
        searchentry.add_controller(keys)

        focus = Gtk.EventControllerFocus()
        focus.connect('leave', lambda ctrl: GLib.timeout_add(
            200, self.hide_completion_if_unfocused))
        searchentry.add_controller(focus)

        searchentry.connect('activate', self.on_entry_activate)
        searchentry.connect('stop-search', self.on_stop_search)

        # Sorting
        sort_options = (('artist', _('Artist')), ('album', _('Album')),
                        ('year', _('Year')),
                        ('added', _('Recently added')))
        sort_labels = dict(sort_options)

        sort_content = Adw.ButtonContent(
            icon_name='view-sort-ascending-symbolic',
            label=sort_labels['artist'], can_shrink=True)

        sort_action = Gio.SimpleAction.new_stateful(
            'sort-by', GLib.VariantType.new('s'), GLib.Variant('s', 'artist'))

        def on_sort_changed(action, value):
            action.set_state(value)
            sort_key = value.get_string()
            self.aview.set_sort_key(sort_key)
            sort_content.set_label(sort_labels.get(sort_key, sort_key))

        sort_action.connect('change-state', on_sort_changed)
        self.window.add_action(sort_action)

        sort_menu = Gio.Menu()
        for sort_key, label in sort_options:
            sort_menu.append(label, "win.sort-by::" + sort_key)
        sort_section = Gio.Menu()
        sort_section.append_section(_('Order by'), sort_menu)

        sort_button = Gtk.MenuButton(child=sort_content,
                                     tooltip_text=_('Order by'),
                                     menu_model=sort_section)
        self.window.filters_row.append(sort_button)

        # Bottom widgets: discs number and enabled filters
        self.ftr_label = Gtk.Label()
        self.ftr_label.add_css_class('dim-label')

        self.ftr_flowbox = Gtk.Box(spacing=6)
        self.ftr_scroll = Gtk.ScrolledWindow(
            child=self.ftr_flowbox, hexpand=True,
            vscrollbar_policy=Gtk.PolicyType.NEVER)

        self.ftr_button = Gtk.Button.new_from_icon_name('edit-clear-all-symbolic')
        self.ftr_button.add_css_class('flat')
        self.ftr_button.set_tooltip_text(_('Delete all filters'))
        self.ftr_button.connect('clicked', self.on_remove_everything)

        self.cleaning_box = Gtk.Box(spacing=6, margin_start=12, margin_end=6,
                                    margin_top=3, margin_bottom=3)
        self.cleaning_box.append(self.ftr_label)
        self.cleaning_box.append(self.ftr_scroll)
        self.cleaning_box.append(self.ftr_button)
        self.window.count_bar.append(Gtk.Separator())
        self.window.count_bar.append(self.cleaning_box)
        self.basic_alb = False

        # Draw widgets
        self.update_filter_infos()
        self.extensions.connect('OnFilterAlbumView', self.update_filter_infos)

        def do_filter(widget):
            # Typing a new search goes back to the albums
            if self.entry_has_focus() and widget.get_text() != '':
                self.close_artist_page()

            self.aview.matched = False
            self.aview.refilter()
            self.update_cleaningbar()
            self.update_completion()

        searchentry.connect('search-changed', do_filter)

    # Filters

    def on_remove_everything(self, wdg):
        # First delete all filters
        self.filter_class.selected_elements = {'genre': [],
                                               'year': [],
                                               'artist': []}
        self.aview.remove_filter_data()
        self.extensions.load_event('OnFilterAlbumView')

        if self.searchentry.get_text() != '':
            # It seems there's something in the searchbar, DELETE IT!!!!
            self.searchentry.set_text('')

        # Job done, updating widgets
        self.update_cleaningbar()

    def remove_filter(self, wdg, fk, fv):
        # Remove a filter
        if fk == 'year':
            years = []
            period = fv[:3]
            i = 0
            while i < 10:
                years.append(str(period) + str(i))
                i += 1
            fv = years

            for y in fv:
                if y in self.filter_class.selected_elements[fk][0]:
                    self.filter_class.selected_elements[fk][0].remove(y)
            self.aview.remove_filter_data(fk)
            if len(self.filter_class.selected_elements[fk][0]) > 0:
                self.aview.add_filter_data(
                    self.filter_class.selected_elements[fk][0], fk)
            else:
                self.filter_class.selected_elements[fk] = []
        else:
            self.filter_class.selected_elements[fk].remove(fv)
            self.aview.remove_filter_data(fk, fv)

        self.extensions.load_event('OnFilterAlbumView')

    def update_filter_infos(self):
        # Update filters
        self.update_cleaningbar()

        # Show every filters selected
        if self.filter_class:
            for wdg in self.filter_buttons:
                self.ftr_flowbox.remove(wdg)
            self.filter_buttons = []

            lst_genre = self.filter_class.selected_elements['genre']
            lst_year = self.filter_class.selected_elements['year']
            lst_artist = self.filter_class.selected_elements['artist']

            try:
                y = []
                for ry in lst_year[0]:
                    ryn = str(ry[0:3]) + '0\'s'
                    if ryn not in y:
                        y.append(ryn)
                lst_year = y
            except IndexError:
                pass

            for fk, kd in (('genre', lst_genre), ('year', lst_year),
                           ('artist', lst_artist)):
                for fr in kd:
                    # Show buttons
                    if fk == 'genre':
                        icon = 'folder-symbolic'
                    elif fk == 'year':
                        icon = 'x-office-calendar-symbolic'
                    else:
                        icon = 'avatar-default-symbolic'

                    content = Adw.ButtonContent(icon_name=icon, label=str(fr))
                    button = Gtk.Button(child=content)
                    button.add_css_class('filter-chip')
                    button.set_tooltip_text(_('Remove this filter'))
                    button.connect('clicked', self.remove_filter, fk, str(fr))
                    self.ftr_flowbox.append(button)
                    self.filter_buttons.append(button)

    def update_cleaningbar(self):
        total_item = self.aview.get_visible_count()

        # Update discs number
        self.ftr_label.set_markup(ngettext('{0} disc', '{0} discs',
                                           total_item).format(
                                  '<b>' + str(total_item) + '</b>'))

        # Activate or deactivate the button that deletes all filters
        has_filters = (self.searchentry.get_text() != '' or
                       len(self.filter_buttons) > 0)
        self.ftr_button.set_sensitive(has_filters)

    # Autocompletion

    def entry_has_focus(self):
        # The focus goes to the text widget inside the search entry
        flags = self.searchentry.get_state_flags()
        return bool(flags & Gtk.StateFlags.FOCUS_WITHIN)

    def refresh_completion(self, text):
        """Build the visible completion items for the current query."""
        query = search_key(text)
        matches = []

        for entry in self.completion_index:
            if query in entry.key:
                position = entry.key.find(query)
                if position == 0:
                    score = 0
                elif entry.key[position - 1] == ' ':
                    score = 1
                else:
                    score = 2
            elif query in entry.extra:
                score = 3
            else:
                continue

            matches.append((score, entry.kind, entry.key, entry))

        matches.sort(key=lambda match: (match[0], match[1], match[2]))

        # The popover opens above the search entry: display the best
        # matches at the bottom, closest to the entry.
        matches = matches[:50]
        matches.reverse()
        items = [self.create_completion_item(match[3])
                 for match in matches]
        self.completion_model.splice(0, self.completion_model.get_n_items(),
                                     items)

        # Highlight the best match, which is now the last row
        total = self.completion_model.get_n_items()
        if total > 0:
            self.completion_selection.set_selected(total - 1)

    def create_completion_item(self, entry):
        """Turn one lightweight entry into a list item."""
        if entry.kind == 1:
            icon = 'avatar-default-symbolic'
            dname = '<b>' + self.functions.view_encode(entry.name, 99) + '</b>'
            infos = ('<b>' + _('Artist') + '</b>\n' +
                     ngettext('{0} album in collection',
                              '{0} albums in collection',
                              entry.count).format(entry.count))
        elif entry.kind == 2:
            icon = 'media-optical-symbolic'
            dname = ('<b>' + self.functions.view_encode(entry.name, 99) +
                     '</b>\n<i>' +
                     self.functions.view_encode(entry.add_a, 99) + '</i>')
            infos = (ngettext('{0} song', '{0} songs', entry.count).format(
                         entry.count) + '\n' +
                     self.functions.human_length(entry.length))
        else:
            icon = 'audio-x-generic-symbolic'
            dname = ('<b>' + self.functions.view_encode(entry.name, 99) +
                     '</b>\n<i>' +
                     self.functions.view_encode(entry.add_a, 99) + ' - ' +
                     self.functions.view_encode(entry.add_b, 99) + '</i>')
            infos = '<b>' + _('Song') + '</b>'

        return CompletionItem(entry.name, dname, infos, icon,
                              entry.picture, entry.add, entry.add_a,
                              entry.add_b)

    def update_completion(self):
        text = self.searchentry.get_text()

        if len(text) > 1 and self.entry_has_focus():
            self.refresh_completion(text)

            if self.completion_model.get_n_items() > 0:
                self.completion.set_size_request(
                    max(420, self.searchentry.get_width()), -1)
                self.completion.popup()
                GLib.idle_add(self.scroll_completion_to_best)
            else:
                self.completion.popdown()
        else:
            self.completion_model.splice(
                0, self.completion_model.get_n_items(), [])
            self.completion.popdown()

    def scroll_completion_to_best(self):
        """Scroll to the best match, at the bottom of the popover."""
        total = self.completion_model.get_n_items()
        if total > 0 and self.completion.get_visible():
            self.completion_view.scroll_to(
                total - 1, Gtk.ListScrollFlags.SELECT, None)
        return False

    def hide_completion_if_unfocused(self):
        if (not self.entry_has_focus() and
            not self.completion_view.has_focus() and
            self.completion_view.get_focus_child() is None):
            self.completion.popdown()
        return False

    def on_entry_key_pressed(self, controller, keyval, keycode, state):
        if keyval == Gdk.KEY_Down and self.completion.get_visible():
            total = self.completion_model.get_n_items()
            if total > 0:
                # Enter the list at the best match, right above the entry
                self.completion_view.scroll_to(
                    total - 1,
                    Gtk.ListScrollFlags.FOCUS | Gtk.ListScrollFlags.SELECT,
                    None)
            return True
        return False

    def on_entry_activate(self, entry):
        if (self.completion.get_visible() and
            self.completion_model.get_n_items() > 0):
            # The best match is the last row, at the bottom
            self.matched(self.completion_model.get_item(
                self.completion_model.get_n_items() - 1))

    def on_stop_search(self, entry):
        self.completion.popdown()
        entry.set_text('')

    def on_completion_activate(self, listview, position):
        item = self.completion_model.get_item(position)
        if item is not None:
            self.matched(item)

    def on_setup_completion(self, factory, list_item):
        box = Gtk.Box(spacing=12)
        picture = CoverPicture(width_request=48, height_request=48)
        picture.add_css_class('album-cover')
        box.append(picture)

        label = Gtk.Label(xalign=0, hexpand=True, use_markup=True,
                          ellipsize=Pango.EllipsizeMode.END)
        box.append(label)

        infos = Gtk.Label(xalign=1, use_markup=True, justify=Gtk.Justification.RIGHT)
        infos.add_css_class('dim-label')
        infos.add_css_class('caption')
        box.append(infos)

        icon = Gtk.Image()
        box.append(icon)
        list_item.set_child(box)

    def on_bind_completion(self, factory, list_item):
        item = list_item.get_item()
        picture, label, infos, icon = list(list_item.get_child())
        picture.set_paintable(self.get_picture(item.picture, 48))
        label.set_markup(item.markup)
        infos.set_markup(item.infos)
        icon.set_from_icon_name(item.icon)

    def get_picture(self, filename, size):
        """Return a picture from a file, or the default one.

        Only existing pictures are cached: covers and artist pictures can
        be downloaded in the background while Bluemindo is running, and
        caching the default picture would hide them until the next rescan.
        """
        key = (filename, size)
        texture = self.pictures.get(key)
        if texture is not None:
            return texture

        if filename is not None and isfile(filename):
            texture = load_texture(filename, size, size)
            if texture is not None:
                self.pictures[key] = texture
                if len(self.pictures) > 256:
                    self.pictures.pop(next(iter(self.pictures)))
                return texture

        return self.default_picture

    def invalidate_picture(self, filename):
        """Forget the cached textures of a picture that was replaced."""
        for key in list(self.pictures):
            if key[0] == filename:
                del self.pictures[key]

    def matched(self, item):
        data_a = item.name
        data_b = item.add

        self.completion.popdown()
        self.aview.matched = [data_a, data_b]
        self.aview.refilter()
        self.extensions.load_event('OnFilterAlbumView')

        if data_b == ARTIST:
            # Matched an artist: show albums
            self.show_artist_page(data_a)
        elif exists(data_b):
            # Matched a song: play it right away
            sng = Song(filename=data_b)
            self.aview.play(sng)

            # Go back to empty search
            self.aview.matched = False
            self.searchentry.set_text('')
        else:
            # Matched an album: load it in a panel
            album = Album(data_b, data_a, self.songs_tree)
            if hasattr(album, 'name'):
                self.aview.on_album_matched(album)

                # Go back to empty search
                self.aview.matched = False
                self.searchentry.set_text('')

    def generate_autocompletion(self, artists, albums, songs_tree, ftr):
        self.filter_class = ftr
        self.songs_tree = songs_tree
        self.pictures = {}

        albums_without_cover = []
        artists_without_picture = []

        # Build a lightweight index once. The GTK CompletionItem objects
        # are only created for the few results displayed for a query.
        self.completion_index = []
        self.completion_model.splice(0, self.completion_model.get_n_items(),
                                     [])
        self.completion.popdown()

        for artist in artists:
            pic = join(self.userconf.datadir, 'modules', 'explorer',
                       'artists', self.functions.get_hash(artist, 'picture'))
            if not isfile(pic):
                artists_without_picture.append(artist)

            self.completion_index.append(CompletionEntry(
                kind=1, name=artist, key=search_key(artist), picture=pic,
                add=ARTIST, count=len(self.songs_tree[artist])))

        for artist, album, cover_artist in albums:
            cover = join(self.userconf.datadir, 'modules', 'player', 'covers',
                         self.functions.get_hash(album, cover_artist))
            if not isfile(cover):
                albums_without_cover.append([cover_artist, album])

            songs = self.songs_tree[artist][album]
            length = 0
            for song in songs:
                length += song[7]

            self.completion_index.append(CompletionEntry(
                kind=2, name=album, key=search_key(album),
                extra=search_key(artist), picture=cover, add=artist,
                add_a=artist, count=len(songs), length=length))

            for song in songs:
                self.completion_index.append(CompletionEntry(
                    kind=3, name=song[0], key=search_key(song[0]),
                    extra=search_key(song[1] + ' ' + song[2]),
                    picture=cover, add=song[8], add_a=song[1],
                    add_b=song[2]))

        # The view can be rebuilt while a previous download is running:
        # ask all its tasks to stop before starting the new ones.
        for stop in self.download_stops:
            stop.set()
        self.download_stops = []

        def new_download():
            """Create an independent stop event/cancellable pair."""
            stop = Event()
            cancellable = Gio.Cancellable()
            cancellable.connect(lambda *args: stop.set())
            self.download_stops.append(stop)
            return stop, cancellable

        deezer = Deezer()

        if len(albums_without_cover) > 0:
            albums_stop, albums_cancel = new_download()
            activity = self.activities.start(
                _('Downloading album covers'),
                detail='0 / %d' % len(albums_without_cover),
                cancellable=albums_cancel)

            # Bind the activity now: the artist block below rebinds it.
            def download_albums(activity=activity):
                try:
                    deezer.get_albums_pictures(
                        albums_without_cover, stop=albums_stop,
                        progress=lambda done, total: self.activities.update(
                            activity, detail='%d / %d' % (done, total),
                            fraction=done / total))
                finally:
                    self.activities.finish(activity)

            Thread(group=None, target=download_albums, name='coverart',
                   daemon=True).start()

        if len(artists_without_picture) > 0:
            artists_stop, artists_cancel = new_download()
            activity = self.activities.start(
                _('Downloading artist pictures'),
                detail='0 / %d' % len(artists_without_picture),
                cancellable=artists_cancel)

            def download_artists(activity=activity):
                try:
                    deezer.get_artists_pictures(
                        artists_without_picture, stop=artists_stop,
                        progress=lambda done, total: self.activities.update(
                            activity, detail='%d / %d' % (done, total),
                            fraction=done / total))
                finally:
                    self.activities.finish(activity)

            Thread(group=None, target=download_artists, name='coverart',
                   daemon=True).start()

    # Artist page

    def show_artist_page(self, artist_name):
        """Push the page of an artist over the albums."""
        if artist_name not in self.aview.songs_tree:
            return False

        navigation = self.window.navigation_view
        page = navigation.find_page('artist:' + artist_name)
        if page is not None:
            # Already in the history: go back to it
            navigation.pop_to_page(page)
        else:
            navigation.push(ArtistPage(self, artist_name))

        self.window.main_stack.set_visible_child_name('albums')
        return True

    def close_artist_page(self):
        self.window.navigation_view.pop_to_tag('albums')

    def on_navigation_popped(self, navigation, page):
        # Back on the albums: forget the artist searched, if any
        if (navigation.get_visible_page().get_tag() == 'albums' and
            self.aview.matched):
            self.searchentry.set_text('')
            self.update_cleaningbar()
