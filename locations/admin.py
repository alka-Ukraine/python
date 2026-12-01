from django.contrib import admin

from .models import CityCover, CityPost, Location, PostComment, Profile, RouteRating, TravelRoute

admin.site.register((CityCover, CityPost, Location, PostComment, Profile, RouteRating, TravelRoute))
