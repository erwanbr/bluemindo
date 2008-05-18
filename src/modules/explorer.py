# -*- coding: utf-8 -*-

#  Bluemindo (Base plugins)
#  explorer.py

#    Bluemindo: A really simple and powerfull audio player in GTK.
#    Copyright (C) 2007-2008  Erwan Briand

#    This program is free software: you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation version 3 of the License.

#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU General Public License for more details.

#    You should have received a copy of the GNU General Public License
#    along with this program.  If not, see <http://www.gnu.org/licenses/>.

from gettext import gettext as _
from thread import start_new_thread
from threading import Thread as pythread
from gobject import idle_add, timeout_add, TYPE_STRING as gString
from gtk.gdk import Pixbuf as gPixbuf, pixbuf_new_from_file, INTERP_BILINEAR
from gtk import (STOCK_DIRECTORY, STOCK_CDROM, STOCK_FILE, TreeStore,
                 CellRendererText, TreeViewColumn, CellRendererPixbuf,
                 ICON_SIZE_MENU, ListStore, TREE_VIEW_COLUMN_FIXED,
                 WIN_POS_CENTER_ALWAYS)
from gtk.glade import XML as glade_XML
from os.path import join, isdir, isfile, expanduser
from os import makedirs, walk
from re import compile as re_compile
from pickle import load as pickle_load, dump as pickle_dump
from operator import itemgetter as operator_itemgetter
import tagpy
import ConfigParser

from common.config import ConfigLoader
from common.functions import Functions

class Explorer:
    def __init__(self, plugin):
        self.plugin = dict({'name': 'Explorer',
                            'description': _('You can configure here how to '
                                             'explore your songs.'),
                            'logo': STOCK_DIRECTORY,
                            'configurable': True})

        plugin.connect('OnBluemindoStarted', self.loadplugin)
        plugin.connect('OnModuleConfiguration', self.loadconfig)
        plugin.connect('OnMenuRefreshPressed', self.refresh)
        
        self.instance_plugin = plugin
        
        config = ConfigLoader()
        self.plugin_conf = join(config.confdir, 'modules', 'explorer')
        if not isdir(self.plugin_conf):
            makedirs(self.plugin_conf)

        self.configfile = ConfigParser.ConfigParser()
        self.configfile_ = self.plugin['name'] + '.cfg'

        self.plugin_data = join(config.datadir, 'modules', 'explorer')
        if not isdir(self.plugin_data):
            makedirs(self.plugin_data)

        self.player_data = join(config.datadir, 'modules', 'player')

        self.functions = Functions()

    def loadplugin(self, glade):
        if isfile(join(self.plugin_conf, self.configfile_)):
            self.widgets = glade
            glade.get_widget('label4').hide()
            pbar = glade.get_widget('progressbar1')
            pbar.set_text(_('Loading music'))
            
            self.configfile.read(join(self.plugin_conf, self.configfile_))
            form0 = self.configfile.get(self.plugin['name'], 'folder')
            form1 = self.configfile.get(self.plugin['name'], 'scan')
            form2 = self.configfile.get(self.plugin['name'], 'mode')

            start_new_thread(self.addsongstotree, (form0, form1, form2, glade))

        else:
            glade.get_widget('hpaned1').hide()
            glade.get_widget('hbox4').hide()
            glade.get_widget('menu-refresh').set_sensitive(False)
            glade.get_widget('label4').set_text(
                _('You should configure the Explorer module.'))

    def refresh(self, glade):
        glade.get_widget('progressbar1').show()
        timeout_can_run = False
        form0 = self.configfile.get(self.plugin['name'], 'folder')
        form2 = self.configfile.get(self.plugin['name'], 'mode')

        start_new_thread(self.addsongstotree, (form0, 'True', form2, glade))

    def addsongstotree(self, folder, scanatstartup, viewmode, widgets):
        timeout_can_run = True
        pbar = widgets.get_widget('progressbar1')
        sbar = widgets.get_widget('statusbar1')
        tview = widgets.get_widget('treeview1')

        if viewmode == 'True':
            widgets.get_widget('vbox2').hide()
            widgets.get_widget('hbox6').show()
        elif viewmode == 'False':
            widgets.get_widget('vbox2').show()
            widgets.get_widget('hbox6').hide()

        def unique(seq, keepstr=True):
            t = type(seq)
            if t in (str, unicode):
                t = (list, ''.join)[bool(keepstr)]
            seen = []
            return t(c for c in seq if not (c in seen or seen.append(c)))
    
        def song_sort(x, y):
            if x['track'] == y['track']:
                return 0
            elif x['track'] < y['track']:
                return -1
            else:
                return 1

        def add_to_playlist(tview, path, column, songs):
            def remove_tags(txt):
                txt = txt.replace('<b>', '')
                txt = txt.replace('</b>', '')
                txt = txt.replace('<i>', '')
                txt = txt.replace('</i>', '')
                return unicode(txt)

            (mod, iter_) = tview.get_selection().get_selected()
            
            self.configfile.read(join(self.plugin_conf, self.configfile_))
            form2 = self.configfile.get(self.plugin['name'], 'mode')
            if not form2 == 'True':
                iter_has_depth = tview.get_model().iter_depth(iter_)
            
                if iter_has_depth == 0:
                    artist_ = remove_tags(mod.get_value(iter_, 1))

                    for as_ in songs:
                        if artist_ == as_:
                            self.instance_plugin.load_event('OnArtistSelected',
                                                        artist_, songs)
                
                elif iter_has_depth == 1:
                    artist = tview.get_model().iter_parent(iter_)

                    artist_ = remove_tags(mod.get_value(artist, 1))
                    album_ = remove_tags(mod.get_value(iter_, 1))
                
                    for au in songs[artist_]:
                        if album_ == au:
                            self.instance_plugin.load_event('OnAlbumSelected',
                                                        album_, artist_, songs)
                
                elif iter_has_depth == 2:
                    album = tview.get_model().iter_parent(iter_)
                    artist = tview.get_model().iter_parent(album)

                    song_ = remove_tags(mod.get_value(iter_, 1))
                    artist_ = remove_tags(mod.get_value(artist, 1))
                    album_ = remove_tags(mod.get_value(album, 1))
    
                    for sg in songs[artist_][album_]:
                        if song_ == sg['title']:
                            self.instance_plugin.load_event(
                            'OnSongSelected', sg['title'], sg['album'],
                            sg['artist'], sg['track'], sg['length'], sg['file'])
            else:
                (_mod, _iter_) = self.widgets.get_widget(
                               'treeview3').get_selection().get_selected()
                album_ = unicode(mod.get_value(iter_, 1))
                artist_ = unicode(_mod.get_value(_iter_, 0))
                sgs = songs[artist_]
                
                for au in sgs:
                    if album_ == au:
                        self.instance_plugin.load_event('OnAlbumSelected',
                                                        album_, artist_, songs)

        def browse_artist(selection, songs, treestore_, column):
            if selection:
                (mod, iter_) = selection.get_selected()
                if iter_:
                    artist = unicode(mod.get_value(iter_, 0))

                    treestore_.clear()
                    items = songs[artist].items()
                    items.sort()
                    items_sort = [key for key, value in items]

                    nb = 0
                    for album_ in items_sort:
                        nb = nb + len(songs[artist][album_])
                
                        _file = join(self.player_data,
                                    self.functions.get_hash(album_, artist)
                                                            + '.covers')
                        if isfile(_file):
                            icon = pixbuf_new_from_file(_file)
                        else:
                            icon = pixbuf_new_from_file(
                                        '../data/image/logo_head_big.png')
    
                        icon = icon.scale_simple(32, 32, INTERP_BILINEAR)
                        treestore_.append((icon, '%s' % album_,
                                          ('<b>%s</b>'
                                            %
                                            len(songs[artist][album_])
                                         )))
    
                    column.set_title('%s albums (%s songs)' % (
                                                            len(songs[artist]),
                                                            nb))
            else: ## This part is a little buggy
                albums = []

                i = 0
                n = -1
                for art in songs:
                    for alb in songs[art]:
                        albums.append({'album': alb, 'artist': art})
                        i = i + 1
                        n = n + len(songs[art][alb])

                albums.sort()

                #print albums
                #print i
                #print n

                column.set_title('%s albums (%s songs)' % (i, n))

                for alb in albums:
                    album_ = alb['album']
                    artist = alb['artist']
                    
                    _file = join(self.player_data, 
                            self.functions.get_hash(album_, artist) + '.covers')

                    if isfile(_file):
                        icon = pixbuf_new_from_file(_file)
                    else:
                        icon = pixbuf_new_from_file(
                                              '../data/image/logo_head_big.png')
    
                    icon = icon.scale_simple(32, 32, INTERP_BILINEAR)
                    treestore_.append((icon, '%s' % album_,
                                      ('<b>%s</b>' % len(songs[artist][album_])
                                      )))

        def load_artist(tview, path, column, songs):
            (mod, iter_) = tview.get_selection().get_selected()
            artist = unicode(mod.get_value(iter_, 0))

            for as_ in songs:
                if artist == as_:
                    self.instance_plugin.load_event('OnArtistSelected',
                                                    artist, songs)

        def do_work(base, tview):
            items = base.items()
            items.sort()
            items_sort = [key for key, value in items]

            if not viewmode == 'True':
                treestore = TreeStore(gPixbuf, gString)
            
                column = TreeViewColumn()

                render_pixbuf = CellRendererPixbuf()
                column.pack_start(render_pixbuf, expand=False)
                column.add_attribute(render_pixbuf, 'pixbuf', 0)

                render_text = CellRendererText()
                column.pack_start(render_text, expand=True)
                column.add_attribute(render_text, 'markup', 1)

                tview.set_model(treestore)
                tview.append_column(column)
                tview.connect('row-activated', add_to_playlist, base)
                treestore.clear()

                for artist in items_sort:
                    logo = tview.render_icon(STOCK_DIRECTORY, ICON_SIZE_MENU)
                    t = treestore.append(None, (logo, '<b>%s</b>' % artist))
                
                    for album in base[artist].keys():
                        logo = tview.render_icon(STOCK_CDROM, ICON_SIZE_MENU)
                        u = treestore.append(t, (logo, '<i>%s</i>' % album))
                    
                        for song in base[artist][album]:
                            logo = tview.render_icon(STOCK_FILE, ICON_SIZE_MENU)
                            v = treestore.append(u, (logo, song['title']))

            else:
                ## Album
                treestore_ = ListStore(gPixbuf, gString, gString)
                albumview = self.widgets.get_widget('treeview4')
                albumview.set_model(treestore_)
                albumview.set_rules_hint(True)
                albumview.connect('row-activated', add_to_playlist, base)

                render_pixbuf_ = CellRendererPixbuf()
                render_text_ = CellRendererText()

                column0 = TreeViewColumn()
                column0.pack_start(render_pixbuf_, expand=False)
                column0.add_attribute(render_pixbuf_, 'pixbuf', 0)
                albumview.append_column(column0)
                
                column1 = TreeViewColumn()
                column1.pack_start(render_text_, expand=True)
                column1.add_attribute(render_text_, 'markup', 1)
                column1.set_min_width(250)
                column1.set_expand(True)
                column1.set_sizing(TREE_VIEW_COLUMN_FIXED)
                albumview.append_column(column1)
                col = column1

                column2 = TreeViewColumn()
                column2.pack_start(render_text_, expand=False)
                column2.add_attribute(render_text_, 'markup', 2)
                albumview.append_column(column2)

                ## Artist
                treestore = ListStore(gString, gString)
                artistview = self.widgets.get_widget('treeview3')
                artistview.set_model(treestore)
                artistview.set_rules_hint(True)
                artistview.connect('row-activated', load_artist, base)
                artistview.get_selection().connect('changed', browse_artist,
                                                   base, treestore_, column1)

                column0 = TreeViewColumn()
                column0.pack_start(render_text_, expand=True)
                column0.add_attribute(render_text_, 'markup', 0)
                column0.set_min_width(280)
                column0.set_expand(True)
                column0.set_sizing(TREE_VIEW_COLUMN_FIXED)
                artistview.append_column(column0)

                column1 = TreeViewColumn()
                column1.pack_start(render_text_, expand=False)
                column1.add_attribute(render_text_, 'markup', 1)
                artistview.append_column(column1)

                treestore.clear()
                treestore_.clear()

                ni = -1
                for artist in items_sort:
                    nb = 0
                    for alb in base[artist]:
                        nb = nb + len(base[artist][alb])
                    treestore.append(('%s' % artist, 
                                      '<b>%s</b>' % nb))
                    ni = ni + nb

                column0.set_title('%s artists (%s songs)' % (len(base), ni))
                browse_artist(None, base, treestore_, col)

        def create_song_base(songs):
            base = {}
        
            artists= []
            albums = []
            
            for song in songs:
                artists.append(song['artist'])
                albums.append((song['artist'], song['album']))
        
            artists = unique(artists)
    
            albums = unique(albums)

            for a in artists:
                base[a] = {}

            for a in albums:
                base[a[0]][a[1]] = []
    
            for s in songs:
                base[s['artist']][s['album']].append(s)
    
            for artist in base.values():
                for album in artist.values():
                    album.sort(song_sort)

            return base
    
        def timeout(pbar):
            if timeout_can_run:
                pbar.pulse()
                return True
    
        def pbarfraction(pbar, fraction):
            pbar.set_fraction(fraction)
            return True
    
        def push_to_status(args):
            args[0].push(0, args[1])
    
        timeout_add(100, timeout, pbar)

        def scan():
            list_songs = list()
            extlist = ('flac', 'ogg', 'mp3')
            for extension in extlist:
                fileregxp = re_compile('.+\.' + extension + '$')
                for (dir_, rep, files) in walk(folder):
                    for file_ in files:
                        if fileregxp.match(file_):
                            filename = join(dir_, file_)
                            list_songs.append(filename)

            idle_add(pbar.set_text, '0/' + str(len(list_songs) - 1))
            pbarfraction(pbar, 0)

            list_songs_with_tags = []
            i = 0
            for file_ in list_songs:
                try:
                    filet = tagpy.FileRef(file_)
                    tag_retrieve = True
                except:
                    tag_retrieve = False
            
                if tag_retrieve:
                    tags_ = filet.tag()
                    audi_ = filet.audioProperties()

                    if not tags_.title == '':
                        title = tags_.title.replace('&', '&amp;')
                    else:
                        title = _('None')

                    if not tags_.artist == '':
                        artist = tags_.artist.replace('&', '&amp;')
                    else:
                        artist = _('None')

                    if not tags_.album == '':
                        album = tags_.album.replace('&', '&amp;')
                    else:
                        album = _('None')

                    song = { 'file': file_,
                             'artist': artist,
                             'title': title,
                             'album': album,
                             'track': tags_.track,
                             'length': audi_.length,
                           }
                    list_songs_with_tags.append(song)
                                    
                    pbarfraction(pbar, i / ( len(list_songs) - 1.0 ) )
                    idle_add(pbar.set_text,
                             str(i) + '/' + str(len(list_songs) - 1))
                    i += 1

            return list_songs_with_tags, list_songs
            
        def serialize_save(list_songs_with_tags, list_songs):
            file0 = open(join(self.plugin_data, 'songs_tags'), 'wb')
            pickle_dump(list_songs_with_tags, file0, -1)
            file0.close()

            file1 = open(join(self.plugin_data, 'songs'), 'wb')
            pickle_dump(list_songs, file1, -1)
            file1.close()

        def serialize_get():
            file0 = open(join(self.plugin_data, 'songs_tags'), 'rb')
            list_songs_with_tags = pickle_load(file0)
            file0.close()

            file1 = open(join(self.plugin_data, 'songs'), 'rb')
            list_songs = pickle_load(file1)
            file1.close()
            
            return list_songs_with_tags, list_songs

        def load(list_songs_with_tags):
            idle_add(pbar.set_text, _('Building tree'))
            do_work(create_song_base(list_songs_with_tags), tview)
            
            idle_add(push_to_status,
                     (sbar, _('All your %s songs have been imported!' %
                              str(len(list_songs) - 1))))
            idle_add(pbar.hide)

        if (scanatstartup == 'True' or
            not (isfile(join(self.plugin_data, 'songs_tags')) and
                 isfile(join(self.plugin_data, 'songs')))):
            timeout_can_run = False
            list_songs_with_tags, list_songs = scan()
            serialize_save(list_songs_with_tags, list_songs)
            load(list_songs_with_tags)
        else:
            list_songs_with_tags, list_songs = serialize_get()
            load(list_songs_with_tags)

        return

    def loadconfig(self, module):
        if module == self.plugin['name']:
            try:
                self.configfile.read(join(self.plugin_conf, self.configfile_))
                form0 = self.configfile.get(self.plugin['name'], 'folder')
                form1 = self.configfile.get(self.plugin['name'], 'scan')
                form2 = self.configfile.get(self.plugin['name'], 'mode')
                file_exist = True
            except:
                file_exist = False

            widgets = glade_XML('modules/explorer.glade', 'window1',
                                domain='bluemindo')
            
            window = widgets.get_widget('window1')
            window.set_position(WIN_POS_CENTER_ALWAYS)
            window.set_title(_('Explorer preferences'))
            
            widgets.get_widget('label2').set_alignment(0, 0.5)
            widgets.get_widget('label4').set_alignment(0, 0.5)
            widgets.get_widget('label5').set_alignment(0, 0.5)
            
            fcbutton = widgets.get_widget('filechooserbutton1')
            chkbox = widgets.get_widget('checkbutton1')
            tglmode = widgets.get_widget('togglebutton1')
            
            if file_exist:
                fcbutton.set_current_folder(form0)

                if form1 == 'True':
                    chkbox.activate()

                if form2 == 'True':
                    tglmode.set_active(1)
                elif form2 == 'False':
                    tglmode.set_active(0)
            else:
                fcbutton.set_current_folder(expanduser('~'))
                tglmode.set_active(0)

            widgets.get_widget('button-validate').connect('clicked',
                                                          self.writeconfig,
                                                          window, fcbutton,
                                                          chkbox, tglmode)

    def writeconfig(self, widget, window, fcbutton, chkbox, tglmode):
        window.hide()
        form0 = fcbutton.get_filename()
        form1 = chkbox.get_active()
        form2 = tglmode.get_active()

        try:
            self.configfile.add_section(self.plugin['name'])
        except:
            pass
        self.configfile.set(self.plugin['name'], 'folder', form0)
        self.configfile.set(self.plugin['name'], 'scan', form1)
        self.configfile.set(self.plugin['name'], 'mode', form2)

        self.configfile.write(open(join(self.plugin_conf, self.configfile_),
                                   'w'))

        pythread(None, self.addsongstotree, None,
                       (form0, form1, form2, self.widgets), {}).start()
