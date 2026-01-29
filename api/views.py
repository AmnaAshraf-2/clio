from datetime import timedelta

import requests

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import redirect
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import ClioContact, ClioToken, ClioMatter
from .serializers import ClioContactSerializer, ClioMatterCreateSerializer, ClioMatterDetailSerializer


def clio_login(request):
    url = (
        f"{settings.CLIO_AUTH_URL}"
        f"?response_type=code"
        f"&client_id={settings.CLIO_CLIENT_ID}"
        f"&redirect_uri={settings.CLIO_REDIRECT_URI}"
        f"&scope=read write"
    )
    return redirect(url)


def clio_callback(request):
    code = request.GET.get("code")

    if not code:
        return JsonResponse({"error": "Authorization code missing"}, status=400)

    data = {
        "grant_type": "authorization_code",
        "client_id": settings.CLIO_CLIENT_ID,
        "client_secret": settings.CLIO_CLIENT_SECRET,
        "redirect_uri": settings.CLIO_REDIRECT_URI,
        "code": code,
    }

    response = requests.post(settings.CLIO_TOKEN_URL, data=data)
    token_data = response.json()

    if "access_token" not in token_data:
        return JsonResponse(
            {
                "error": "Failed to get access token",
                "clio_response": token_data
            },
            status=400
        )

    ClioToken.objects.update_or_create(
        id=1,
        defaults={
            "access_token": token_data["access_token"],
            "refresh_token": token_data.get("refresh_token"),
            "expires_at": timezone.now() + timedelta(seconds=token_data["expires_in"]),
        }
    )

    return JsonResponse({"success": "Clio connected successfully"})


def is_token_expired(token):
    if token is None or token.expires_at is None:
        return True
    return timezone.now() >= token.expires_at


def refresh_clio_token(token_obj):
    url = "https://app.clio.com/oauth/token"

    payload = {
        "grant_type": "refresh_token",
        "refresh_token": token_obj.refresh_token,
        "client_id": settings.CLIO_CLIENT_ID,
        "client_secret": settings.CLIO_CLIENT_SECRET,
    }

    response = requests.post(url, data=payload)
    data = response.json()

    if "access_token" not in data:
        raise Exception(f"Failed to refresh token: {data}")

    token_obj.access_token = data["access_token"]
    token_obj.refresh_token = data.get("refresh_token", token_obj.refresh_token)
    token_obj.expires_at = timezone.now() + timedelta(seconds=data["expires_in"])
    token_obj.save()

    return token_obj.access_token

def get_valid_access_token():

    token = ClioToken.objects.first()
    if token is None:
        raise Exception("Clio is not connected. Please authorize first.")

    if is_token_expired(token):
        return refresh_clio_token(token)
    return token.access_token


class ClioContactsAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):

        access_token = get_valid_access_token()

        url = f"{settings.CLIO_API_BASE_URL}/contacts"

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }

        response = requests.get(url, headers=headers)

        if response.status_code != 200:
            return Response(
                {
                    "error": "Clio API error",
                    "details": response.json()
                },
                status=response.status_code
            )

        return Response(response.json(), status=200)


class ClioContactDetailAPIView(APIView):
    permission_classes = [AllowAny]

    def get_object(self, id):
        try:
            return ClioContact.objects.get(id=id)
        except ClioContact.DoesNotExist:
            return None

    def get(self, request, id):
        contact = self.get_object(id)
        if not contact:
            return Response({"error": "Contact not found"}, status=404)

        access_token = get_valid_access_token()

        url = f"{settings.CLIO_API_BASE_URL}/contacts/{contact.clio_id}"
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }

        response = requests.get(url, headers=headers)

        return Response(response.json(), status=response.status_code)

    def delete(self, request, id):
        contact = self.get_object(id)
        if not contact:
            return Response({"error": "Contact not found"}, status=404)

        access_token = get_valid_access_token()

        url = f"{settings.CLIO_API_BASE_URL}/contacts/{contact.clio_id}"

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }

        response = requests.delete(url, headers=headers)

        if response.status_code in [200, 204]:
            contact.delete()
            return Response({"success": "Contact deleted"}, status=200)

        return Response(response.json(), status=response.status_code)

    def patch(self, request, id):
        contact = self.get_object(id)
        if not contact:
            return Response({"error": "Contact not found"}, status=404)

        serializer = ClioContactSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)

        access_token = get_valid_access_token()

        payload = {
            "data": {
                "type": "Person",
                "first_name": serializer.validated_data.get("first_name"),
                "last_name": serializer.validated_data.get("last_name"),
                "email_addresses": [
                    {
                        "name": "Work",
                        "address": serializer.validated_data.get("email")
                    }
                ]
            }
        }

        url = f"{settings.CLIO_API_BASE_URL}/contacts/{contact.clio_id}"

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }

        response = requests.patch(url, headers=headers, json=payload)
        clio_data = response.json()["data"]

        contact.first_name = clio_data.get("first_name")
        contact.last_name = clio_data.get("last_name")
        contact.email = serializer.validated_data.get("email")
        contact.save()

        return Response(ClioContactSerializer(contact).data, status=200)


class ClioContactCreateView(APIView):
    def post(self, request):
        serializer = ClioContactSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                serializer.errors,
                status=status.HTTP_400_BAD_REQUEST
            )

        token = ClioToken.objects.first()
        if token is None:
            return Response(
                {
                    "error": "Clio is not connected. Please authorize first."
                },
                status=401
            )

        access_token = get_valid_access_token()

        url = f"{settings.CLIO_API_BASE_URL}/contacts"

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }

        payload = {
            "data": {
                "type": "Person",
                "first_name": serializer.validated_data["first_name"],
                "last_name": serializer.validated_data["last_name"],
                "email_addresses": [
                    {
                        "name": "Work",
                        "address": serializer.validated_data["email"]
                    }
                ]
            }
        }

        response = requests.post(
            url,
            headers=headers,
            json=payload
        )

        if response.status_code not in [200, 201]:
            return Response(
                {
                    "error": "Clio API error",
                    "details": response.json()
                },
                status=response.status_code
            )

        clio_data = response.json()["data"]

        clio_contact = ClioContact.objects.create(
            first_name=clio_data.get("first_name") or request.data.get("first_name"),
            last_name=clio_data.get("last_name") or request.data.get("last_name"),
            email=serializer.validated_data["email"],
            clio_id=clio_data.get("id")
        )

        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED
        )


# -------------------------

class ClioMattersAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):

        access_token = get_valid_access_token()

        url = f"{settings.CLIO_API_BASE_URL}/matters"

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }

        response = requests.get(url, headers=headers)

        if response.status_code != 200:
            return Response(
                {
                    "error": "Clio API error",
                    "details": response.json()
                },
                status=response.status_code
            )

        return Response(response.json()["data"], status=200)


class ClioMatterDetailAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, matter_id):

        access_token = get_valid_access_token()

        url = f"{settings.CLIO_API_BASE_URL}/matters/{matter_id}"

        headers = {
            "Authorization": f"Bearer {access_token}"
        }

        response = requests.get(
            url,
            headers=headers
        )

        if response.status_code != 200:
            return Response(
                response.json(),
                status=response.status_code
            )

        return Response(
            response.json()["data"],
            status=200
        )

    def delete(self, request, matter_id):

        access_token = get_valid_access_token()

        url = f"{settings.CLIO_API_BASE_URL}/matters/{matter_id}"

        headers = {
            "Authorization": f"Bearer {access_token}"
        }

        response = requests.delete(
            url,
            headers=headers
        )

        if response.status_code in [200, 204]:
            ClioMatter.objects.filter(clio_id=matter_id).delete()
            return Response({
                "success": "Matter deleted"
            },
                status=200
            )

        return Response(
            response.json(),
            status=response.status_code
        )

    def patch(self, request, matter_id):

        serializer = ClioMatterCreateSerializer(data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=400)

        access_token = get_valid_access_token()

        url = f"{settings.CLIO_API_BASE_URL}/matters/{matter_id}"

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }

        client = serializer.validated_data.get("client")
        if client and not client.clio_id:
            return Response(
                {
                    "error": "Client is not synced with Clio"
                },
                status=400
            )

        data = {"type": "Matter"}

        for field in ["description", "status", "open_date", "close_date",
                      "practice_area", "notes", "custom_fields"]:
            value = serializer.validated_data.get(field)
            if value is not None:
                data[field] = value

        if "status" not in data:
            data["status"] = "open"

        if client:
            data["client"] = {
                "id": client.clio_id,
                "type": "Contact"
            }

        payload = {"data": data}

        response = requests.patch(
            url,
            headers=headers,
            json=payload
        )

        if response.status_code not in [200, 201]:
            return Response(response.json(), status=response.status_code)

        clio_data = response.json()["data"]

        ClioMatter.objects.update_or_create(
            clio_id=clio_data["id"],
            defaults={
                "description": clio_data.get("description"),
                "status": clio_data.get("status"),
                "display_number": clio_data.get("display_number"),
                "open_date": clio_data.get("open_date"),
                "close_date": clio_data.get("close_date"),
                "practice_area": clio_data.get("practice_area"),
                "notes": clio_data.get("notes"),
                "custom_fields": clio_data.get("custom_fields"),
            }
        )

        return Response(clio_data, status=200)


class ClioMatterCreateAPIView(APIView):

    def post(self, request):

        serializer = ClioMatterCreateSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(serializer.errors, status=400)

        token = ClioToken.objects.first()
        if not token:
            return Response(
                {"error": "Clio not connected"},
                status=401
            )

        url = f"{settings.CLIO_API_BASE_URL}/matters"
        access_token = get_valid_access_token()


        payload = {
            "data": {
                "type": "Matter",
                "description": serializer.validated_data.get("description"),
                "status": serializer.validated_data.get("status"),
                "practice_area": serializer.validated_data.get("practice_area"),
                "client": {
                    "id": serializer.validated_data["client"].clio_id,
                    "type": "Contact"
                }
            }
        }

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }

        clio_response = requests.post(
            url,
            json=payload,
            headers=headers
        )

        if clio_response.status_code not in [200, 201]:
            return Response(
                {
                    "error": "Failed to create matter in Clio",
                    "details": clio_response.json()
                },
                status=clio_response.status_code
            )

        clio_data = clio_response.json()["data"]

        matter = serializer.save(
            clio_id=clio_data["id"]
        )

        return Response(
            ClioMatterDetailSerializer(matter).data,
            status=status.HTTP_201_CREATED
        )