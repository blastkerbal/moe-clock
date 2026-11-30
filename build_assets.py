#!/usr/bin/env python3
"""Build the extension themes/ directory from Moe-Counter digits.

Moe-Counter (https://github.com/journey-ad/Moe-Counter) is MIT, excluding
theme images. This script is the install-time fetch-themes step: it downloads
digit files, keeps the first frame, and writes the PNGs extension.js expects.

    python3 build_assets.py fetch-themes [--out DIR] [--only a,b] [--list]

Layout (see extension.js renderGlyphs and app/moe-clock.py texture()):

    themes/themes.json
    themes/<theme>/0.png … 9.png
    themes/<theme>/colon.png
    themes/<theme>/px/0.png … 9.png
    themes/<theme>/px/colon.png

themes.json records each glyph's original size. The px/ copies are a 4×
nearest-neighbor scale, used when the pixelated setting is on.
"""
import argparse
import io
import json
import os
import shutil
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

REPO = 'journey-ad/Moe-Counter'
REFS = ('master', 'main')
# Same set the original local builder skipped.
SKIP = {
    'booru-lewd',
    'booru-qualityhentais',
    'gelbooru-h',
    'moebooru-h',
    'rule34',
    'e621',
    'cat-girls-yay',
}
# gif before png, matching the original picker. Later formats are accepted
# because Moe-Counter's themify.js also loads webp and jpeg.
EXTS = ('gif', 'png', 'webp', 'jpg', 'jpeg')
PX = 4
RAW = 'https://raw.githubusercontent.com/' + REPO
API = 'https://api.github.com/repos/' + REPO
UA = 'moe-clock-fetch-themes'


def default_out():
    return os.path.join(
        os.path.expanduser('~'),
        '.local', 'share', 'gnome-shell', 'extensions',
        'moe-clock@tomo.local', 'themes')


def fetch_bytes(url, retries=4):
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA})
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            # 404 is definitive (wrong ref or missing file). Retry other HTTP errors.
            code = exc.code
            exc.close()
            if code == 404:
                raise RuntimeError(f'HTTP 404 for {url}') from exc
            last = exc
            time.sleep(0.8 * (attempt + 1))
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last = exc
            time.sleep(0.8 * (attempt + 1))
    raise RuntimeError(f'could not download {url}: {last}')


def theme_index():
    """Return (ref, {theme: [filenames]}) from the Moe-Counter git tree."""
    last = None
    for ref in REFS:
        url = f'{API}/git/trees/{ref}?recursive=1'
        try:
            payload = json.loads(fetch_bytes(url))
        except RuntimeError as exc:
            last = exc
            if '404' in str(exc):
                continue
            raise
        if payload.get('truncated'):
            raise RuntimeError(f'Moe-Counter tree at {ref} was truncated')
        themes = {}
        prefix = 'assets/theme/'
        for item in payload.get('tree', []):
            if item.get('type') != 'blob':
                continue
            path = item.get('path') or ''
            if not path.startswith(prefix):
                continue
            parts = path[len(prefix):].split('/')
            if len(parts) != 2:
                continue
            theme, name = parts
            themes.setdefault(theme, []).append(name)
        if themes:
            return ref, themes
        last = RuntimeError(f'no themes found at {ref}')
    raise RuntimeError(f'could not list Moe-Counter themes: {last}')


def pick_filename(files, digit):
    by_lower = {name.lower(): name for name in files}
    for ext in EXTS:
        found = by_lower.get(f'{digit}.{ext}')
        if found:
            return found
    raise FileNotFoundError(
        f'no {digit}.{{{",".join(EXTS)}}} among {", ".join(sorted(files))}')


def raw_url(ref, theme, filename):
    theme_q = urllib.parse.quote(theme)
    file_q = urllib.parse.quote(filename)
    return f'{RAW}/{ref}/assets/theme/{theme_q}/{file_q}'


def require_pil():
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        sys.stderr.write(
            'Pillow is required to convert theme images.\n'
            'Install it with: python3 -m pip install --user Pillow\n')
        sys.exit(1)
    return Image, ImageDraw


def first_frame(Image, data):
    with Image.open(io.BytesIO(data)) as im:
        im.seek(0)
        return im.convert('RGBA')


def save_pair(im, dest_dir, name, Image):
    im.save(os.path.join(dest_dir, name), optimize=True)
    im.resize((im.width * PX, im.height * PX), Image.NEAREST).save(
        os.path.join(dest_dir, 'px', name), optimize=True)


def make_colon(Image, ImageDraw, height):
    """Same colon the original local builder drew from the median digit height."""
    h = height
    w = max(6, round(h * 0.28))
    s = max(2, round(h * 0.08))
    o = max(1, round(s * 0.2))
    c = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    dr = ImageDraw.Draw(c)
    for cy in (0.40, 0.66):
        y = round(h * cy)
        x = (w - s) // 2
        dr.rectangle([x - o, y - o, x + s - 1 + o, y + s - 1 + o], fill=(30, 30, 30, 255))
        dr.rectangle([x, y, x + s - 1, y + s - 1], fill=(255, 255, 255, 255))
    return c, w, h


def select_themes(index, only):
    if only:
        missing = [name for name in only if name not in index and name not in SKIP]
        nsfw = [name for name in only if name in SKIP]
        if nsfw:
            raise SystemExit('refusing NSFW themes: ' + ', '.join(nsfw))
        if missing:
            raise SystemExit('unknown themes: ' + ', '.join(missing))
        return list(only)
    names = sorted(name for name in index if name not in SKIP)
    skipped = sorted(name for name in index if name in SKIP)
    return names, skipped


def fetch_themes(out, only=None, list_only=False):
    ref, index = theme_index()
    if list_only:
        if only:
            names = select_themes(index, only)
        else:
            names, _skipped = select_themes(index, None)
        for name in names:
            print(name)
        skipped = sorted(name for name in index if name in SKIP)
        print(f'# {len(names)} themes from {REPO}@{ref}; skipped {len(skipped)}',
              file=sys.stderr)
        return

    Image, ImageDraw = require_pil()

    if only:
        names = select_themes(index, only)
        skipped = []
    else:
        names, skipped = select_themes(index, None)
    if not names:
        raise SystemExit('no themes to fetch')
    if not only and 'moebooru' not in names:
        raise SystemExit('moebooru is missing from Moe-Counter; it is the default theme')

    for name in skipped:
        print(f'skipping {name}', file=sys.stderr)

    jobs = []
    for theme in names:
        files = index[theme]
        for digit in range(10):
            try:
                filename = pick_filename(files, str(digit))
            except FileNotFoundError as exc:
                raise SystemExit(f'{theme}: {exc}') from exc
            jobs.append((theme, digit, raw_url(ref, theme, filename)))

    print(f'Downloading {len(names)} themes ({len(jobs)} digits) from {REPO}@{ref}',
          file=sys.stderr)
    blobs = {}
    errors = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(fetch_bytes, url): (theme, digit, url)
                   for theme, digit, url in jobs}
        done = 0
        for fut in as_completed(futures):
            theme, digit, url = futures[fut]
            done += 1
            try:
                blobs[(theme, digit)] = fut.result()
            except Exception as exc:  # noqa: BLE001 - report every failed digit
                errors.append(f'{theme}/{digit} ({url}): {exc}')
            if done % 50 == 0 or done == len(jobs):
                print(f'  {done}/{len(jobs)}', file=sys.stderr)
    if errors:
        raise SystemExit('download failed:\n' + '\n'.join(errors[:30]))

    parent = os.path.dirname(os.path.abspath(out)) or '.'
    os.makedirs(parent, exist_ok=True)
    staging = tempfile.mkdtemp(prefix='.moe-themes-', dir=parent)
    try:
        manifest = {}
        for theme in names:
            dest = os.path.join(staging, theme)
            os.makedirs(os.path.join(dest, 'px'))
            sizes = {}
            for digit in range(10):
                im = first_frame(Image, blobs[(theme, digit)])
                save_pair(im, dest, f'{digit}.png', Image)
                sizes[str(digit)] = [im.width, im.height]
            heights = sorted(size[1] for size in sizes.values())
            height = heights[len(heights) // 2]
            colon, cw, ch = make_colon(Image, ImageDraw, height)
            save_pair(colon, dest, 'colon.png', Image)
            sizes['colon'] = [cw, ch]
            manifest[theme] = {'sizes': sizes, 'height': height}
            print(theme, file=sys.stderr)

        with open(os.path.join(staging, 'themes.json'), 'w', encoding='utf-8') as fh:
            json.dump({'px_scale': PX, 'themes': manifest}, fh, indent=0)
            fh.write('\n')

        try:
            license_url = f'{RAW}/{ref}/LICENSE'
            license_text = fetch_bytes(license_url).decode('utf-8')
        except Exception as exc:  # noqa: BLE001
            license_text = (
                'Moe-Counter license text could not be downloaded '
                f'({exc}). See https://github.com/{REPO}/blob/{ref}/LICENSE\n'
                'That MIT license excludes theme images.\n')
        notice = (
            'Theme images in this directory were downloaded at install time from\n'
            f'https://github.com/{REPO} (assets/theme, ref {ref}).\n'
            'Moe-Counter is MIT, excluding all themes. The artwork belongs to its\n'
            'creators and is not part of the Moe Clock source repository.\n'
            'NSFW themes are not downloaded: '
            + ', '.join(sorted(SKIP)) + '.\n\n')
        with open(os.path.join(staging, 'LICENSE-Moe-Counter.txt'), 'w', encoding='utf-8') as fh:
            fh.write(notice)
            fh.write(license_text)
            if not license_text.endswith('\n'):
                fh.write('\n')

        publish(staging, os.path.abspath(out))
        staging = None
    finally:
        if staging:
            shutil.rmtree(staging, ignore_errors=True)
    print(f'{len(manifest)} themes -> {os.path.abspath(out)}')


def publish(staging, out):
    if os.path.lexists(out):
        old = out + '.old'
        if os.path.lexists(old):
            shutil.rmtree(old)
        os.rename(out, old)
        try:
            os.rename(staging, out)
        except Exception:
            os.rename(old, out)
            raise
        shutil.rmtree(old, ignore_errors=True)
    else:
        os.rename(staging, out)


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='cmd', required=True)
    fetch = sub.add_parser('fetch-themes', help='download digits into themes/')
    fetch.add_argument('--out', default=default_out(),
                        help='destination themes directory (default: installed extension)')
    fetch.add_argument('--only', default='',
                        help='comma-separated theme names to download')
    fetch.add_argument('--list', action='store_true',
                        help='print theme names and do not download')
    return parser.parse_args(argv)


def main(argv):
    args = parse_args(argv)
    if args.cmd == 'fetch-themes':
        only = [part for part in args.only.split(',') if part] or None
        try:
            fetch_themes(args.out, only=only, list_only=args.list)
        except urllib.error.HTTPError as exc:
            raise SystemExit(f'HTTP {exc.code} from {exc.url}') from exc
        except RuntimeError as exc:
            raise SystemExit(str(exc)) from exc
        return 0
    raise SystemExit(f'unknown command {args.cmd}')


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
