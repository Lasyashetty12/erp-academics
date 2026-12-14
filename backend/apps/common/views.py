from django.db import connection
from django.http import JsonResponse
from django.views.decorators.http import require_GET


@require_GET
def health(request):
    """Liveness and database check for Render and UptimeRobot."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        cursor.fetchone()
    return JsonResponse({"status": "ok"})


COLLEGE = {
    "id": "branch-default",
    "name": "Manchester PU College",
    "code": "MTPU",
    "city": "",
    "address": "",
    "phone": "",
    "email": "",
    "principal_name": "",
}


@require_GET
def branches(request):
    """The branch list the shell shows in the header. One campus for now."""
    return JsonResponse({"branches": [COLLEGE]})


@require_GET
def branding(request):
    """College name and logo text shown on the login page and sidebar."""
    return JsonResponse(
        {
            "branding": {
                "collegeName": "Manchester PU College",
                "tagline": "Campus ERP",
                "campusName": "Manchester Campus",
                "logo": "",
            }
        }
    )
