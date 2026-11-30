import Adw from 'gi://Adw';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Gtk from 'gi://Gtk';
import {ExtensionPreferences} from 'resource:///org/gnome/Shell/Extensions/js/extensions/prefs.js';

export default class MoeClockPrefs extends ExtensionPreferences {
    fillPreferencesWindow(window) {
        const page = new Adw.PreferencesPage();
        const group = new Adw.PreferencesGroup({
            title: 'Moe Clock',
            description: 'Theme, size and format are set in the Moe Clock app.',
        });
        const row = new Adw.ActionRow({title: 'Open Moe Clock', activatable: true});
        row.add_suffix(new Gtk.Image({icon_name: 'go-next-symbolic'}));
        row.connect('activated', () => {
            const app = Gio.DesktopAppInfo.new('local.tomo.MoeClock.desktop');
            if (app)
                app.launch([], null);
            else
                GLib.spawn_command_line_async(`python3 ${GLib.get_home_dir()}/.local/share/moe-clock/moe-clock.py`);
            window.close();
        });
        group.add(row);
        page.add(group);
        window.add(page);
    }
}
