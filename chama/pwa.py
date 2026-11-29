"""Installable app ("Add to home screen") support.

The web app manifest and the service worker are served from the site root (not
/static/) so the worker can control every page, and so icon URLs go through
{% static %} and pick up WhiteNoise's hashed file names.
"""
from django.shortcuts import render
from django.views.decorators.cache import cache_control


@cache_control(max_age=3600, public=True)
def manifest(request):
    return render(request, "chama/pwa/manifest.webmanifest", content_type="application/manifest+json")


@cache_control(no_cache=True, max_age=0)
def service_worker(request):
    response = render(request, "chama/pwa/sw.js", content_type="application/javascript")
    response["Service-Worker-Allowed"] = "/"
    return response


def offline(request):
    return render(request, "chama/pwa/offline.html")


def install_guide(request):
    return render(request, "chama/pwa/install.html")
