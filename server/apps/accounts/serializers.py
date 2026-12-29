from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import Account


class RegisterSerializer(serializers.Serializer):
    username = serializers.RegexField(
        r"^[A-Za-z0-9_]{3,20}$",
        error_messages={"invalid": "Use 3 to 20 letters, numbers or underscores."},
    )
    email = serializers.EmailField()
    password = serializers.CharField(max_length=128, trim_whitespace=False)

    def validate_username(self, value):
        if Account.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("That username is taken.")
        return value

    def validate(self, data):
        try:
            validate_password(data["password"], Account(username=data["username"], email=data["email"]))
        except DjangoValidationError as error:
            raise serializers.ValidationError({"password": error.messages}) from error
        return data


class LoginSerializer(serializers.Serializer):
    login = serializers.CharField(max_length=254)
    password = serializers.CharField(max_length=128, trim_whitespace=False)


class TokenSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=100)


class ResetPasswordSerializer(TokenSerializer):
    password = serializers.CharField(max_length=128, trim_whitespace=False)
