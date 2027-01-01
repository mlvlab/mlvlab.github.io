import io
import json
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import Mock, patch

import mlv_tv as tv


CHANNEL = 'UCVrQb8tuebaf86q0N6Rmfpg'
EXTERNAL = 'UCGrDqGtuzUBKY5zjqHbq84A'
DRONE = '7MD1YtBRjWU'


class MlvTVTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.cache = Path(directory.name) / 'metadata.json'
        def empty_feed(url):
            self.assertEqual(url, 'https://www.youtube.com/feeds/videos.xml?channel_id=' + CHANNEL)
            return b'<feed/>'

        self.fetch = Mock(side_effect=empty_feed)

    def test_id_and_link_forms(self):
        for value in ('DHITTEfH1qs', 'https://www.youtube.com/watch?list=abc&v=DHITTEfH1qs',
                      'youtu.be/DHITTEfH1qs?t=5', 'https://m.youtube.com/shorts/DHITTEfH1qs',
                      'https://www.youtube-nocookie.com/embed/DHITTEfH1qs', 'youtube.com/live/DHITTEfH1qs'):
            self.assertEqual(tv.video_id(value), 'DHITTEfH1qs')
        for value in ('', 'short', 'https://example.org/watch?v=DHITTEfH1qs',
                      'https://youtube.com/playlist?list=DHITTEfH1qs', 'https://youtu.be/DHITTEfH1qs123'):
            self.assertEqual(tv.video_id(value), '')

    def test_verified_catalog_survives_outage_and_external_rows_control_visibility(self):
        catalog = json.loads(tv.CATALOG.read_text(encoding='utf-8'))
        manual = {'-ddlpMOvfIc': 'YTN', 'DHITTEfH1qs': 'QAT'}
        with patch.object(tv, 'public_uploads', side_effect=OSError('offline')), \
                patch.object(tv, 'recent_uploads', side_effect=OSError('offline')), redirect_stderr(io.StringIO()):
            videos = tv.collect_videos(CHANNEL, manual, set(), self.fetch, self.cache)
            after = tv.collect_videos(CHANNEL, {}, set(), self.fetch, self.cache)
        self.assertEqual(set(catalog['retained']), {DRONE})
        self.assertEqual({v['id'] for v in videos}, set(catalog['uploads']) | {DRONE} | manual.keys())
        self.assertEqual(len(after), len(catalog['uploads']) + 1)
        self.assertTrue(all(v['auto'] for v in after))
        times = [v['published'] for v in videos]
        self.assertEqual(times, sorted(times, reverse=True))
        self.assertEqual([v['title'] for v in videos if not v['auto']], ['YTN', 'QAT'])

    def test_full_playlist_newer_than_rss_window_and_new_external_video_same_day(self):
        ids = [f'{i:011d}' for i in range(22)]
        titles = {vid: f'Upload {index}' for index, vid in enumerate(ids)}
        feed = f'''<feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015">
          <entry><yt:videoId>{ids[0]}</yt:videoId><title>Title</title>
          <published>2026-12-28T13:00:00+01:00</published></entry></feed>'''
        def fetch(url):
            if '/feeds/' in url:
                return feed.encode()
            vid = url.split('v=')[1]
            self.assertNotEqual(vid, ids[0])
            owner = EXTERNAL if vid == 'abc123def45' else CHANNEL
            time = '03:30' if owner == EXTERNAL else '03:00'
            return (f'<meta name="title" content="Demo &amp; Talk"><meta itemprop="identifier" content="{vid}">'
                    f'<meta itemprop="datePublished" content="2026-12-28T{time}:00-08:00">'
                    f'{{"channelId":"{owner}"}}').encode()
        with patch.object(tv, 'public_uploads', return_value=titles), redirect_stdout(io.StringIO()):
            manual = {'abc123def45': '', ids[0]: 'Duplicate', 'unlisted001': 'Other lab upload'}
            videos = tv.collect_videos(CHANNEL, manual, {ids[1]}, fetch, self.cache)
            self.assertEqual([v['id'] for v in videos], [ids[0], 'abc123def45', *ids[2:], DRONE])
            self.assertEqual(videos[0]['title'], 'Upload 0')
            self.assertEqual(videos[1]['title'], 'Demo & Talk')
            self.assertEqual(videos[1]['published'], '2026-12-28T11:30:00Z')
            self.assertEqual(videos[1]['date'], '2026-12-28')
        with patch.object(tv, 'public_uploads', side_effect=OSError()), \
                patch.object(tv, 'recent_uploads', return_value={}), \
                redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            cached = tv.collect_videos(CHANNEL, {'abc123def45': ''}, {ids[1]}, self.fetch, self.cache)
        self.assertEqual(cached, videos)

    def test_unchanged_playlist_picks_up_newer_feed_entries_and_respects_notion_visibility(self):
        feed = {
            'newvideo001': {'title': 'New upload', 'published': '2026-12-31T10:00:00Z'},
            'krfbBGgg2hM': {'title': 'Duplicate', 'published': '2026-12-31T08:31:19Z'},
            'oldvideo001': {'title': 'Old removal', 'published': '2025-12-31T10:00:00Z'},
        }
        with patch.object(tv, 'public_uploads', return_value={'krfbBGgg2hM': 'Latest in playlist'}), \
                patch.object(tv, 'recent_uploads', return_value=feed):
            visible = tv.collect_videos(CHANNEL, {}, set(), self.fetch, self.cache)
            with redirect_stdout(io.StringIO()) as log:
                hidden = tv.collect_videos(CHANNEL, {}, {'newvideo001'}, self.fetch, self.cache)
            self.assertIn('1 channel video(s) hidden', log.getvalue())
        self.assertEqual([v['id'] for v in visible], ['newvideo001', 'krfbBGgg2hM', DRONE])
        self.assertEqual([v['id'] for v in hidden], ['krfbBGgg2hM', DRONE])
        self.assertEqual(visible[1]['title'], 'Latest in playlist')
        self.fetch.assert_not_called()

    def test_no_phantom_uploads_after_removal_or_when_automatic_sync_is_off(self):
        with patch.object(tv, 'public_uploads', return_value={'krfbBGgg2hM': 'Current'}) as listing:
            videos = tv.collect_videos(CHANNEL, {'QOpWYhMxAls': 'Old row'}, set(), self.fetch, self.cache)
            manual = tv.collect_videos('', {'DHITTEfH1qs': 'QAT'}, set(), self.fetch, self.cache)
        listing.assert_called_once_with(CHANNEL)
        self.assertEqual([v['id'] for v in videos], ['krfbBGgg2hM', DRONE])
        self.assertEqual([v['id'] for v in manual], ['DHITTEfH1qs'])

    def test_new_external_link_is_retried_after_rate_limit(self):
        manual = {'abc123def45': 'New external'}
        with patch.object(tv, 'public_uploads', return_value={'krfbBGgg2hM': 'Lab'}), \
                patch.object(tv, 'watch_metadata', side_effect=[OSError('HTTP 429'),
                    {'channel_id': EXTERNAL, 'title': 'Video', 'published': '2026-12-31T08:30:00Z'}]), \
                redirect_stderr(io.StringIO()):
            first = tv.collect_videos(CHANNEL, manual, set(), self.fetch, self.cache)
            second = tv.collect_videos(CHANNEL, manual, set(), self.fetch, self.cache)
        self.assertEqual([v['id'] for v in first], ['krfbBGgg2hM', DRONE])
        self.assertEqual([v['id'] for v in second], ['krfbBGgg2hM', 'abc123def45', DRONE])


if __name__ == '__main__':
    unittest.main()
