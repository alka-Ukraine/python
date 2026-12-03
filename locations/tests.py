from unittest.mock import patch
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import DatabaseError
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image
from rest_framework.test import APITestCase

from .models import CityCover, CityPost, Location, PostComment, Profile, RouteRating, TravelRoute
from .serializers import LocationSerializer


class CityPostPermissionsTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.author = User.objects.create_user(username='author', password='safe-test-password-123')
        self.other = User.objects.create_user(username='other', password='safe-test-password-123')
        self.post = CityPost.objects.create(city='Львів', title='Прогулянка', body='Старе місто', author=self.author)

    def test_public_can_read_but_not_create(self):
        list_url = reverse('city-posts-list')
        self.assertEqual(self.client.get(list_url, {'city': 'львів'}).data[0]['id'], self.post.id)
        response = self.client.post(list_url, {'city': 'Львів', 'title': 'Новий', 'body': 'Текст'})
        self.assertIn(response.status_code, (401, 403))

    def test_only_author_can_edit_post(self):
        detail_url = reverse('city-posts-detail', args=[self.post.id])
        self.client.force_authenticate(user=self.other)
        self.assertEqual(self.client.patch(detail_url, {'title': 'Чужа зміна'}).status_code, 403)
        self.client.force_authenticate(user=self.author)
        self.assertEqual(self.client.patch(detail_url, {'title': 'Нова назва'}).status_code, 200)
        self.post.refresh_from_db()
        self.assertEqual(self.post.title, 'Нова назва')

    def test_author_is_taken_from_authenticated_user(self):
        self.client.force_authenticate(user=self.other)
        response = self.client.post(reverse('city-posts-list'), {
            'city': 'Львів', 'title': 'Мій маршрут', 'body': 'Деталі', 'author': self.author.username,
        })
        self.assertEqual(response.status_code, 201)
        self.assertEqual(CityPost.objects.get(pk=response.data['id']).author, self.other)


class JwtCityPostFlowTests(APITestCase):
    def test_registered_user_can_publish_with_jwt(self):
        registration = self.client.post(reverse('register'), {
            'username': 'traveler', 'password': 'long-unique-test-password-421',
        })
        self.assertEqual(registration.status_code, 201)

        login = self.client.post(reverse('token_obtain_pair'), {
            'username': 'traveler', 'password': 'long-unique-test-password-421',
        })
        self.assertEqual(login.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")

        created = self.client.post(reverse('city-posts-list'), {
            'city': 'Київ', 'title': 'Улюблений маршрут', 'body': 'Прогулянка центром',
        })
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data['author'], 'traveler')
        self.assertEqual(self.client.get(reverse('city-posts-list'), {'city': 'Київ'}).data[0]['id'], created.data['id'])


class LocationSearchTests(APITestCase):
    def test_cyrillic_search_is_case_insensitive(self):
        Location.objects.create(name='Софійський собор', country='Україна', city='Київ', latitude=50.45, longitude=30.52)
        response = self.client.get(reverse('locations'), {'search': 'київ'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)

    def test_search_still_returns_locations_when_history_write_fails(self):
        Location.objects.create(name='Софійський собор', country='Україна', city='Київ', latitude=50.45, longitude=30.52)
        with self.assertLogs('locations.views', level='ERROR'):
            with patch('locations.views.SearchHistory.objects.create', side_effect=DatabaseError('read only')):
                response = self.client.get(reverse('locations'), {'search': 'Київ'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)


class LocationPublishingTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.author = User.objects.create_user(username='location-author', password='safe-test-password-123')
        self.other = User.objects.create_user(username='location-other', password='safe-test-password-123')

    def test_member_can_publish_without_coordinates_and_public_can_view(self):
        self.client.force_authenticate(user=self.author)
        created = self.client.post(reverse('locations'), {
            'name': 'Тиха вуличка', 'city': 'Львів', 'country': 'Україна',
            'description': 'Місце для прогулянки',
        })
        self.assertEqual(created.status_code, 201)
        self.assertIsNone(created.data['latitude'])
        self.assertEqual(created.data['submitted_by'], self.author.username)

        self.client.force_authenticate(user=None)
        detail = self.client.get(reverse('location-detail', args=[created.data['id']]))
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data['name'], 'Тиха вуличка')
        self.assertEqual(len(self.client.get(reverse('locations'), {'search': 'львів'}).data), 1)

    def test_failed_response_does_not_leave_a_published_location(self):
        self.client.force_authenticate(user=self.author)
        with patch.object(LocationSerializer, 'get_photos', side_effect=RuntimeError('response failed')):
            with self.assertRaises(RuntimeError):
                self.client.post(reverse('locations'), {
                    'name': 'Тестова точка', 'city': 'Київ', 'country': 'Україна',
                })
        self.assertFalse(Location.objects.filter(name='Тестова точка').exists())

    def test_only_author_can_edit_location(self):
        location = Location.objects.create(name='Площа', city='Львів', country='Україна', submitted_by=self.author)
        detail_url = reverse('location-detail', args=[location.pk])
        old_detail_url = reverse('interesting-places-detail', args=[location.pk])

        self.client.force_authenticate(user=self.other)
        self.assertEqual(self.client.patch(detail_url, {'description': 'Чужа зміна'}).status_code, 403)
        self.assertEqual(self.client.delete(old_detail_url).status_code, 403)

        self.client.force_authenticate(user=self.author)
        self.assertEqual(self.client.patch(detail_url, {'description': 'Мій опис'}).status_code, 200)
        location.refresh_from_db()
        self.assertEqual(location.description, 'Мій опис')

    def test_member_can_upload_gallery_and_public_can_read_it(self):
        def photo(name):
            stream = BytesIO()
            Image.new('RGB', (24, 24), '#a58e9b').save(stream, format='JPEG')
            return SimpleUploadedFile(name, stream.getvalue(), content_type='image/jpeg')

        self.client.force_authenticate(user=self.author)
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            created = self.client.post(reverse('locations'), {
                'name': 'Сад', 'city': 'Київ', 'country': 'Україна',
                'image': photo('main.jpg'), 'extra_photos': [photo('second.jpg'), photo('third.jpg')],
            }, format='multipart')
            self.assertEqual(created.status_code, 201, created.data)
            self.assertEqual(len(created.data['photos']), 2)
            self.client.force_authenticate(user=None)
            detail = self.client.get(reverse('location-detail', args=[created.data['id']]))
            self.assertEqual(detail.status_code, 200)
            self.assertEqual(len(detail.data['photos']), 2)
            self.assertTrue(detail.data['image'].endswith('main.jpg'))


class AddressSearchTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.author = get_user_model().objects.create_user(username='map-author', password='safe-test-password-123')

    def test_requires_account_and_complete_address(self):
        url = reverse('geocode')
        self.assertIn(self.client.get(url, {'address': 'Хрещатик, 36'}).status_code, (401, 403))
        self.client.force_authenticate(user=self.author)
        self.assertEqual(self.client.get(url, {'address': 'вул.'}).status_code, 400)

    def test_returns_candidates_caches_results_and_limits_requests(self):
        self.client.force_authenticate(user=self.author)
        url = reverse('geocode')
        result = [{'display_name': 'Хрещатик, 36, Київ', 'lat': '50.448', 'lon': '30.522'}]
        with patch('locations.geocoding.urlopen', return_value=BytesIO(json.dumps(result).encode())) as lookup:
            params = {'address': 'Хрещатик, 36', 'city': 'Київ', 'country': 'Україна'}
            first = self.client.get(url, params)
            second = self.client.get(url, params)
            limited = self.client.get(url, {'address': 'Інша адреса, 10', 'city': 'Київ'})
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.data, [{'label': 'Хрещатик, 36, Київ', 'lat': 50.448, 'lng': 30.522}])
        self.assertEqual(second.status_code, 200)
        self.assertEqual(limited.status_code, 429)
        self.assertEqual(lookup.call_count, 1)
        self.assertIn('Travely', lookup.call_args.args[0].get_header('User-agent'))


class CommunityFeaturesTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.author = User.objects.create_user(username='traveler@example.com', password='safe-test-password-123')
        self.reader = User.objects.create_user(username='reader@example.com', password='safe-test-password-123')
        self.post = CityPost.objects.create(city='Київ', title='Прогулянка', body='Площа', author=self.author)

    def test_profile_nickname_is_public_and_author_identity_stays_stable(self):
        self.client.force_authenticate(user=self.author)
        updated = self.client.patch(reverse('my-profile'), {'nickname': 'Мандрівник', 'bio': 'Люблю Київ'})
        self.assertEqual(updated.status_code, 200)
        self.client.force_authenticate(user=None)
        profile = self.client.get(reverse('public-profile', args=[self.author.pk]))
        self.assertEqual(profile.data['nickname'], 'Мандрівник')
        self.assertNotIn('username', profile.data)
        post = self.client.get(reverse('city-posts-detail', args=[self.post.pk]))
        self.assertEqual(post.data['author'], 'Мандрівник')
        self.assertEqual(post.data['author_id'], self.author.pk)

    def test_route_rating_is_unique_per_user_and_owner_only_edit(self):
        self.client.force_authenticate(user=self.author)
        created = self.client.post(reverse('routes-list'), {
            'title': 'Центр', 'description': 'Пішки', 'city': 'Київ', 'min_people': 5,
            'points': [{'lat': 50.45, 'lng': 30.52}, {'lat': 50.46, 'lng': 30.53}],
        }, format='json')
        self.assertEqual(created.status_code, 201, created.data)
        route_id = created.data['id']
        self.client.force_authenticate(user=self.reader)
        self.assertEqual(self.client.patch(reverse('routes-detail', args=[route_id]), {'title': 'Чуже'}).status_code, 403)
        rating_url = reverse('route-rating', args=[route_id])
        self.assertEqual(self.client.put(rating_url, {'score': 4}).status_code, 200)
        self.assertEqual(self.client.put(rating_url, {'score': 5}).data['rating'], 5)
        self.assertEqual(RouteRating.objects.filter(route_id=route_id).count(), 1)
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(reverse('routes-detail', args=[route_id])).data['ratings_count'], 1)
        self.assertEqual(self.client.get(reverse('routes-list'), {'date': '2026-02-31'}).status_code, 200)

    def test_reply_must_belong_to_same_post(self):
        other_post = CityPost.objects.create(city='Львів', title='Інша', body='Текст', author=self.author)
        self.client.force_authenticate(user=self.reader)
        comment_url = reverse('post-comments', args=[self.post.pk])
        comment = self.client.post(comment_url, {'body': 'Гарна ідея'})
        self.assertEqual(comment.status_code, 201, comment.data)
        reply = self.client.post(comment_url, {'body': 'Дякую', 'parent': comment.data['id']})
        self.assertEqual(reply.status_code, 201, reply.data)
        wrong = self.client.post(reverse('post-comments', args=[other_post.pk]), {'body': 'Не тут', 'parent': comment.data['id']})
        self.assertEqual(wrong.status_code, 400)
        self.assertEqual(PostComment.objects.count(), 2)

    def test_route_form_accepts_map_points_as_json_text(self):
        self.client.force_authenticate(user=self.author)
        created = self.client.post(reverse('routes-list'), {
            'title': 'Прогулянка', 'description': 'Дві зупинки', 'city': 'Київ',
            'min_people': '13', 'points': '[{"lat":50.45,"lng":30.52},{"lat":50.46,"lng":30.53}]',
        }, format='multipart')
        self.assertEqual(created.status_code, 201, created.data)
        route = TravelRoute.objects.get(pk=created.data['id'])
        self.assertEqual(route.points[0]['lat'], 50.45)
        self.assertEqual(route.min_people, 13)
        self.assertEqual(len(self.client.get(reverse('routes-list'), {'people': 12}).data), 0)
        self.assertEqual(len(self.client.get(reverse('routes-list'), {'people': 13}).data), 1)
        invalid = self.client.post(reverse('routes-list'), {
            'title': 'Невірно', 'description': 'Дві зупинки', 'city': 'Київ',
            'min_people': '1001', 'points': '[{"lat":50.45,"lng":30.52},{"lat":50.46,"lng":30.53}]',
        }, format='multipart')
        self.assertEqual(invalid.status_code, 400)


class CityCanonicalizationTests(APITestCase):
    def setUp(self):
        self.author = get_user_model().objects.create_user(
            username='city-author', password='safe-test-password-123'
        )

    def test_old_and_new_city_spellings_share_one_post_collection(self):
        old = CityPost.objects.create(city='Kyiv', title='Old', body='Old story', author=self.author)
        CityPost.objects.filter(pk=old.pk).update(city='Київ', city_key='київ')
        self.client.force_authenticate(user=self.author)
        created = self.client.post(reverse('city-posts-list'), {
            'city': 'Kiyiv', 'title': 'New', 'body': 'New story',
        })
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data['city'], 'Kyiv')
        for search in ('Kyiv', 'Kiyiv', 'Київ', 'Киев'):
            response = self.client.get(reverse('city-posts-list'), {'city': search})
            self.assertEqual({item['id'] for item in response.data}, {old.id, created.data['id']})
            self.assertEqual({item['city'] for item in response.data}, {'Kyiv'})

    def test_old_location_is_found_in_english(self):
        old = Location.objects.create(name='Музей', country='Україна', city='Kyiv')
        Location.objects.filter(pk=old.pk).update(city='Київ')
        for search in ('Kyiv', 'Kiyiv', 'Київ'):
            response = self.client.get(reverse('locations'), {'search': search})
            self.assertEqual(len(response.data), 1)
            self.assertEqual(response.data[0]['city'], 'Kyiv')

    def test_equivalent_city_cover_cannot_be_created_twice(self):
        CityCover.objects.create(city='Київ', city_key='київ', image='city-covers/old.png', uploaded_by=self.author)
        image = BytesIO()
        Image.new('RGB', (1, 1), 'white').save(image, format='PNG')
        self.client.force_authenticate(user=self.author)
        response = self.client.post(reverse('city-covers-list'), {
            'city': 'Kiyiv', 'image': SimpleUploadedFile('new.png', image.getvalue(), content_type='image/png'),
        }, format='multipart')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(CityCover.objects.count(), 1)
        self.assertEqual(self.client.get(reverse('city-covers-list'), {'city': 'Kyiv'}).data[0]['city'], 'Kyiv')

    def test_route_search_matches_older_and_newer_city_spellings(self):
        route = TravelRoute.objects.create(title='Поділ', city='Київ', description='Пішки', author=self.author, points=[{'lat': 50.45, 'lng': 30.52}, {'lat': 50.46, 'lng': 30.53}])
        self.assertEqual(route.city, 'Kyiv')
        for search in ('Kyiv', 'Київ', 'Kiyiv'):
            response = self.client.get(reverse('routes-list'), {'city': search})
            self.assertEqual([item['id'] for item in response.data], [route.id])

    def test_public_profile_read_does_not_write_to_database(self):
        self.assertFalse(Profile.objects.filter(user=self.author).exists())
        response = self.client.get(reverse('public-profile', args=[self.author.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['nickname'], 'city-author')
        self.assertFalse(Profile.objects.filter(user=self.author).exists())


class RealCityValidationTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.author = get_user_model().objects.create_user(username='city-validator', password='safe-test-password-123')
        self.client.force_authenticate(user=self.author)

    def tearDown(self):
        cache.clear()

    def test_known_city_is_resolved_without_network(self):
        with patch('locations.geocoding.urlopen') as lookup:
            response = self.client.get(reverse('city-resolve'), {'q': 'Київ'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['city'], 'Kyiv')
        lookup.assert_not_called()

    def test_digits_are_rejected_by_lookup_and_all_publishers(self):
        self.assertEqual(self.client.get(reverse('city-resolve'), {'q': 'Київ123'}).status_code, 400)
        payloads = [
            (reverse('locations'), {'name': 'Парк', 'city': 'Київ123', 'country': 'Україна'}),
            (reverse('city-posts-list'), {'title': 'Прогулянка', 'body': 'Опис', 'city': 'Київ123'}),
            (reverse('routes-list'), {'title': 'Прогулянка', 'description': 'Опис', 'city': 'Київ123', 'points': [{'lat': 50.4, 'lng': 30.5}, {'lat': 50.5, 'lng': 30.6}]}),
        ]
        for url, data in payloads:
            with self.subTest(url=url):
                response = self.client.post(url, data, format='json')
                self.assertEqual(response.status_code, 400)
                self.assertIn('city', response.data)
        image = BytesIO()
        Image.new('RGB', (1, 1), 'white').save(image, format='PNG')
        cover = self.client.post(reverse('city-covers-list'), {
            'city': 'Київ123', 'image': SimpleUploadedFile('cover.png', image.getvalue(), content_type='image/png'),
        }, format='multipart')
        self.assertEqual(cover.status_code, 400)
        self.assertIn('city', cover.data)
        self.assertEqual(Location.objects.count(), 0)
        self.assertEqual(CityPost.objects.count(), 0)
        self.assertEqual(TravelRoute.objects.count(), 0)
        self.assertEqual(CityCover.objects.count(), 0)

    def test_fuzzy_result_does_not_validate_a_misspelled_city(self):
        nearby_result = [{'addresstype': 'city', 'name': 'Київ', 'display_name': 'Київ, Україна', 'namedetails': {'name:en': 'Kyiv', 'name:uk': 'Київ'}}]
        with patch('locations.geocoding.urlopen', return_value=BytesIO(json.dumps(nearby_result).encode())):
            response = self.client.get(reverse('city-resolve'), {'q': 'Киїщ'})
        self.assertEqual(response.status_code, 400)
        self.assertIn('не знайдено', response.data['detail'])

    def test_other_real_city_is_accepted_from_exact_geocoder_name(self):
        real_result = [{'addresstype': 'city', 'name': 'Тернопіль', 'display_name': 'Тернопіль, Україна', 'namedetails': {'name:en': 'Ternopil', 'name:uk': 'Тернопіль'}}]
        with patch('locations.geocoding.urlopen', return_value=BytesIO(json.dumps(real_result).encode())):
            response = self.client.get(reverse('city-resolve'), {'q': 'Тернопіль'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['city'], 'Ternopil')

class DemoSeedTests(APITestCase):
    def test_seed_is_repeatable_and_creates_complete_content(self):
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            call_command('seed_demo', verbosity=0)
            first_counts = (Profile.objects.count(), Location.objects.count(), CityCover.objects.count(), CityPost.objects.count(), TravelRoute.objects.count(), PostComment.objects.count(), RouteRating.objects.count())
            call_command('seed_demo', verbosity=0)
            self.assertEqual(first_counts, (3, 15, 4, 14, 8, 5, 11))
            self.assertEqual(first_counts, (Profile.objects.count(), Location.objects.count(), CityCover.objects.count(), CityPost.objects.count(), TravelRoute.objects.count(), PostComment.objects.count(), RouteRating.objects.count()))
            for city in ('Kyiv', 'Lviv', 'Tokyo', 'Osaka'):
                self.assertGreaterEqual(CityPost.objects.filter(city=city).count(), 2)
                self.assertGreaterEqual(TravelRoute.objects.filter(city=city).count(), 2)
            tokyo_post_photos = {Path(image).stem for image in CityPost.objects.filter(city='Tokyo').values_list('image', flat=True)}
            tokyo_location_photos = {Path(image).stem for image in Location.objects.filter(city='Tokyo').values_list('image', flat=True)}
            self.assertEqual(len(tokyo_post_photos), 4)
            self.assertFalse(tokyo_post_photos & tokyo_location_photos)
            self.assertEqual(sum(place.photos.count() for place in Location.objects.all()), 3)
            self.assertGreater(len(set(CityPost.objects.values_list('created_at', flat=True))), 1)
            self.assertLess(PostComment.objects.first().created_at, timezone.now())
            self.assertTrue(all(place.image for place in Location.objects.all()))
            self.assertEqual(Location.objects.filter(city='Kyiv', category='Краєвиди').count(), 2)
            self.assertEqual(Location.objects.filter(city='Lviv', category='Архітектура').count(), 2)
            self.assertEqual(Location.objects.filter(city='Tokyo', category='Прогулянки').count(), 2)
            self.assertEqual(Location.objects.filter(city='Osaka', category='Прогулянки').count(), 2)
