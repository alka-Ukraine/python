"""Populate a local or preview database with fictional Travely demo content."""

from datetime import timedelta
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files import File
from django.core.management.base import BaseCommand
from django.utils import timezone

from locations.models import CityCover, CityPost, Location, LocationPhoto, PostComment, Profile, RouteRating, TravelRoute


ASSETS = Path(__file__).resolve().parents[2] / 'demo_assets'


def attach_image(instance, field, filename):
    if getattr(instance, field):
        return
    with (ASSETS / filename).open('rb') as source:
        getattr(instance, field).save(filename, File(source), save=True)


class Command(BaseCommand):
    help = 'Add fictional demo profiles, locations, posts, routes and ratings without duplicating them.'

    def handle(self, *args, **options):
        people = [
            ('travely_demo_marta', 'Марта', 'Люблю знаходити тихі вулиці, кав’ярні та міські краєвиди.', 'marta-avatar.png'),
            ('travely_demo_oleh', 'Олег', 'Складаю маршрути для неспішних прогулянок і зберігаю цікаві місця.', 'oleh-avatar.png'),
            ('travely_demo_sofia', 'Софія', 'Записую маленькі відкриття з кожної подорожі.', None),
        ]
        users = {}
        for username, nickname, bio, avatar in people:
            user, created = get_user_model().objects.get_or_create(username=username)
            if created:
                user.set_unusable_password()
                user.save(update_fields=['password'])
            profile, _ = Profile.objects.get_or_create(user=user, defaults={'nickname': nickname, 'bio': bio})
            if avatar:
                attach_image(profile, 'avatar', avatar)
            users[nickname] = user

        city_media = {
            'Kyiv': ('kyiv-podil.png', users['Марта']),
            'Lviv': ('lviv-old-town.png', users['Олег']),
            'Tokyo': ('tokyo-asakusa.png', users['Софія']),
        }
        for city, (image, user) in city_media.items():
            cover = CityCover.objects.filter(city_key=city.casefold()).first()
            if cover is None:
                cover = CityCover.objects.create(city=city, uploaded_by=user, image='')
                attach_image(cover, 'image', image)

        places = [
            ('Андріївський узвіз', 'Kyiv', 'Україна', 'Історичні вулиці', 'Андріївський узвіз, Київ', 50.4591, 30.5174, 'kyiv-podil.png', 'Сюди добре приходити без поспіху: роздивитися старі фасади, зазирнути в майстерні та спуститися до Подолу. Особливо гарне світло буває вранці.', users['Марта']),
            ('Київський фунікулер', 'Kyiv', 'Україна', 'Краєвиди', 'вул. Сагайдачного, 3, Київ', 50.4560, 30.5240, 'kyiv-funicular.png', 'Коротка поїздка між Подолом і Верхнім містом. Після виходу варто пройтися до оглядових точок над Дніпром.', users['Олег']),
            ('Площа Ринок', 'Lviv', 'Україна', 'Історичні вулиці', 'площа Ринок, Львів', 49.8419, 24.0315, 'lviv-old-town.png', 'Серце старого міста: кам’яниці, маленькі кав’ярні та кілька вулиць, у які хочеться звернути навмання.', users['Олег']),
            ('Італійський дворик', 'Lviv', 'Україна', 'Архітектура', 'площа Ринок, 6, Львів', 49.8421, 24.0328, 'lviv-courtyard.png', 'Затишний дворик у центрі Львова. Добра зупинка на маршруті, коли хочеться перепочити від гамірної площі.', users['Софія']),
            ('Вулички Асакуси', 'Tokyo', 'Японія', 'Прогулянки', 'Asakusa, Taito City, Tokyo', 35.7148, 139.7967, 'tokyo-asakusa.png', 'За кілька кроків від жвавих туристичних вулиць можна знайти тихі провулки й невеликі крамниці. Найприємніше гуляти ввечері.', users['Софія']),
            ('Стежка до храму Мейдзі', 'Tokyo', 'Японія', 'Парки та храми', '1-1 Yoyogikamizonocho, Shibuya, Tokyo', 35.6764, 139.6993, 'tokyo-shrine.png', 'Зелена алея серед дерев веде до храмового комплексу. Тут легко зробити паузу посеред насиченого дня в Токіо.', users['Марта']),
        ]
        locations = {}
        for name, city, country, category, address, lat, lng, image, description, user in places:
            place, _ = Location.objects.get_or_create(name=name, city=city, defaults={
                'country': country, 'category': category, 'address': address,
                'latitude': lat, 'longitude': lng, 'description': description, 'submitted_by': user,
            })
            attach_image(place, 'image', image)
            locations[name] = place
        galleries = [('Андріївський узвіз', 'kyiv-funicular.png'), ('Площа Ринок', 'lviv-courtyard.png'), ('Вулички Асакуси', 'tokyo-shrine.png')]
        for name, image in galleries:
            place = locations[name]
            if not place.photos.exists():
                photo = LocationPhoto(location=place, position=0)
                attach_image(photo, 'image', image)

        stories = [
            ('Ранок на Подолі: маршрут без поспіху', 'Kyiv', 'Почала з кави біля Контрактової площі й пішла вгору Андріївським узвозом. Вранці тут ще тихо, тож можна спокійно роздивитися деталі будинків.\n\nПорада: залиште трохи часу на бічні вулички. Саме там я знайшла найкращий краєвид цієї прогулянки.', 'kyiv-podil.png', users['Марта']),
            ('П’ятнадцять хвилин на фунікулері й біля нього', 'Kyiv', 'Фунікулер — коротка частина прогулянки, але вона добре з’єднує Поділ із Верхнім містом. Я піднявся нагору, а назад спустився пішки.\n\nЯкщо плануєте фото, приходьте до вечірнього світла і перевірте графік роботи перед поїздкою.', 'kyiv-funicular.png', users['Олег']),
            ('Львів, який відкривається у двориках', 'Lviv', 'На площі Ринок людно, але достатньо зазирнути у дворик — і місто звучить інакше. Я знайшла місце для короткої паузи та записала кілька адрес на наступний раз.\n\nМій план: одна головна вулиця, два випадкові повороти й жодного поспіху.', 'lviv-courtyard.png', users['Софія']),
            ('Один день пішки старим Львовом', 'Lviv', 'Почали з площі Ринок, потім просто йшли туди, де сподобалися фасади. Такий маршрут добре працює для першого знайомства з містом.\n\nЗручне взуття важливіше за довгий список точок: бруківка швидко нагадує про себе.', 'lviv-old-town.png', users['Олег']),
            ('Тихий вечір в Асакусі', 'Tokyo', 'Після основних вулиць звернула у провулки Асакуси. Ліхтарі вже засвітилися, а натовп поступово розійшовся.\n\nЦе гарне місце для неспішної прогулянки й фотографій міських деталей. Поважайте приватність мешканців і не знімайте людей зблизька без дозволу.', 'tokyo-asakusa.png', users['Софія']),
            ('Зелена пауза посеред Токіо', 'Tokyo', 'Між поїздками метро залишила годину на стежку до храму Мейдзі. Після шумних кварталів дерева й тиша відчуваються особливо добре.\n\nРаджу додати цю прогулянку між двома активними частинами дня, а не бігти сюди заради однієї фотографії.', 'tokyo-shrine.png', users['Марта']),
        ]
        posts = {}
        for (title, city, body, image, author), age_days in zip(stories, (4, 16, 9, 42, 3, 27)):
            post, created = CityPost.objects.get_or_create(title=title, city=city, defaults={'body': body, 'author': author})
            attach_image(post, 'image', image)
            if created:
                published = timezone.now() - timedelta(days=age_days)
                CityPost.objects.filter(pk=post.pk).update(created_at=published, updated_at=published)
            posts[title] = post

        routes = [
            ('Поділ і Верхнє місто пішки', 'Kyiv', 'Україна', 'Почніть з Андріївського узвозу, спустіться до Подолу й завершіть прогулянку біля фунікулера. На весь маршрут закладіть дві години з паузами.', '2027-05-15', 2, [(50.4591, 30.5174), (50.4623, 30.5195), (50.4560, 30.5240)], 'kyiv-podil.png', users['Марта']),
            ('Старий Львів за пів дня', 'Lviv', 'Україна', 'Площа Ринок, невеликі дворики та кілька спонтанних зупинок. Маршрут зручний для компанії, що вперше приїхала до Львова.', '2027-06-12', 4, [(49.8419, 24.0315), (49.8421, 24.0328), (49.8406, 24.0297)], 'lviv-old-town.png', users['Олег']),
            ('Асакуса після заходу сонця', 'Tokyo', 'Японія', 'Вечірня прогулянка кварталом Асакуса: від головної вулиці до тихіших провулків. Рухайтеся повільно й залиште час на вечерю.', None, 2, [(35.7148, 139.7967), (35.7116, 139.7966), (35.7096, 139.7957)], 'tokyo-asakusa.png', users['Софія']),
            ('Токіо: місто і зелена пауза', 'Tokyo', 'Японія', 'Поєднайте прогулянку парком навколо храму Мейдзі з міськими вулицями Сібуї. У мапі позначені три зручні зупинки.', '2027-04-24', 5, [(35.6764, 139.6993), (35.6725, 139.7030), (35.6595, 139.7005)], 'tokyo-shrine.png', users['Марта']),
        ]
        saved_routes = []
        for (title, city, country, description, date, people_count, points, image, author), age_days in zip(routes, (7, 20, 13, 31)):
            route, created = TravelRoute.objects.get_or_create(title=title, city=city, defaults={
                'country': country, 'description': description, 'start_date': date,
                'min_people': people_count, 'points': [{'lat': lat, 'lng': lng} for lat, lng in points], 'author': author,
            })
            attach_image(route, 'image', image)
            if created:
                published = timezone.now() - timedelta(days=age_days)
                TravelRoute.objects.filter(pk=route.pk).update(created_at=published, updated_at=published)
            saved_routes.append(route)

        for route, scores in zip(saved_routes, [(5, 4), (5, 5), (4, 5), (5, 4)]):
            for user, score in zip((users['Софія'], users['Олег']), scores):
                if user != route.author:
                    RouteRating.objects.get_or_create(route=route, user=user, defaults={'score': score})

        discussion = [
            ('Ранок на Подолі: маршрут без поспіху', users['Олег'], 'Дякую за ідею з бічними вулицями! Додам їх до наступної прогулянки.', None),
            ('Ранок на Подолі: маршрут без поспіху', users['Марта'], 'Рада, що стане в пригоді. Гарної прогулянки!', 0),
            ('Львів, який відкривається у двориках', users['Марта'], 'Збережу цей дворик для наступної поїздки до Львова.', None),
            ('Тихий вечір в Асакусі', users['Олег'], 'А в який час провулки стають тихішими?', None),
            ('Тихий вечір в Асакусі', users['Софія'], 'У мене було спокійніше вже після заходу сонця.', 3),
        ]
        created_comments = []
        for (title, author, body, reply_to), age_days in zip(discussion, (2, 1, 8, 2, 1)):
            parent = created_comments[reply_to] if reply_to is not None else None
            comment, created = PostComment.objects.get_or_create(post=posts[title], author=author, body=body, parent=parent)
            if created:
                PostComment.objects.filter(pk=comment.pk).update(created_at=timezone.now() - timedelta(days=age_days))
            created_comments.append(comment)

        self.stdout.write(self.style.SUCCESS(
            f'Demo ready: {len(users)} profiles, {len(locations)} locations, {len(posts)} posts, '
            f'{len(saved_routes)} routes, {len(created_comments)} comments.'
        ))
