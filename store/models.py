"""
Branch model for the application.
"""

from django.db import models

from base.manager import SoftDeleteModel
from base.utils import StringProcessor, phone_regex

# Create your models here.


class Store(SoftDeleteModel):
    """Store model for the application."""

    class StoreTypeChoice(models.TextChoices):
        """Store type choices"""

        MAIN = "MAIN", "Main"
        SUB = "SUB", "Sub"

    name = models.CharField(max_length=100, unique=True)
    code = models.CharField(max_length=10, unique=True)
    type = models.CharField(
        max_length=10, choices=StoreTypeChoice.choices, default=StoreTypeChoice.SUB
    )
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="sub_stores",
    )

    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=20, null=True, blank=True)
    phone_two = models.CharField(
        max_length=20,
        blank=True,
        null=True,
        validators=[phone_regex],
        help_text="Secondary phone number",
    )
    first_line = models.CharField(
        max_length=255, help_text="First line of address (e.g., Building name, Street)"
    )
    second_line = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        help_text="Second line of address (e.g., Area, Locality)",
    )
    city = models.CharField(max_length=100, help_text="City name")
    state = models.CharField(max_length=100, help_text="State name")
    pincode = models.CharField(max_length=10, help_text="PIN/ZIP code")
    gst_no = models.CharField(
        max_length=15, blank=True, null=True, help_text="GST Registration Number"
    )
    created_by = models.ForeignKey(
        "user.CustomUser",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="stores",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        """Meta class for Store model."""

        verbose_name_plural = "Stores"
        ordering = ["name"]

    def __str__(self):
        """store name return"""
        return self.name

    def save(self, *args, **kwargs):
        self.name = StringProcessor(self.name).toTitle()
        self.code = StringProcessor(self.code).toUppercase()
        self.email = StringProcessor(self.email).toCapitalize()
        self.first_line = StringProcessor(self.first_line).toTitle()
        self.second_line = StringProcessor(self.second_line).toTitle()
        self.city = StringProcessor(self.city).toTitle()
        self.state = StringProcessor(self.state).toTitle()
        self.pincode = StringProcessor(self.pincode).toUppercase()
        self.gst_no = StringProcessor(self.gst_no).toUppercase()
        super().save(*args, **kwargs)
