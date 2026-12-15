from django.contrib.auth import authenticate, login, logout
from django.middleware.csrf import CsrfViewMiddleware, get_token
from drf_spectacular.utils import extend_schema
from drf_spectacular.types import OpenApiTypes
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import LoginSerializer, UserSerializer
from .throttling import LoginIpThrottle, LoginUserThrottle


class CsrfView(APIView):
    """Sets the CSRF cookie and returns the token in the body.

    The SPA sends it back in X-CSRFToken. When the SPA and API are on different sites
    (vercel.app and onrender.com), the page cannot read the API's cookie, so the body is its only source.
    """

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(responses={200: None})
    def get(self, request):
        return Response({"detail": "CSRF cookie set.", "csrfToken": get_token(request._request)})


class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = [SessionAuthentication]  # no session yet, so CSRF is checked below
    throttle_classes = [LoginIpThrottle, LoginUserThrottle]

    @extend_schema(request=LoginSerializer, responses={200: UserSerializer})
    def post(self, request):
        # Login is a state change, so check CSRF explicitly before any session exists.
        reason = CsrfViewMiddleware(lambda r: None).process_view(request._request, None, (), {})
        if reason is not None:
            return Response({"detail": "CSRF check failed."}, status=status.HTTP_403_FORBIDDEN)

        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(
            request._request,
            username=serializer.validated_data["username"],
            password=serializer.validated_data["password"],
        )
        if user is None or not user.is_active:
            return Response({"detail": "Invalid username or password."}, status=status.HTTP_401_UNAUTHORIZED)

        login(request._request, user)
        return Response(UserSerializer(user).data)


@extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        logout(request._request)
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
class MeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: UserSerializer})
    def get(self, request):
        return Response(UserSerializer(request.user).data)
