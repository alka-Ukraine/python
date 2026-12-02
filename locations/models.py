from django.conf import settings
from django.db import models

from .city_names import canonical_city


class Location(models.Model):
    name = models.CharField(max_length=100)
    country = models.CharField(max_length=100)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    image = models.ImageField(upload_to='locations/', blank=True)

    description = models.TextField(blank=True)
    city = models.CharField(max_length=100, blank=True)
    category = models.CharField(max_length=100, blank=True)
    address = models.CharField(max_length=200, blank=True)
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='submitted_locations',
    )

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.city = canonical_city(self.city)
        super().save(*args, **kwargs)


class LocationPhoto(models.Model):
    location = models.ForeignKey(Location, on_delete=models.CASCADE, related_name='photos')
    image = models.ImageField(upload_to='locations/')
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['position', 'id']

class SearchHistory(models.Model):
    query = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='search_history',
    )

    def __str__(self):
        return self.query


class CityCover(models.Model):
    city = models.CharField(max_length=100, unique=True)
    city_key = models.CharField(max_length=100, unique=True, editable=False)
    image = models.ImageField(upload_to='city-covers/')
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.city

    def save(self, *args, **kwargs):
        self.city = self.city.strip()
        self.city_key = self.city.casefold()
        super().save(*args, **kwargs)


class CityPost(models.Model):
    city = models.CharField(max_length=100, db_index=True)
    city_key = models.CharField(max_length=100, db_index=True, editable=False)
    title = models.CharField(max_length=160)
    body = models.TextField()
    image = models.ImageField(upload_to='city-posts/', blank=True)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        self.city = canonical_city(self.city)
        self.city_key = self.city.casefold()
        super().save(*args, **kwargs)


class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='travely_profile')
    nickname = models.CharField(max_length=60, blank=True)
    bio = models.TextField(max_length=1000, blank=True)
    phone = models.CharField(max_length=32, blank=True)
    avatar = models.ImageField(upload_to='avatars/', blank=True)

    def __str__(self):
        return self.nickname or self.user.username


class TravelRoute(models.Model):
    title = models.CharField(max_length=160)
    description = models.TextField()
    city = models.CharField(max_length=100, db_index=True)
    country = models.CharField(max_length=100, blank=True)
    start_date = models.DateField(null=True, blank=True)
    min_people = models.PositiveSmallIntegerField(default=1)
    points = models.JSONField(default=list)
    image = models.ImageField(upload_to='routes/', blank=True)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='travel_routes')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        self.city = canonical_city(self.city)
        super().save(*args, **kwargs)


class RouteRating(models.Model):
    route = models.ForeignKey(TravelRoute, on_delete=models.CASCADE, related_name='ratings')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    score = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=['route', 'user'], name='unique_route_rating')]


class PostComment(models.Model):
    post = models.ForeignKey(CityPost, on_delete=models.CASCADE, related_name='comments')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.CASCADE, related_name='replies')
    body = models.TextField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)
