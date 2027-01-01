"""Build MLV TV from the public uploads playlist and visible external links."""
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlsplit
import xml.etree.ElementTree as ET


CATALOG = Path(__file__).with_name('mlv_tv_catalog.json')
VIDEO_ID = re.compile(r'[A-Za-z0-9_-]{11}')
WATCH = 'https://www.youtube.com/watch?v='


def video_id(value):
    value = (value or '').strip()
    if VIDEO_ID.fullmatch(value):
        return value
    try:
        url = urlsplit(value if '://' in value else 'https://' + value)
    except ValueError:
        return ''
    path = url.path.strip('/').split('/')
    if url.hostname in ('youtu.be', 'www.youtu.be'):
        candidate = path[0]
    elif url.hostname in ('youtube.com', 'www.youtube.com', 'm.youtube.com',
                          'music.youtube.com', 'www.youtube-nocookie.com'):
        if path[0] == 'watch':
            candidate = parse_qs(url.query).get('v', [''])[0]
        elif len(path) == 2 and path[0] in ('shorts', 'live', 'embed'):
            candidate = path[1]
        else:
            return ''
    else:
        return ''
    return candidate if VIDEO_ID.fullmatch(candidate) else ''


def utc(value):
    timestamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    return timestamp.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def watch_metadata(vid, fetch):
    """Read the original publish time for a link absent from the recent feed."""
    page = fetch(WATCH + vid).decode('utf-8')
    identifier = re.search(r'<meta itemprop="identifier" content="([^"]+)"', page)
    date = re.search(r'<meta itemprop="datePublished" content="([^"]+)"', page)
    title = re.search(r'<meta name="title" content="([^"]+)"', page)
    channel = re.search(r'"channelId":"(UC[\w-]{22})"', page)
    if not (identifier and identifier[1] == vid and date and title and channel):
        raise ValueError(f'No YouTube metadata for {vid}')
    return {'title': html.unescape(title[1]), 'published': utc(date[1]), 'channel_id': channel[1]}


def lookup_new_video(vid, fetch):
    try:
        return watch_metadata(vid, fetch)
    except (OSError, ValueError) as exc:
        # A rate-limited or invalid new link must not take down unrelated pages.
        print(f'  ! Retrying MLV TV video {vid} next build: {exc}', file=sys.stderr)
        return None


def recent_uploads(channel, fetch):
    ns = {'a': 'http://www.w3.org/2005/Atom', 'yt': 'http://www.youtube.com/xml/schemas/2015'}
    feed = ET.fromstring(fetch('https://www.youtube.com/feeds/videos.xml?channel_id=' + channel))
    recent = {}
    for entry in feed.findall('a:entry', ns):
        vid = entry.findtext('yt:videoId', '', ns)
        published = entry.findtext('a:published', '', ns)
        if VIDEO_ID.fullmatch(vid) and published and entry.findtext('yt:channelId', channel, ns) == channel:
            recent[vid] = {'title': entry.findtext('a:title', '', ns), 'published': utc(published)}
    return recent


def public_uploads(channel):
    """Read every page of the uploads playlist. Never request video or audio streams."""
    from yt_dlp import YoutubeDL

    playlist = 'UU' + channel[2:]
    options = {'extract_flat': True, 'skip_download': True, 'quiet': True, 'cachedir': False,
               'socket_timeout': 18, 'extractor_retries': 1, 'ignoreerrors': False}
    with YoutubeDL(options) as client:
        result = client.extract_info('https://www.youtube.com/playlist?list=' + playlist, download=False)
    entries = result['entries']
    if (result['id'] != playlist or result['channel_id'] != channel or not entries
            or len(entries) < (result.get('playlist_count') or 0)):
        raise ValueError('Incomplete or mismatched YouTube uploads playlist')
    return {e['id']: e['title'] for e in entries
            if e and VIDEO_ID.fullmatch(e['id']) and e.get('channel_id') == channel
            and e.get('availability') in (None, 'public') and e.get('live_status') != 'is_upcoming'}


def sync_uploads(channel, previous, fetch):
    try:
        titles = public_uploads(channel)
        if not titles:
            raise ValueError('Empty public uploads playlist')
    except Exception as exc:
        if not previous:
            raise
        print(f'  ! Using the last MLV TV catalog and recent feed: {exc}', file=sys.stderr)
        titles = None

    # YouTube can refresh the public feed before the uploads playlist.
    try:
        recent = recent_uploads(channel, fetch)
    except (OSError, ValueError, ET.ParseError) as exc:
        print(f'  ! YouTube feed unavailable: {exc}', file=sys.stderr)
        recent = {}
    if titles is None:
        return {**previous, **recent}

    uploads = {}
    for vid, title in titles.items():
        info = previous.get(vid) or recent.get(vid) or lookup_new_video(vid, fetch)
        if not info:
            continue
        if info.get('channel_id', channel) != channel:
            raise ValueError(f'Unexpected YouTube channel for {vid}')
        uploads[vid] = {'title': title, 'published': info['published']}
    if not uploads:
        raise ValueError('No dated public uploads available')
    # Only fill the gap at the front. Older removals must stay off the site.
    newest = max(item['published'] for item in uploads.values())
    for vid, info in recent.items():
        if vid not in uploads and info['published'] > newest:
            uploads[vid] = info
    return uploads


def collect_videos(channel, manual, hidden, fetch, cache_path):
    """Manual titles come from Notion. Cached metadata alone never adds external links."""
    seed = json.loads(CATALOG.read_text(encoding='utf-8'))
    cache = json.loads(cache_path.read_text(encoding='utf-8')) if cache_path.is_file() else seed
    known = {**seed['external'], **cache['external']}
    for catalog in (seed, cache):
        for vid, entry in catalog['uploads'].items():
            known[vid] = {**entry, 'channel_id': catalog['channel_id']}
    for vid, entry in seed['retained'].items():
        known[vid] = {**entry, 'channel_id': seed['channel_id']}
    uploads, retained, external = {}, {}, {}
    if channel:
        if not re.fullmatch(r'UC[\w-]{22}', channel):
            raise ValueError('Expected a YouTube channel ID in youtube_channel_id')
        if seed['channel_id'] == channel:
            retained = seed['retained']
        previous = cache if cache['channel_id'] == channel else seed
        uploads = sync_uploads(channel, previous['uploads'] if previous['channel_id'] == channel else {}, fetch)

    combined = {**retained, **uploads}
    suppressed = len(hidden.intersection(combined))
    if suppressed:
        print(f'::notice title=MLV TV::{suppressed} channel video(s) hidden by Notion Show on Site')
    for vid in manual:
        if vid in combined or vid in hidden:
            continue
        info = known.get(vid) or lookup_new_video(vid, fetch)
        if not info or info['channel_id'] == channel:
            continue  # Old rows must not reintroduce other unlisted lab videos.
        external[vid] = info
        combined[vid] = {**info, 'title': manual[vid] or info['title']}

    if channel:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps({'channel_id': channel, 'uploads': uploads, 'external': external},
                                         ensure_ascii=False), encoding='utf-8')
    now = datetime.now(timezone.utc)
    videos = []
    for vid, info in combined.items():
        if vid in hidden:
            continue
        published = info['published']
        age = now - datetime.fromisoformat(published.replace('Z', '+00:00'))
        videos.append({'id': vid, 'title': info['title'], 'url': WATCH + vid, 'auto': vid not in external,
                       'published': published, 'date': published[:10], 'new': timedelta(0) <= age < timedelta(days=7)})
    return sorted(videos, key=lambda v: v['published'], reverse=True)
