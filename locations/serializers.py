
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from .city_names import canonical_city, matching_city_keys
from .geocoding import GeocodingBusy, GeocodingUnavailable, InvalidCity, resolve_city
from rest_framework.exceptions import APIException, Throttled

User = get_user_model()

from .models import CityCover, CityPost, Location, LocationPhoto, PostComment, Profile, RouteRating, SearchHistory, TravelRoute


def display_name(user):
    if user is None:
        return None
    profile = getattr(user, 'travely_profile', None)
    return profile.nickname if profile and profile.nickname else (f'Мандрівник #{user.pk}' if '@' in user.username else user.username)


def validate_photo(value):
    if value.size > 8 * 1024 * 1024:
        raise serializers.ValidationError('Фото має бути не більше 8 МБ.')
    if value.content_type not in ('image/jpeg', 'image/png', 'image/webp', 'image/gif'):
        raise serializers.ValidationError('Оберіть JPG, PNG, WebP або GIF.')
    return value


class CityLookupUnavailable(APIException):
    status_code = 503
    default_detail = 'Перевірка міста зараз недоступна. Спробуйте пізніше.'


def validate_real_city(value):
    try:
        return resolve_city(value)
    except InvalidCity as error:
        raise serializers.ValidationError(str(error)) from error
    except GeocodingBusy as error:
        raise Throttled(wait=1, detail='Зачекайте секунду й повторіть перевірку міста.') from error
    except GeocodingUnavailable as error:
        raise CityLookupUnavailable from error


class EnglishCityRepresentation:
    def to_representation(self, instance):
        result = super().to_representation(instance)
        result['city'] = canonical_city(result.get('city', ''))
        return result


class LocationSerializer(EnglishCityRepresentation, serializers.ModelSerializer):
    submitted_by = serializers.SerializerMethodField()
    submitted_by_id = serializers.IntegerField(read_only=True)
    photos = serializers.SerializerMethodField()
    extra_photos = serializers.ListField(child=serializers.ImageField(validators=[validate_photo]), max_length=7, required=False, write_only=True)

    class Meta:
        model = Location
        fields = ['id', 'name', 'country', 'latitude', 'longitude', 'description', 'city', 'category', 'address', 'image', 'photos', 'extra_photos', 'submitted_by', 'submitted_by_id']
        read_only_fields = ['id', 'submitted_by']
        extra_kwargs = {'city': {'required': True, 'allow_blank': False}}

    def get_submitted_by(self, obj):
        return display_name(obj.submitted_by)

    def get_photos(self, obj):
        request = self.context.get('request')
        return [request.build_absolute_uri(photo.image.url) if request else photo.image.url for photo in obj.photos.all()]

    def create(self, validated_data):
        photos = validated_data.pop('extra_photos', [])
        location = super().create(validated_data)
        for position, photo in enumerate(photos):
            LocationPhoto.objects.create(location=location, image=photo, position=position)
        return location

    def update(self, instance, validated_data):
        photos = validated_data.pop('extra_photos', [])
        location = super().update(instance, validated_data)
        start = location.photos.count()
        for offset, photo in enumerate(photos):
            LocationPhoto.objects.create(location=location, image=photo, position=start + offset)
        if photos and hasattr(location, '_prefetched_objects_cache'):
            location._prefetched_objects_cache.pop('photos', None)
        return location

    def validate_image(self, value):
        return validate_photo(value)

    def validate_extra_photos(self, value):
        existing = self.instance.photos.count() if self.instance else 0
        if existing + len(value) > 7:
            raise serializers.ValidationError('Для однієї локації можна додати до 8 фото.')
        return value

    def validate(self, attrs):
        latitude = attrs.get('latitude', getattr(self.instance, 'latitude', None))
        longitude = attrs.get('longitude', getattr(self.instance, 'longitude', None))
        if (latitude is None) != (longitude is None):
            raise serializers.ValidationError('Вкажіть обидві координати.')
        return attrs

    def validate_city(self, value):
        return validate_real_city(value)


class SearchHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = SearchHistory
        fields = '__all__'


class CityCoverSerializer(EnglishCityRepresentation, serializers.ModelSerializer):
    uploaded_by = serializers.SerializerMethodField()
    uploaded_by_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = CityCover
        fields = ['id', 'city', 'image', 'uploaded_by', 'uploaded_by_id', 'updated_at']
        read_only_fields = ['id', 'uploaded_by', 'updated_at']

    def validate_city(self, value):
        city = validate_real_city(value)
        matches = CityCover.objects.filter(city_key__in=matching_city_keys(CityCover, city))
        if self.instance:
            matches = matches.exclude(pk=self.instance.pk)
        if matches.exists():
            raise serializers.ValidationError('Для цього міста вже є головне фото.')
        return city

    def validate_image(self, value):
        return validate_photo(value)

    def get_uploaded_by(self, obj):
        return display_name(obj.uploaded_by)


class CityPostSerializer(EnglishCityRepresentation, serializers.ModelSerializer):
    author = serializers.SerializerMethodField()
    author_id = serializers.IntegerField(read_only=True)
    author_avatar = serializers.SerializerMethodField()

    class Meta:
        model = CityPost
        fields = ['id', 'city', 'title', 'body', 'image', 'author', 'author_id', 'author_avatar', 'created_at', 'updated_at']
        read_only_fields = ['id', 'author', 'created_at', 'updated_at']

    def validate_city(self, value):
        return validate_real_city(value)

    def validate_image(self, value):
        return validate_photo(value)

    def get_author(self, obj):
        return display_name(obj.author)

    def get_author_avatar(self, obj):
        profile = getattr(obj.author, 'travely_profile', None)
        return self.context['request'].build_absolute_uri(profile.avatar.url) if profile and profile.avatar else None


class ProfileSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source='user_id', read_only=True)
    username = serializers.CharField(source='user.username', read_only=True)
    nickname = serializers.CharField(max_length=60, allow_blank=True, required=False)

    class Meta:
        model = Profile
        fields = ['id', 'username', 'nickname', 'bio', 'phone', 'avatar']

    def validate_avatar(self, value):
        return validate_photo(value)

    def validate_nickname(self, value):
        value = value.strip()
        if value and Profile.objects.filter(nickname__iexact=value).exclude(pk=getattr(self.instance, 'pk', None)).exists():
            raise serializers.ValidationError('Цей нік уже зайнятий.')
        return value


class PublicProfileSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source='user_id', read_only=True)
    nickname = serializers.SerializerMethodField()

    class Meta:
        model = Profile
        fields = ['id', 'nickname', 'bio', 'phone', 'avatar']

    def get_nickname(self, obj):
        return display_name(obj.user)


class TravelRouteSerializer(serializers.ModelSerializer):
    author = serializers.SerializerMethodField()
    author_id = serializers.IntegerField(read_only=True)
    rating = serializers.SerializerMethodField()
    ratings_count = serializers.SerializerMethodField()
    my_rating = serializers.SerializerMethodField()

    class Meta:
        model = TravelRoute
        fields = ['id', 'title', 'description', 'city', 'country', 'start_date', 'min_people', 'points', 'image', 'author', 'author_id', 'rating', 'ratings_count', 'my_rating', 'created_at', 'updated_at']
        read_only_fields = ['id', 'author', 'author_id', 'rating', 'ratings_count', 'my_rating', 'created_at', 'updated_at']

    def get_author(self, obj):
        return display_name(obj.author)

    def get_rating(self, obj):
        scores = [item.score for item in obj.ratings.all()]
        return round(sum(scores) / len(scores), 1) if scores else None

    def get_ratings_count(self, obj):
        return len(obj.ratings.all())

    def get_my_rating(self, obj):
        user = self.context['request'].user
        return next((item.score for item in obj.ratings.all() if user.is_authenticated and item.user_id == user.id), None)

    def validate_image(self, value):
        return validate_photo(value)

    def validate_city(self, value):
        return validate_real_city(value)

    def validate_min_people(self, value):
        if not 1 <= value <= 1000:
            raise serializers.ValidationError('Вкажіть від 1 до 1000 мандрівників.')
        return value

    def validate_points(self, value):
        if not isinstance(value, list) or not 2 <= len(value) <= 30:
            raise serializers.ValidationError('Додайте від 2 до 30 точок маршруту.')
        for point in value:
            if not isinstance(point, dict) or not isinstance(point.get('lat'), (int, float)) or not isinstance(point.get('lng'), (int, float)) or not -90 <= point['lat'] <= 90 or not -180 <= point['lng'] <= 180:
                raise serializers.ValidationError('Некоректні координати маршруту.')
        return value


class RouteRatingSerializer(serializers.ModelSerializer):
    class Meta:
        model = RouteRating
        fields = ['score']

    def validate_score(self, value):
        if not 1 <= value <= 5:
            raise serializers.ValidationError('Оцінка має бути від 1 до 5.')
        return value


class PostCommentSerializer(serializers.ModelSerializer):
    author = serializers.SerializerMethodField()
    author_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = PostComment
        fields = ['id', 'post', 'parent', 'body', 'author', 'author_id', 'created_at']
        read_only_fields = ['id', 'post', 'author', 'author_id', 'created_at']

    def get_author(self, obj):
        return display_name(obj.author)


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True,
        min_length=8
    )

    class Meta:
        model = User
        fields = ['username', 'password']

    def validate_password(self, value):
        validate_password(value)
        return value

    def create(self, validated_data):
        user = User.objects.create_user(
            username=validated_data['username'],
            password=validated_data['password']
        )
        return user
