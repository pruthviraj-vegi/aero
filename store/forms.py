"""Forms for store management."""

import re

from django import forms
from .models import Store


class StoreForm(forms.ModelForm):
    """Form for creating or updating a store."""

    class Meta:
        """Metadata for StoreForm."""

        model = Store
        fields = [
            "name", "code", "type", "parent", "email", "phone", "phone_two",
            "first_line", "second_line", "city", "state", "pincode", "gst_no",
            "is_active"
        ]
        widgets = {
            "name": forms.TextInput(
                attrs={
                    "class": "form-input",
                    "placeholder": "Store Name",
                    "autofocus": True,
                }
            ),
            "code": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "e.g. MAIN, BR01"}
            ),
            "type": forms.Select(
                attrs={"class": "form-select"}
            ),
            "parent": forms.Select(
                attrs={"class": "form-select"}
            ),
            "email": forms.EmailInput(
                attrs={"class": "form-input", "placeholder": "store@example.com"}
            ),
            "phone": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "10-digit Phone Number"}
            ),
            "phone_two": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "Secondary Phone Number"}
            ),
            "first_line": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "First line of address"}
            ),
            "second_line": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "Second line (optional)"}
            ),
            "city": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "City"}
            ),
            "state": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "State"}
            ),
            "pincode": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "PIN/ZIP Code"}
            ),
            "gst_no": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "GST Registration Number"}
            ),
            "is_active": forms.CheckboxInput(
                attrs={"class": "form-check-input"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Exclude self from parent dropdown on edit
        if self.instance and self.instance.pk:
            self.fields["parent"].queryset = Store.objects.exclude(pk=self.instance.pk)

        # On validation errors, move autofocus to the first errored field
        if self.errors:
            for field in self.fields.values():
                field.widget.attrs.pop("autofocus", None)
            for field_name in self.fields:
                if field_name in self.errors:
                    self.fields[field_name].widget.attrs["autofocus"] = True
                    break

    # ─── Name validation ───
    def clean_name(self):
        """Validate store name."""
        name = self.cleaned_data.get("name", "").strip()
        if not name:
            raise forms.ValidationError("Store name is required.")
        if len(name) < 2:
            raise forms.ValidationError("Name must be at least 2 characters.")
        if len(name) > 100:
            raise forms.ValidationError("Name must not exceed 100 characters.")
        return name

    # ─── Code validation ───
    def clean_code(self):
        """Validate store code is alphanumeric and unique."""
        code = self.cleaned_data.get("code", "").strip().upper()
        if not code:
            raise forms.ValidationError("Store code is required.")
        if len(code) > 10:
            raise forms.ValidationError("Code must not exceed 10 characters.")
        if not re.match(r"^[A-Z0-9]+$", code):
            raise forms.ValidationError(
                "Code can only contain letters and numbers."
            )

        # Uniqueness check (exclude current instance on update)
        qs = Store.objects.filter(code=code)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("A store with this code already exists.")
        return code

    # ─── Email validation ───
    def clean_email(self):
        """Validate email uniqueness."""
        email = self.cleaned_data.get("email", "").strip().lower()
        if not email:
            raise forms.ValidationError("Email is required.")

        # Uniqueness check (exclude current instance on update)
        qs = Store.objects.filter(email=email)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("A store with this email already exists.")
        return email

    def validate_unique(self):
        """Skip model-level unique check for code/email (handled in clean methods)."""
        exclude = self._get_validation_exclusions()
        exclude.add("code")
        exclude.add("email")
        exclude.add("name")
        try:
            self.instance.validate_unique(exclude=exclude)
        except forms.ValidationError as e:
            self._update_errors(e)

    # ─── Phone validation ───
    def clean_phone(self):
        """Validate phone number if provided."""
        phone = self.cleaned_data.get("phone", "")
        if phone:
            phone = phone.strip()
            if not re.match(r"^\d{10}$", phone):
                raise forms.ValidationError("Phone number must be exactly 10 digits.")
        return phone or ""
