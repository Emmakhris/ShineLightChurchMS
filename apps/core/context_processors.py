from .models import ChurchSettings


def church(request):
    return {"church": ChurchSettings.load()}
