from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import AddressSearchView, CityLookupView, CityCoverViewSet, CityPostViewSet, InterestingPlaceViewSet, LocationDetailView, LocationListView, LoginView, MyProfileView, PostCommentDetailView, PostCommentListView, PublicProfileView, RegisterView, RouteRatingView, RouteViewSet, SearchHistoryListView

router = DefaultRouter()
router.register('interesting-places', InterestingPlaceViewSet, basename='interesting-places')
router.register('city-covers', CityCoverViewSet, basename='city-covers')
router.register('city-posts', CityPostViewSet, basename='city-posts')
router.register('routes', RouteViewSet, basename='routes')

urlpatterns = [
    path('', include(router.urls)),
    path('locations/', LocationListView.as_view(), name='locations'),
    path('geocode/', AddressSearchView.as_view(), name='geocode'),
    path('cities/resolve/', CityLookupView.as_view(), name='city-resolve'),
    path('locations/<int:pk>/', LocationDetailView.as_view(), name='location-detail'),
    path('search-history/', SearchHistoryListView.as_view(), name='search-history'),
    path('register/', RegisterView.as_view(), name='register'),
    path('profile/me/', MyProfileView.as_view(), name='my-profile'),
    path('profiles/<int:pk>/', PublicProfileView.as_view(), name='public-profile'),
    path('routes/<int:pk>/rating/', RouteRatingView.as_view(), name='route-rating'),
    path('city-posts/<int:pk>/comments/', PostCommentListView.as_view(), name='post-comments'),
    path('comments/<int:pk>/', PostCommentDetailView.as_view(), name='comment-detail'),
    path('login/', LoginView.as_view(), name='login'),
]
