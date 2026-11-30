// Moe Clock: draws the lock screen and top bar clocks with Moe-Counter digit images (offline).
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';

import {Extension, InjectionManager} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as UnlockDialog from 'resource:///org/gnome/shell/ui/unlockDialog.js';

const FALLBACK_THEME = 'moebooru';
// Top bar date formats (no weekday).
const DATE_FORMATS = {'month-day': '%b %-d', 'day-month': '%-d %b', 'numeric': '%-m/%-d'};

// Shared renderer: fills an St.BoxLayout with digit widgets. Returns false if nothing changed.
function renderGlyphs(ext, row, state, {theme, height, seconds, gap, prefix}) {
    const s = ext._settings;
    const manifest = ext._manifest;
    if (!manifest.themes[theme])
        theme = manifest.themes[FALLBACK_THEME] ? FALLBACK_THEME : Object.keys(manifest.themes)[0];
    const info = manifest.themes[theme];
    const H = height;
    const px = s.get_boolean('pixelated');
    const colon = s.get_boolean('show-colon');

    const now = GLib.DateTime.new_now_local();
    let fmt = s.get_string('clock-format');
    if (fmt === 'system')
        fmt = ext._ifaceSettings.get_string('clock-format') === '12h' ? '12h' : '24h';
    let h = now.get_hour();
    let ampm = null;
    if (fmt === '12h') {
        ampm = h < 12 ? 'AM' : 'PM';
        h = h % 12 || 12;
    }
    const pad = n => String(n).padStart(2, '0');
    const groups = [s.get_boolean('leading-zero') ? pad(h) : String(h), pad(now.get_minute())];
    if (seconds)
        groups.push(pad(now.get_second()));
    const glyphs = [];
    groups.forEach((g, i) => {
        if (i > 0)
            glyphs.push(colon ? 'colon' : 'gap');
        glyphs.push(...g);
    });
    const pre = prefix ? now.format(prefix) : '';
    const key = `${theme}|${H}|${px}|${gap}|${glyphs.join(',')}|${ampm}|${pre}`;
    if (key === state.key)
        return false;
    state.key = key;

    row.destroy_all_children();
    const textStyle = `font-size: ${Math.max(9, Math.round(H * (prefix ? 0.5 : 0.22)))}px; font-weight: bold;`;
    if (pre) {
        row.add_child(new St.Label({
            text: pre, y_align: Clutter.ActorAlign.CENTER,
            style: `font-weight: bold; margin-right: 6px;`,
        }));
    }
    const base = `${ext.path}/themes/${theme}/${px ? 'px/' : ''}`;
    const scale = H / info.height;
    glyphs.forEach((g, i) => {
        let w, style;
        if (g === 'gap') {
            w = Math.round(H * 0.15);
            style = `height: ${H}px;`;
        } else {
            const [sw, sh] = info.sizes[g];
            w = Math.max(1, Math.round(sw * scale));
            const gh = Math.max(1, Math.round(sh * scale));
            const uri = GLib.filename_to_uri(`${base}${g}.png`, null);
            style = `background-image: url("${uri}"); background-size: ${w}px ${gh}px; height: ${gh}px;`;
        }
        row.add_child(new St.Widget({
            style: `${style} width: ${w}px; margin-left: ${i > 0 ? gap : 0}px;`,
            y_align: prefix ? Clutter.ActorAlign.CENTER : Clutter.ActorAlign.END,
        }));
    });
    if (ampm) {
        row.add_child(new St.Label({
            text: ampm,
            y_align: prefix ? Clutter.ActorAlign.CENTER : Clutter.ActorAlign.END,
            style: prefix ? 'font-weight: bold; margin-left: 4px;'
                : `${textStyle} color: white; margin-left: 8px; text-shadow: 0 1px 3px rgba(0,0,0,0.6);`,
        }));
    }
    return true;
}

class ClockPatchBase {
    constructor(ext) {
        this._ext = ext;
        this._settings = ext._settings;
        this._secondsId = 0;
        this._state = {key: null};
    }

    _connectCommon(wallClock, owner) {
        this._settings.connectObject('changed', () => this._sync(), this);
        this._ext._ifaceSettings.connectObject('changed::clock-format', () => this._update(), this);
        // Plain connect (not connectObject): GNOME disposes the lock screen WallClock
        // before our destroy handler runs, and a tracked connection would warn later.
        this._wallClockId = wallClock?.connect('notify::clock', () => this._update()) ?? 0;
        owner.connectObject('destroy', () => this._teardown(false), this);
    }

    _setSeconds(on) {
        if (on && !this._secondsId) {
            this._secondsId = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 1, () => {
                this._update();
                return GLib.SOURCE_CONTINUE;
            });
        } else if (!on && this._secondsId) {
            GLib.source_remove(this._secondsId);
            this._secondsId = 0;
        }
    }

    _update() {
        if (!this._row)
            return;
        try {
            this._render();
        } catch (e) {
            console.error(`moe-clock: render failed: ${e}`);
            this._showStock(true);
        }
    }

    _teardown(restoreStock) {
        this._setSeconds(false);
        this._settings.disconnectObject(this);
        this._ext._ifaceSettings.disconnectObject(this);
        // When the owner is being destroyed, GNOME has already disposed its WallClock
        // (whose handlers die with it), so only disconnect it on a normal restore.
        if (restoreStock && this._wallClockId)
            this._wallClock?.disconnect(this._wallClockId);
        this._wallClockId = 0;
        this._owner?.disconnectObject(this);
        const row = this._row;
        this._row = null;
        if (restoreStock) {
            row?.destroy();
            this._showStock(true);
        }
        this._ext._patches?.delete(this);
    }

    restore() {
        this._teardown(true);
    }
}

class LockClockPatch extends ClockPatchBase {
    constructor(clock, ext) {
        super(ext);
        this._clock = this._owner = clock;
        this._wallClock = clock._wallClock;
        this._row = new St.BoxLayout({name: 'moe-clock-row', x_align: Clutter.ActorAlign.CENTER});
        clock.insert_child_at_index(this._row, Math.max(0, clock.get_children().indexOf(clock._time)));
        this._connectCommon(this._wallClock, clock);
        this._sync();
    }

    _sync() {
        const on = this._settings.get_boolean('lock-enabled');
        this._showStock(!on);
        this._clock._date.visible = !on || this._settings.get_boolean('show-date');
        this._setSeconds(on && this._settings.get_boolean('show-seconds'));
        this._state.key = null;
        this._update();
    }

    _showStock(stock) {
        this._clock._time.visible = stock;
        if (this._row)
            this._row.visible = !stock;
        if (stock)
            this._clock._date.show();
    }

    _render() {
        if (!this._settings.get_boolean('lock-enabled'))
            return;
        const s = this._settings;
        renderGlyphs(this._ext, this._row, this._state, {
            theme: s.get_string('theme'),
            height: s.get_int('digit-height'),
            seconds: s.get_boolean('show-seconds'),
            gap: s.get_int('spacing'),
        });
    }

    _teardown(restoreStock) {
        super._teardown(restoreStock);
        if (this._clock)
            this._clock._moeClockPatch = null;
    }
}

class PanelClockPatch extends ClockPatchBase {
    constructor(dateMenu, ext) {
        super(ext);
        this._dateMenu = this._owner = dateMenu;
        this._label = dateMenu._clockDisplay;
        this._wallClock = dateMenu._clock;
        this._row = new St.BoxLayout({
            name: 'moe-clock-panel-row',
            y_align: Clutter.ActorAlign.CENTER,
            style: 'spacing: 0px;',
        });
        const box = this._label.get_parent();
        box.insert_child_above(this._row, this._label);
        this._connectCommon(this._wallClock, dateMenu);
        Main.panel.connectObject('notify::height', () => this._update(), this);
        this._sync();
    }

    _teardown(restoreStock) {
        Main.panel.disconnectObject(this);
        super._teardown(restoreStock);
    }

    _sync() {
        const on = this._settings.get_boolean('top-enabled');
        this._showStock(!on);
        this._setSeconds(on && this._settings.get_boolean('top-show-seconds'));
        this._state.key = null;
        this._update();
    }

    _showStock(stock) {
        this._label.visible = stock;
        if (this._row)
            this._row.visible = !stock;
    }

    _panelHeight() {
        const scale = St.ThemeContext.get_for_stage(global.stage).scale_factor || 1;
        const ph = Main.panel.height > 0 ? Main.panel.height / scale : 32;
        return Math.max(12, Math.round(ph - 6));
    }

    _render() {
        if (!this._settings.get_boolean('top-enabled'))
            return;
        const s = this._settings;
        const theme = s.get_string('top-theme') || s.get_string('theme');
        const fixed = s.get_int('top-digit-height');
        const height = Math.min(fixed > 0 ? fixed : this._panelHeight(), this._panelHeight());
        renderGlyphs(this._ext, this._row, this._state, {
            theme,
            height,
            seconds: s.get_boolean('top-show-seconds'),
            gap: 0,
            prefix: s.get_boolean('top-show-date')
                ? (DATE_FORMATS[s.get_string('top-date-format')] ?? DATE_FORMATS['month-day']) : null,
        });
    }
}

export default class MoeClockExtension extends Extension {
    enable() {
        this._settings = this.getSettings();
        this._ifaceSettings = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
        this._patches = new Set();
        const [, bytes] = Gio.File.new_for_path(`${this.path}/themes/themes.json`).load_contents(null);
        this._manifest = JSON.parse(new TextDecoder().decode(bytes));

        const ext = this;
        this._injectionManager = new InjectionManager();
        this._injectionManager.overrideMethod(UnlockDialog.UnlockDialog.prototype, '_showClock',
            original => function (...args) {
                ext._patchLockClock(this._clock);
                return original.apply(this, args);
            });
        this._patchLockClock(Main.screenShield?._dialog?._clock);

        const dateMenu = Main.panel?.statusArea?.dateMenu;
        if (dateMenu?._clockDisplay && dateMenu._clockDisplay.get_parent()) {
            try {
                this._patches.add(new PanelClockPatch(dateMenu, this));
            } catch (e) {
                console.error(`moe-clock: could not patch top bar clock: ${e}`);
            }
        }
    }

    _patchLockClock(clock) {
        if (!clock || clock._moeClockPatch || !clock._time || !clock._date)
            return;
        try {
            const patch = new LockClockPatch(clock, this);
            clock._moeClockPatch = patch;
            this._patches.add(patch);
        } catch (e) {
            console.error(`moe-clock: could not patch lock screen clock: ${e}`);
        }
    }

    disable() {
        this._injectionManager?.clear();
        this._injectionManager = null;
        for (const p of [...this._patches])
            p.restore();
        this._patches = null;
        this._settings = null;
        this._ifaceSettings = null;
        this._manifest = null;
    }
}
