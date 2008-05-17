# -*- coding: utf-8 -*-

#  Bluemindo (Base plugins)
#  lyrics.py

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
from threading import Thread as pythread
from gobject import idle_add
from os.path import join, isdir, isfile, expanduser
from gtk import WRAP_WORD, STOCK_FILE, WIN_POS_CENTER_ALWAYS
from gtk.glade import XML as glade_XML
from os import makedirs, remove
from urllib import urlopen as urllib_urlopen, quote as urllib_quote
from re import findall as re_findall
import ConfigParser

from common.config import ConfigLoader
from common.functions import Functions

class Lyrics:
    def __init__(self, plugin):   
        self.plugin = dict(
            {'name': 'Lyrics',
             'description': _('Configure the lyrics downloader.'),
             'logo': STOCK_FILE,
             'configurable': True})

        plugin.connect('OnBluemindoStarted', self.loadplugin)
        plugin.connect('OnModuleConfiguration', self.loadconfig)
        plugin.connect('OnPlayNewSong', self.handler_play_new_song)
        plugin.connect('OnToolLyricsPressed', self.hideorshow)
        plugin.connect('OnToolReloadLyricsPressed', self.handler_reload_lyrics)
        plugin.connect('OnToolSaveLyricsPressed', self.handler_save_lyrics)
        
        config = ConfigLoader()
        self.plugin_conf = join(config.confdir, 'modules', 'lyrics')
        if not isdir(self.plugin_conf):
            makedirs(self.plugin_conf)

        self.configfile = ConfigParser.ConfigParser()
        self.configfile_ = self.plugin['name'] + '.cfg'

        self.default_server = 'lyricwiki.org'
        self.default_active = 'True'

        if not isfile(join(self.plugin_conf, self.configfile_)):
            self.write_default_config()

        self.plugin_data = join(config.datadir, 'modules', 'lyrics')
        if not isdir(self.plugin_data):
            makedirs(self.plugin_data)

        self.functions = Functions()

    def loadplugin(self, glade):
        self.glade = glade
        self.lyrics_text = glade.get_widget('hbox3')
        self.lyrics_tool = glade.get_widget('toolbar3')
        
        self.lyrics_text.hide()
        self.lyrics_tool.hide()
        
        self.bluemindo = glade.get_widget('vpaned1')
        self.toolbarplaylist = glade.get_widget('toolbar4')
        self.state = 0

    def hideorshow(self):
        if self.state == 0:
            self.state = 1
            self.lyrics_text.show()
            self.lyrics_tool.show()
            self.bluemindo.hide()
            self.toolbarplaylist.hide()

        elif self.state == 1:
            self.state = 0
            self.lyrics_text.hide()
            self.lyrics_tool.hide()
            self.bluemindo.show()
            self.toolbarplaylist.show()

    def handler_play_new_song(self, song):
        title = song[0]
        artist = song[2]
        pythread(None, self.download_lyrics, None, (title, artist), {}).start()

    def download_lyrics(self, title, artist):
        self.configfile.read(join(self.plugin_conf, self.configfile_))
        lyricsactive = self.configfile.get(self.plugin['name'], 'active')
        lyricsserver = self.configfile.get(self.plugin['name'], 'server')
        lyricsfile = join(self.plugin_data,
                          self.functions.get_hash(title, artist) + '.lyrics')

        lyrics = None

        if not isfile(lyricsfile) and lyricsactive == self.default_active:
            if lyricsserver == 'lyricwiki.org':
                artist.replace(' ', '_')
                title.replace(' ', '_')
                url = ("http://www.lyricwiki.org/%s:%s" %
                       (urllib_quote(artist.encode('utf-8')), 
                        urllib_quote(title.encode('utf-8'))))

                page = urllib_urlopen(url).read(200000)
                for lyrics in re_findall('(?s)<div id="lyric">(.*?)</div>',
                                         page):
                    lyrics = lyrics.replace('<br/>', '\n')

            elif lyricsserver == 'lyrc.com.ar':
                url = (
                    'http://lyrc.com.ar/en/tema1en.php?artist=%s&songname=%s' %
                    (urllib_quote(artist.encode('utf-8')),
                     urllib_quote(title.encode('utf-8'))))
                page = urllib_urlopen(url).read(200000)
                for lyrics in re_findall(
                    '(?s)</script></td></tr></table>(.*?)<br><br><a href="',
                    page):
                    lyrics = lyrics.replace('<br />', '')

            elif lyricsserver == 'lyriki.com':
                artist.replace(' ', '_')
                title.replace(' ', '_')
                url = ('http://www.lyriki.com/%s:%s' %
                       (urllib_quote(artist.encode('utf-8')), 
                        urllib_quote(title.encode('utf-8'))))

                page = urllib_urlopen(url).read(200000)
                for lyrics in re_findall('(?s)<p>(.*?)</p>', page):
                    lyrics = lyrics.replace('<br />', '\n')

            if not lyrics == None:
                file_ = open(lyricsfile, 'w')
                file_.write(lyrics)
                file_.close()

            else:
                lyrics = _('Lyrics not found (for %(title)s - %(artist)s).' % {'title': title, 'artist': artist})

        elif isfile(lyricsfile) and lyricsactive == self.default_active:
            file_ = open(lyricsfile)
            lyrics = file_.read()
            file_.close()

        elif not lyricsactive == self.default_active:
            lyrics = _('Lyrics retrieve disabled.')

        idle_add(self.show_lyrics, lyrics)

    def show_lyrics(self, lyrics):
        text = self.glade.get_widget('textview1')
        text.set_wrap_mode(WRAP_WORD)
        buffer_ = text.get_buffer()
        buffer_.set_text(lyrics)

    def handler_reload_lyrics(self):
        title = unicode(self.glade.get_widget(
            'label1').get_text().replace('<b>', '').replace('</b>', ''))
        artist = unicode(self.glade.get_widget(
            'label2').get_text().replace('<i>', '').replace('</i>', ''))
        
        if not title == '' and not artist == '':
            lyricsfile = join(self.plugin_data,
                              self.functions.get_hash(title, artist) + '.lyrics')
        
            if isfile(lyricsfile):
                remove(lyricsfile)

            pythread(None, self.download_lyrics, None,
                     (title, artist), {}).start()
    
    def handler_save_lyrics(self):
        title = unicode(self.glade.get_widget(
            'label1').get_text().replace('<b>', '').replace('</b>', ''))
        artist = unicode(self.glade.get_widget(
            'label2').get_text().replace('<i>', '').replace('</i>', ''))
        
        if not title == '' and not artist == '':
            lyricsfile = join(self.plugin_data,
                              self.functions.get_hash(title, artist) + '.lyrics')
            text = self.glade.get_widget('textview1')
            buffer_ = text.get_buffer()
            lyrics = buffer_.get_text(buffer_.get_start_iter(),
                                      buffer_.get_end_iter())
            file_ = open(lyricsfile, 'w')
            file_.write(lyrics)
            file_.close()

    def loadconfig(self, module):
        if module == self.plugin['name']:
            self.configfile.read(join(self.plugin_conf, self.configfile_))
            form0 = self.configfile.get(self.plugin['name'], 'active')
            form1 = self.configfile.get(self.plugin['name'], 'server')

            widgets = glade_XML('modules/lyrics.glade', 'window1',
                                domain='bluemindo')
            
            window = widgets.get_widget('window1')
            window.set_position(WIN_POS_CENTER_ALWAYS)
            window.set_title(_('Lyrics preferences'))
            
            widgets.get_widget('label2').set_alignment(0, 0.5)
            widgets.get_widget('label3').set_alignment(0, 0.5)

            combo = widgets.get_widget('combobox1')
            chkbox = widgets.get_widget('checkbutton1')

            if form1 == self.default_server:
                combo.set_active(0)
            elif form1 == 'lyrc.com.ar':
                combo.set_active(1)
            elif form1 == 'lyriki.com':
                combo.set_active(2)

            if form0 == self.default_active:
                chkbox.set_active(True)
            else:
                chkbox.set_active(False)

            widgets.get_widget('button-validate').connect('clicked',
                                                          self.writeconfig,
                                                          window, combo,
                                                          chkbox)

    def writeconfig(self, widget, window, combo, chkbox):
        window.hide()
        form0 = chkbox.get_active()
        form1 = combo.get_model()[combo.get_active()][0]

        try:
            self.configfile.add_section(self.plugin['name'])
        except:
            pass
        
        self.configfile.set(self.plugin['name'], 'active', form0)
        self.configfile.set(self.plugin['name'], 'server', form1)

        self.configfile.write(open(join(self.plugin_conf, self.configfile_),
                                   'w'))

    def write_default_config(self):
        self.configfile.add_section(self.plugin['name'])
        self.configfile.set(self.plugin['name'], 'active', self.default_active)
        self.configfile.set(self.plugin['name'], 'server', self.default_server)

        self.configfile.write(open(join(self.plugin_conf, self.configfile_),
                                   'w'))
