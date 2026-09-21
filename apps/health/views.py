from django.shortcuts import render
from django.http import HttpResponse, JsonResponse
from rest_framework.response import Response

def health_check(request):
    return JsonResponse({
        "health":"ok"
    }, safe=False)