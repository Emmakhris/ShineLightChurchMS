from django.contrib import admin

from .models import Asset, Category, Maintenance

admin.site.register(Category)
admin.site.register(Asset)
admin.site.register(Maintenance)
