# -*- coding: utf-8 -*-

#  Bluemindo (Base plugins)
#  player.py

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
from xml.parsers.expat import ExpatError
from threading import Thread as pythread
from gobject import idle_add, timeout_add
from os.path import join, isdir, isfile, expanduser, exists
from os import makedirs, remove
from gtk import (STOCK_MEDIA_PLAY, STOCK_MEDIA_PAUSE, JUSTIFY_LEFT,
                 FileChooserDialog, FILE_CHOOSER_ACTION_OPEN, STOCK_CANCEL,
                 RESPONSE_CANCEL, STOCK_OPEN, RESPONSE_OK, FileFilter,
                 WIN_POS_CENTER_ALWAYS)
from gtk.gdk import INTERP_BILINEAR, pixbuf_new_from_file
from gtk.glade import XML as glade_XML
from urllib import urlretrieve
from shutil import copyfile
import ConfigParser
import gst

from libs.amazon import setLicense as amazonkey, searchByKeyword as amazonsearch
from common.config import ConfigLoader
from common.functions import Functions
from media.gstreamer import GStreamer
amazonkey('0T1CC8DE1HQGRWEMBG82')

class Player:
    def __init__(self, plugin):   
        self.plugin = dict(
            {'name': 'Player',
             'description': _('Configure how Bluemindo play your songs.'),
             'logo': STOCK_MEDIA_PLAY,
             'configurable': True})

        plugin.connect('OnBluemindoStarted', self.loadplugin)
        plugin.connect('OnModuleConfiguration', self.loadconfig)
        plugin.connect('OnPlaylistContentAnswer', self.get_playlist)
        plugin.connect('OnPreviousPressed', self.handler_previous)
        plugin.connect('OnStopPressed', self.handler_stop)
        plugin.connect('OnPlayPressed', self.handler_play)
        plugin.connect('OnNextPressed', self.handler_next)
        plugin.connect('OnPlayNewSong', self.handler_play_new_song)
        
        self.instance_plugin = plugin
        
        config = ConfigLoader()
        self.plugin_conf = join(config.confdir, 'modules', 'player')
        if not isdir(self.plugin_conf):
            makedirs(self.plugin_conf)

        self.configfile = ConfigParser.ConfigParser()
        self.configfile_ = self.plugin['name'] + '.cfg'

        self.default_artwork = 'True'
        self.default_title = 'True'

        if not isfile(join(self.plugin_conf, self.configfile_)):
            self.write_default_config()

        self.plugin_data = join(config.datadir, 'modules', 'player')
        if not isdir(self.plugin_data):
            makedirs(self.plugin_data)

        self.gst = GStreamer()
        self._plist = None

        self.functions = Functions()
        self.config = config

    def loadplugin(self, glade):
        self.glade = glade
        
        self.repeat = glade.get_widget('tool-repeat')
        self.tool = glade.get_widget('toolbar2')
        self.tool.hide()
    
        album_cover = glade.get_widget('image1')
        self.image_set(album_cover, '../data/image/logo_head_big.png', 85)

        alb_btn = glade.get_widget('button1')
        alb_btn.connect('clicked', self.on_album_clicked)

        glade.get_widget('label2').set_alignment(0, 0.5)
        glade.get_widget('label3').set_alignment(0, 0.5)
        
        glade.get_widget('hscale1').connect('change-value',
                                            self.on_change_value)

    def on_change_value(self, widget, scroll, value):
        # Jump to another place in the song
        seconds = int(value)
        self.gst.seek(seconds)

    def on_album_clicked(self, widget):
        # Change album artwork
        album = unicode(self.glade.get_widget('label3').get_text())
        artist = unicode(self.glade.get_widget(
            'label2').get_text().replace('<i>', '').replace('</i>', ''))

        if not album == '' and not artist == '':
            file_selector = FileChooserDialog(_('Change album artwork'), None,
                            FILE_CHOOSER_ACTION_OPEN, (STOCK_CANCEL,
                            RESPONSE_CANCEL, STOCK_OPEN, RESPONSE_OK))

            filter_ = FileFilter()
            filter_.add_pattern('*.gif')
            filter_.add_pattern('*.png')
            filter_.add_pattern('*.jpg')
            filter_.add_pattern('*.jpeg')
            file_selector.set_filter(filter_)

            fld = file_selector.run()

            # Select a file, copy it in the covers directory
            file_ = None
            if fld == RESPONSE_OK:
                file_ = file_selector.get_filename()
                if not file_ == None:

                    _file = join(self.plugin_data,
                                 self.functions.get_hash(album, artist) + '.covers')
                    if isfile(_file):
                        remove(_file)

                    copyfile(file_, _file)
                    self.image_set(self.glade.get_widget('image1'), _file, 90)

            file_selector.destroy()

    def handler_previous(self):
        # Handle previous button
        cur =  self.gst.getnow()
        self.gst.stop()

        # If the playlist is not empty
        if len(self._plist) > 0:
            n = 0
            id_in_playlist = 0
            for song in self._plist:
                if song[5] == cur:
                    id_in_playlist = n
                n = n + 1

            _p = 0
            _n = id_in_playlist - 1

            # Load the previous song
            if _n < _p and self.repeat.get_active():
                self.instance_plugin.load_event('OnPlayNewSong',
                                              self._plist[len(self._plist) - 1])
            # Don't do anything
            elif _n < _p and not self.repeat.get_active():
                pass
            # Load the previous song
            else:
                self.instance_plugin.load_event('OnPlayNewSong',
                                              self._plist[id_in_playlist - 1])
        else:
            # The playlist is empty but we want another song
            self.instance_plugin.load_event('OnPlayPressedWithoutQueue')

    def handler_next(self):
        # Handle next button
        cur =  self.gst.getnow()
        self.gst.stop()

        # If the playlist is not empty
        if len(self._plist) > 0:
            n = 0
            id_in_playlist = 0
            for song in self._plist:
                if song[5] == cur:
                    id_in_playlist = n
                n = n + 1

            _p = len(self._plist) - 1
            _n = id_in_playlist + 1

            # Load the next song
            if _n > _p and self.repeat.get_active():
                self.instance_plugin.load_event('OnPlayNewSong',
                                              self._plist[0])
            # Don't do anything
            elif _n > _p and not self.repeat.get_active():
                pass
            # Load the next song
            else:
                self.instance_plugin.load_event('OnPlayNewSong',
                                              self._plist[id_in_playlist + 1])
        else:
            # The playlist is empty but we want another song
            self.instance_plugin.load_event('OnPlayPressedWithoutQueue')

    def handler_stop(self):
        # Handle stop button
        self.glade.get_widget('tool-play').set_stock_id(STOCK_MEDIA_PLAY)
        self.glade.get_widget('hscale1').set_value(0)
        self.image_set(self.glade.get_widget('image1'),
                       '../data/image/logo_head_big.png', 85)
        self.glade.get_widget('label1').set_text('')
        self.glade.get_widget('label2').set_text('')
        self.glade.get_widget('label3').set_text('')
        self.glade.get_widget('label5').set_text('')
        self.glade.get_widget('label6').set_text('')

        # Stop Gstreamer
        self.gst.stop()
        self.current_playing_file('')

    def handler_play(self):
        # Handle play button
        rtn = self.gst.playpause(None)
        if rtn == 42:
            # We don't listen anything but we want to listen music
            self.instance_plugin.load_event('OnPlayPressedWithoutQueue')

        # Change button to PAUSE if we are playing and vice-versa
        if rtn == 42 or rtn == 'STOPPED' or rtn == 'PAUSED':
            self.glade.get_widget('tool-play').set_stock_id(STOCK_MEDIA_PLAY)
        elif rtn == 'PLAYING':
            self.glade.get_widget('tool-play').set_stock_id(STOCK_MEDIA_PAUSE)

    def handler_play_new_song(self, song):
        # Load a new song
        self.tool.show()
        self.glade.get_widget('tool-play').set_stock_id(STOCK_MEDIA_PAUSE)
        self.glade.get_widget('label1').set_markup('<b>%s</b>' % song[0])
        self.glade.get_widget('label2').set_markup('<i>%s</i>' % song[2])
        self.glade.get_widget('label3').set_text(song[1])
        self.glade.get_widget('label5').set_text('00:00')
        self.glade.get_widget('label6').set_text(' - ' +
                                        self.functions.great_length(song[4]))

        # Start the timer
        timeout_add(500, self.scale_timer)

        # Download the cover
        pythread(None, self.download_cover, None,
                 (song[1], song[0], song[2]), {}).start()

        # Start Gstreamer
        self.gst.playpause(song[5])
        self.current_playing_file(song[2] + ' - ' + song[0])

    def scale_timer(self):
        # This function updates the seek bar
        try:
            self.glade.get_widget(
                 'label5').set_text(self.functions.great_length(int(
                                    self.gst.getposition() / 1000000000)))
            self.glade.get_widget(
                'hscale1').set_value(int(self.gst.getposition() / 1000000000))
            return True
        except gst.QueryError:
            pass

        state = self.gst.getstatus()
        if state == 'NULL':
            self.handler_next()

    def get_playlist(self, playlist):
        # Return the playlist
        self._plist = playlist

    def download_cover(self, album, title, artist):
        # Download an album cover via Amazon and store it into `datadir`
        # If we cannot find any cover, we show the beautiful Bluemindo's
        # logo made by terr1en
        _file = join(self.plugin_data, self.functions.get_hash(album, artist)
                                                                    + '.covers')
        pimg = self.glade.get_widget('image1')
        self.image_set(pimg, '../data/image/logo_head_big.png', 85)

        self.configfile.read(join(self.plugin_conf, self.configfile_))
        _artwork = self.configfile.get(self.plugin['name'], 'artwork')
        _title = self.configfile.get(self.plugin['name'], 'title')

        if _title == self.default_title:
            self.glade.get_widget('window1').set_title(
                'Bluemindo [ ' + title + ' - ' + artist + ' ]')

        if _artwork == self.default_artwork and not isfile(_file):
            try:
                amazonresult = amazonsearch(album.encode('latin1') + ' ' +
                                            artist.encode('latin1'),
                                            product_line='music')
            except ExpatError, error:
                print 'ExpatError in PyAmazon.\n%s' % error
                amazonresult = 'noresult'

            if not amazonresult == 'noresult':
                url = amazonresult[0].URL
                urlretrieve(amazonresult[0].ImageUrlLarge, _file)

                if exists(_file):
                    self.image_set(pimg, _file, 90)
                else:
                    self.image_set(pimg, '../data/image/logo_head_big.png', 85)
            else:
                self.image_set(pimg, '../data/image/logo_head_big.png', 85)

        elif _artwork == self.default_artwork and isfile(_file):
            self.image_set(pimg, _file, 90)

    def image_set(self, pimg, pfile, pscale):
        # Change image from pixbuf
        pixbuf = pixbuf_new_from_file(pfile)
        pixbuf = pixbuf.scale_simple(pscale, pscale, INTERP_BILINEAR)
        idle_add(pimg.set_from_pixbuf, pixbuf)

    def current_playing_file(self, data):
        # Update the current-playing file in `datadir`
        file_ = open(join(self.config.datadir, 'current-playing'), 'wb')
        file_.write(data)
        file_.close()

    def loadconfig(self, module):
        if module == self.plugin['name']:
            self.configfile.read(join(self.plugin_conf, self.configfile_))
            form0 = self.configfile.get(self.plugin['name'], 'artwork')
            form1 = self.configfile.get(self.plugin['name'], 'title')

            widgets = glade_XML('modules/player.glade', 'window1',
                                domain='bluemindo')
            
            window = widgets.get_widget('window1')
            window.set_position(WIN_POS_CENTER_ALWAYS)
            window.set_title(_('Player preferences'))
            
            widgets.get_widget('label2').set_alignment(0, 0.5)
            widgets.get_widget('label3').set_alignment(0, 0.5)
            
            chkbox0 = widgets.get_widget('checkbutton1')
            chkbox1 = widgets.get_widget('checkbutton3')

            if form0 == self.default_artwork:
                chkbox0.set_active(True)
            else:
                chkbox0.set_active(False)

            if form1 == self.default_title:
                chkbox1.set_active(True)
            else:
                chkbox1.set_active(False)

            widgets.get_widget('button-validate').connect('clicked',
                                                          self.writeconfig,
                                                          window, chkbox0,
                                                          chkbox1)

    def writeconfig(self, widget, window, chkbox0, chkbox1):
        window.hide()
        form0 = chkbox0.get_active()
        form1 = chkbox1.get_active()

        try:
            self.configfile.add_section(self.plugin['name'])
        except:
            pass
        
        self.configfile.set(self.plugin['name'], 'artwork', form0)
        self.configfile.set(self.plugin['name'], 'title', form1)

        self.configfile.write(open(join(self.plugin_conf, self.configfile_),
                                   'w'))

    def write_default_config(self):
        self.configfile.add_section(self.plugin['name'])
        self.configfile.set(self.plugin['name'], 'artwork',
                            self.default_artwork)
        self.configfile.set(self.plugin['name'], 'title', self.default_title)

        self.configfile.write(open(join(self.plugin_conf, self.configfile_),
                                   'w'))
