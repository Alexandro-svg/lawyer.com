from django.db import models


class Lawyer(models.Model):
    slug = models.SlugField(max_length=255, unique=True, db_index=True)
    source_url = models.URLField(max_length=500, unique=True)

    # Основные данные
    full_name = models.CharField(max_length=255, db_index=True)
    firm_name = models.CharField(max_length=255, blank=True, default="", db_index=True)
    firm_url = models.URLField(max_length=500, blank=True, default="")
    title = models.CharField(max_length=255, blank=True, default="")
    status = models.CharField(max_length=100, blank=True, default="")

    # Локация (основной адрес + все города из каталога)
    street_address = models.CharField(max_length=255, blank=True, default="")
    city = models.CharField(max_length=120, blank=True, default="", db_index=True)
    state = models.CharField(max_length=50, default="CA", db_index=True)
    zip_code = models.CharField(max_length=20, blank=True, default="", db_index=True)
    locations = models.JSONField(default=list, blank=True)

    # Контакты и ссылки
    phones = models.JSONField(default=list, blank=True)
    website = models.URLField(max_length=500, blank=True, default="")
    social_links = models.JSONField(default=dict, blank=True)

    # Профессиональный профиль
    practice_areas = models.JSONField(default=list, blank=True)
    bar_admissions = models.JSONField(default=list, blank=True)
    education = models.JSONField(default=list, blank=True)
    languages = models.JSONField(default=list, blank=True)
    awards = models.JSONField(default=list, blank=True)
    bio = models.TextField(blank=True, default="")

    # Рейтинг и отзывы
    rating = models.DecimalField(max_digits=3, decimal_places=2, null=True, blank=True)
    reviews_count = models.PositiveIntegerField(default=0)

    # Метаданные
    scraped_at = models.DateTimeField(null=True, blank=True)
    avatar_url = models.URLField(max_length=500, blank=True, default="")
    experience_years = models.PositiveSmallIntegerField(null=True, blank=True)
    raw_data = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "lawyers"
        ordering = ["full_name"]
        indexes = [
            models.Index(fields=["state", "city"]),
            models.Index(fields=["full_name", "city"]),
        ]

    def __str__(self) -> str:
        return f"{self.full_name} ({self.city}, {self.state})"