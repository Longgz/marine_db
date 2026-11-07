from django.contrib.auth.models import AbstractUser
from django.db import models
from catalog.domains import ROLES, VIEWER, EDITOR, REVIEWER, ADMIN


class User(AbstractUser):
    role = models.CharField(max_length=10, choices=ROLES, default=VIEWER)

    @property
    def is_editor(self): return self.role in (EDITOR, ADMIN) or self.is_superuser
    @property
    def is_reviewer(self): return self.role in (REVIEWER, ADMIN) or self.is_superuser
    @property
    def is_admin_role(self): return self.role == ADMIN or self.is_superuser
    @property
    def sees_all(self): return self.role in (REVIEWER, ADMIN) or self.is_superuser
