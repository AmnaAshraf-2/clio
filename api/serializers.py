from rest_framework import serializers
from .models import ClioContact, ClioMatter

class ClioContactSerializer(serializers.ModelSerializer):
    first_name = serializers.CharField(required=True)
    last_name = serializers.CharField(required=True)
    email = serializers.EmailField(required=True)

    class Meta:
        model = ClioContact
        fields = ['first_name', 'last_name', 'email']


class ClioContactMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = ClioContact
        fields = ["id", "first_name", "last_name", "email"]


class ClioMatterDetailSerializer(serializers.ModelSerializer):
    client = ClioContactMiniSerializer(read_only=True)

    class Meta:
        model = ClioMatter
        fields = [
            "id",
            "clio_id",
            "client",
            "display_number",
            "description",
            "status",
            "open_date",
            "close_date",
            "practice_area",
            "notes",
            "custom_fields",
        ]


class ClioMatterCreateSerializer(serializers.ModelSerializer):
    client_id = serializers.PrimaryKeyRelatedField(
        queryset=ClioContact.objects.all(),
        source="client"
    )

    class Meta:
        model = ClioMatter
        fields = [
            "clio_id",
            "client_id",
            "display_number",
            "description",
            "status",
            "open_date",
            "close_date",
            "practice_area",
            "notes",
            "custom_fields",
        ]
