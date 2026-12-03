import logging
from datetime import date as calendar_date

from django.db import DatabaseError, connection, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework.authtoken.models import Token
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.generics import CreateAPIView, ListCreateAPIView, ListAPIView, RetrieveAPIView, RetrieveUpdateDestroyAPIView
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, BasePermission, IsAuthenticated, IsAuthenticatedOrReadOnly
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import status
from rest_framework.viewsets import ModelViewSet

from django.contrib.auth import get_user_model
from .city_names import canonical_city, matching_city_keys
from .models import CityCover, CityPost, Location, PostComment, Profile, RouteRating, SearchHistory, TravelRoute
from .serializers import CityCoverSerializer, CityPostSerializer, LocationSerializer, PostCommentSerializer, ProfileSerializer, PublicProfileSerializer, RegisterSerializer, RouteRatingSerializer, SearchHistorySerializer, TravelRouteSerializer
from .geocoding import GeocodingBusy, GeocodingUnavailable, InvalidCity, resolve_city, search_address


logger = logging.getLogger(__name__)


class IsOwnerOrReadOnly(BasePermission):
    def has_object_permission(self, request, view, obj):
        return request.method in ('GET', 'HEAD', 'OPTIONS') or (
            request.user.is_authenticated
            and getattr(obj, 'author_id', getattr(obj, 'uploaded_by_id', None)) == request.user.id
        )


class IsLocationAuthorOrReadOnly(BasePermission):
    def has_object_permission(self, request, view, obj):
        return request.method in ('GET', 'HEAD', 'OPTIONS') or (
            request.user.is_authenticated
            and (request.user.is_staff or obj.submitted_by_id == request.user.id)
        )


class LocationListView(ListCreateAPIView):
    queryset = Location.objects.select_related('submitted_by').prefetch_related('photos').all()
    serializer_class = LocationSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        return super().create(request, *args, **kwargs)

    def list(self, request, *args, **kwargs):
        search = request.query_params.get('search', '').strip()
        if search:
            user = request.user if request.user.is_authenticated else None
            try:
                SearchHistory.objects.create(query=search, user=user)
            except DatabaseError:
                logger.exception('Could not record search history')
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        search = self.request.query_params.get('search', '').strip()
        if search and connection.vendor == 'sqlite':
            term = search.casefold()
            city_term = canonical_city(search).casefold()
            matches = [
                pk for pk, name, city, country, category in Location.objects.values_list(
                    'pk', 'name', 'city', 'country', 'category'
                )
                if any(term in (value or '').casefold() for value in (name, city, country, category))
                or city_term in canonical_city(city).casefold()
            ]
            return self.queryset.filter(pk__in=matches)
        matching_cities = [
            city for city in Location.objects.order_by().values_list('city', flat=True).distinct()
            if search and canonical_city(search).casefold() in canonical_city(city).casefold()
        ]
        return self.queryset.filter(
            Q(name__icontains=search)
            | Q(city__icontains=search)
            | Q(city__in=matching_cities)
            | Q(country__icontains=search)
            | Q(category__icontains=search)
        )

    def perform_create(self, serializer):
        serializer.save(submitted_by=self.request.user)


class AddressSearchView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        address = request.query_params.get('address', '').strip()
        city = request.query_params.get('city', '').strip()
        country = request.query_params.get('country', '').strip()
        if len(address) < 5 or len(address) > 200 or len(city) > 100 or len(country) > 100:
            return Response({'detail': 'Вкажіть повну адресу місця.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            places = search_address(address, city, country)
        except GeocodingBusy:
            return Response({'detail': 'Зачекайте секунду й повторіть пошук.'}, status=status.HTTP_429_TOO_MANY_REQUESTS)
        except GeocodingUnavailable:
            logger.exception('Address search service is unavailable')
            return Response({'detail': 'Не вдалося знайти адресу. Спробуйте ще раз пізніше.'}, status=status.HTTP_502_BAD_GATEWAY)
        return Response(places)


class CityLookupView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        try:
            city = resolve_city(request.query_params.get('q', ''))
        except InvalidCity as error:
            return Response({'detail': str(error)}, status=status.HTTP_400_BAD_REQUEST)
        except GeocodingBusy:
            return Response({'detail': 'Зачекайте секунду й повторіть перевірку міста.'}, status=status.HTTP_429_TOO_MANY_REQUESTS)
        except GeocodingUnavailable:
            logger.exception('City lookup service is unavailable')
            return Response({'detail': 'Перевірка міста зараз недоступна. Спробуйте пізніше.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response({'city': city})


class LocationDetailView(RetrieveUpdateDestroyAPIView):
    queryset = Location.objects.select_related('submitted_by').prefetch_related('photos').all()
    serializer_class = LocationSerializer
    permission_classes = [IsAuthenticatedOrReadOnly, IsLocationAuthorOrReadOnly]
    parser_classes = [MultiPartParser, FormParser, JSONParser]


class SearchHistoryListView(ListAPIView):
    serializer_class = SearchHistorySerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return SearchHistory.objects.filter(user=self.request.user).order_by('-created_at')


class InterestingPlaceViewSet(ModelViewSet):
    queryset = Location.objects.select_related('submitted_by').prefetch_related('photos').all()
    serializer_class = LocationSerializer
    permission_classes = [IsAuthenticatedOrReadOnly, IsLocationAuthorOrReadOnly]

    def perform_create(self, serializer):
        serializer.save(submitted_by=self.request.user)


class CityCoverViewSet(ModelViewSet):
    serializer_class = CityCoverSerializer
    permission_classes = [IsAuthenticatedOrReadOnly, IsOwnerOrReadOnly]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_queryset(self):
        queryset = CityCover.objects.select_related('uploaded_by').all()
        city = self.request.query_params.get('city', '').strip()
        return queryset.filter(city_key__in=matching_city_keys(CityCover, city)) if city else queryset

    def perform_create(self, serializer):
        serializer.save(uploaded_by=self.request.user)


class CityPostViewSet(ModelViewSet):
    serializer_class = CityPostSerializer
    permission_classes = [IsAuthenticatedOrReadOnly, IsOwnerOrReadOnly]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_queryset(self):
        queryset = CityPost.objects.select_related('author', 'author__travely_profile').order_by('-created_at')
        city = self.request.query_params.get('city', '').strip()
        return queryset.filter(city_key__in=matching_city_keys(CityPost, city)) if city else queryset

    def perform_create(self, serializer):
        serializer.save(author=self.request.user)


class RegisterView(CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]
    throttle_scope = 'register'


class MyProfileView(RetrieveUpdateDestroyAPIView):
    serializer_class = ProfileSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    http_method_names = ['get', 'patch', 'head', 'options']

    def get_object(self):
        profile, _ = Profile.objects.get_or_create(user=self.request.user)
        return profile


class PublicProfileView(RetrieveAPIView):
    serializer_class = PublicProfileSerializer
    permission_classes = [AllowAny]

    def get_object(self):
        user = get_object_or_404(get_user_model(), pk=self.kwargs['pk'])
        return Profile.objects.filter(user=user).first() or Profile(user=user)


class RouteViewSet(ModelViewSet):
    serializer_class = TravelRouteSerializer
    permission_classes = [IsAuthenticatedOrReadOnly, IsOwnerOrReadOnly]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_queryset(self):
        queryset = TravelRoute.objects.select_related('author', 'author__travely_profile').prefetch_related('ratings').order_by('-created_at')
        city = self.request.query_params.get('city', '').strip()
        date = self.request.query_params.get('date', '').strip()
        people = self.request.query_params.get('people', '').strip()
        if city:
            canonical = canonical_city(city)
            matching_cities = [value for value in TravelRoute.objects.order_by().values_list('city', flat=True).distinct() if canonical_city(value).casefold() == canonical.casefold()]
            queryset = queryset.filter(Q(city__in=matching_cities) | Q(city__icontains=city) | Q(title__icontains=city) | Q(country__icontains=city))
        if date:
            try:
                queryset = queryset.filter(start_date=calendar_date.fromisoformat(date))
            except ValueError:
                return queryset.none()
        if people:
            try:
                queryset = queryset.filter(min_people__lte=int(people))
            except ValueError:
                pass
        return queryset

    def perform_create(self, serializer):
        serializer.save(author=self.request.user)


class RouteRatingView(APIView):
    permission_classes = [IsAuthenticated]

    def put(self, request, pk):
        route = get_object_or_404(TravelRoute, pk=pk)
        serializer = RouteRatingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        RouteRating.objects.update_or_create(route=route, user=request.user, defaults=serializer.validated_data)
        return Response(TravelRouteSerializer(TravelRoute.objects.select_related('author', 'author__travely_profile').prefetch_related('ratings').get(pk=pk), context={'request': request}).data)


class PostCommentListView(ListCreateAPIView):
    serializer_class = PostCommentSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]

    def get_queryset(self):
        return PostComment.objects.filter(post_id=self.kwargs['pk']).select_related('author', 'author__travely_profile').order_by('created_at')

    def perform_create(self, serializer):
        post = get_object_or_404(CityPost, pk=self.kwargs['pk'])
        parent = serializer.validated_data.get('parent')
        if parent and (parent.post_id != post.id or parent.parent_id is not None):
            from rest_framework.exceptions import ValidationError
            raise ValidationError({'parent': 'Відповідати можна лише на коментар до цього посту.'})
        serializer.save(post=post, author=self.request.user)


class PostCommentDetailView(RetrieveUpdateDestroyAPIView):
    queryset = PostComment.objects.select_related('author', 'author__travely_profile')
    serializer_class = PostCommentSerializer
    permission_classes = [IsAuthenticatedOrReadOnly, IsOwnerOrReadOnly]
    http_method_names = ['delete', 'options']


class LoginView(ObtainAuthToken):
    """Keep the existing token login available to older API clients."""

    def post(self, request, *args, **kwargs):
        serializer = self.serializer_class(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data['user']
        token, _ = Token.objects.get_or_create(user=user)
        return Response({'token': token.key, 'user_id': user.pk, 'username': user.username})
