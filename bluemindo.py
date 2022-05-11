#!/usr/bin/env python3
# -*- coding: utf-8 -*-


from gi import require_version
require_version('Gtk', '4.0')
require_version('Adw', '1')

from gi.repository.Gtk import ApplicationWindow
from gi.repository.Adw import Application
from sys import argv as sys_argv 


class MainWindow(ApplicationWindow):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Things will go here
        print (args, kwargs)

class MyApp(Application):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.connect('activate', self.on_activate)

    def on_activate(self, app):
        self.win = MainWindow(application=app)
        self.win.present()

app = MyApp(application_id='com.example.GtkApplication')
app.run(sys_argv)
