# -*- coding: utf-8 -*-

#  Bluemindo (Base plugins)
#  playlist.py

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
from os.path import join, isdir, isfile, expanduser
from os import makedirs, remove
from gtk import (STOCK_INDEX, ListStore, CellRendererText, TreeViewColumn,
                 CellRendererPixbuf, ICON_SIZE_LARGE_TOOLBAR,
                 TREE_VIEW_COLUMN_FIXED, WIN_POS_CENTER_ALWAYS)
from gtk.glade import XML as glade_XML
from gobject import TYPE_STRING as gString, TYPE_INT as gInt
from pickle import load as pickle_load, dump as pickle_dump
from random import shuffle as random_shuffle, randrange as random_randrange
from pickle import load as pickle_load
import ConfigParser
import tagpy

from common.config import ConfigLoader
from common.functions import Functions

class Playlist:
    def __init__(self, plugin):   
        self.plugin = dict({'name': 'Playlist',
                            'description': _('You can configure the '
                                             'comportment of the playlist.'),
                            'logo': STOCK_INDEX,
                            'configurable': True})

        plugin.connect('OnBluemindoStarted', self.loadplugin)
        plugin.connect('OnModuleConfiguration', self.loadconfig)
        plugin.connect('OnSongSelected', self.handler_song)
        plugin.connect('OnAlbumSelected', self.handler_album)
        plugin.connect('OnArtistSelected', self.handler_artist)
        plugin.connect('OnPlayPressedWithoutQueue', self.play_item)
        plugin.connect('OnBluemindoQuitted', self.dump_playlist)
        
        self.instance_plugin = plugin
        
        config = ConfigLoader()
        self.plugin_conf = join(config.confdir, 'modules', 'playlist')
        if not isdir(self.plugin_conf):
            makedirs(self.plugin_conf)

        self.configfile = ConfigParser.ConfigParser()
        self.configfile_ = self.plugin['name'] + '.cfg'
        
        if not isfile(join(self.plugin_conf, self.configfile_)):
            self.write_default_config()

        conf_ = self.configfile.read(join(self.plugin_conf, self.configfile_))
        
        _rpt_ = self.configfile.get(self.plugin['name'], 'repeat')
        if _rpt_ == 'True':
            self.repeat_mode = True
        elif _rpt_ == 'False':
            self.repeat_mode = False

        self.plugin_data = join(config.datadir, 'modules', 'playlist')
        self.plugin_data_ = join(config.datadir, 'modules')
        if not isdir(self.plugin_data):
            makedirs(self.plugin_data)

        self.functions = Functions()

    def loadplugin(self, glade):
        self.glade = glade
        self.playlist = []
        self.instance_plugin.load_event('OnPlaylistContentAnswer',
                                        self.playlist)

        self.is_track = self.configfile.get(self.plugin['name'], 'columntrack')
        self.is_length = self.configfile.get(self.plugin['name'],
                                             'columnlength')
        self.is_backup = self.configfile.get(self.plugin['name'], 'backup')
        is_repeat = self.configfile.get(self.plugin['name'], 'repeat')
        
        def width_calculator(percent, total):
            return int(total / 100. * percent)
        
        btn_clear = glade.get_widget('tool-clear')
        btn_shuffle = glade.get_widget('tool-shuffle')
        btn_repeat = glade.get_widget('tool-repeat')

        if is_repeat == 'True':
            glade.get_widget('tool-repeat').set_active(True)
        elif is_repeat == 'False':
            glade.get_widget('tool-repeat').set_active(False)
        
        btn_clear.connect('clicked', self.clear_playlist)
        btn_shuffle.connect('clicked', self.shuffle_playlist)
        btn_repeat.connect('clicked', self.repeat)

        glade.get_widget('entry1').connect('key-press-event',
                                                 self.playlistfilter)
        glade.get_widget('toolbutton5').connect('clicked',
                                                 self.clearfilter)


        liststore = ListStore(gInt, gString, gString, gString, gString)

        treeview = glade.get_widget('treeview2')
        treeview.set_model(liststore)
        treeview.set_rules_hint(True)
        treeview.set_headers_clickable(True)
        tvwidth = treeview.get_allocation().width
        treeview.connect('row-activated', self.select_song_in_playlist)

        def add_columns(title, width, mom, i, show=True):
            column = TreeViewColumn()
            column.set_title(title)
            
            if mom:
                column.set_min_width(width)
                column.set_expand(True)
                column.set_sizing(TREE_VIEW_COLUMN_FIXED)
            else:
                column.set_max_width(width)

            render_text = CellRendererText()
            column.pack_start(render_text, expand=True)
            column.add_attribute(render_text, 'markup', i)
            column.set_clickable(True)
            column.connect('clicked', self.reorderbycolumn, i, liststore)
            
            if not show:
                column.set_visible(False)
            
            treeview.append_column(column)
    
        if self.is_track == 'True':
            showt = True
        else:
            showt = False

        if self.is_length == 'True':
            showl = True
        else:
            showl = False
        
        add_columns(_('#'), width_calculator(6., tvwidth), False, 0, showt)
        add_columns(_('Song'), width_calculator(31., tvwidth), True, 1)
        add_columns(_('Artist'), width_calculator(27., tvwidth), True, 2)
        add_columns(_('Album'), width_calculator(27., tvwidth), True, 3)
        add_columns(_('Length'), width_calculator(9., tvwidth), False, 4, showl)

        if isfile(join(self.plugin_data, 'playlist')):

            if self.is_backup == 'False':
                remove(join(self.plugin_data, 'playlist'))
            else:
                file_ = open(join(self.plugin_data, 'playlist'), 'rb')
                self.playlist = pickle_load(file_)
                file_.close()
            
                n = 0

                tview = glade.get_widget('treeview2')
                tstore = tview.get_model()
                
                for sg in self.playlist:
                    tstore.append((sg[3], sg[0], sg[1], sg[2], sg[4]))
                    
                    n += 1
                
                glade.get_widget('statusbar1').push(
                    0, _('Playlist restored (%s songs).' % ( n ) ))

    def reorderbycolumn(self, treeviewcolumn, cid, liststore):
        # Reorder songs by column
        songs = self.playlist

        if cid == 0:
            songs.sort(lambda x,y:cmp(x[3],y[3]))
        elif cid == 1:
            songs.sort(lambda x,y:cmp(x[0],y[0]))
        elif cid == 2:
            songs.sort(lambda x,y:cmp(x[2],y[2]))
        elif cid == 3:
            songs.sort(lambda x,y:cmp(x[1],y[1]))
        elif cid == 4:
            songs.sort(lambda x,y:cmp(x[4],y[4]))

        liststore.clear()
        self.playlist = songs
        for sg in self.playlist:
            liststore.append((sg[3], sg[0], sg[1],
                              sg[2], self.functions.great_length(sg[4])))

    def clearfilter(self, button):
        self.glade.get_widget('entry1').set_text('')

    def playlistfilter(self, entry, event):
        search = entry.get_text()

    def clear_playlist(self, widget):
        # Clear playlist
        self.glade.get_widget('treeview2').get_model().clear()
        self.playlist[:] = []

    def shuffle_playlist(self, widget):
        # Shuffle the playlist
        past = self.playlist
        index = range(0, len(past))
        random_shuffle(index)

        # Reorder the TreeModel
        if len(index) > 1:
            self.glade.get_widget('treeview2').get_model().reorder(index)

        previous = range(0, len(past))
        new_playlist = [[]] * len(index)

        # Reorder the playlist
        i = 0
        for _id_ in previous:
            new_playlist[_id_] = past[index[i]]
            i = i + 1

        # Save
        self.playlist = new_playlist

        # Send the new playlist to modules
        self.instance_plugin.load_event('OnPlaylistContentAnswer',
                                        self.playlist)

    def repeat(self, widget):
        # Enable or disable Repeat mode
        _repeat = widget.get_active()
        
        self.configfile.set(self.plugin['name'], 'repeat', _repeat)
        self.configfile.write(open(join(self.plugin_conf, self.configfile_),
                                   'w'))
        
        if _repeat == 'True':
            self.repeat_mode = True
        elif _repeat == 'False':
            self.repeat_mode = False

    def select_song_in_playlist(self, widget, a, b):
        # Play a song in the playlist
        self.play_item()

    def play_item(self):
        # Load a song
        treeview = self.glade.get_widget('treeview2')
        (mod, iter_) = treeview.get_selection().get_selected()

        if not treeview.get_selection().get_selected()[1] == None:
            track = mod.get_value(iter_, 0)
            name = mod.get_value(iter_, 1)
            artist = mod.get_value(iter_, 2)
            album = mod.get_value(iter_, 3)
            length = mod.get_value(iter_, 4)

            for n in self.playlist:
                if (n[0] == unicode(name) and n[1] == unicode(album) and
                    n[2] == unicode(artist)):
                    self.glade.get_widget('hscale1').set_value(0)
                    self.glade.get_widget('hscale1').set_range(0, float(n[4]))
                    self.instance_plugin.load_event('OnPlayNewSong', n)
        else:
            file_ = open(join(self.plugin_data_, 'explorer', 'songs'), 'rb')
            list_songs = pickle_load(file_)
            file_.close()
            
            index = random_randrange(len(list_songs) - 1)
            song = list_songs[index]

            try:
                filetag = tagpy.FileRef(song)
                tag_retrieve = True
            except:
                tag_retrieve = False
            
            if tag_retrieve:
                tags = filetag.tag()
                audi = filetag.audioProperties()
                
                _song = [tags.title, tags.album, tags.artist, tags.track,
                         audi.length, song]
                self.glade.get_widget('hscale1').set_value(0)
                self.glade.get_widget('hscale1').set_range(0,
                                                           float(audi.length))

                # Sending start song event
                self.instance_plugin.load_event('OnPlayNewSong', _song)

    def handler_song(self, song_tag):
        title = song_tag[0]
        album = song_tag[1]
        artist = song_tag[2]
        track = song_tag[3]
        length = song_tag[4]
        file_ = song_tag[5]

        sg_ = (title, album, artist, track, length, file_)
        if not sg_ in self.playlist:
            tview = self.glade.get_widget('treeview2')
            tstore = tview.get_model()

            iter_ = tstore.append((track, title, artist, album,
                                   self.functions.great_length(length)))
            tview.get_selection().select_iter(iter_)
                
            self.playlist.append((title, album, artist, track, length, file_))
        
            self.glade.get_widget('statusbar1').push(
                0, _('Added song %(title)s from %(artist)s to playlist.' % {'title': title, 'artist': artist}))
        else:
            self.glade.get_widget('statusbar1').push(
            0, _('%s is already in your playlist.' % title))

    def handler_album(self, album_tag):
        album = album_tag[0]
        artist = album_tag[1]
        songs = album_tag[2]
        n = 0
        
        tview = self.glade.get_widget('treeview2')
        tstore = tview.get_model()

        for sg in songs[artist][album]:
            title = sg['title']
            album = sg['album']
            artist = sg['artist']
            track = sg['track']
            length = sg['length']
            file_ = sg['file']
            
            sg_ = (title, album, artist, track, length, file_)
            if not sg_ in self.playlist:
                iter_ = tstore.append((track, title, artist, album,
                                       self.functions.great_length(length)))
                if not n:
                    tview.get_selection().select_iter(iter_)
        
                self.playlist.append((title, album, artist, track, length, file_))
                n += 1
            
                self.glade.get_widget('statusbar1').push(
                0, _('Added album %(album)s from %(artist)s to '
                     'playlist (%(songs)s songs).' % {'album': album,
                                                      'artist': artist,
                                                      'songs': n}))
            else:
                self.glade.get_widget('statusbar1').push(
                0, _('%s is already in your playlist.' % title))

    def handler_artist(self, artist_tag):
        artist = artist_tag[0]
        songs = artist_tag[1]        
        n = 0
        
        tview = self.glade.get_widget('treeview2')
        tstore = tview.get_model()
                
        for alb in songs[artist]:
            for sg in songs[artist][alb]:
                title = sg['title']
                album = sg['album']
                artist = sg['artist']
                track = sg['track']
                length = sg['length']
                file_ = sg['file']

                sg_ = (title, album, artist, track, length, file_)
                if not sg_ in self.playlist:
                    iter_ = tstore.append((track, title, artist, album,
                                           self.functions.great_length(length)))
                    if not n:
                        tview.get_selection().select_iter(iter_)
            
                    self.playlist.append((title, album, artist, track, length,
                                          file_))
                    n += 1

                    self.glade.get_widget('statusbar1').push(
                    0, _('Added all albums from %(artist)s to '
                         'playlist (%(songs)s songs).' % {'artist': artist,
                                                          'songs': n}))
                else:
                    self.glade.get_widget('statusbar1').push(
                    0, _('%s is already in your playlist.' % title))

    def dump_playlist(self):
        file_ = join(self.plugin_data, 'playlist')
        _conf = self.configfile.read(join(self.plugin_conf, self.configfile_))
        _is_backup = self.configfile.get(self.plugin['name'], 'backup')

        if _is_backup == 'True':
            file_ = open(file_, 'wb')
            pickle_dump(self.playlist, file_, -1)
            file_.close()

    def loadconfig(self, module):
        if module == self.plugin['name']:
            self.configfile.read(join(self.plugin_conf, self.configfile_))
            form0 = self.configfile.get(self.plugin['name'], 'columntrack')
            form1 = self.configfile.get(self.plugin['name'], 'columnlength')
            form2 = self.configfile.get(self.plugin['name'], 'backup')
            form3 = self.configfile.get(self.plugin['name'], 'repeat')

            widgets = glade_XML('modules/playlist.glade', 'window1',
                                domain='bluemindo')
            
            window = widgets.get_widget('window1')
            window.set_position(WIN_POS_CENTER_ALWAYS)
            window.set_title(_('Playlist preferences'))
            
            widgets.get_widget('label2').set_alignment(0, 0.5)
            widgets.get_widget('label4').set_alignment(0, 0.5)
            
            chkbox0 = widgets.get_widget('checkbutton2')
            chkbox1 = widgets.get_widget('checkbutton3')
            chkbox2 = widgets.get_widget('checkbutton1')
            
            if form0 == 'True':
                chkbox0.activate()

            if form1 == 'True':
                chkbox1.activate()

            if form2 == 'True':
                chkbox2.activate()

            widgets.get_widget('button-validate').connect('clicked',
                                                          self.writeconfig,
                                                          window, chkbox0,
                                                          chkbox1, chkbox2,
                                                          form3)

    def writeconfig(self, widget, window, chkbox0, chkbox1, chkbox2, form3):
        window.hide()
        form0 = chkbox0.get_active()
        form1 = chkbox1.get_active()
        form2 = chkbox2.get_active()

        try:
            self.configfile.add_section(self.plugin['name'])
        except:
            pass
        self.configfile.set(self.plugin['name'], 'columntrack', form0)
        self.configfile.set(self.plugin['name'], 'columnlength', form1)
        self.configfile.set(self.plugin['name'], 'backup', form2)
        self.configfile.set(self.plugin['name'], 'repeat', form3)

        self.configfile.write(open(join(self.plugin_conf, self.configfile_),
                                   'w'))

    def write_default_config(self):
        self.configfile.add_section(self.plugin['name'])
        self.configfile.set(self.plugin['name'], 'columntrack', 'True')
        self.configfile.set(self.plugin['name'], 'columnlength', 'True')
        self.configfile.set(self.plugin['name'], 'backup', 'True')
        self.configfile.set(self.plugin['name'], 'repeat', 'False')

        self.configfile.write(open(join(self.plugin_conf, self.configfile_),
                                   'w'))
