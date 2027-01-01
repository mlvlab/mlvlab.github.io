import base64
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout, redirect_stderr

from publication_media import video_info
from refresh_snapshot import create_snapshot
from validate_site import validate


ROOT = Path(__file__).resolve().parents[1]
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a1XkAAAAASUVORK5CYII=')


class ImageFallbackTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.snapshot = self.root / 'snapshot'
        self.snapshot.mkdir()

    def load(self, files=None, labels=None, identities=None, aliases=None, archive=None):
        manifest = {'files': files or {}, 'labels': labels or {},
                    'identities': identities or {}, 'aliases': aliases or {},
                    'archive': archive or {}}
        (self.snapshot / 'manifest.json').write_text(json.dumps(manifest))
        config = json.loads((ROOT / 'config.json').read_text())
        config['youtube_channel_id'] = ''
        (self.root / 'config.json').write_text(json.dumps(config))
        source = self.root / 'fetch_notion.py'
        source.write_text((ROOT / 'fetch_notion.py').read_text())
        spec = importlib.util.spec_from_file_location('fetch_under_test', source)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_reordered_figure_uses_caption_instead_of_previous_row_number(self):
        module = self.load({'fig:1:0': 'old.webp', 'fig:2:0': 'wanted.webp'},
                           {'fig:1:0': 'Another paper', 'fig:2:0': 'Target paper'})
        self.assertEqual(module.snapshot_file('fig:1:0', 'fig', 'Target paper'),
                         self.snapshot / 'wanted.webp')

    def test_new_slide_does_not_take_unrelated_positional_image(self):
        module = self.load({'slide:0': 'old.webp'}, {'slide:0': 'Previous event'})
        self.assertIsNone(module.snapshot_file('slide:0', 'slide', 'New event'))

    def test_publication_title_alias_can_reuse_a_figure(self):
        module = self.load({'fig:3:0': 'paper.webp'}, {'fig:3:0': 'Figure caption'},
                           aliases={'pubthumb': {'paper title': ['fig:3:0']}})
        self.assertEqual(module.snapshot_file('pubthumb:1', 'fig', 'Paper title'),
                         self.snapshot / 'paper.webp')

    def test_repeated_lookup_does_not_consume_next_duplicate_photo(self):
        module = self.load({'photo:0': 'first.webp', 'photo:1': 'second.webp'},
                           {'photo:0': 'Lab picnic', 'photo:1': 'Lab picnic'})
        self.assertEqual(module.snapshot_file('photo:8', 'photo', 'Lab picnic'),
                         self.snapshot / 'first.webp')
        self.assertEqual(module.snapshot_file('photo:8', 'photo', 'Lab picnic'),
                         self.snapshot / 'first.webp')
        self.assertEqual(module.snapshot_file('photo:9', 'photo', 'Lab picnic'),
                         self.snapshot / 'second.webp')

    def test_known_but_missing_snapshot_file_fails_the_build(self):
        module = self.load({'hero': 'missing.webp'})
        with self.assertRaises(RuntimeError):
            module.save_image('hero', 'hero', [])

    def test_expired_google_sites_source_without_backup_fails_the_build(self):
        module = self.load()
        with self.assertRaises(RuntimeError):
            module.save_image('person:1', 'person',
                              ['https://lh3.googleusercontent.com/sitesv/expired'], label='New person')

    def test_intentionally_absent_optional_photo_is_allowed(self):
        module = self.load()
        self.assertEqual(module.save_image('person:1', 'person', [], label='New person'), '')

    def test_text_preview_tolerates_unavailable_images(self):
        module = self.load({'hero': 'missing.webp'})
        with redirect_stderr(io.StringIO()):
            self.assertEqual(module.save_image('hero', 'hero', [], no_images=True), '')

    def test_row_identity_survives_both_caption_edit_and_reordering(self):
        module = self.load({'fig:1:0': 'other.webp', 'fig:2:0': 'wanted.webp'},
                           {'fig:1:0': 'Renamed caption', 'fig:2:0': 'Old caption'},
                           identities={'fig:1:0': 'other-row', 'fig:2:0': 'same-row'})
        self.assertEqual(module.snapshot_file('fig:1:0', 'fig', 'Renamed caption', source_id='same-row'),
                         self.snapshot / 'wanted.webp')

    def test_caption_match_cannot_override_conflicting_known_row_identity(self):
        module = self.load({'photo:0': 'other.webp'}, {'photo:0': 'Lab picnic'},
                           identities={'photo:0': 'other-row'})
        self.assertIsNone(module.snapshot_file('photo:9', 'photo', 'Lab picnic', source_id='new-row'))

    def test_publication_alias_accepts_the_reused_figures_own_identity(self):
        module = self.load({'fig:1:0': 'paper.webp'}, {'fig:1:0': 'Caption'},
                           identities={'fig:1:0': 'figure-row'},
                           aliases={'pubthumb': {'paper title': ['fig:1:0']}})
        self.assertEqual(module.snapshot_file('pubthumb:1', 'fig', 'Paper title', source_id='paper-row'),
                         self.snapshot / 'paper.webp')

    def test_two_publications_can_share_an_explicitly_aliased_figure_backup(self):
        module = self.load({'fig:1:0': 'paper.webp'}, {'fig:1:0': 'Figure caption'},
                           aliases={'pubthumb': {'first paper': ['fig:1:0'],
                                                'second paper': ['fig:1:0']}})
        self.assertEqual(module.snapshot_file('pubthumb:1', 'fig', 'First paper'),
                         self.snapshot / 'paper.webp')
        self.assertEqual(module.snapshot_file('pubthumb:2', 'fig', 'Second paper'),
                         self.snapshot / 'paper.webp')

    def row(self, identity, **values):
        props = {}
        for key, value in values.items():
            if isinstance(value, list):
                props[key] = {'type': 'relation', 'relation': [{'id': v} for v in value]}
            elif isinstance(value, (int, float)) or (key == 'Order' and value is None):
                props[key] = {'type': 'number', 'number': value}
            else:
                props[key] = {'type': 'rich_text', 'rich_text': [{'plain_text': value}]}
        return {'id': identity, 'created_time': '2026-10-13T00:00:00Z', 'properties': props}

    def run_main(self, module, tables, argv=None, download=None, migrated=()):
        sources = {module.CFG['data_sources'][name]: rows for name, rows in tables.items()}
        with patch.object(module, 'TOKEN', 'test-token'), \
                patch.object(module, 'has_order_marker', side_effect=lambda source: source in migrated), \
                patch.object(module, 'query_all', side_effect=lambda source: sources.get(source, [])), \
                patch.object(module, 'fetch_bytes', side_effect=download or OSError('offline')), \
                patch('sys.argv', ['fetch_notion.py'] + (argv or [])), \
                redirect_stdout(io.StringIO()):
            module.main()
        return json.loads((self.root / 'build' / 'site_data.json').read_text()), \
            json.loads((self.root / 'build' / 'assets.json').read_text())

    def test_generated_timestamp_uses_utc(self):
        module = self.load()
        with patch.object(module.time, 'gmtime', return_value=module.time.gmtime(0)):
            data, _ = self.run_main(module, {})
        self.assertEqual(data['generated'], '1970-01-01 00:00')

    def test_missing_gallery_backups_are_reported_together_and_stop_the_build(self):
        module = self.load()
        photos = [self.row(name, Caption=name, Order=i, **{'Image URL': 'https://lh3.googleusercontent.com/sitesv/expired'})
                  for i, name in enumerate(['Poster', 'Workshop'], 1)]
        with self.assertRaises(RuntimeError) as failure:
            self.run_main(module, {'photos': photos})
        self.assertIn('Poster', str(failure.exception))
        self.assertIn('Workshop', str(failure.exception))
        self.assertFalse((self.root / 'build' / 'site_data.json').exists())

    def test_topic_description_preserves_native_links_and_bold_text(self):
        module = self.load()
        topic = self.row('topic', Topic='Vision', Order=1)
        url = 'https://example.org/AI_(vision)?a=1&b=2'
        topic['properties']['Description'] = {'type': 'rich_text', 'rich_text': [
            {'plain_text': 'See\n'},
            {'plain_text': '[Project]', 'annotations': {'bold': True}, 'href': url},
        ]}
        data, _ = self.run_main(module, {'topics': [
            topic, self.row('plain', Topic='Video', Order=2, Description='Plain text'),
        ]})
        formatted, plain = data['topics']
        self.assertEqual(formatted['desc_segments'], [
            {'text': 'See\n', 'bold': False, 'color': 'default', 'href': ''},
            {'text': '[Project]', 'bold': True, 'color': 'default', 'href': url},
        ])
        self.assertEqual(plain['desc'], 'Plain text')
        self.assertNotIn('desc_segments', plain)

    def test_research_lists_use_publication_topics_without_curated_relations(self):
        module = self.load()
        hidden = self.row('hidden-paper', Title='Hidden paper', Year=2027,
                          **{'Research Topics': ['topic-a']})
        hidden['properties']['Show on Site'] = {'type': 'checkbox', 'checkbox': False}
        data, _ = self.run_main(module, {
            'topics': [self.row('topic-a', Topic='First topic', Order=1,
                                **{'Related Publications': ['legacy-paper']}),
                       self.row('topic-b', Topic='Second topic', Order=2)],
            'publications': [self.row('new-paper', Title='New paper', Year=2026,
                                      **{'Research Topics': ['topic-a', 'topic-b', 'topic-a', 'missing-topic'],
                                         'Venue (short)': 'ICML', 'Paper Link': 'https://example.org/paper',
                                         'Presentation': 'Oral'}),
                             self.row('legacy-paper', Title='Legacy selection', Year=2025), hidden],
        })
        paper, legacy = data['pubs']
        self.assertEqual(paper['topics'], [1, 2])
        self.assertEqual(legacy['topics'], [])
        expected = [{'venue': "ICML '26", 'title': 'New paper', 'url': 'https://example.org/paper',
                     'note': 'Oral', 'pub': paper['id']}]
        self.assertEqual(data['topics'][0]['related'], expected)
        self.assertEqual(data['topics'][1]['related'], expected)

    def test_inserting_a_topic_with_fractional_order_preserves_paper_links(self):
        module = self.load()
        data, _ = self.run_main(module, {
            'topics': [self.row('old', Topic='Agents', Order=1),
                       self.row('new', Topic='Video', Order=0.5)],
            'publications': [self.row('paper', Title='Agent paper', **{'Research Topics': ['old']})],
        })
        self.assertEqual([t['name'] for t in data['topics']], ['Video', 'Agents'])
        self.assertEqual(data['pubs'][0]['topics'], [2])
        self.assertEqual([len(t['related']) for t in data['topics']], [0, 1])

    def test_research_lists_update_when_a_publication_changes_topics(self):
        module = self.load()
        paper = self.row('paper', Title='Moving paper', Year=2026,
                         **{'Research Topics': ['topic-a']})
        tables = {'topics': [self.row('topic-a', Topic='First topic', Order=1,
                                     **{'Related Publications': ['paper']}),
                             self.row('topic-b', Topic='Second topic', Order=2)],
                  'publications': [paper]}
        before, _ = self.run_main(module, tables)
        self.assertEqual([len(t['related']) for t in before['topics']], [1, 0])
        paper['properties']['Research Topics']['relation'] = [{'id': 'topic-b'}]
        after, _ = self.run_main(module, tables)
        self.assertEqual([len(t['related']) for t in after['topics']], [0, 1])
        self.assertEqual(after['pubs'][0]['topics'], [2])

    def test_research_lists_keep_publication_order_after_integer_order_migration(self):
        module = self.load()
        data, _ = self.run_main(module, {
            'topics': [self.row('topic', Topic='Topic')],
            'publications': [self.row('newer-year', Title='Newer year', Year=2026, Order=1,
                                      **{'Research Topics': ['topic']}),
                             self.row('higher-order', Title='Higher order', Year=2025, Order=2,
                                      **{'Research Topics': ['topic']})],
        }, migrated=(module.CFG['data_sources']['publications'],))
        self.assertEqual([p['title'] for p in data['pubs']], ['Higher order', 'Newer year'])
        self.assertEqual([p['title'] for p in data['topics'][0]['related']], ['Higher order', 'Newer year'])

    def test_highlights_keep_fractional_orders_between_adjacent_slides(self):
        module = self.load()
        rows = [self.row(str(n), Caption=str(n), Order=n, **{'Image URL': 'https://example.invalid/slide.png'})
                for n in (16.5, 16, 17)]
        with patch.object(module, 'api') as api:
            data, _ = self.run_main(module, {'highlights': rows}, download=lambda url: PNG,
                                    migrated=(module.CFG['data_sources']['highlights'],))
        self.assertEqual([slide['caption'] for slide in data['highlights']], ['17', '16.5', '16'])
        api.assert_not_called()

    def test_blank_order_gets_next_integer_above_fractional_maximum(self):
        module = self.load()
        rows = [self.row('existing', Order=16.5), self.row('new', Order=None)]
        with patch.object(module, 'api') as api:
            display = module.ordered_rows(rows, 'highlights', True)
            api.assert_called_once_with('PATCH', '/pages/new', {'properties': {'Order': {'number': 17}}})
        self.assertEqual([row['properties']['Order']['number'] for row in display], [17, 16.5])

    def test_invalid_or_duplicate_orders_fail_before_filling_blanks(self):
        module = self.load()
        for value in (-1, 0, 0.5, float('nan'), float('inf'), 16.5, 17.0):
            with self.subTest(value=value), patch.object(module, 'api') as api:
                rows = [self.row('blank', Order=None), self.row('a', Order=16.5),
                        self.row('b', Order=17), self.row('invalid', Order=value)]
                with self.assertRaisesRegex(ValueError, 'Order on invalid'):
                    module.ordered_rows(rows, 'highlights', True)
                api.assert_not_called()

    def test_integer_orders_include_hidden_rows_and_resume_after_partial_write(self):
        module = self.load()
        existing = self.row('hidden', Order=17)
        existing['properties']['Show on Site'] = {'type': 'checkbox', 'checkbox': False}
        rows = [self.row('b', Order=None), existing, self.row('a', Order=None)]
        with patch.object(module, 'api', side_effect=[{}, OSError('offline')]):
            with self.assertRaises(OSError):
                module.ordered_rows(rows, 'people', True)
        with patch.object(module, 'api') as api:
            display = module.ordered_rows(rows, 'people', True)
            api.assert_called_once_with('PATCH', '/pages/b', {'properties': {'Order': {'number': 19}}})
            self.assertEqual([r['id'] for r in display], ['a', 'b'])
            module.ordered_rows(rows, 'people', True)
            self.assertEqual(api.call_count, 1)

    def test_migrated_publications_use_global_order_across_years(self):
        module = self.load()
        rows = [self.row('a', Order=3, Year=2025), self.row('b', Order=1, Year=2026),
                self.row('c', Order=2, Year=2026)]
        with patch.object(module, 'api') as api:
            for mode, expected in [(True, ['a', 'c', 'b']), (False, ['b', 'c', 'a'])]:
                display = module.ordered_rows(rows, 'publications', mode)
                self.assertEqual([r['id'] for r in display], expected)
            api.assert_not_called()

    def test_reversed_numbers_keep_display_order_for_ascending_lists(self):
        module = self.load()
        old = [self.row('first', Order=0.3, Year=2026), self.row('second', Order=8, Year=2025),
               self.row('third', Order=3.5, Year=2026)]
        new = [self.row('first', Order=3, Year=2026), self.row('second', Order=1, Year=2025),
               self.row('third', Order=2, Year=2026)]
        for table in ('topics', 'photos', 'highlights', 'figures'):
            with self.subTest(table=table):
                before = module.ordered_rows(old, table, False)
                after = module.ordered_rows(new, table, True)
                self.assertEqual([r['id'] for r in before], [r['id'] for r in after])

    def test_migrated_news_uses_order_and_unmigrated_publications_keep_year_order(self):
        module = self.load()
        tables = {
            'news': [self.row('older', Date='2025-01-01', Order=2),
                     self.row('newer', Date='2026-01-01', Order=1)],
            'publications': [self.row('p', Title='Earlier', Year=2024, Order=1),
                             self.row('q', Title='Later', Year=2025, Order=2)],
        }
        for migrated, first_date in [((), '2026-01-01'), ([module.CFG['data_sources']['news']], '2025-01-01')]:
            data, _ = self.run_main(module, tables, migrated=migrated)
            self.assertEqual(data['news'][0]['date'], first_date)
            self.assertEqual([p['year'] for p in data['pubs']], [2025, 2024])

    def test_order_marker_follows_the_resolved_copy(self):
        module = self.load()
        description = [{'plain_text': '설명\n홈페이지 정렬 = '}, {'plain_text': 'Order DESC'}]
        with patch.object(module, 'resolved_id', return_value='new-copy'), \
                patch.object(module, 'api', return_value={'description': description}) as api:
            self.assertTrue(module.has_order_marker('configured-source'))
            api.assert_called_once_with('GET', '/data_sources/new-copy')
            description.clear()
            self.assertFalse(module.has_order_marker('configured-source'))

    def test_news_display_text_preserves_native_formatting_and_all_extra_links(self):
        module = self.load()
        row = self.row('news-row', **{'News title': 'Original title', 'Date': '2026-10-29',
                                    'Link 1': 'https://example.org/paper', 'Link Label 1': 'Paper',
                                    'Link 2': 'mailto:lab@example.org', 'Link Label 2': 'Contact',
                                    'Link 3': '/details'})
        row['properties']['Display text'] = {'type': 'rich_text', 'rich_text': [
            {'plain_text': 'Seven', 'annotations': {'bold': True, 'color': 'red'},
             'href': 'https://example.org/news'},
            {'plain_text': ' papers accepted.', 'annotations': {'bold': False, 'color': 'default'},
             'href': None},
        ]}
        data, _ = self.run_main(module, {'news': [row]})
        news = data['news'][0]
        self.assertEqual(news['md'], '[**Seven**](https://example.org/news) papers accepted. '
                         '[Paper](https://example.org/paper) [Contact](mailto:lab@example.org) [Link](/details)')
        self.assertEqual(news.get('segments'), [
            {'text': 'Seven', 'bold': True, 'color': 'red', 'href': 'https://example.org/news'},
            {'text': ' papers accepted.', 'bold': False, 'color': 'default', 'href': ''},
            {'text': ' ', 'bold': False, 'color': 'default', 'href': ''},
            {'text': 'Paper', 'bold': False, 'color': 'default', 'href': 'https://example.org/paper'},
            {'text': ' ', 'bold': False, 'color': 'default', 'href': ''},
            {'text': 'Contact', 'bold': False, 'color': 'default', 'href': 'mailto:lab@example.org'},
            {'text': ' ', 'bold': False, 'color': 'default', 'href': ''},
            {'text': 'Link', 'bold': False, 'color': 'default', 'href': '/details'},
        ])

    def test_news_native_title_formatting_works_for_each_existing_alias(self):
        module = self.load()
        for name in ('News title', 'Title', 'News'):
            with self.subTest(name=name):
                row = self.row('news-row')
                row['properties'][name] = {'type': 'title', 'title': [
                    {'plain_text': 'Seven', 'annotations': {'bold': True, 'color': 'blue'},
                     'href': 'https://example.org/news'},
                ]}
                data, _ = self.run_main(module, {'news': [row]})
                self.assertEqual(data['news'][0].get('segments'), [
                    {'text': 'Seven', 'bold': True, 'color': 'blue', 'href': 'https://example.org/news'},
                ])

    def test_news_missing_empty_and_whitespace_display_text_fall_back_to_title(self):
        module = self.load()
        for display in (None, [], [{'plain_text': ''}],
                        [{'plain_text': ' \n ', 'annotations': {'bold': True, 'color': 'red'}}]):
            with self.subTest(display=display):
                row = self.row('news-row', **{'News title': 'Existing **bold** [link](/paper)'})
                if display is not None:
                    row['properties']['Display text'] = {'type': 'rich_text', 'rich_text': display}
                data, _ = self.run_main(module, {'news': [row]})
                self.assertEqual(data['news'][0]['md'], 'Existing **bold** [link](/paper)')
                self.assertNotIn('segments', data['news'][0])

    def test_plain_display_text_keeps_markdown_and_does_not_add_segments(self):
        module = self.load()
        row = self.row('news-row', **{'News title': 'Old title',
                                    'Display text': '**Seven** papers [accepted](/news)',
                                    'Link 1': '/paper', 'Link Label 1': 'Paper'})
        data, _ = self.run_main(module, {'news': [row]})
        self.assertEqual(data['news'][0]['md'], '**Seven** papers [accepted](/news) [Paper](/paper)')
        self.assertNotIn('segments', data['news'][0])

    def test_news_native_link_alone_creates_segments(self):
        module = self.load()
        row = self.row('news-row')
        row['properties']['News title'] = {'type': 'title', 'title': [
            {'plain_text': 'Read the news', 'annotations': {'bold': False, 'color': 'default'},
             'href': 'https://example.org/news'},
        ]}
        data, _ = self.run_main(module, {'news': [row]})
        self.assertEqual(data['news'][0].get('segments'), [
            {'text': 'Read the news', 'bold': False, 'color': 'default',
             'href': 'https://example.org/news'},
        ])

    def test_news_native_bold_or_color_alone_creates_segments(self):
        module = self.load()
        for annotations in ({'bold': True, 'color': 'default'}, {'bold': False, 'color': 'green'},
                            {'bold': False, 'color': 'yellow_background'}):
            with self.subTest(annotations=annotations):
                row = self.row('news-row')
                row['properties']['Display text'] = {'type': 'rich_text', 'rich_text': [
                    {'plain_text': 'Seven', 'annotations': annotations},
                ]}
                data, _ = self.run_main(module, {'news': [row]})
                self.assertEqual(data['news'][0].get('segments'), [
                    {'text': 'Seven', 'bold': annotations['bold'], 'color': annotations['color'], 'href': ''},
                ])

    def test_news_extra_link_labels_keep_native_color_and_bold(self):
        module = self.load()
        row = self.row('news-row', **{'News title': 'Seven', 'Link 1': '/news'})
        row['properties']['Display text'] = {'type': 'rich_text', 'rich_text': [
            {'plain_text': 'Seven', 'annotations': {'bold': True}},
        ]}
        row['properties']['Link Label 1'] = {'type': 'rich_text', 'rich_text': [
            {'plain_text': 'More', 'annotations': {'bold': True, 'color': 'green'}},
        ]}
        data, _ = self.run_main(module, {'news': [row]})
        self.assertEqual(data['news'][0]['md'], '**Seven** [**More**](/news)')
        self.assertEqual(data['news'][0].get('segments', [])[-1:], [
            {'text': 'More', 'bold': True, 'color': 'green', 'href': '/news'},
        ])

    def test_news_label_only_formatting_activates_segments_and_preserves_all_links(self):
        module = self.load()
        cases = [
            (1, 'Paper', 'Seven papers accepted. [**Paper**](/paper) [Project](/project) [Code](/code)'),
            (2, 'Project', 'Seven papers accepted. [Paper](/paper) [**Project**](/project) [Code](/code)'),
            (3, 'Code', 'Seven papers accepted. [Paper](/paper) [Project](/project) [**Code**](/code)'),
        ]
        for slot, label, bold_md in cases:
            for annotations in ({'bold': True, 'color': 'default'}, {'bold': False, 'color': 'green'},
                                {'bold': False, 'color': 'yellow_background'}):
                with self.subTest(slot=slot, annotations=annotations):
                    row = self.row('news-row', **{
                        'News title': 'Seven papers accepted.',
                        'Link 1': '/paper', 'Link Label 1': 'Paper',
                        'Link 2': '/project', 'Link Label 2': 'Project',
                        'Link 3': '/code', 'Link Label 3': 'Code',
                    })
                    row['properties'][f'Link Label {slot}'] = {'type': 'rich_text', 'rich_text': [
                        {'plain_text': label, 'annotations': annotations},
                    ]}
                    data, _ = self.run_main(module, {'news': [row]})
                    news = data['news'][0]
                    self.assertIn('segments', news)
                    segments = news['segments']
                    self.assertEqual(''.join(part['text'] for part in segments),
                                     'Seven papers accepted. Paper Project Code')
                    links = [part for part in segments if part['href']]
                    self.assertEqual([part['href'] for part in links], ['/paper', '/project', '/code'])
                    self.assertEqual(links[slot - 1]['color'], annotations['color'])
                    self.assertEqual(links[slot - 1]['bold'], annotations['bold'])
                    self.assertEqual(news['md'], bold_md if annotations['bold'] else
                                     'Seven papers accepted. [Paper](/paper) [Project](/project) [Code](/code)')

    def test_news_formatted_labels_without_links_do_not_activate_segments(self):
        module = self.load()
        row = self.row('news-row', **{'News title': 'Existing **bold** [link](/paper)'})
        for slot in (1, 2, 3):
            row['properties'][f'Link Label {slot}'] = {'type': 'rich_text', 'rich_text': [
                {'plain_text': 'Unused label', 'annotations': {'bold': True, 'color': 'green'}},
            ]}
        data, _ = self.run_main(module, {'news': [row]})
        self.assertEqual(data['news'][0]['md'], 'Existing **bold** [link](/paper)')
        self.assertNotIn('segments', data['news'][0])

    def test_news_color_names_are_fixed_and_malformed_values_fall_back_safely(self):
        module = self.load()
        colors = ['default', 'gray', 'brown', 'orange', 'yellow', 'green', 'blue', 'purple', 'pink', 'red',
                  'gray_background', 'brown_background', 'orange_background', 'yellow_background',
                  'green_background', 'blue_background', 'purple_background', 'pink_background', 'red_background']
        bad_colors = ['red\" onclick=\"evil()', 'rebeccapurple', None, {}, []]
        row = self.row('news-row')
        row['properties']['Display text'] = {'type': 'rich_text', 'rich_text': [
            {'plain_text': str(index), 'annotations': {'color': color, 'bold': True}}
            for index, color in enumerate(colors + bad_colors)
        ]}
        data, _ = self.run_main(module, {'news': [row]})
        segments = data['news'][0].get('segments', [])
        self.assertEqual([segment['color'] for segment in segments], colors + ['default'] * len(bad_colors))

    def test_news_does_not_change_generic_rich_and_prop_behavior(self):
        module = self.load()
        parts = [{'plain_text': 'Seven', 'annotations': {'bold': True, 'color': 'red'},
                  'href': 'https://example.org/news'}]
        self.assertEqual(module.rich(parts), '[**Seven**](https://example.org/news)')
        self.assertEqual(module.prop({'Title': {'type': 'title', 'title': parts}}, 'Title'),
                         '[Seven](https://example.org/news)')
        self.assertEqual(module.prop({'Text': {'type': 'rich_text', 'rich_text': parts}}, 'Text'),
                         '[**Seven**](https://example.org/news)')

    def test_main_preserves_row_ids_and_shared_publication_alias_in_backup_metadata(self):
        module = self.load({'person:5': 'person.png', 'photo:5': 'photo.png',
                            'slide:5': 'slide.png', 'fig:5:0': 'figure.png'},
                           {'person:5': 'Old name', 'photo:5': 'Old photo',
                            'slide:5': 'Old highlight', 'fig:5:0': 'Old figure'},
                           identities={'person:5': 'person-row', 'photo:5': 'photo-row',
                                       'slide:5': 'slide-row', 'fig:5:0': 'figure-row'})
        for name in ['person.png', 'photo.png', 'slide.png', 'figure.png']:
            (self.snapshot / name).write_bytes(PNG)
        data, assets = self.run_main(module, {
            'people': [self.row('person-row', Name='Renamed person')],
            'photos': [self.row('photo-row', Caption='Renamed photo')],
            'highlights': [self.row('slide-row', Caption='Renamed highlight')],
            'figures': [self.row('figure-row', Caption='Renamed figure', Publication=['paper-row'])],
            'publications': [self.row('paper-row', Title='Paper title')],
        })
        self.assertEqual(data['people'][0]['photo'], 'person:1')
        self.assertEqual(data['photos'][0]['img'], 'photo:0')
        self.assertEqual(data['highlights'][0]['img'], 'slide:0')
        self.assertEqual(data['pubs'][0]['thumb'], 'fig:0:0')
        metadata = json.loads((self.root / 'build' / 'image_metadata.json').read_text())
        self.assertEqual(metadata['identities'], {'person:1': 'person-row', 'photo:0': 'photo-row',
                                                  'slide:0': 'slide-row', 'fig:0:0': 'figure-row'})
        self.assertEqual(metadata['aliases']['pubthumb']['paper title'], ['fig:0:0'])
        self.assertEqual(metadata['labels']['fig:0:0'], 'Renamed figure')
        self.assertEqual(set(assets), {'person:1', 'photo:0', 'slide:0', 'fig:0:0'})

    def test_failed_upload_uses_valid_related_figure_before_losing_thumbnail(self):
        module = self.load({'fig:0:0': 'figure.png'}, {'fig:0:0': 'Figure caption'})
        (self.snapshot / 'figure.png').write_bytes(PNG)
        paper = self.row('paper-row', Title='Paper title')
        paper['properties']['Thumbnail File'] = {'type': 'files', 'files': [
            {'external': {'url': 'https://example.invalid/expired.png'}}]}
        data, assets = self.run_main(module, {
            'figures': [self.row('figure-row', Caption='Figure caption', Publication=['paper-row'])],
            'publications': [paper],
        })
        self.assertTrue(data['pubs'][0]['thumb'])
        self.assertIn(data['pubs'][0]['thumb'], assets)

    def test_unavailable_figure_relation_does_not_mask_valid_publication_thumbnail(self):
        module = self.load()
        data, assets = self.run_main(module, {
            'figures': [self.row('figure-row', Caption='Empty figure', Publication=['paper-row'])],
            'publications': [self.row('paper-row', Title='Paper title',
                                      **{'Thumbnail URL': 'https://example.invalid/paper.png'})],
        }, download=lambda url: PNG)
        self.assertEqual(data['pubs'][0]['thumb'], 'pubthumb:1')
        self.assertIn('pubthumb:1', assets)

    def test_publication_without_current_source_recovers_title_matched_backup(self):
        module = self.load({'pubthumb:9': 'paper.png'}, {'pubthumb:9': 'Paper title'})
        (self.snapshot / 'paper.png').write_bytes(PNG)
        data, assets = self.run_main(module, {'publications': [self.row('paper-row', Title='Paper title')]})
        self.assertEqual(data['pubs'][0]['thumb'], 'pubthumb:1')
        self.assertIn('pubthumb:1', assets)

    def publication_upload(self, module, payload):
        paper = self.row('paper-row', Title='Media paper')
        paper['properties']['Thumbnail File'] = {'type': 'files', 'files': [
            {'file': {'url': 'https://example.invalid/opaque?token=temporary'}}]}
        data, assets = self.run_main(module, {'publications': [paper]}, download=lambda url: payload)
        data = {'pubs': data['pubs']}  # Isolate the publication bundle from the lab's social icons.
        self.assertEqual(validate(data, assets, module.OUT, require_static=False), [])
        self.assertNotIn('temporary', json.dumps([data, assets]))
        return data, assets

    def test_publication_gif_preserves_frames_and_timing_with_a_still_poster(self):
        module = self.load()
        buffer = io.BytesIO()
        frames = [module.Image.new('RGB', (840, 420), color) for color in ('red', 'blue', 'green')]
        frames[0].save(buffer, 'GIF', save_all=True, append_images=frames[1:], duration=[50, 110, 240], loop=0)
        data, assets = self.publication_upload(module, buffer.getvalue())
        paper = data['pubs'][0]
        for field, width in [('thumb', 840), ('preview', 560), ('poster', 280)]:
            with module.Image.open(module.OUT / assets[paper[field]]) as im:
                self.assertEqual((im.format, im.width), ('WEBP', width))
                if field == 'poster':
                    self.assertEqual(im.n_frames, 1)
                    continue
                durations = []
                for i in range(im.n_frames):
                    im.seek(i)
                    im.load()
                    durations.append(im.info['duration'])
                self.assertEqual(durations, [50, 110, 240])
                self.assertEqual(im.info['loop'], 0)

    def test_publication_static_image_has_a_smaller_preview_and_full_resolution_on_click(self):
        module = self.load()
        buffer = io.BytesIO()
        module.Image.linear_gradient('L').resize((1200, 800)).save(buffer, 'PNG')
        data, assets = self.publication_upload(module, buffer.getvalue())
        paper = data['pubs'][0]
        self.assertNotIn('poster', paper)
        for field, width in [('thumb', 1200), ('preview', 560)]:
            with module.Image.open(module.OUT / assets[paper[field]]) as image:
                self.assertEqual((image.format, image.width), ('WEBP', width))

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg is required')
    def test_publication_mp4_is_silent_optimized_and_recoverable_after_snapshot_refresh(self):
        module = self.load()
        source = self.root / 'clip.mp4'
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=s=800x400:r=30',
                        '-f', 'lavfi', '-i', 'sine', '-t', '1', '-c:v', 'mpeg4', '-c:a', 'aac',
                        str(source)], check=True)
        data, assets = self.publication_upload(module, source.read_bytes())
        paper = data['pubs'][0]
        full = module.OUT / assets[paper['thumb']]
        preview = module.OUT / assets[paper['preview']]
        self.assertEqual(video_info(full)['width'], 800)
        small = video_info(preview)
        self.assertEqual((small['width'], small['height'], small['avg_frame_rate']), (560, 280, '24/1'))
        content = preview.read_bytes()
        self.assertLess(content.index(b'moov'), content.index(b'mdat'))
        with module.Image.open(module.OUT / assets[paper['poster']]) as poster:
            self.assertEqual((poster.format, poster.size), ('WEBP', (280, 140)))
        metadata = json.loads((self.root / 'build/image_metadata.json').read_text())
        manifest = create_snapshot(data, assets, lambda rel: (module.OUT / rel).read_bytes(),
                                   self.snapshot, metadata=metadata)
        self.assertEqual(manifest['files'], assets)
        # Hide the paper, then recover its full video by stable Notion identity.
        hidden = create_snapshot({}, {}, lambda rel: b'', self.snapshot, metadata={})
        archive = hidden['archive']
        self.assertEqual(len(archive['files']), 1)
        restored, files = self.run_main(self.load(archive=archive), {
            'publications': [self.row('paper-row', Title='Renamed paper')]})
        self.assertEqual(files[restored['pubs'][0]['thumb']], assets[paper['thumb']])
        self.assertEqual(validate({'pubs': restored['pubs']}, files, module.OUT, require_static=False), [])
        preview.write_bytes(content[:len(content)//2])
        self.assertTrue(any('invalid video' in msg for msg in validate(data, assets, module.OUT, False)))

    def test_video_rows_never_get_order_numbers_and_only_need_one_thumbnail_per_id(self):
        module = self.load()
        module.CFG['youtube_channel_id'] = 'UCVrQb8tuebaf86q0N6Rmfpg'
        rows = [
            self.row('old', **{'YouTube ID': 'krfbBGgg2hM', 'Order': None, 'Title': 'Old title'}),
            self.row('external', **{'YouTube URL': 'https://youtu.be/-ddlpMOvfIc', 'Title': 'YTN', 'Order': 99}),
            self.row('duplicate', **{'YouTube URL': 'https://www.youtube.com/watch?v=-ddlpMOvfIc'}),
            self.row('hidden', **{'YouTube ID': 'DHITTEfH1qs', 'Show on Site': False}),
            self.row('blank'),
        ]
        with patch('mlv_tv.public_uploads', return_value={'krfbBGgg2hM': 'Live title'}), \
                patch.dict('os.environ', NOTION_INTEGER_ORDER='true'), patch.object(module, 'api') as api, \
                redirect_stderr(io.StringIO()):
            data, assets = self.run_main(module, {'videos': rows}, download=lambda url: PNG)
        api.assert_not_called()
        self.assertEqual([v['id'] for v in data['videos']], ['krfbBGgg2hM', '-ddlpMOvfIc', '7MD1YtBRjWU'])
        self.assertEqual([v['title'] for v in data['videos'][:2]], ['Live title', 'YTN'])
        self.assertEqual(set(assets), {v['thumb'] for v in data['videos']})
        self.assertEqual(module.IMAGE_METADATA['identities'], {'yt:-ddlpMOvfIc': 'external'})

    def test_auto_video_thumbnail_failure_is_not_misreported_as_optional_feed_failure(self):
        module = self.load()
        module.CFG['youtube_channel_id'] = 'UCVrQb8tuebaf86q0N6Rmfpg'
        with patch('mlv_tv.public_uploads', return_value={'krfbBGgg2hM': 'New video'}), \
                redirect_stderr(io.StringIO()), self.assertRaisesRegex(RuntimeError, 'Image unavailable for yt:krfbBGgg2hM'):
            self.run_main(module, {})

    def test_local_webp_backup_is_copied_without_repeated_lossy_encoding(self):
        module = self.load({'photo:0': 'photo.webp'}, {'photo:0': 'Lab picnic'})
        if module.Image is None:
            self.skipTest('Pillow is required to verify image encoding')
        buffer = io.BytesIO()
        module.Image.new('RGB', (4, 4), (123, 57, 211)).save(buffer, format='WEBP', lossless=True)
        original = buffer.getvalue()
        (self.snapshot / 'photo.webp').write_bytes(original)
        result = module.save_image('photo:2', 'photo', [], label='Lab picnic')
        self.assertEqual((self.root / 'site' / result).read_bytes(), original)
        self.assertEqual(result, f'img/{hashlib.sha256(original).hexdigest()}.webp')

    def test_reuploaded_published_webp_preserves_bytes_after_caption_change(self):
        module = self.load()
        if module.Image is None:
            self.skipTest('Pillow is required to verify image encoding')
        buffer = io.BytesIO()
        module.Image.new('RGB', (13, 8), (123, 57, 211)).save(buffer, format='WEBP', lossless=True)
        original = buffer.getvalue()
        rel = f'img/{hashlib.sha256(original).hexdigest()}.webp'
        module = self.load({'photo:0': rel}, {'photo:0': 'Original caption'})
        with patch.object(module, 'fetch_bytes', return_value=original) as download:
            result = module.save_image('photo:2', 'photo', ['https://example.org/photo'], label='New caption')
        download.assert_called_once_with('https://example.org/photo')
        self.assertEqual(result, rel)
        self.assertEqual((module.OUT / result).read_bytes(), original)

    def test_site_content_image_file_precedes_url_and_is_not_embedded(self):
        module = self.load()
        url = 'https://example.org/signed-icon'
        row = self.row('icon', Key='youtube_icon_url', Value='https://example.org/old')
        row['properties']['Image File'] = {'type': 'files', 'files': [{'file': {'url': url}}]}
        with patch.object(module, 'fetch_bytes', return_value=PNG) as download:
            data, assets = self.run_main(module, {'site_content': [row]}, download=download)
        download.assert_called_once_with(url)
        self.assertIn('social:0', assets)
        self.assertNotIn(url, json.dumps([data, assets]))

    def test_changed_image_at_same_logical_key_gets_a_new_url(self):
        module = self.load()
        if module.Image is None:
            self.skipTest('Pillow is required to verify image encoding')
        source = self.root / 'paper.png'
        module.Image.new('RGB', (4, 4), 'red').save(source)
        first = module.save_image('pubthumb:20', 'fig', [str(source)])
        original = (module.OUT / first).read_bytes()
        module.Image.new('RGB', (4, 4), 'blue').save(source)
        second = module.save_image('pubthumb:20', 'fig', [str(source)])
        self.assertNotEqual(first, second)
        self.assertEqual((module.OUT / first).read_bytes(), original)
        self.assertNotEqual((module.OUT / second).read_bytes(), original)

    def test_reordered_image_keeps_its_url_after_encoding(self):
        module = self.load()
        if module.Image is None:
            self.skipTest('Pillow is required to verify image encoding')
        module.CFG['image_widths']['fig'] = 2
        source = self.root / 'paper.png'
        module.Image.new('RGB', (4, 4), 'red').save(source)
        first = module.save_image('pubthumb:20', 'fig', [str(source)])
        second = module.save_image('pubthumb:21', 'fig', [str(source)])
        self.assertEqual(first, second)
        encoded = (module.OUT / first).read_bytes()
        self.assertEqual(first, f'img/{hashlib.sha256(encoded).hexdigest()}.webp')
        with module.Image.open(io.BytesIO(encoded)) as image:
            self.assertEqual(image.size, (2, 2))

    def test_social_png_stays_transparent_after_resizing(self):
        module = self.load()
        if module.Image is None:
            self.skipTest('Pillow is required to verify image encoding')
        module.CFG['image_widths']['social'] = 2
        source = self.root / 'icon.png'
        module.Image.new('RGBA', (4, 4), (255, 0, 0, 128)).save(source)
        result = module.save_image('social:0', 'social', [str(source)])
        encoded = (module.OUT / result).read_bytes()
        self.assertEqual(result, f'img/{hashlib.sha256(encoded).hexdigest()}.png')
        with module.Image.open(io.BytesIO(encoded)) as image:
            self.assertEqual(image.format, 'PNG')
            self.assertEqual(image.size, (2, 2))
            self.assertEqual(image.getpixel((0, 0)), (255, 0, 0, 128))

    def test_restored_hidden_row_recovers_archived_image_by_identity_after_rename(self):
        module = self.load(archive={
            'files': {'photo:archived:abcd': 'hidden.png'},
            'labels': {'photo:archived:abcd': 'Old caption'},
            'identities': {'photo:archived:abcd': 'hidden-row'},
            'aliases': {'photo': {'old caption': ['photo:archived:abcd']}},
        })
        (self.snapshot / 'hidden.png').write_bytes(PNG)
        data, assets = self.run_main(module, {
            'photos': [self.row('hidden-row', Caption='Restored and renamed photo')],
        })
        self.assertEqual(data['photos'], [{'img': 'photo:0', 'caption': 'Restored and renamed photo'}])
        self.assertIn('photo:0', assets)

    def test_archive_publication_alias_can_recover_hidden_shared_figure(self):
        module = self.load(archive={
            'files': {'fig:archived:abcd': 'hidden.webp'},
            'labels': {'fig:archived:abcd': 'Old caption'},
            'identities': {'fig:archived:abcd': 'figure-row'},
            'aliases': {'pubthumb': {'hidden paper': ['fig:archived:abcd']}},
        })
        self.assertEqual(module.snapshot_file('pubthumb:1', 'fig', 'Hidden paper', source_id='paper-row'),
                         self.snapshot / 'hidden.webp')

    def test_active_backup_wins_over_archived_copy_of_same_row(self):
        module = self.load({'photo:1': 'current.webp'}, {'photo:1': 'Current caption'},
                           identities={'photo:1': 'same-row'}, archive={
                               'files': {'photo:archived:abcd': 'old.webp'},
                               'labels': {'photo:archived:abcd': 'Old caption'},
                               'identities': {'photo:archived:abcd': 'same-row'},
                           })
        self.assertEqual(module.snapshot_file('photo:9', 'photo', 'Old caption', source_id='same-row'),
                         self.snapshot / 'current.webp')

    def test_active_semantic_label_wins_over_archive_alias(self):
        module = self.load({'photo:1': 'current.webp'}, {'photo:1': 'Lab picnic'}, archive={
            'files': {'photo:archived:abcd': 'old.webp'},
            'aliases': {'photo': {'lab picnic': ['photo:archived:abcd']}},
        })
        self.assertEqual(module.snapshot_file('photo:9', 'photo', 'Lab picnic'),
                         self.snapshot / 'current.webp')

    def test_hidden_youtube_thumbnail_recovers_archived_stable_key_when_urls_fail(self):
        module = self.load(archive={
            'files': {'yt:archived:abcd': 'hidden-video.png'},
            'stable_keys': {'yt:abc123def45': 'yt:archived:abcd'},
        })
        (self.snapshot / 'hidden-video.png').write_bytes(PNG)
        with patch.object(module, 'fetch_bytes', side_effect=OSError('offline')):
            result = module.save_image('yt:abc123def45', 'yt',
                                       ['https://i.ytimg.com/vi/abc123def45/hq720.jpg'])
        self.assertTrue(result)
        self.assertTrue((self.root / 'site' / result).is_file())

    def test_active_youtube_thumbnail_wins_over_archived_stable_key(self):
        module = self.load({'yt:abc123def45': 'current.webp'}, archive={
            'files': {'yt:archived:abcd': 'old.webp'},
            'stable_keys': {'yt:abc123def45': 'yt:archived:abcd'},
        })
        self.assertEqual(module.snapshot_file('yt:abc123def45', 'yt'),
                         self.snapshot / 'current.webp')


if __name__ == '__main__':
    unittest.main()
