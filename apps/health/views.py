from django.http import JsonResponse


def health_check(request):
    return JsonResponse({"health": "so far so good"}, safe=False)
