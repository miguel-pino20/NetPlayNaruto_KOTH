import unittest
from unittest.mock import patch

from mobile.backend import visitor_art, visitor_profile


class VisitorTests(unittest.TestCase):
    def test_private_or_unspecified_never_forwards_counts(self):
        favorite = dict(name='Haku', portrait='/static/characters/2.png', wins=5, rate=25, uses=20)
        stats = dict(total=200, wins=70, losses=80, rate=35, favorites=[favorite]*6)
        for flag in (True, None, 0, 'false'):
            with self.subTest(flag=flag):
                data = dict(stats=stats, un6_card=dict(pc=930), un6_badge=dict(tier=3), wins=80)
                if flag is not None:
                    data['private'] = flag
                profile = visitor_profile(data)
                self.assertEqual(profile, {'private': True, 'stats': {'favorites': [
                    dict(name='Haku', portrait='/static/characters/2.png')]*5}})
        self.assertEqual(visitor_profile({'private': False, 'stats': stats})['stats'], stats)

    def test_visitor_media_uses_remote_items_and_no_local_equipment(self):
        item = dict(id=43, image_version='e'*64)
        profile = dict(background=item, character=dict(id=5, image_version='../invalid'))
        with patch('mobile.backend.cache_appearance', return_value='visitor.jpg') as cache:
            result = visitor_art('/cache', 'session', 15, profile)
            cache.assert_called_once_with('/cache', 'visitor-15', 'background', item, 'session')
            self.assertEqual(result, dict(background='visitor.jpg', portraits={}))

    def test_missing_media_keeps_favorites(self):
        profile = dict(character=dict(id=8, image_version='f'*64), avatar_url='invalid',
                       stats=dict(favorites=[dict(name='Haku')]))
        with patch('mobile.backend.cache_appearance', side_effect=OSError('offline')), \
                patch('mobile.backend.history_portraits', return_value={}) as portraits:
            self.assertEqual(visitor_art('/cache', 'session', 8, profile), {'portraits': {}})
            portraits.assert_called_once_with('/cache', [{'players': [{'name': 'Haku'}]}])
