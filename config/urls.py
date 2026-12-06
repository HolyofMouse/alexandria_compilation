from django.contrib import admin
from django.urls import path, include
from core.views import errors as error_views

urlpatterns = [
    path('django-admin/', admin.site.urls),
    path('404/', error_views.custom_404, name='custom_404_preview'),
    path('403/', error_views.custom_403, name='custom_403_preview'),
    path('500/', error_views.custom_500, name='custom_500_preview'),
    path('', include('core.urls')),
]

handler404 = 'core.views.errors.custom_404'
handler403 = 'core.views.errors.custom_403'
handler500 = 'core.views.errors.custom_500'
