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
from threading import Thread
from os.path import join, isfile, exists

from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango

from bluemindo.common.sqlite import SQLite
from bluemindo.common.functions import Functions, default_cover, load_texture
from bluemindo.common.config import ConfigLoader
from bluemindo.common.webservices import LastFm

from bluemindo.models.song import Song
from bluemindo.models.album import Album

ARTIST = 'blm.!ARTIST!'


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
        self.songs_tree = {}

        self.albumview_window = self.aview.wdw_albumview
        self.albumview_current = None

        searchentry = self.window.search_entry
        self.searchentry = searchentry

        # Create the autocompletion popover
        self.completion_model = Gio.ListStore(item_type=CompletionItem)
        self.completion_filter = Gtk.CustomFilter.new(self.completion_match)
        filtered = Gtk.FilterListModel(model=self.completion_model,
                                       filter=self.completion_filter)
        self.completion_results = Gtk.SliceListModel(model=filtered, size=50)

        factory = Gtk.SignalListItemFactory()
        factory.connect('setup', self.on_setup_completion)
        factory.connect('bind', self.on_bind_completion)

        self.completion_view = Gtk.ListView(
            model=Gtk.SingleSelection(model=self.completion_results),
            factory=factory, single_click_activate=True)
        self.completion_view.add_css_class('navigation-sidebar')
        self.completion_view.connect('activate', self.on_completion_activate)

        self.completion = Gtk.Popover(
            autohide=False, has_arrow=False, position=Gtk.PositionType.BOTTOM,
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
        sort_action = Gio.SimpleAction.new_stateful(
            'sort-by', GLib.VariantType.new('s'), GLib.Variant('s', 'artist'))

        def on_sort_changed(action, value):
            action.set_state(value)
            self.aview.set_sort_key(value.get_string())

        sort_action.connect('change-state', on_sort_changed)
        self.window.add_action(sort_action)

        sort_menu = Gio.Menu()
        for label, key in ((_('Artist'), 'artist'), (_('Album'), 'album'),
                           (_('Year'), 'year')):
            sort_menu.append(label, "win.sort-by::" + key)
        sort_section = Gio.Menu()
        sort_section.append_section(_('Order by'), sort_menu)

        sort_button = Gtk.MenuButton(icon_name='view-sort-ascending-symbolic',
                                     tooltip_text=_('Order by'),
                                     menu_model=sort_section)
        self.window.search_bar.append(sort_button)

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
        self.window.albums_box.append(Gtk.Separator())
        self.window.albums_box.append(self.cleaning_box)
        self.basic_alb = False

        # Draw widgets
        self.update_filter_infos()
        self.extensions.connect('OnFilterAlbumView', self.update_filter_infos)

        def do_filter(widget):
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

    def completion_match(self, item):
        text = self.searchentry.get_text().lower()
        return text != '' and item.name.lower().startswith(text)

    def entry_has_focus(self):
        # The focus goes to the text widget inside the search entry
        flags = self.searchentry.get_state_flags()
        return bool(flags & Gtk.StateFlags.FOCUS_WITHIN)

    def update_completion(self):
        self.completion_filter.changed(Gtk.FilterChange.DIFFERENT)

        if (len(self.searchentry.get_text()) > 1 and
            self.completion_results.get_n_items() > 0 and
            self.entry_has_focus()):
            self.completion.set_size_request(
                max(420, self.searchentry.get_width()), -1)
            self.completion.popup()
        else:
            self.completion.popdown()

    def hide_completion_if_unfocused(self):
        if (not self.entry_has_focus() and
            not self.completion_view.has_focus() and
            self.completion_view.get_focus_child() is None):
            self.completion.popdown()
        return False

    def on_entry_key_pressed(self, controller, keyval, keycode, state):
        if keyval == Gdk.KEY_Down and self.completion.get_visible():
            self.completion_view.grab_focus()
            return True
        return False

    def on_entry_activate(self, entry):
        if (self.completion.get_visible() and
            self.completion_results.get_n_items() > 0):
            self.matched(self.completion_results.get_item(0))

    def on_stop_search(self, entry):
        self.completion.popdown()
        entry.set_text('')

    def on_completion_activate(self, listview, position):
        self.matched(self.completion_results.get_item(position))

    def on_setup_completion(self, factory, list_item):
        box = Gtk.Box(spacing=12)
        picture = Gtk.Image(pixel_size=48)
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
        picture.set_from_paintable(self.get_picture(item.picture, 48))
        label.set_markup(item.markup)
        infos.set_markup(item.infos)
        icon.set_from_icon_name(item.icon)

    def get_picture(self, filename, size):
        """Return a picture from a file, or the default one."""
        key = (filename, size)
        if key not in self.pictures:
            texture = None
            if filename is not None and isfile(filename):
                texture = load_texture(filename, size, size)
            self.pictures[key] = texture or default_cover()
        return self.pictures[key]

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
            # Matched a song: queue to playlist
            sng = Song(filename=data_b)
            self.aview.queue(sng)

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
        items = []

        # Launch autocompletion now that the songs tree is generated
        def append_autocompletion(name, kind):
            if kind == 1:
                # Artist
                icon = 'avatar-default-symbolic'

                pic = join(self.userconf.datadir, 'modules', 'explorer',
                           'artists', self.functions.get_hash(name, 'picture'))
                if not isfile(pic):
                    artists_without_picture.append(name)

                dname = '<b>' + self.functions.view_encode(name, 99) + '</b>'

                nb_albums = len(self.songs_tree[name])
                infos = ('<b>' + _('Artist') + '</b>\n' +
                         ngettext('{0} album in collection',
                                  '{0} albums in collection',
                                  nb_albums).format(nb_albums))

                items.append(CompletionItem(name, dname, infos, icon, pic,
                                            ARTIST))
            elif kind == 2:
                # Album
                icon = 'media-optical-symbolic'

                artist = name[0]
                name = name[1]

                cover = join(self.userconf.datadir, 'modules', 'player',
                             'covers', self.functions.get_hash(name, artist))
                if not isfile(cover):
                    albums_without_cover.append([artist, name])

                dname = ('<b>' + self.functions.view_encode(name, 99) +
                         '</b>\n<i>' + self.functions.view_encode(artist, 99) +
                         '</i>')

                length = 0
                songs = 0
                for song in self.songs_tree[artist][name]:
                    songs += 1
                    length += song[7]

                hlgth = self.functions.human_length(length)
                infos = (ngettext('{0} song', '{0} songs', songs).format(
                             songs) + '\n' + hlgth)

                self.cur_cover = cover
                items.append(CompletionItem(name, dname, infos, icon, cover,
                                            artist))
            elif kind == 3:
                # Song
                icon = 'audio-x-generic-symbolic'

                artist = name[1]
                album = name[2]
                filename = name[8]
                name = name[0]

                dname = ('<b>' + self.functions.view_encode(name, 99) +
                         '</b>\n<i>' + self.functions.view_encode(artist, 99) +
                         ' - ' + self.functions.view_encode(album, 99) +
                         '</i>')

                infos = '<b>' + _('Song') + '</b>'

                items.append(CompletionItem(name, dname, infos, icon,
                                            self.cur_cover, filename, artist,
                                            album))

        for a in artists:
            append_autocompletion(a, 1)

        for a in albums:
            append_autocompletion(a, 2)

            for sng in self.songs_tree[a[0]][a[1]]:
                append_autocompletion(sng, 3)

        self.completion_model.splice(0, self.completion_model.get_n_items(),
                                     items)

        # Retrieve album covers
        lastfm = LastFm()
        thread = Thread(group=None, target=lastfm.get_albums_pictures,
                        name='coverart',
                        kwargs={'albums': albums_without_cover}, daemon=True)
        thread.start()

        # Retrieve artist pictures
        thread = Thread(group=None, target=lastfm.get_artists_pictures,
                        name='coverart',
                        kwargs={'artists': artists_without_picture},
                        daemon=True)
        thread.start()

    # Artist page

    def show_artist_page(self, artist_name):
        stack = self.window.main_stack

        # Check if there's already a page opened
        if self.albumview_current is not None:
            stack.remove(self.albumview_current)
            self.albumview_current = None

        # Check if everything is ok
        songs_tree = self.aview.songs_tree
        if artist_name not in songs_tree:
            return False

        # Get the Album objects for every discs of this artist
        art_genre = []
        art_years = []

        albums = {}
        albs = songs_tree[artist_name]
        for alb in albs:
            albobj = Album(artist_name, alb, songs_tree)

            if albobj.year not in albums:
                albums[albobj.year] = []

            albums[albobj.year].append(albobj)

            if albobj.genre and albobj.genre not in art_genre:
                art_genre.append(albobj.genre)
            if albobj.year and albobj.year not in art_years:
                art_years.append(albobj.year)

        # Show artist view
        mainbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24,
                          margin_top=24, margin_bottom=24, margin_start=24,
                          margin_end=24)
        page = Gtk.ScrolledWindow(child=mainbox,
                                  hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.albumview_current = page

        # Header: picture, name, genres and decades
        header = Gtk.Box(spacing=18)
        mainbox.append(header)

        pic = join(self.userconf.datadir, 'modules', 'explorer',
                   'artists', self.functions.get_hash(artist_name, 'picture'))
        picture = Gtk.Picture(paintable=self.get_picture(pic, 130),
                              width_request=130, height_request=130,
                              content_fit=Gtk.ContentFit.CONTAIN)
        picture.add_css_class('album-cover')
        header.append(picture)

        infos = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                        valign=Gtk.Align.CENTER, hexpand=True)
        header.append(infos)

        lbl_artist = Gtk.Label(label=artist_name, xalign=0, wrap=True)
        lbl_artist.add_css_class('title-1')
        infos.append(lbl_artist)

        lbl_genre = Gtk.Label(label=', '.join(art_genre), xalign=0,
                              wrap=True)
        lbl_genre.add_css_class('title-4')
        infos.append(lbl_genre)

        dcds = []
        art_years.sort()
        for yr in art_years:
            decade = str(yr[:3]) + '0\'s'
            if decade not in dcds:
                dcds.append(decade)
        lbl_year = Gtk.Label(label=', '.join(dcds), xalign=0)
        lbl_year.add_css_class('dim-label')
        infos.append(lbl_year)

        # Play every albums
        def on_play_albums(wdg, albums):
            for item in sorted(albums):
                for album in albums[item]:
                    self.aview.queue(album)

        btn_play = Gtk.Button(label=_('Add all albums to playlist'),
                              halign=Gtk.Align.START, margin_top=6)
        btn_play.add_css_class('pill')
        btn_play.add_css_class('suggested-action')
        btn_play.connect('clicked', on_play_albums, albums)
        infos.append(btn_play)

        # Closing the widget
        def on_close(*args):
            self.close_artist_page()

        btn_close = Gtk.Button.new_from_icon_name('window-close-symbolic')
        btn_close.set_valign(Gtk.Align.START)
        btn_close.add_css_class('circular')
        btn_close.set_tooltip_text(_('Exit and go back to albums view'))
        btn_close.connect('clicked', on_close)
        header.append(btn_close)

        # Populate popular songs
        sql = SQLite()
        cur_nb = sql.execute('select filename from stats_songs where ' +
                             'artist=:fname order by tracks desc limit 10',
                             {'fname': artist_name})
        songs = cur_nb.fetchall()
        sql.close()

        if len(songs) > 0:
            mainbox.append(self.section_title(_('Popular songs')))

            parentw = Gtk.Grid(column_spacing=12, column_homogeneous=True)
            mainbox.append(parentw)

            half = (len(songs) + 1) // 2
            for i, sng in enumerate(songs):
                song = Song(filename=sng[0])
                if not hasattr(song, 'title'):
                    continue

                column, row = (0, i) if i < half else (1, i - half)
                parentw.attach(self.create_song_row(song), column, row, 1, 1)

        # Populate albums
        issues_nb = sum(len(albums[year]) for year in albums)
        mainbox.append(self.section_title(
            ngettext('{0} album', '{0} albums', issues_nb).format(issues_nb)))

        albumbox = Gtk.FlowBox(homogeneous=True,
                               selection_mode=Gtk.SelectionMode.NONE,
                               max_children_per_line=10)
        mainbox.append(albumbox)

        for alb in sorted(albums.keys()):
            for album in albums[alb]:
                pic = join(self.userconf.datadir, 'modules', 'player',
                           'covers', self.functions.get_hash(album.name,
                                                             artist_name))

                # Album button
                bbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                               spacing=6)
                img = Gtk.Picture(paintable=self.get_picture(pic, 150),
                                  width_request=150, height_request=150,
                                  content_fit=Gtk.ContentFit.CONTAIN)
                img.add_css_class('album-cover')
                bbox.append(img)

                lbl1 = Gtk.Label(label=album.name, max_width_chars=18,
                                 ellipsize=Pango.EllipsizeMode.END)
                lbl1.add_css_class('heading')
                bbox.append(lbl1)

                if album.year != '':
                    lbl2 = Gtk.Label(label=album.year)
                    lbl2.add_css_class('dim-label')
                    bbox.append(lbl2)

                btn = Gtk.Button(child=bbox)
                btn.add_css_class('flat')
                btn.set_tooltip_text(album.name)
                btn.connect('clicked', lambda wdg, alb=album:
                            self.aview.show_album(alb, wdg))
                albumbox.append(btn)

        # Populate similar artists, from Last.fm
        similar_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                              spacing=12)
        mainbox.append(similar_box)

        def show_similar_artists(similar_artists):
            if len(similar_artists) == 0 or page.get_parent() is None:
                return False

            similar_box.append(self.section_title(_('Similar artists')))

            artistsbox = Gtk.FlowBox(homogeneous=True,
                                     selection_mode=Gtk.SelectionMode.NONE,
                                     max_children_per_line=10)
            similar_box.append(artistsbox)

            for similar in similar_artists:
                pic = join(self.userconf.datadir, 'modules', 'explorer',
                           'artists', self.functions.get_hash(similar,
                                                               'picture'))

                albums_count = len(self.songs_tree[similar])

                # Artist button
                bbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                               spacing=6)
                img = Gtk.Picture(paintable=self.get_picture(pic, 100),
                                  width_request=100, height_request=100,
                                  content_fit=Gtk.ContentFit.CONTAIN)
                img.add_css_class('album-cover')
                bbox.append(img)

                lbl1 = Gtk.Label(label=similar, max_width_chars=15,
                                 ellipsize=Pango.EllipsizeMode.END)
                lbl1.add_css_class('heading')
                bbox.append(lbl1)

                lbl2 = Gtk.Label(label=ngettext('{0} album', '{0} albums',
                                                albums_count).format(
                                                    albums_count))
                lbl2.add_css_class('dim-label')
                bbox.append(lbl2)

                btn = Gtk.Button(child=bbox)
                btn.add_css_class('flat')
                btn.connect('clicked', lambda wdg, artist=similar:
                            self.show_artist_page(artist))
                artistsbox.append(btn)

            return False

        def get_similar_artists():
            similar_artists = []

            api = LastFm()
            apiresult = api.get_similar_artists(artist_name)
            for item in apiresult:
                if item in self.songs_tree:
                    similar_artists.append(item)

            GLib.idle_add(show_similar_artists, similar_artists)

        Thread(group=None, target=get_similar_artists, name='similar',
               daemon=True).start()

        # Display everything
        stack.add_named(page, 'artist')
        stack.set_visible_child(page)

    def close_artist_page(self):
        stack = self.window.main_stack
        stack.set_visible_child_name('albums')

        if self.albumview_current is not None:
            page = self.albumview_current
            self.albumview_current = None
            # Remove the page once the transition is over
            GLib.timeout_add(stack.get_transition_duration() + 50,
                             lambda: stack.remove(page) or False)

        self.searchentry.set_text('')
        self.update_cleaningbar()

    def section_title(self, text):
        label = Gtk.Label(label=text, xalign=0)
        label.add_css_class('title-3')
        return label

    def create_song_row(self, song):
        song_wdg = Gtk.Box(spacing=0)

        song_btr = Gtk.Button(hexpand=True)
        song_btr.add_css_class('flat')
        song_btr.connect('clicked', lambda wdg: self.aview.play(song))
        song_btr_content = Gtk.Box(spacing=6)
        song_btr.set_child(song_btr_content)

        song_ti = Gtk.Label(label=song.title, xalign=0, hexpand=True,
                            ellipsize=Pango.EllipsizeMode.END)
        song_btr_content.append(song_ti)

        song_le = Gtk.Label(label=self.functions.human_length(song.length))
        song_le.add_css_class('dim-label')
        song_le.add_css_class('numeric')
        song_btr_content.append(song_le)

        song_wdg.append(song_btr)

        song_add = Gtk.Button.new_from_icon_name('list-add-symbolic')
        song_add.add_css_class('flat')
        song_add.set_valign(Gtk.Align.CENTER)
        song_add.set_tooltip_text(_('Add to playlist'))
        song_add.connect('clicked', lambda wdg: self.aview.queue(song))
        song_wdg.append(song_add)

        return song_wdg

