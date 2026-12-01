# Travely API

Django API для локацій, JWT авторизації, постів і головних фото міст.

## Локальний запуск

Скопіюйте `.env.sample` у `.env`, задайте власний `DJANGO_SECRET_KEY`, потім:

```bash
make up
```

API буде на `http://localhost:8000/api/`, документація — на `http://localhost:8000/swagger/`. Docker запускає PostgreSQL, виконує міграції та зберігає завантажені фото у volume `media_data`. `make shell` відкриває Django shell.

Для запуску без Docker можна задати `SQLITE_DB_PATH` до локального файлу бази даних поза репозиторієм, виконати `python manage.py migrate` і `python manage.py runserver`. Якщо змінну не задано, використовується `db.sqlite3` у корені репозиторію.

## Нові маршрути

- `POST /api/register/` — реєстрація.
- `POST /api/token/`, `POST /api/token/refresh/`, `POST /api/token/blacklist/` — JWT.
- `GET /api/city-posts/?city=Львів` — пости міста. `POST` додає пост, `PATCH /api/city-posts/<id>/` змінює власний пост.
- `GET /api/city-covers/?city=Львів` — головне фото міста. `POST` додає фото, `PATCH /api/city-covers/<id>/` змінює фото його автора.
- `GET /api/locations/?search=Львів` і `GET /api/locations/<id>/` — пошук та перегляд локацій без входу. `POST /api/locations/` додає локацію, `PATCH` і `DELETE /api/locations/<id>/` доступні її автору. Координати необов’язкові.
- `GET/PATCH /api/profile/me/` — власний профіль: нік, опис, необов’язковий телефон і аватар. `GET /api/profiles/<id>/` — публічний профіль без адреси електронної пошти.
- `GET/POST /api/routes/`, `GET/PATCH/DELETE /api/routes/<id>/` — маршрути з мапою (2–30 точок), датою, мінімальною кількістю мандрівників від 1 до 1000 та фото. Змінювати маршрут може його автор. Пошук приймає `people=<число>` і показує маршрути, чий мінімум не перевищує розмір групи. `PUT /api/routes/<id>/rating/` з оцінкою 1–5 створює або оновлює власну оцінку користувача.
- `GET/POST /api/city-posts/<id>/comments/` — відповіді на пости; поле `parent` дозволяє відповісти на коментар першого рівня.

Для запису передайте `Authorization: Bearer <access>`. Фото JPG, PNG, WebP і GIF завантажуйте як `multipart/form-data`; максимальний розмір — 8 МБ. Точки маршруту в multipart передавайте JSON рядком, наприклад `[{"lat":50.45,"lng":30.52},{"lat":50.46,"lng":30.53}]`. Читання матеріалів відкрите без входу. Старий `/api/login/` залишено для існуючих клієнтів.

Для продакшну потрібне постійне сховище медіафайлів: локальний Docker volume працює на одному сервері, а тимчасова файлова система serverless середовища не збереже фото між запусками. Бекенд підтримує S3-сумісний bucket: задайте `AWS_STORAGE_BUCKET_NAME`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` і, за потреби, `AWS_S3_REGION_NAME` та `AWS_S3_ENDPOINT_URL`. Без `AWS_STORAGE_BUCKET_NAME` локальний запуск використовує Docker volume.

Додайте адресу фронтенду до `CORS_URL` (кілька адрес — через кому). Для production також задайте `ALLOWED_HOSTS`, `DEBUG=False` і секретний `DJANGO_SECRET_KEY`. Виконайте `python manage.py test` та `python manage.py check` після налаштування середовища.
