from django.urls import path
from . import views
from .views import (
    ClioContactsAPIView,
    ClioContactCreateView,
    ClioContactDetailAPIView,
    ClioMattersAPIView,
    ClioMatterDetailAPIView,
    ClioMatterCreateAPIView
)

urlpatterns=[
    path('clio/login/', views.clio_login, name='clio_login'),
    path('clio/callback/', views.clio_callback, name='clio_callback'),
    path('clio/contacts/', ClioContactsAPIView.as_view(), name='clio_contacts'),
    path('clio/contacts/<int:id>/', ClioContactDetailAPIView.as_view(), name='clio_create'),
    path('clio/create-contact/', ClioContactCreateView.as_view(), name='clio_create'),
    path('clio/matters/', ClioMattersAPIView.as_view(), name='clio_contacts'),
    path('clio/matters/<int:matter_id>/', ClioMatterDetailAPIView.as_view(), name='clio_create'),
    path('clio/create-matters/', ClioMatterCreateAPIView.as_view(), name='clio_create'),
]