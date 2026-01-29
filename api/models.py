from django.db import models
from django.contrib.auth.models import User


class ClioToken(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    access_token = models.TextField()
    refresh_token = models.TextField()
    expires_at = models.DateTimeField()


class ClioContact(models.Model):
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    email = models.EmailField()
    clio_id = models.CharField(max_length=100, null=True, blank=True)  # Clio's contact ID


class ClioMatter(models.Model):
    clio_id = models.IntegerField(unique=True)
    client = models.ForeignKey(
        ClioContact,
        on_delete=models.CASCADE,
        related_name="matters"
    )
    display_number = models.CharField(max_length=50, blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    status = models.CharField(max_length=50, blank=True, null=True)
    open_date = models.DateField(blank=True, null=True)
    close_date = models.DateField(blank=True, null=True)
    practice_area = models.CharField(max_length=100, blank=True, null=True)
    notes = models.TextField(blank=True, null=True)
    custom_fields = models.JSONField(blank=True, null=True)

    def __str__(self):
        return self.display_number or str(self.clio_id)
