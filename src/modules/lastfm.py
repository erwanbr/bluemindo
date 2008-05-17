# -*- coding: utf-8 -*-

#  Bluemindo (Base plugins)
#  lastfm.py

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
from gtk import WIN_POS_CENTER_ALWAYS
from threading import Thread as pythread
from base64 import b64decode, b64encode
from gtk.glade import XML as glade_XML
from os.path import join, isdir, isfile, expanduser
from os import makedirs, chmod
from time import strftime, gmtime
import ConfigParser

from libs.audioscrobbler import AudioScrobblerPost
from common.config import ConfigLoader

class Lastfm:
    def __init__(self, plugin):   
        self.plugin = dict({'name': 'Last.fm',
                            'description': _('Send the songs you are playing '
                                             'to your profile.'),
                            'logo': '../data/image/lastfm_small.png',
                            'configurable': True})

        plugin.connect('OnModuleConfiguration', self.loadconfig)
        plugin.connect('OnPlayNewSong', self.handler_play_new_song)
        
        config = ConfigLoader()
        self.plugin_conf = join(config.confdir, 'modules', 'lastfm')
        if not isdir(self.plugin_conf):
            makedirs(self.plugin_conf)

        self.configfile = ConfigParser.ConfigParser()
        self.configfile_ = self.plugin['name'] + '.cfg'

    def handler_play_new_song(self, song):
        pythread(None, self.lasfm_query, None,
                 (song[0], song[2], song[1], song[4]), {}).start()

    def lasfm_query(self, title, artist, album, length):
        try:
            self.configfile.read(join(self.plugin_conf, self.configfile_))
            form0 = self.configfile.get(self.plugin['name'], 'username')
            form1 = self.configfile.get(self.plugin['name'], 'password')
            file_exist = True
        except:
            file_exist = False

        if file_exist and not form0 == '' and not form1 == '':
            datetime = strftime("%Y-%m-%d %H:%M:%S", gmtime())
            
            track = dict(
                            artist_name = artist,
                            song_title = title,
                            length = length,
                            date_played = datetime,
                            album = album,
                            mbid = ''
                        )

            post = AudioScrobblerPost(form0, b64decode(form1))
            post(**track)

    def loadconfig(self, module):
        if module == self.plugin['name']:
            try:
                self.configfile.read(join(self.plugin_conf, self.configfile_))
                form0 = self.configfile.get(self.plugin['name'], 'username')
                form1 = self.configfile.get(self.plugin['name'], 'password')
                file_exist = True
            except:
                file_exist = False

            widgets = glade_XML('modules/lastfm.glade', 'window1',
                                domain='bluemindo')
            
            window = widgets.get_widget('window1')
            window.set_position(WIN_POS_CENTER_ALWAYS)
            window.set_title(_('Last.fm preferences'))
            
            widgets.get_widget('label2').set_alignment(0, 0.5)
            widgets.get_widget('label4').set_alignment(0, 0.5)
            
            field0 = widgets.get_widget('entry1')
            field1 = widgets.get_widget('entry2')
            
            if file_exist:
                field0.set_text(form0)
                field1.set_text(b64decode(form1))

            widgets.get_widget('button-validate').connect('clicked',
                                                          self.writeconfig,
                                                          window, field0,
                                                          field1)

    def writeconfig(self, widget, window, field0, field1):
        window.hide()
        form0 = field0.get_text()
        form1 = field1.get_text()

        try:
            self.configfile.add_section(self.plugin['name'])
        except:
            pass
        self.configfile.set(self.plugin['name'], 'username', form0)
        self.configfile.set(self.plugin['name'], 'password', b64encode(form1))

        self.configfile.write(open(join(self.plugin_conf, self.configfile_),
                                   'w'))
        chmod(join(self.plugin_conf, self.configfile_), 0600)
