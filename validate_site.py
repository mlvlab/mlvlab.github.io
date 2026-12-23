#!/usr/bin/env python3
"""Reject incomplete media bundles before they replace the published site."""
import argparse
import json
from fractions import Fraction
from pathlib import Path, PurePosixPath

from PIL import Image

from publication_media import PREVIEW_FPS, PREVIEW_SIZE, video_info

HERE = Path(__file__).resolve().parent
STATIC_IMAGES = ('logo', 'hero', 'collab', 'research_banner', 'banner_people', 'banner_photos')


def local_image_path(rel):
    path = PurePosixPath(str(rel))
    return (str(rel).startswith('img/') and not path.is_absolute()
            and '..' not in path.parts and '\\' not in str(rel)
            and '?' not in str(rel) and '#' not in str(rel))


def image_references(data):
    for collection, field in (('people', 'photo'), ('pubs', 'thumb'), ('pubs', 'preview'),
                              ('pubs', 'poster'), ('photos', 'img'),
                              ('highlights', 'img'), ('videos', 'thumb'), ('socials', 'icon')):
        for row in data.get(collection, []):
            if row.get(field):
                yield row[field]
    for topic in data.get('topics', []):
        for figure in topic.get('figures', []):
            if figure.get('img'):
                yield figure['img']


def validate(data, assets, root, require_static=True):
    errors = []
    required = set(image_references(data))
    if require_static:
        required.update(STATIC_IMAGES)
    for key in sorted(required - assets.keys()):
        errors.append(f'missing asset: {key}')
    for paper in data.get('pubs', []):
        if str(assets.get(paper.get('thumb'), '')).endswith('.mp4'):
            if not paper.get('poster') or not str(assets.get(paper.get('preview'), '')).endswith('.mp4'):
                errors.append(f"{paper['thumb']}: missing video preview or poster")
    checked = set()
    for key, rel in assets.items():
        if not local_image_path(rel):
            errors.append(f'{key}: expected a local img/ path, got {rel}')
            continue
        video = rel.endswith('.mp4')
        if video and not key.startswith(('pubthumb:', 'pubpreview:')):
            errors.append(f'{key}: video outside a publication thumbnail')
            continue
        preview = video and key.startswith('pubpreview:')
        check = (rel, preview)
        if check in checked:
            continue
        checked.add(check)
        path = Path(root) / rel
        if not path.is_file():
            errors.append(f'{key}: missing file {rel}')
            continue
        try:
            if video:
                info = video_info(path)
                if preview and (
                    max(info['width'], info['height']) > PREVIEW_SIZE or
                    Fraction(info['avg_frame_rate']) > PREVIEW_FPS
                ):
                    errors.append(f'{key}: video preview exceeds the size or frame rate limit')
                continue
            with Image.open(path) as im:
                im.verify()
            with Image.open(path) as im:
                im.load()
        except Exception as error:
            errors.append(f'{key}: invalid {"video" if video else "image"} {rel}: {error}')
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot', action='store_true', help='validate the repository backup')
    args = parser.parse_args()
    if args.snapshot:
        root = HERE / 'snapshot'
        data = json.loads((root / 'site_data.json').read_text())
        manifest = json.loads((root / 'manifest.json').read_text())
        assets = manifest['files']
    else:
        config = json.loads((HERE / 'config.json').read_text())
        root = HERE / config['output_dir']
        data = json.loads((HERE / 'build/site_data.json').read_text())
        assets = json.loads((HERE / 'build/assets.json').read_text())
    errors = validate(data, assets, root)
    if args.snapshot:
        errors += validate({}, manifest.get('archive', {}).get('files', {}), root, require_static=False)
    if errors:
        raise SystemExit('Image validation failed:\n' + '\n'.join(errors))
    print(f'Validated {len(assets)} media references and all local media files.')


if __name__ == '__main__':
    main()
