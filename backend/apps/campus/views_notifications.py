"""The bell in the top bar (/api/notifications/*)."""

from rest_framework.response import Response
from rest_framework.views import APIView

from .common import IsSignedIn
from .models import Notification


def _row(n):
    return {"id": str(n.id), "title": n.title, "message": n.message or None, "link_tab": n.link_tab or None,
            "is_read": 1 if n.is_read else 0, "created_at": n.created_at.isoformat()}


class MyNotificationsView(APIView):
    permission_classes = [IsSignedIn]

    def get(self, request):
        mine = Notification.objects.filter(user=request.user)
        return Response({"notifications": [_row(n) for n in mine[:50]], "unreadCount": mine.filter(is_read=False).count()})


class ReadView(APIView):
    permission_classes = [IsSignedIn]

    def post(self, request, pk):
        Notification.objects.filter(pk=pk, user=request.user).update(is_read=True)
        return Response({"success": True})


class ReadAllView(APIView):
    permission_classes = [IsSignedIn]

    def post(self, request):
        Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
        return Response({"success": True})
