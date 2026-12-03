"""Populate a local or preview database with fictional Travely demo content."""

from datetime import timedelta
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files import File
from django.core.management.base import BaseCommand
from django.utils import timezone

from locations.models import CityCover, CityPost, Location, LocationPhoto, PostComment, Profile, RouteRating, TravelRoute


ASSETS = Path(__file__).resolve().parents[2] / 'demo_assets'


def attach_image(instance, field, filename, replace=False):
    current = getattr(instance, field)
    if current and (not replace or Path(current.name).name.startswith(Path(filename).stem)):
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
            'Osaka': ('osaka-dotonbori.png', users['Олег']),
        }
        for city, (image, user) in city_media.items():
            cover = CityCover.objects.filter(city_key=city.casefold()).first()
            if cover is None:
                cover = CityCover.objects.create(city=city, uploaded_by=user, image='')
                attach_image(cover, 'image', image)

        places = [
            ('Андріївський узвіз', 'Kyiv', 'Україна', 'Історичні вулиці', 'Андріївський узвіз, Київ', 50.4591, 30.5174, 'kyiv-podil.png', 'Сюди добре приходити без поспіху: роздивитися старі фасади, зазирнути в майстерні та спуститися до Подолу. Особливо гарне світло буває вранці.', users['Марта']),
            ('Контрактова площа', 'Kyiv', 'Україна', 'Історичні вулиці', 'Контрактова площа, Київ', 50.4628164, 30.5175269, 'kyiv-kontraktova.png', 'Почніть прогулянку Подолом тут: простір площі дає змогу роздивитися старі будівлі й обрати, у який провулок звернути далі. Я люблю затриматися на кілька хвилин перед підйомом до Андріївського узвозу.', users['Софія']),
            ('Київський фунікулер', 'Kyiv', 'Україна', 'Краєвиди', 'вул. Сагайдачного, 3, Київ', 50.4560, 30.5240, 'kyiv-funicular.png', 'Коротка поїздка між Подолом і Верхнім містом. Після виходу варто пройтися до оглядових точок над Дніпром.', users['Олег']),
            ('Володимирська гірка', 'Kyiv', 'Україна', 'Краєвиди', 'Володимирський узвіз, 1, Київ', 50.45677, 30.52630, 'kyiv-hill.png', 'Після підйому від Подолу я пройшлася алеями парку й зупинилася біля оглядового майданчика. Звідси добре видно Дніпро; на захід сонця варто прийти трохи раніше, щоб знайти спокійне місце.', users['Марта']),
            ('Площа Ринок', 'Lviv', 'Україна', 'Історичні вулиці', 'площа Ринок, Львів', 49.8419, 24.0315, 'lviv-old-town.png', 'Серце старого міста: кам’яниці, маленькі кав’ярні та кілька вулиць, у які хочеться звернути навмання.', users['Олег']),
            ('Вірменська вулиця', 'Lviv', 'Україна', 'Історичні вулиці', 'вулиця Вірменська, Львів', 49.8431999, 24.0315609, 'lviv-virmenska.png', 'Від площі Ринок сюди лише кілька хвилин пішки. Кам’яниці й вузький прохід задають зовсім інший ритм прогулянки — варто відкласти телефон і просто придивитися до деталей.', users['Марта']),
            ('Італійський дворик', 'Lviv', 'Україна', 'Архітектура', 'площа Ринок, 6, Львів', 49.8421, 24.0328, 'lviv-courtyard.png', 'Затишний дворик у центрі Львова. Добра зупинка на маршруті, коли хочеться перепочити від гамірної площі.', users['Софія']),
            ('Палац Потоцьких', 'Lviv', 'Україна', 'Архітектура', 'вулиця Коперника, 15, Львів', 49.8379530, 24.0269294, 'lviv-potocki.png', 'Після камерних львівських двориків фасад палацу здається особливо урочистим. Я прийшов сюди заради архітектури й залишив час на неспішну прогулянку навколо будівлі.', users['Олег']),
            ('Вулички Асакуси', 'Tokyo', 'Японія', 'Прогулянки', 'Asakusa, Taito City, Tokyo', 35.7148, 139.7967, 'tokyo-asakusa.png', 'За кілька кроків від жвавих туристичних вулиць можна знайти тихі провулки й невеликі крамниці. Найприємніше гуляти ввечері.', users['Софія']),
            ('Вулиця Накамісе', 'Tokyo', 'Японія', 'Прогулянки', 'Nakamise-dori, Asakusa, Taito City, Tokyo', 35.7125206, 139.7965171, 'tokyo-nakamise.png', 'Це жвава пішохідна дорога до храму Сенсо-дзі. Звертайте увагу не лише на крамниці, а й на бічні проходи: вони допомагають відчути район трохи спокійніше.', users['Олег']),
            ('Стежка до храму Мейдзі', 'Tokyo', 'Японія', 'Парки та храми', '1-1 Yoyogikamizonocho, Shibuya, Tokyo', 35.6764, 139.6993, 'tokyo-shrine.png', 'Зелена алея серед дерев веде до храмового комплексу. Тут легко зробити паузу посеред насиченого дня в Токіо.', users['Марта']),
            ('Парк Йойоґі', 'Tokyo', 'Японія', 'Парки та храми', '1-1 Yoyogikamizonocho, Shibuya City, Tokyo', 35.6714052, 139.6951716, 'tokyo-yoyogi.png', 'Я залишила цей парк на вільну годину між районами. Широкі доріжки й дерева дають перепочити від міського шуму, а далі зручно продовжити прогулянку в бік Харадзюку.', users['Софія']),
            ('Музей історії Осаки', 'Osaka', 'Японія', 'Культурні об’єкти та пам’ятки', '4-1-32 Otemae, Chuo Ward, Osaka', 34.6826183, 135.5208131, 'osaka-museum.png', 'Зайшов сюди після прогулянки біля замку. Експозиції допомагають скласти історію міста в одну картину, а саму будівлю цікаво роздивитися й ззовні.', users['Олег']),
            ('Дотонборі', 'Osaka', 'Японія', 'Прогулянки', 'Dotonbori, Chuo Ward, Osaka', 34.6690306, 135.5015715, 'osaka-dotonbori.png', 'Увечері район відбивається у воді каналу й стає особливо жвавим. Я пройшлася набережною, а потім звернула на тихішу вулицю по вечерю.', users['Софія']),
            ('Сінсекай', 'Osaka', 'Японія', 'Прогулянки', 'Ebisu-Higashi, Naniwa Ward, Osaka', 34.6520901, 135.5061908, 'osaka-shinsekai.png', 'Тут зовсім інший настрій Осаки: ретро-вивіски, вузькі вулиці й вежа Цутенкаку на горизонті. Раджу не поспішати та заглядати в бічні проходи.', users['Марта']),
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
            ('Тихий вечір в Асакусі', 'Tokyo', 'Після основних вулиць звернула у провулки Асакуси. Ліхтарі вже засвітилися, а натовп поступово розійшовся.\n\nЦе гарне місце для неспішної прогулянки й фотографій міських деталей. Поважайте приватність мешканців і не знімайте людей зблизька без дозволу.', 'tokyo-asakusa-evening-post.png', users['Софія']),
            ('Зелена пауза посеред Токіо', 'Tokyo', 'Між поїздками метро залишила годину на стежку до храму Мейдзі. Після шумних кварталів дерева й тиша відчуваються особливо добре.\n\nРаджу додати цю прогулянку між двома активними частинами дня, а не бігти сюди заради однієї фотографії.', 'tokyo-meiji-gate-post.png', users['Марта']),
            ('Контрактова площа до обіду', 'Kyiv', 'Прийшла на площу, коли кав’ярні тільки відчинялися. Звідси зручно почати прогулянку Подолом і вже потім вирішити, чи підніматися Андріївським узвозом.\n\nЯ залишила час просто посидіти й роздивитися фасади, перш ніж іти далі.', 'kyiv-kontraktova.png', users['Софія']),
            ('Захід сонця на Володимирській гірці', 'Kyiv', 'Піднявся до парку після прогулянки набережною. Стежки ведуть до кількох оглядових точок, тож можна знайти місце навіть у жвавий вечір.\n\nВізьміть легку куртку: на відкритому схилі відчутно більше вітру.', 'kyiv-hill.png', users['Олег']),
            ('Вірменська вулиця без маршруту', 'Lviv', 'Від площі Ринок звернула на Вірменську й дозволила собі просто блукати. Тут цікаво дивитися на двері, дворики та дрібні деталі старих будинків.\n\nНайкраща частина прогулянки — випадкові повороти, які не позначені в плані.', 'lviv-virmenska.png', users['Марта']),
            ('Пів години біля Палацу Потоцьких', 'Lviv', 'Палац став моєю останньою зупинкою перед вечерею. Після вузьких вулиць його фасад і відкритий простір навколо виглядають особливо виразно.\n\nЦе гарна коротка пауза, якщо гуляєте центром пішки.', 'lviv-potocki.png', users['Софія']),
            ('Накамісе і бічні вулиці Асакуси', 'Tokyo', 'Пройшов жвавою Накамісе до храму, а назад повернувся паралельними вулицями. Там спокійніше й легше помітити маленькі крамниці.\n\nЯкщо фотографуєте, не перекривайте прохід іншим людям.', 'tokyo-nakamise-lane-post.png', users['Олег']),
            ('Парк Йойоґі між двома районами', 'Tokyo', 'Після галасливого ранку зайшла в парк Йойоґі на годину. Широкі алеї дають перепочити, а звідси зручно продовжити день у бік Харадзюку.\n\nМені сподобалося не планувати тут нічого, крім прогулянки.', 'tokyo-yoyogi-park-post.png', users['Марта']),
            ('Вечір уздовж каналу Дотонборі', 'Osaka', 'Після заходу сонця вивіски відбиваються у воді, а район стає особливо живим. Я пройшлася вздовж каналу й знайшла тихішу вулицю для вечері.\n\nЗалиште час і на містки: звідти відкривається інший ракурс.', 'osaka-dotonbori.png', users['Софія']),
            ('Осака з висоти музею', 'Osaka', 'Почав день з Музею історії Осаки, а потім пішки рушив до замкового парку. Так легше поєднати розповіді про минуле міста з місцями, які бачиш навколо.\n\nНа обидві зупинки закладіть кілька годин без поспіху.', 'osaka-museum.png', users['Олег']),
        ]
        posts = {}
        for (title, city, body, image, author), age_days in zip(stories, (4, 16, 9, 42, 3, 27, 12, 5, 14, 8, 6, 18, 10, 22)):
            post, created = CityPost.objects.get_or_create(title=title, city=city, defaults={'body': body, 'author': author})
            attach_image(post, 'image', image, replace=post.author_id == author.id and image.endswith('-post.png'))
            if created:
                published = timezone.now() - timedelta(days=age_days)
                CityPost.objects.filter(pk=post.pk).update(created_at=published, updated_at=published)
            posts[title] = post

        routes = [
            ('Поділ і Верхнє місто пішки', 'Kyiv', 'Україна', 'Почніть з Андріївського узвозу, спустіться до Подолу й завершіть прогулянку біля фунікулера. На весь маршрут закладіть дві години з паузами.', '2027-05-15', 2, [(50.4591, 30.5174), (50.4623, 30.5195), (50.4560, 30.5240)], 'kyiv-podil.png', users['Марта']),
            ('Старий Львів за пів дня', 'Lviv', 'Україна', 'Площа Ринок, невеликі дворики та кілька спонтанних зупинок. Маршрут зручний для компанії, що вперше приїхала до Львова.', '2027-06-12', 4, [(49.8419, 24.0315), (49.8421, 24.0328), (49.8406, 24.0297)], 'lviv-old-town.png', users['Олег']),
            ('Асакуса після заходу сонця', 'Tokyo', 'Японія', 'Вечірня прогулянка кварталом Асакуса: від головної вулиці до тихіших провулків. Рухайтеся повільно й залиште час на вечерю.', None, 2, [(35.7148, 139.7967), (35.7116, 139.7966), (35.7096, 139.7957)], 'tokyo-asakusa.png', users['Софія']),
            ('Токіо: місто і зелена пауза', 'Tokyo', 'Японія', 'Поєднайте прогулянку парком навколо храму Мейдзі з міськими вулицями Сібуї. У мапі позначені три зручні зупинки.', '2027-04-24', 5, [(35.6764, 139.6993), (35.6725, 139.7030), (35.6595, 139.7005)], 'tokyo-shrine.png', users['Марта']),
            ('Поділ від площі до узвозу', 'Kyiv', 'Україна', 'Почніть з Контрактової площі, пройдіть кілька тихих провулків і підніміться Андріївським узвозом. Залиште час на фото та каву.', '2027-05-22', 3, [(50.4628, 30.5175), (50.4611, 30.5149), (50.4591, 30.5174)], 'kyiv-kontraktova.png', users['Софія']),
            ('Вірменська та львівські дворики', 'Lviv', 'Україна', 'Невелике коло старим центром: Вірменська вулиця, площа Ринок та Італійський дворик. Відстані короткі, тож зручно йти без поспіху.', '2027-06-20', 2, [(49.8432, 24.0316), (49.8419, 24.0315), (49.8421, 24.0328)], 'lviv-virmenska.png', users['Марта']),
            ('Осака: від музею до каналу', 'Osaka', 'Японія', 'Спочатку зазирніть до музею біля замку, а ввечері прогуляйтеся вздовж каналу Дотонборі. Між районами зручно проїхати метро.', None, 4, [(34.6826, 135.5208), (34.6873, 135.5259), (34.6690, 135.5016)], 'osaka-museum.png', users['Олег']),
            ('Вогні Дотонборі та Сінсекай', 'Osaka', 'Японія', 'Два райони з різним настроєм за один вечір. Почніть з каналу Дотонборі й завершіть прогулянку серед ретро-вивісок Сінсекай.', '2027-04-17', 5, [(34.6690, 135.5016), (34.6641, 135.5061), (34.6521, 135.5062)], 'osaka-dotonbori.png', users['Софія']),
        ]
        saved_routes = []
        for (title, city, country, description, date, people_count, points, image, author), age_days in zip(routes, (7, 20, 13, 31, 3, 15, 11, 24)):
            route, created = TravelRoute.objects.get_or_create(title=title, city=city, defaults={
                'country': country, 'description': description, 'start_date': date,
                'min_people': people_count, 'points': [{'lat': lat, 'lng': lng} for lat, lng in points], 'author': author,
            })
            attach_image(route, 'image', image)
            if created:
                published = timezone.now() - timedelta(days=age_days)
                TravelRoute.objects.filter(pk=route.pk).update(created_at=published, updated_at=published)
            saved_routes.append(route)

        for route, scores in zip(saved_routes, [(5, 4), (5, 5), (4, 5), (5, 4), (5, 4), (4, 5), (5, 4), (4, 5)]):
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
