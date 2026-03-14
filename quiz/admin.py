from django.contrib import admin
from .models import Question,Quiz,Category

admin.site.register(Question)
admin.site.register(Quiz)
admin.site.register(Category)



#list_display shows useful columns in the admin list.

#search_fields gives full-text search (on specified fields).

#list_filter produces sidebar filters for quick narrowing.

#Great for QA and data curation.