#!/usr/bin/env python3
"""Moe Clock customizer: settings for the Moe Clock lock screen extension (offline)."""
import json, os, subprocess, sys
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Gsk', '4.0')
gi.require_version('Graphene', '1.0')
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Graphene, Gsk, Gtk

UUID = 'moe-clock@tomo.local'
EXT_DIR = os.path.join(GLib.get_user_data_dir(), 'gnome-shell', 'extensions', UUID)
SCHEMA_ID = 'org.gnome.shell.extensions.moe-clock'
APP_ID = 'local.tomo.MoeClock'

with open(os.path.join(EXT_DIR, 'themes', 'themes.json')) as f:
    MANIFEST = json.load(f)
THEMES = MANIFEST['themes']

def load_settings():
    src = Gio.SettingsSchemaSource.new_from_directory(
        os.path.join(EXT_DIR, 'schemas'), Gio.SettingsSchemaSource.get_default(), False)
    return Gio.Settings.new_full(src.lookup(SCHEMA_ID, False), None, None)

_tex_cache = {}
def texture(theme, glyph, px):
    key = (theme, glyph, px)
    if key not in _tex_cache:
        path = os.path.join(EXT_DIR, 'themes', theme, 'px' if px else '', f'{glyph}.png')
        _tex_cache[key] = Gdk.Texture.new_from_filename(path)
    return _tex_cache[key]


class GlyphStrip(Gtk.Widget):
    """Draws a row of Moe-Counter glyphs, like the extension does on the lock screen."""
    def __init__(self, height=48):
        super().__init__()
        self.theme = 'moebooru'
        self.glyphs = list('0123')
        self.height = height
        self.pixelated = True
        self.gap = 0
        self.suffix = None

    def set_content(self, theme, glyphs, height, pixelated, gap, suffix=None):
        self.theme, self.glyphs, self.height = theme, glyphs, height
        self.pixelated, self.gap, self.suffix = pixelated, gap, suffix
        self.queue_resize()

    def _layout(self):
        info = THEMES.get(self.theme) or THEMES['moebooru']
        scale = self.height / info['height']
        items, x = [], 0
        for i, g in enumerate(self.glyphs):
            if i:
                x += self.gap
            if g == 'gap':
                w = round(self.height * 0.15); items.append((None, x, w, 0)); x += w; continue
            sw, sh = info['sizes'][g]
            w, h = max(1, round(sw * scale)), max(1, round(sh * scale))
            items.append((g, x, w, h)); x += w
        return items, x

    def do_measure(self, orientation, for_size):
        if orientation == Gtk.Orientation.HORIZONTAL:
            _, w = self._layout()
            if self.suffix:
                w += max(10, round(self.height * 0.22)) * 2 + 8
            return w, w, -1, -1
        return self.height, self.height, -1, -1

    def do_snapshot(self, snap):
        items, total = self._layout()
        filt = Gsk.ScalingFilter.NEAREST if self.pixelated else Gsk.ScalingFilter.TRILINEAR
        for g, x, w, h in items:
            if g is None:
                continue
            r = Graphene.Rect().init(x, self.height - h, w, h)
            snap.append_scaled_texture(texture(self.theme, g, self.pixelated), filt, r)
        if self.suffix:
            layout = self.create_pango_layout(self.suffix)
            from gi.repository import Pango
            fd = Pango.FontDescription.from_string(f'Sans Bold {max(10, round(self.height * 0.22))}px')
            fd.set_absolute_size(max(10, round(self.height * 0.22)) * Pango.SCALE)
            layout.set_font_description(fd)
            _, lh = layout.get_pixel_size()
            snap.save()
            p = Graphene.Point(); p.init(total + 8, self.height - lh)
            snap.translate(p)
            c = Gdk.RGBA(); c.parse('white')
            snap.append_layout(layout, c)
            snap.restore()


class MoeClockWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title='Moe Clock', default_width=760, default_height=860)
        self.settings = load_settings()
        self.iface = Gio.Settings.new('org.gnome.desktop.interface')

        view = Adw.ToolbarView()
        header = Adw.HeaderBar()
        reset = Gtk.Button(icon_name='edit-undo-symbolic', tooltip_text='Reset to defaults')
        reset.connect('clicked', self.on_reset)
        header.pack_end(reset)
        view.add_top_bar(header)

        self.banner = Adw.Banner(title='The Moe Clock extension is off', button_label='Turn on')
        self.banner.connect('button-clicked', self.on_enable)
        view.add_top_bar(self.banner)

        page = Adw.PreferencesPage()
        view.set_content(page)
        self.set_content(view)

        # Live preview, styled like the lock screen.
        pg = Adw.PreferencesGroup(title='Preview', description='Updates the lock screen live')
        frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, halign=Gtk.Align.FILL)
        frame.add_css_class('moe-preview')
        frame.set_size_request(-1, 260)
        self.preview = GlyphStrip()
        self.preview.set_halign(Gtk.Align.CENTER); self.preview.set_valign(Gtk.Align.END)
        self.preview.set_vexpand(True)
        self.date_label = Gtk.Label(); self.date_label.add_css_class('moe-date')
        hint = Gtk.Label(label='Click or press a key'); hint.add_css_class('moe-hint'); hint.set_vexpand(True)
        hint.set_valign(Gtk.Align.START)
        for w in (self.preview, self.date_label, hint):
            frame.append(w)
        pg.add(frame)
        page.add(pg)

        g = Adw.PreferencesGroup(title='Lock screen')
        lk = Adw.SwitchRow(title='Moe digits on the lock screen')
        self.settings.bind('lock-enabled', lk, 'active', Gio.SettingsBindFlags.DEFAULT)
        g.add(lk)
        self.height_row = Adw.SpinRow.new_with_range(24, 480, 4)
        self.height_row.set_title('Digit size'); self.height_row.set_subtitle('Height in pixels (GNOME clock text is about 96)')
        self.settings.bind('digit-height', self.height_row, 'value', Gio.SettingsBindFlags.DEFAULT)
        g.add(self.height_row)

        self.fmt_row = Adw.ComboRow(title='Time format')
        fmts = ['system', '24h', '12h']
        self.fmt_row.set_model(Gtk.StringList.new(['Follow GNOME setting', '24-hour', '12-hour']))
        self.fmt_row.set_selected(fmts.index(self.settings.get_string('clock-format')))
        self.fmt_row.connect('notify::selected', lambda r, _: self.settings.set_string('clock-format', fmts[r.get_selected()]))
        g.add(self.fmt_row)

        for key, title, sub in [
            ('show-seconds', 'Show seconds', None),
            ('leading-zero', 'Leading zero on hours', '09:05 instead of 9:05'),
            ('show-colon', 'Show colon', None),
            ('show-date', 'Show date', 'The weekday and date line under the clock'),
            ('pixelated', 'Pixelated scaling', 'Crisp pixels; off for smooth scaling'),
        ]:
            row = Adw.SwitchRow(title=title)
            if sub: row.set_subtitle(sub)
            self.settings.bind(key, row, 'active', Gio.SettingsBindFlags.DEFAULT)
            g.add(row)

        sp = Adw.SpinRow.new_with_range(0, 60, 1)
        sp.set_title('Gap between digits'); sp.set_subtitle('Pixels')
        self.settings.bind('spacing', sp, 'value', Gio.SettingsBindFlags.DEFAULT)
        g.add(sp)
        page.add(g)

        # Top bar
        bg = Adw.PreferencesGroup(title='Top bar', description='Clock in the top bar; the date menu still opens on click')
        bar = Gtk.Box(halign=Gtk.Align.FILL)
        bar.add_css_class('moe-bar')
        self.bar_date = Gtk.Label(); self.bar_date.add_css_class('moe-bar-text')
        self.bar_strip = GlyphStrip(height=26)
        inner = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER, hexpand=True)
        inner.append(self.bar_date); inner.append(self.bar_strip)
        bar.append(inner)
        bg.add(bar)
        te = Adw.SwitchRow(title='Moe digits in the top bar')
        self.settings.bind('top-enabled', te, 'active', Gio.SettingsBindFlags.DEFAULT)
        bg.add(te)
        self.top_theme_row = Adw.ComboRow(title='Top bar theme')
        self.top_themes = [''] + sorted(THEMES)
        self.top_theme_row.set_model(Gtk.StringList.new(['Same as lock screen'] + sorted(THEMES)))
        cur = self.settings.get_string('top-theme')
        self.top_theme_row.set_selected(self.top_themes.index(cur) if cur in self.top_themes else 0)
        self.top_theme_row.connect('notify::selected', lambda r, _: self.settings.set_string('top-theme', self.top_themes[r.get_selected()]))
        bg.add(self.top_theme_row)
        ts = Adw.SpinRow.new_with_range(0, 120, 1)
        ts.set_title('Top bar digit size'); ts.set_subtitle('Pixels; 0 fits the top bar (capped at the bar height)')
        self.settings.bind('top-digit-height', ts, 'value', Gio.SettingsBindFlags.DEFAULT)
        bg.add(ts)
        for key, title in [('top-show-seconds', 'Show seconds in the top bar'), ('top-show-date', 'Show date in the top bar')]:
            row = Adw.SwitchRow(title=title)
            self.settings.bind(key, row, 'active', Gio.SettingsBindFlags.DEFAULT)
            bg.add(row)
        self.date_fmts = ['month-day', 'day-month', 'numeric']
        self.date_fmt_row = Adw.ComboRow(title='Top bar date format')
        self.date_fmt_row.set_model(Gtk.StringList.new(['Month Day (Nov 30)', 'Day Month (30 Nov)', 'Numeric (11/30)']))
        cur = self.settings.get_string('top-date-format')
        self.date_fmt_row.set_selected(self.date_fmts.index(cur) if cur in self.date_fmts else 0)
        self.date_fmt_row.connect('notify::selected', lambda r, _: self.settings.set_string('top-date-format', self.date_fmts[r.get_selected()]))
        bg.add(self.date_fmt_row)
        page.add(bg)

        tg = Adw.PreferencesGroup(title='Theme', description=f'{len(THEMES)} Moe-Counter themes, bundled offline')
        self.flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.SINGLE, homogeneous=False,
                                max_children_per_line=3, min_children_per_line=1,
                                row_spacing=6, column_spacing=6)
        self.flow.add_css_class('moe-themes')
        self.children = {}
        for t in sorted(THEMES):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_top=6, margin_bottom=6,
                          margin_start=6, margin_end=6)
            strip = GlyphStrip(height=56)
            strip.set_content(t, list('0123'), 56, True, 0)
            strip.set_halign(Gtk.Align.CENTER)
            lab = Gtk.Label(label=t); lab.add_css_class('caption')
            box.append(strip); box.append(lab)
            child = Gtk.FlowBoxChild(child=box)
            child.theme = t
            child.set_tooltip_text(t)
            self.flow.append(child)
            self.children[t] = child
        self.flow.connect('child-activated', lambda fb, ch: self.settings.set_string('theme', ch.theme))
        self.flow.connect('selected-children-changed', self.on_theme_selected)
        tg.add(self.flow)
        page.add(tg)

        sel = self.children.get(self.settings.get_string('theme'))
        if sel: self.flow.select_child(sel)

        self.settings.connect('changed', lambda *a: self.refresh())
        self.iface.connect('changed::clock-format', lambda *a: self.refresh())
        GLib.timeout_add_seconds(1, self.tick)
        self.refresh()
        self.update_banner()

    def on_theme_selected(self, fb):
        sel = fb.get_selected_children()
        if sel and sel[0].theme != self.settings.get_string('theme'):
            self.settings.set_string('theme', sel[0].theme)

    def tick(self):
        self.refresh()
        return GLib.SOURCE_CONTINUE

    def refresh(self):
        s = self.settings
        now = GLib.DateTime.new_now_local()
        fmt = s.get_string('clock-format')
        if fmt == 'system':
            fmt = '12h' if self.iface.get_string('clock-format') == '12h' else '24h'
        h, ampm = now.get_hour(), None
        if fmt == '12h':
            ampm = 'AM' if h < 12 else 'PM'; h = h % 12 or 12
        hs = f'{h:02d}' if s.get_boolean('leading-zero') else str(h)
        def build(secs):
            groups = [hs, f'{now.get_minute():02d}']
            if secs:
                groups.append(f'{now.get_second():02d}')
            out = []
            for i, gr in enumerate(groups):
                if i: out.append('colon' if s.get_boolean('show-colon') else 'gap')
                out.extend(gr)
            return out
        glyphs = build(s.get_boolean('show-seconds'))
        ttheme = s.get_string('top-theme') or s.get_string('theme')
        if ttheme not in THEMES: ttheme = 'moebooru'
        th = s.get_int('top-digit-height') or 26
        th = min(th, 26)
        self.bar_strip.set_content(ttheme, build(s.get_boolean('top-show-seconds')), th,
                                   s.get_boolean('pixelated'), 0, ampm)
        self.bar_strip.queue_draw()
        fmts = {'month-day': '%b %-d', 'day-month': '%-d %b', 'numeric': '%-m/%-d'}
        self.bar_date.set_label(now.format(fmts.get(s.get_string('top-date-format'), '%b %-d')))
        self.bar_date.set_visible(s.get_boolean('top-show-date'))
        theme = s.get_string('theme')
        if theme not in THEMES: theme = 'moebooru'
        self.preview.set_content(theme, glyphs, s.get_int('digit-height'), s.get_boolean('pixelated'),
                                 s.get_int('spacing'), ampm)
        self.preview.queue_draw()
        self.date_label.set_label(now.format('%A %B %-d'))
        self.date_label.set_visible(s.get_boolean('show-date'))
        ch = self.children.get(theme)
        if ch and not ch.is_selected():
            self.flow.select_child(ch)

    def ext_state(self):
        try:
            r = subprocess.run(['gnome-extensions', 'info', UUID], capture_output=True, text=True)
        except Exception:
            return 'ACTIVE'
        if r.returncode != 0:
            return 'MISSING'
        for line in r.stdout.splitlines():
            if line.strip().startswith('State:'):
                return line.split(':', 1)[1].strip()
        return 'UNKNOWN'

    def update_banner(self):
        state = self.ext_state()
        if state == 'MISSING':
            self.banner.set_title('Log out and back in once to load the Moe Clock extension')
            self.banner.set_button_label(None)
            self.banner.set_revealed(True)
        elif state in ('ACTIVE', 'ENABLED', 'UNKNOWN'):
            self.banner.set_revealed(False)
        else:
            self.banner.set_title(f'The Moe Clock extension is not running ({state.lower()})')
            self.banner.set_button_label('Turn on')
            self.banner.set_revealed(True)

    def on_enable(self, *_):
        subprocess.run(['gnome-extensions', 'enable', UUID])
        GLib.timeout_add(800, lambda: (self.update_banner(), False)[1])

    def on_reset(self, *_):
        for k in self.settings.settings_schema.list_keys():
            self.settings.reset(k)
        self.fmt_row.set_selected(0)
        self.top_theme_row.set_selected(0)
        self.date_fmt_row.set_selected(0)


CSS = b"""
.moe-preview { background: linear-gradient(160deg, #2b3a55, #1b1b2a 60%, #3a2440);
  border-radius: 14px; padding: 18px; }
.moe-date { color: white; font-size: 20px; font-weight: 600; }
.moe-bar { background: #000; border-radius: 10px; padding: 3px 8px; min-height: 26px; }
.moe-bar-text { color: white; font-weight: bold; }
.moe-hint { color: rgba(255,255,255,0.7); font-size: 13px; }
"""

class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_activate(self):
        win = self.get_active_window()
        if not win:
            prov = Gtk.CssProvider(); prov.load_from_data(CSS, len(CSS))
            Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov,
                                                      Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            win = MoeClockWindow(self)
        win.present()

if __name__ == '__main__':
    sys.exit(App().run(sys.argv))
