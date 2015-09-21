# -*- coding: utf-8 -*-

# Bluemindo: A really simple but powerful audio player in Python/PyGTK.
# Copyright (C) 2007-2015  Erwan Briand

# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation version 3 of the License.

# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.

# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

from gettext import gettext as _
from gi.repository.Gtk import (ListStore, Builder as gtk_builder, Box, Label,
                               Button, EventBox, CssProvider, StyleContext,
                               STYLE_PROVIDER_PRIORITY_APPLICATION, Dialog,
                               FileChooserDialog, FileChooserAction,
                               ResponseType, EntryCompletion, CellRendererText,
                               CellRendererPixbuf, InfoBar)
from gi.repository.Gdk import threads_enter, threads_leave, Display
from gi.repository.GdkPixbuf import Pixbuf
from gi.repository.GObject import markup_escape_text, idle_add
from gi.repository.GLib import Error as GLIBError
from threading import Thread
from os.path import join, isfile, exists
from random import randrange
from sys import exit
from shutil import copyfile

from modules.explorer.musicdb import MusicDatabase
from common.functions import Functions
from common.config import ConfigLoader
from common.webservices import LastFm

class Explorer:
    def __init__(self, extensionsloader):
        self.extensions = extensionsloader
        self.module = {'name': 'Explorer'}

        self.functions = Functions()
        self.userconf = ConfigLoader()

        # Pointers to signals PLAY/QUEUE/COVER
        self.curp = None
        self.curq = None
        self.curc = None
        self.cur_pxbf = None

        self.songs_tree = {}

        # Create the Albums view
        def launch_explorer(wdg):
            self.widgets = wdg

            # Create the IconView
            self.albumview = self.widgets[1].get_object('albumview')
            self.albummodel = ListStore(Pixbuf, str, str, str)

            self.albumview.set_pixbuf_column(0)
            self.albumview.set_markup_column(1)

            self.albumview.set_column_spacing(0)
            self.albumview.set_spacing(0)
            self.albumview.set_item_width(100)
            self.albumview.set_property('activate-on-single-click', True)

            # Add a filter to the ListStore model
            self.albumfilter = self.albummodel.filter_new(None)
            self.matched = False
            self.matchedbar = None

            def filter_visible(model, iter, data):
                usrf = self.widgets[1].get_object('searchentry').get_text()
                search_a = model.get_value(iter, 3)
                search_b = model.get_value(iter, 2)

                if self.matched:
                    usrf_a = self.matched[0]
                    usrf_b = self.matched[1]

                    if usrf_b == 'blm.!ARTIST!':
                        if usrf_a.lower() == search_b.lower():
                            return True
                    else:   
                        if (usrf_a.lower() == search_a.lower() and
                            usrf_b.lower() == search_b.lower()):
                            return True
                else:
                    if len(model) > 0:
                        if (usrf.lower() in search_a.lower() or
                            usrf.lower() in search_b.lower()):
                            return True
                        else:
                            return False

            self.albumfilter.set_visible_func(filter_visible)
            self.albumview.set_model(self.albumfilter)

            # Create the autocompletion columns
            self.completion_model = ListStore(Pixbuf, str, str, str, str, str,
                                              str, str)
            ecomplet = EntryCompletion()
            ecomplet.set_model(self.completion_model)

            pixbufcell = CellRendererPixbuf()
            ecomplet.pack_start(pixbufcell, False)
            ecomplet.add_attribute(pixbufcell, 'pixbuf', 0)

            markupcell = CellRendererText()
            markupcell.props.xpad = 10
            ecomplet.pack_start(markupcell, True)
            ecomplet.add_attribute(markupcell, 'markup', 1)

            markupcell = CellRendererText()
            markupcell.props.xpad = 5
            ecomplet.pack_start(markupcell, False)
            ecomplet.add_attribute(markupcell, 'markup', 2)

            pixbufcell = CellRendererPixbuf()
            ecomplet.pack_start(pixbufcell, False)
            ecomplet.add_attribute(pixbufcell, 'icon_name', 3)

            ecomplet.props.text_column = 4

            def matched(widget, model, iter):
                item = model[iter]
                data_a = item[4]
                data_b = item[5]

                self.matched = [data_a, data_b]
                self.albumfilter.refilter()

                if self.albumpanel is not None:
                    self.albumpanel.get_object('box1').hide()

                if data_b == 'blm.!ARTIST!':
                    # Matched an artist: show albums and an InfoBar
                    gldi = join(self.functions.datadir, 'glade', 'info.ui')
                    box = gtk_builder()
                    box.add_from_file(gldi)

                    self.matchedbar = box.get_object('infobar')

                    text = _('%s has been found!' % ('<b>' +
                             self.functions.view_encode(data_a) + '</b>'))

                    box.get_object('label').set_markup(text)

                    def do_action(wdg, data):
                        sorted_albums = []
                        for album in self.songs_tree[data]:
                            sorted_albums.append(album)

                        sorted_albums.sort()

                        for album in sorted_albums:
                            self.queue('album', [data, album])
                            self.extensions.load_event('OnNextPressed')

                    playb = box.get_object('button_play')
                    playb.set_label(_('Play all albums'))
                    playb.connect('clicked', do_action, data_a)

                    self.widgets[1].get_object('box7').add(self.matchedbar)
                    self.matchedbar.show()
                elif exists(data_b):
                    # Matched a song: queue to playlist
                    sng_data = [data_a, item[6], item[7], data_b]
                    self.queue('song', sng_data)
                elif len(self.albumfilter) == 1:
                    # Matched an album: load it in a panel
                    for item in self.albumfilter:
                        self.albumview.select_path(item.path)
                        self.on_item_activated(self.albumview, item.path)

            ecomplet.connect('match-selected', matched)

            searchentry = self.widgets[1].get_object('searchentry')
            searchentry.set_completion(ecomplet)
            searchentry.grab_focus()

            def do_filter(widget):
                if not self.matched and self.matchedbar is not None:
                    self.matchedbar.hide()
                    self.matchedbar = None

                self.albumfilter.refilter() 
                self.matched = False

            searchentry.connect('changed', do_filter)

            def grab_entry_focus(widget, event):
                key = event.string
                if key != '':
                    self.widgets[1].get_object('searchentry').grab_focus()
                    self.widgets[1].get_object('searchentry').set_text(key)
                    self.widgets[1].get_object('searchentry').set_position(-1)

            self.albumview.connect('key-press-event', grab_entry_focus)

            # Populate the view
            self.populate()

            # Connect to signals
            self.albumpanel = None
            self.currentalbum = None
            self.albumview.connect('item_activated', self.on_item_activated)

            def repopulate(wdg):
                self.extensions.load_event('OnAbortPlayback')
                self.populate(True)

            self.widgets[0][3].connect('clicked', repopulate)


        self.extensions.connect('OnBluemindoStarted', launch_explorer)
        self.extensions.connect('AskShuffleSong', self.shuffle_song_asked)

    def populate(self, force_scan=False):
        threads_enter()

        # Do we have a working directory or not?
        if self.userconf.config['Explorer']['folder'] == '':
            fcdialog = FileChooserDialog(
                        title=_('Open your music directory'),
                        action=FileChooserAction.SELECT_FOLDER,
                        buttons=(_('Select'), ResponseType.OK))

            fcdialog.set_transient_for(self.widgets[0][11])
            response = fcdialog.run()
            if response == ResponseType.OK:
                foldername = fcdialog.get_filename()
                self.userconf.update_key('Explorer', 'folder', foldername)
                force_scan = True
            else:
                print("Bluemindo can't work without opening a music " +
                      "directory. Exiting…")
                exit(0)

            fcdialog.destroy()

        # Call database
        musicdb = MusicDatabase(self.userconf.config['Explorer']['folder'])

        # Do we scan for new files?
        if (bool(int(self.userconf.config['Explorer']['scan_at_startup'])) or
            force_scan):
            def do_scan():
                # Freeze user interface
                gldfile = join(self.functions.datadir, 'glade', 'loading.ui')
                win = gtk_builder()
                win.add_from_file(gldfile)
                box_content = win.get_object('box1')

                # Create an interface to help the user waiting for the job
                bluemindo = join(self.functions.datadir, 'image', 'bluemindo.png')
                img = win.get_object('image')
                cover_px = Pixbuf.new_from_file(bluemindo)
                idle_add(img.set_from_pixbuf, cover_px)

                idle_add(win.get_object('label').set_markup,
                         '<span size="x-large"><b>' +
                         _('Reloading music database.') + '</b></span>')

                idle_add(self.widgets[0][1].set_sensitive, False)
                idle_add(self.widgets[0][2].set_sensitive, False)
                idle_add(self.widgets[0][3].set_sensitive, False)
                idle_add(self.widgets[0][5].set_sensitive, False)
                idle_add(self.widgets[0][6].set_sensitive, False)
                idle_add(self.widgets[0][7].set_sensitive, False)
                idle_add(self.widgets[0][8].set_sensitive, False)

                idle_add(self.widgets[1].get_object('box1').add, box_content)

                lbl = win.get_object('label_info')
                idle_add(lbl.set_text,
                         _('Starting… Prepares to search for new files.'))

                # Update GUI
                box_content.show_all()
                self.widgets[1].get_object('box2').hide()

                # Do the scanning
                pb = win.get_object('progressbar')
                musicdb.scan(lbl, pb)

                # Show original GUI
                idle_add(self.widgets[0][1].set_sensitive, True)
                idle_add(self.widgets[0][2].set_sensitive, True)
                idle_add(self.widgets[0][3].set_sensitive, True)
                idle_add(box_content.hide)
                idle_add(self.widgets[1].get_object('box2').show_all)
                idle_add(self.create_view)

            thread = Thread(group=None, target=do_scan,
                            name='scanning', args=())
            thread.start()
        else:
            self.create_view()

        threads_leave()

    def create_view(self):
        # Call database
        musicdb = MusicDatabase(self.userconf.config['Explorer']['folder'])
        self.database = musicdb.load()

        self.albums_tree = []
        album_names = []
        album_iter = {}

        # Activate player buttons
        self.widgets[0][5].set_sensitive(True)
        self.widgets[0][6].set_sensitive(True)
        self.widgets[0][7].set_sensitive(True)
        self.widgets[0][8].set_sensitive(True)

        # Create the tree artists→albums→songs
        def unique(seq, keepstr=True):
            """This function ensures there are only unique values."""
            t = type(seq)
            if t in (str, str):
                t = (list, ''.join)[bool(keepstr)]
            seen = []
            return t(c for c in seq if not (c in seen or seen.append(c)))

        # Create the songs tree
        songs_tree = {}
        artists = []
        albums = []
        albums_dl = []

        for result in self.database:
            artists.append(result[1])
            albums.append((result[1], result[2]))

        artists = unique(artists)
        albums = unique(albums)

        for a in artists:
            songs_tree[a] = {}

        for a in albums:
            songs_tree[a[0]][a[1]] = []

        # Add songs
        for result in self.database:
            songs_tree[result[1]][result[2]].append(result)

        # Sort songs
        for artist in songs_tree.values():
            for album in artist.values():
                album.sort(key=lambda student: student[3])

        self.songs_tree = songs_tree

        i = 0
        for art in self.songs_tree:
            for alb in self.songs_tree[art]:
                album_names.append(alb)
                self.albums_tree.append({'album': alb, 'artist': art})
                i = i + 1

        # Sort everything
        self.albums_tree.sort(key=lambda item: item['album'].lower())
        self.albums_tree.sort(key=lambda item: item['artist'].lower())

        # Send the music tree to all extensions
        self.extensions.load_event('OnSongsTreeCreated', self.songs_tree)

        albums_without_cover = []
        artists_without_picture = []

        # Launch autocompletion now that the songs tree is generated
        def append_autocompletion(name, kind):
            fnf = join(self.functions.datadir, 'image', 'logo_head_big.png')

            if kind == 1:
                # Artist
                icon = 'face-smile-symbolic'

                pic = join(self.userconf.datadir, 'modules', 'explorer',
                           'artists', self.functions.get_hash(name, 'picture'))

                try:
                    if isfile(pic):
                        pxbf = Pixbuf.new_from_file_at_scale(pic, 70, 70, True)
                    else:
                        pxbf = Pixbuf.new_from_file_at_scale(fnf, 70, 70, True)
                        artists_without_picture.append(name)
                except GLIBError:
                    pxbf = Pixbuf.new_from_file_at_scale(fnf, 70, 70, True)

                dname = '<b>' + self.functions.view_encode(name, 99) + '</b>'

                infos = ('<b>' + _('Artist') + '</b>\n' +
                         _('%s albums in collection.' % ('<b>' +
                         str(len(self.songs_tree[name])) + '</b>')))

                add = 'blm.!ARTIST!'
                add_a = ''
                add_b = ''
            elif kind == 2:
                # Album
                icon = 'media-optical-symbolic'

                artist = name[0]
                name = name[1]

                cover = join(self.userconf.datadir, 'modules', 'player',
                             'covers', self.functions.get_hash(name, artist))
                if isfile(cover):
                    pxbf = Pixbuf.new_from_file_at_scale(cover, 70, 70, True)
                else:
                    pxbf = Pixbuf.new_from_file_at_scale(fnf, 70, 70, True)

                dname = ('<b>' + self.functions.view_encode(name, 99) +
                         '</b>\n<i>' + self.functions.view_encode(artist, 99) +
                         '</i>')

                length = 0
                songs = 0
                for song in self.songs_tree[artist][name]:
                    songs += 1
                    length += song[7]

                hlgth = self.functions.human_length(length)
                infos = (_('%s songs' % ('<b>' + str(songs) + '</b>')) + '\n' +
                         _('Total playing time: %s.' % ('<i>' + hlgth + '</i>')
                        ))

                self.cur_pxbf = pxbf

                add = artist
                add_a = ''
                add_b = ''
            elif kind == 3:
                # Song
                icon = 'media-record-symbolic'

                artist = name[1]
                album = name[2]

                add = name[8]
                add_a = artist
                add_b = album

                name = name[0]

                dname = ('<b>' + self.functions.view_encode(name, 99) +
                         '</b>\n<i>' + self.functions.view_encode(artist, 99) +
                         ' - ' + self.functions.view_encode(album, 99) +
                         '</i>')

                infos = '<b>' + _('Song') + '</b>'

                pxbf = self.cur_pxbf

            self.completion_model.append([pxbf, dname, infos, icon, name, add,
                                          add_a, add_b])

        self.completion_model.clear()

        for a in artists:
            append_autocompletion(a, 1)

        for a in albums:
            append_autocompletion(a, 2)

            for sng in self.songs_tree[a[0]][a[1]]:
                append_autocompletion(sng, 3)

        # Show albums in the main explorer view
        for alb in self.albums_tree:
            bdir = join(self.userconf.datadir, 'modules', 'player', 'covers')
            album = alb['album']
            artist = alb['artist']

            cover = join(bdir, self.functions.get_hash(album, artist))
            if isfile(cover):
                cover_px = Pixbuf.new_from_file_at_scale(cover, 150, 150, True)
            else:
                albums_without_cover.append([artist, album])
                cover_px = Pixbuf.new_from_file(join(self.functions.datadir,
                                                'image', 'logo_head_big.png'))

            self.albummodel.append([cover_px, '<b>' +
                                   self.functions.view_encode(album) +
                                   '</b>\n<span foreground="grey">' +
                                   self.functions.view_encode(artist) +
                                   '</span>',
                                   artist, album])

        # Retrieve album covers
        lastfm = LastFm()
        thread = Thread(group=None, target=lastfm.get_albums_pictures,
                        name='coverart',
                        kwargs={'albums': albums_without_cover})
        thread.start()

        # Retrieve artist pictures
        thread = Thread(group=None, target=lastfm.get_artists_pictures,
                        name='coverart',
                        kwargs={'artists': artists_without_picture})
        thread.start()


    def on_item_activated(self, icon_view, path):
        treeiter = self.albumfilter.get_iter(path)
        album = self.albumfilter.get_value(treeiter, 3)
        artist = self.albumfilter.get_value(treeiter, 2)

        if self.albumpanel is None:
            glade_album = join(self.functions.datadir, 'glade', 'albumview.ui')
            box = gtk_builder()
            box.add_from_file(glade_album)

            self.widgets[1].get_object('box6').add(box.get_object('box1'))
            self.albumpanel = box

        self.albumpanel.get_object('label_album').set_text(
                                          album)
        self.albumpanel.get_object('label_artist').set_text(
                                          artist)

        bdir = join(self.userconf.datadir, 'modules', 'player', 'covers')
        cover = join(bdir, self.functions.get_hash(album, artist))
        if isfile(cover):
            cover_px = Pixbuf.new_from_file_at_scale(cover, 180, 180, True)
        else:
            cover_px = Pixbuf.new_from_file(join(self.functions.datadir,
                                            'image', 'logo_head_big.png'))

        self.albumpanel.get_object('album_cover').set_from_pixbuf(cover_px)

        try:
            self.albumpanel.get_object('button_play').disconnect(self.curp)
            self.albumpanel.get_object('button_add').disconnect(self.curq)
        except TypeError:
            pass

        def play_album(wdg, album):
            self.play('album', album)

        def queue_album(wdg, album):
            # Arguments order: artist, album
            self.queue('album', album)

        def change_cover(wdg, album):
            artist_name, album_name = album

            fcdialog = FileChooserDialog(
                        title=_('Change the cover picture for this album'),
                        buttons=(_('Select'), ResponseType.OK))

            fcdialog.set_transient_for(self.widgets[0][11])
            response = fcdialog.run()
            if response == ResponseType.OK:
                filename = fcdialog.get_filename()

                datadir = self.userconf.datadir
                hash_a = self.functions.get_hash(album_name, artist_name)
                pictures_dir = join(datadir, 'modules', 'player', 'covers')
                album_file = join(pictures_dir, hash_a)

                copyfile(filename, album_file)

                new = Pixbuf.new_from_file_at_scale(album_file, 180, 180, True)
                self.albumpanel.get_object('album_cover').set_from_pixbuf(new)

            fcdialog.destroy()

        self.curp = self.albumpanel.get_object('button_play').connect(
                                               'clicked', play_album,
                                               [artist, album])

        self.curq = self.albumpanel.get_object('button_add').connect(
                                               'clicked', queue_album,
                                               [artist, album])

        self.curc = self.albumpanel.get_object('button_cover').connect(
                                               'clicked', change_cover,
                                               [artist, album])

        def close(wdg):
            if self.albumpanel is not None:
                self.albumpanel.get_object('box1').hide()

        self.albumpanel.get_object('button_close').connect('clicked', close)

        songs = []
        for song in self.songs_tree[artist][album]:
            track = song[6]
            title = song[0]
            length = song[7]
            filename = song[8]

            songs.append([track, title, length, [title,
                                                 album,
                                                 artist,
                                                 filename]])

        songs.sort(key=lambda item: item[0])
        i = 0
        a = -1
        previous_column = 0

        grid_songs = self.albumpanel.get_object('grid_songs')
        grid_songs.set_size_request(-1, 200)

        try:
            kids = grid_songs.get_children()
            for kid in kids:
                grid_songs.remove(kid)
        except IndexError:
            pass

        for song in songs:
            i += 1
            a += 1

            song_event = EventBox(name='styledbox')
            song_event.set_can_focus(True)
            song_wdg = Box(spacing=0)
            song_event.add(song_wdg)

            display = Display.get_default()
            screen = display.get_default_screen()

            css_provider = CssProvider()
            css_stylesheet = """
            #stylehover
            {
                background-color: #cccccc;
            }
            
            #stylebasic
            {
                background-color: @bg_color;
            }"""
            css_provider.load_from_data(bytes(css_stylesheet.encode()))
            context = StyleContext()
            context.add_provider_for_screen(screen,
                        css_provider, STYLE_PROVIDER_PRIORITY_APPLICATION)

            def enter(wdg, ka):
                wdg.set_name('stylehover')

            def leave(wdg, ka):
                wdg.set_name('stylebasic')

            def click(wdg, ka, song):
                play(wdg, song)

            def queue(wdg, song):
                # Arguments order: title, artist, album, file.
                self.queue('song', [song[0], song[2], song[1], song[3]])

            def play(wdg, song):
                # Arguments order: title, artist, album, file.
                self.play('song', [song[0], song[2], song[1], song[3]])

            song_event.connect('enter_notify_event', enter)
            song_event.connect('leave_notify_event', leave)
            song_event.connect('button-press-event', click, song[3])

            song_tr = Label()
            song_tr.set_markup('<span foreground="grey">' + str(song[0])
                               + '</span>')
            song_tr.set_width_chars(3)
            song_wdg.pack_start(song_tr, False, True, 0)

            song_ti = Label()
            song_ti.set_markup('<b>' + self.functions.view_encode(song[1], 22)
                               + '</b>')
            song_ti.set_alignment(0.0, 0.5)
            song_ti.set_size_request(190, -1)
            song_wdg.pack_start(song_ti, False, False, 0)

            length = self.functions.human_length(song[2])
            song_le = Label()
            song_le.set_markup('<span foreground="grey">' + length
                               + '</span>')
            song_le.set_width_chars(5)
            song_wdg.pack_start(song_le, False, True, 0)

            song_add = Button.new_from_icon_name('list-add-symbolic', 0)
            song_add.set_property('relief', 2)
            song_add.set_size_request(14, 14)
            song_add.connect('clicked', queue, song[3])
            song_wdg.pack_start(song_add, False, False, 0)

            song_play = Button.new_from_icon_name('media-playback-start-symbolic', 0)
            song_play.set_property('relief', 2)
            song_play.connect('clicked', play, song[3])
            song_wdg.pack_start(song_play, False, False, 0)

            if i <= len(songs)/2:
                column = 0
                previous_column = 0
                row = a
            else:
                if previous_column == 0:
                    a = 0
                column = 1
                previous_column = 1
                row = a

            grid_songs.attach(song_event, column, row, 1, 1)
            song_event.show_all()
            self.albumpanel.get_object('box1').show()


    def play(self, kind, what):
        if kind == 'album':
            songs = []
            original_songs = self.songs_tree[what[0]][what[1]]

            original_songs.sort(key=lambda item: item[6])
            for song in original_songs:
                # Arguments order: title, artist, album, file.
                songs.append([song[0], song[1], song[2], song[8]])

            self.extensions.load_event('OnPlayNewAlbum', songs)
        else:
            self.extensions.load_event('OnPlayNewSong', what)

    def queue(self, kind, what):
        if kind == 'album':
            self.extensions.load_event('OnAlbumQueued', what)
        else:
            self.extensions.load_event('OnSongQueued', what)

    def shuffle_song_asked(self):
        if len(self.database) > 1:
            index = randrange(len(self.database))
            song_inf = self.database[index]

            song = [song_inf[0], song_inf[1],
                    song_inf[2], song_inf[8]]

            self.extensions.load_event('OnPlayNewSong', song)
