"""Abstract base models matching the existing VARCHAR(64) UUID PK convention."""
import uuid

from django.db import models
from django.utils import timezone


def new_erp_id() -> str:
    """Generate a compact string primary key matching existing schema IDs."""
    return str(uuid.uuid4())


class StringIdModel(models.Model):
    """Abstract base with string UUID primary key for zero-friction table parity."""

    id = models.CharField(max_length=64, primary_key=True, default=new_erp_id, editable=False)

    class Meta:
        abstract = True


class TimestampedModel(StringIdModel):
    """Abstract base with created_at timestamp."""

    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        abstract = True
