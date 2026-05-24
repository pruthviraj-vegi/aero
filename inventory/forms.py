"""Forms for inventory management."""

import re

from django import forms
from .models import Product, AssemblyProduct


class ProductForm(forms.ModelForm):
    """Form for creating or updating a product."""

    class Meta:
        """Metadata for ProductForm."""

        model = Product
        fields = [
            "company_name",
            "part_name",
            "part_number",
            "uom",
            "purchased_price",
            "selling_price",
            "discount",
            "is_active",
            "notes",
        ]
        widgets = {
            "company_name": forms.TextInput(
                attrs={
                    "class": "form-input",
                    "placeholder": "Company / Brand Name",
                    "autofocus": True,
                }
            ),
            "part_name": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "Part Name"}
            ),
            "part_number": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "Part Number (optional)"}
            ),
            "uom": forms.Select(attrs={"class": "form-select"}),
            "purchased_price": forms.NumberInput(
                attrs={"class": "form-input", "placeholder": "0.00", "step": "0.01"}
            ),
            "selling_price": forms.NumberInput(
                attrs={"class": "form-input", "placeholder": "0.00", "step": "0.01"}
            ),
            "discount": forms.NumberInput(
                attrs={"class": "form-input", "placeholder": "0.00", "step": "0.01"}
            ),
            "is_active": forms.CheckboxInput(attrs={"class": "form-checkbox"}),
            "notes": forms.Textarea(
                attrs={
                    "class": "form-input",
                    "placeholder": "Notes",
                    "rows": 3,
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Only add the initial stock fields if creating a new product
        if not self.instance.pk:
            from store.models import Store

            main_store = Store.objects.filter(type="MAIN").first()
            self.fields["initial_store"] = forms.ModelChoiceField(
                queryset=Store.objects.all(),
                required=False,
                initial=main_store,
                widget=forms.Select(attrs={"class": "form-select"}),
                label="Initial Store",
            )
            self.fields["initial_quantity"] = forms.DecimalField(
                required=False,
                initial=1,
                min_value=0,
                max_digits=10,
                decimal_places=2,
                widget=forms.NumberInput(
                    attrs={"class": "form-input", "placeholder": "0.00", "step": "0.01"}
                ),
                label="Initial Quantity",
            )

        if self.errors:
            for field in self.fields.values():
                if hasattr(field.widget, "attrs"):
                    field.widget.attrs.pop("autofocus", None)
            for field_name in self.fields:
                if field_name in self.errors:
                    if hasattr(self.fields[field_name].widget, "attrs"):
                        self.fields[field_name].widget.attrs["autofocus"] = True
                    break

    def clean_company_name(self):
        """Validate company name."""
        name = self.cleaned_data.get("company_name", "").strip()
        if not name:
            raise forms.ValidationError("Company name is required.")
        if len(name) < 2:
            raise forms.ValidationError("Company name must be at least 2 characters.")
        return name

    def clean_part_name(self):
        """Validate part name."""
        name = self.cleaned_data.get("part_name", "").strip()
        if not name:
            raise forms.ValidationError("Part name is required.")
        if len(name) < 2:
            raise forms.ValidationError("Part name must be at least 2 characters.")
        return name

    def clean_purchased_price(self):
        """Validate purchased price is non-negative."""
        price = self.cleaned_data.get("purchased_price")
        if price is not None and price < 0:
            raise forms.ValidationError("Purchased price cannot be negative.")
        return price

    def clean_selling_price(self):
        """Validate selling price is non-negative."""
        price = self.cleaned_data.get("selling_price")
        if price is not None and price < 0:
            raise forms.ValidationError("Selling price cannot be negative.")
        return price

    def clean_discount(self):
        """Validate discount is within range."""
        discount = self.cleaned_data.get("discount")
        if discount is not None:
            if discount < 0:
                raise forms.ValidationError("Discount cannot be negative.")
            if discount > 100:
                raise forms.ValidationError("Discount cannot exceed 100%.")
        return discount


class StockAdjustmentForm(forms.Form):
    """Form to manually adjust inventory stock for a specific store."""

    new_quantity = forms.DecimalField(
        min_value=0,
        max_digits=10,
        decimal_places=2,
        widget=forms.NumberInput(
            attrs={
                "class": "form-input",
                "placeholder": "Enter exact current stock limit",
                "step": "0.01",
                "autofocus": True,
            }
        ),
        label="Actual (Correct) Quantity",
        help_text="Enter the correct physical amount you currently have.",
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(
            attrs={
                "class": "form-input",
                "placeholder": "Reason for adjustment (e.g., Typo correction, Damage, Found extra)",
                "rows": 3,
            }
        ),
        label="Reason / Notes",
    )


class StockTransferForm(forms.ModelForm):
    """Form to transfer stock between stores for a specific product."""

    class Meta:
        from .models import StockMovement

        model = StockMovement
        fields = ["from_store", "to_store", "quantity", "notes"]
        widgets = {
            "from_store": forms.Select(attrs={"class": "form-select"}),
            "to_store": forms.Select(attrs={"class": "form-select"}),
            "quantity": forms.NumberInput(
                attrs={
                    "class": "form-input",
                    "placeholder": "0.00",
                    "step": "0.01",
                    "autofocus": True,
                }
            ),
            "notes": forms.Textarea(
                attrs={
                    "class": "form-input",
                    "placeholder": "Transfer notes",
                    "rows": 3,
                }
            ),
        }

    def __init__(self, *args, product=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.product = product

        if product:
            from store.models import Store

            # From store should only be stores that have inventory for this product
            self.fields["from_store"].queryset = Store.objects.filter(
                inventories__product=product, inventories__quantity__gt=0
            ).distinct()

            # To store should only be stores that have inventory for this product
            self.fields["to_store"].queryset = Store.objects.filter(
                inventories__product=product
            ).distinct()

        if self.errors:
            for field in self.fields.values():
                if hasattr(field.widget, "attrs"):
                    field.widget.attrs.pop("autofocus", None)
            for field_name in self.fields:
                if field_name in self.errors:
                    if hasattr(self.fields[field_name].widget, "attrs"):
                        self.fields[field_name].widget.attrs["autofocus"] = True
                    break

    def clean(self):
        cleaned_data = super().clean()
        from_store = cleaned_data.get("from_store")
        to_store = cleaned_data.get("to_store")
        quantity = cleaned_data.get("quantity")

        if from_store and to_store and from_store == to_store:
            raise forms.ValidationError(
                "Source and destination stores cannot be the same."
            )

        if from_store and quantity and self.product:
            from .models import Inventory

            # Validate that the source store has enough stock
            inv = Inventory.objects.filter(
                product=self.product, store=from_store
            ).first()
            if not inv or inv.quantity < quantity:
                raise forms.ValidationError(
                    f"Insufficient stock in {from_store.name}. Available: {inv.quantity if inv else 0}"
                )

        return cleaned_data


class StockReceiveForm(forms.ModelForm):
    """Form to receive new stock (purchase) into a specific store."""

    class Meta:
        from .models import StockMovement

        model = StockMovement
        fields = ["to_store", "quantity", "notes"]
        widgets = {
            "to_store": forms.Select(attrs={"class": "form-select"}),
            "quantity": forms.NumberInput(
                attrs={
                    "class": "form-input",
                    "placeholder": "0.00",
                    "step": "0.01",
                    "autofocus": True,
                }
            ),
            "notes": forms.Textarea(
                attrs={
                    "class": "form-input",
                    "placeholder": "PO number, supplier details, or notes",
                    "rows": 3,
                }
            ),
        }

    def __init__(self, *args, product=None, **kwargs):
        super().__init__(*args, **kwargs)
        from store.models import Store

        if product:
            # Only show stores that have inventory for this product
            receiving_stores = Store.objects.filter(
                inventories__product=product
            ).order_by("name")
            self.fields["to_store"].queryset = receiving_stores
            if receiving_stores.exists():
                self.fields["to_store"].initial = receiving_stores.first()
        else:
            main_stores = Store.objects.filter(type="MAIN").order_by("name")
            self.fields["to_store"].queryset = main_stores
            if main_stores.exists():
                self.fields["to_store"].initial = main_stores.first()

        self.fields["to_store"].label = "Receiving Store"

        if self.errors:
            for field in self.fields.values():
                if hasattr(field.widget, "attrs"):
                    field.widget.attrs.pop("autofocus", None)
            for field_name in self.fields:
                if field_name in self.errors:
                    if hasattr(self.fields[field_name].widget, "attrs"):
                        self.fields[field_name].widget.attrs["autofocus"] = True
                    break


"""Forms for the Assembly app."""


class AssemblyProductForm(forms.ModelForm):
    """Form for creating or updating an AssemblyProduct."""

    class Meta:
        model = AssemblyProduct
        fields = ["name", "description"]
        widgets = {
            "name": forms.TextInput(
                attrs={
                    "class": "form-input",
                    "placeholder": "Assembly product name",
                    "autofocus": True,
                }
            ),
            "description": forms.Textarea(
                attrs={
                    "class": "form-input",
                    "placeholder": "Optional description",
                    "rows": 3,
                }
            ),
        }
