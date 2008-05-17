# -*- coding: utf-8 -*-

#  Bluemindo
#  editsong.py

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
from gtk import MessageDialog, DIALOG_MODAL, MESSAGE_INFO, BUTTONS_OK
from gtk.glade import XML as glade_XML
import tagpy

class EditSong:
    def __init__(self, glade, gst):
        cur = gst.nowplaying

        if not cur == None:
            # tagpy initialization
            try:
                self.filetag = tagpy.FileRef(cur)
                tag_retrieve = True
            except:
                tag_retrieve = False
            
            if tag_retrieve:
                self.tags = self.filetag.tag()

            # Start the GUI
            xml = glade_XML('../data/glade/editsongwindow.glade', 'window1',
                            domain='bluemindo')
            window = xml.get_widget('window1')
            window.set_title(_('Edit a song - Bluemindo'))
        
            xml.get_widget('label2').set_alignment(0, 0.5)
            xml.get_widget('label4').set_alignment(0, 0.5)
            xml.get_widget('label5').set_alignment(0, 0.5)
            xml.get_widget('label6').set_alignment(0, 0.5)

            xml.get_widget('entry1').set_text(self.tags.title)
            xml.get_widget('entry2').set_text(self.tags.artist)
            xml.get_widget('entry3').set_text(self.tags.album)
            xml.get_widget('entry4').set_text(cur)
            xml.get_widget('spinbutton1').set_value(self.tags.track)

            # GTK handlers
            xml.get_widget('button-validate').connect('clicked',
                                                      self.valid_song, xml)
            xml.get_widget('button-cancel').connect('clicked', self.quit, xml)

    def valid_song(self, widget, glade):
        # Write edited tags
        glade.get_widget('window1').destroy()
    
        self.tags.title = glade.get_widget('entry1').get_text()
        self.tags.artist = glade.get_widget('entry2').get_text()
        self.tags.album = glade.get_widget('entry3').get_text()
        self.tags.track = int(glade.get_widget('spinbutton1').get_value())

        self.filetag.save()

        msgbox = MessageDialog(None, DIALOG_MODAL, MESSAGE_INFO, BUTTONS_OK,
                               _('Audio tags written. You should actualise '
                                 'your songs base for see.'))
        msgbox.set_title(_('Information.'))
        msgbox.run()
        msgbox.destroy()

    def quit(self, widget, glade):
        glade.get_widget('window1').destroy()
