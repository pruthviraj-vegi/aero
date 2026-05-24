"""
Views for the Inventory app — Product CRUD with AJAX table support.
"""

import logging
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.db.models import Sum
from django.http import JsonResponse
from django.shortcuts import render
from django.urls import reverse_lazy
from django.shortcuts import get_object_or_404, redirect

from django.db import transaction
from django.views.generic import FormView, TemplateView

from django.views.generic import CreateView, DeleteView, DetailView, UpdateView

from base.authorized import RequiredPermissionMixin, required_permission
from base.utils import render_paginated_response, table_sorting
from inventory.forms import (
    ProductForm,
    StockAdjustmentForm,
    StockReceiveForm,
    StockTransferForm,
)
from inventory.models import Product, Inventory, InventoryLog, StockMovement

from store.models import Store


logger = logging.getLogger(__name__)

PRODUCTS_PER_PAGE = 20
PRODUCT_VALID_SORT_FIELDS = {
    "company_name",
    "part_name",
    "part_number",
    "barcode",
    "uom",
    "selling_price",
    "is_active",
    "created_at",
}


@required_permission("inventory.view_product")
def product_fetch_view(request):
    """Return product table rows + pagination as JSON for AJAX calls."""
    user = request.user
    if user.is_superuser:
        qs = Product.objects.all()
    else:
        if getattr(user, "store", None):
            qs = Product.objects.filter(inventories__store=user.store).distinct()
        else:
            qs = Product.objects.none()

    sort_table = table_sorting(request, PRODUCT_VALID_SORT_FIELDS, "-id")
    qs = qs.order_by(*sort_table)

    return render_paginated_response(
        request, qs, "inventory/fetch.html", per_page=PRODUCTS_PER_PAGE
    )


# ── List ────────────────────────────────────────────────────────────────
@required_permission("inventory.view_product")
def product_list_view(request):
    """Render the main product list page (table loaded via AJAX)."""
    user = request.user
    if user.is_superuser:
        products_count = Product.objects.count()
    else:
        if getattr(user, "store", None):
            products_count = (
                Product.objects.filter(inventories__store=user.store).distinct().count()
            )
        else:
            products_count = 0

    context = {
        "title": "Inventory",
        "products_count": products_count,
    }
    return render(request, "inventory/main.html", context)


# ── Detail ──────────────────────────────────────────────────────────────
class ProductDetailView(RequiredPermissionMixin, DetailView):
    """CBV to display product details with inventory and logs."""

    model = Product
    template_name = "inventory/detail.html"
    context_object_name = "product"
    required_permission = "inventory.view_product"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        product = self.object
        user = self.request.user
        context["title"] = f"{product.part_name} — Details"

        if user.is_superuser:
            inventories = (
                Inventory.objects.filter(product=product)
                .select_related("store")
                .order_by("store__name")
            )
            logs = (
                InventoryLog.objects.filter(product=product)
                .select_related("store", "created_by")
                .order_by("-created_at")[:20]
            )
        else:
            if getattr(user, "store", None):
                inventories = (
                    Inventory.objects.filter(product=product, store=user.store)
                    .select_related("store")
                    .order_by("store__name")
                )
                logs = (
                    InventoryLog.objects.filter(product=product, store=user.store)
                    .select_related("store", "created_by")
                    .order_by("-created_at")[:20]
                )
            else:
                inventories = Inventory.objects.none()
                logs = InventoryLog.objects.none()

        context["inventories"] = inventories
        context["total_stock"] = (
            inventories.aggregate(total=Sum("quantity"))["total"] or 0
        )
        context["logs"] = logs

        return context


# ── Create ──────────────────────────────────────────────────────────────
class ProductCreateView(RequiredPermissionMixin, CreateView):
    """CBV to create a new product record."""

    model = Product
    form_class = ProductForm
    template_name = "inventory/form.html"
    success_url = reverse_lazy("inventory:list")
    required_permission = "inventory.add_product"

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        response = super().form_valid(form)

        # Check if initial inventory was provided
        initial_store = form.cleaned_data.get("initial_store")
        initial_quantity = form.cleaned_data.get("initial_quantity")

        if initial_store and initial_quantity and initial_quantity > 0:
            # Create the inventory record
            Inventory.objects.create(
                product=self.object, store=initial_store, quantity=initial_quantity
            )
            # Create the opening log
            InventoryLog.objects.create(
                product=self.object,
                store=initial_store,
                type=InventoryLog.TypeChoices.INITIAL,
                quantity_change=initial_quantity,
                quantity_before=0,
                quantity_after=initial_quantity,
                notes="Initial stock assignment during product creation",
                created_by=self.request.user,
            )

        messages.success(self.request, "Product created successfully!")
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = "Add Product"
        context["product"] = None
        return context

    def form_invalid(self, form):
        logger.error("Form invalid: %s", form.errors)
        messages.error(self.request, "Please correct the errors below.")
        return super().form_invalid(form)

    def get_success_url(self):
        return reverse_lazy("inventory:list")


# ── Update ──────────────────────────────────────────────────────────────
class ProductUpdateView(RequiredPermissionMixin, UpdateView):
    """CBV to update an existing product record."""

    model = Product
    form_class = ProductForm
    template_name = "inventory/form.html"
    success_url = reverse_lazy("inventory:list")
    required_permission = "inventory.change_product"

    def form_valid(self, form):
        messages.success(self.request, "Product updated successfully!")
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = "Edit Product"
        context["product"] = self.object
        return context

    def form_invalid(self, form):
        logger.error("Form invalid: %s", form.errors)
        messages.error(self.request, "Please correct the errors below.")
        return super().form_invalid(form)

    def get_success_url(self):
        return reverse_lazy("inventory:list")


# ── Delete ──────────────────────────────────────────────────────────────
class ProductDeleteView(RequiredPermissionMixin, DeleteView):
    """CBV to soft-delete a product after confirmation."""

    model = Product
    template_name = "inventory/delete.html"
    success_url = reverse_lazy("inventory:list")
    required_permission = "inventory.delete_product"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = f"Delete {self.object.part_name}"
        return context

    def form_valid(self, form):
        messages.success(
            self.request, f"Product '{self.object.part_name}' deleted successfully!"
        )
        return super().form_valid(form)

    def get_success_url(self):
        return reverse_lazy("inventory:list")


# ── Stock Adjustment ───────────────────────────────────────────────────


class StockAdjustmentView(RequiredPermissionMixin, FormView):
    """CBV to manually adjust stock volume for an existing inventory record."""

    template_name = "inventory/adjustment_form.html"
    required_permission = "inventory.change_inventory"
    form_class = StockAdjustmentForm

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.inventory = None
        self.product = None

    def dispatch(self, request, *args, **kwargs):
        self.inventory = get_object_or_404(Inventory, pk=self.kwargs["pk"])
        self.product = self.inventory.product
        return super().dispatch(request, *args, **kwargs)

    def get_initial(self):
        initial = super().get_initial()
        initial["new_quantity"] = self.inventory.quantity
        return initial

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = f"Adjust Stock: {self.product.part_name}"
        context["inventory"] = self.inventory
        context["product"] = self.product
        return context

    def form_valid(self, form):
        new_quantity = form.cleaned_data["new_quantity"]
        notes = form.cleaned_data["notes"]

        quantity_before = self.inventory.quantity
        quantity_change = new_quantity - quantity_before

        if quantity_change != 0:
            # Save the new quantity
            self.inventory.quantity = new_quantity
            self.inventory.save(update_fields=["quantity", "updated_at"])

            # Log the change
            InventoryLog.objects.create(
                product=self.product,
                store=self.inventory.store,
                type=InventoryLog.TypeChoices.ADJUSTMENT,
                quantity_change=quantity_change,
                quantity_before=quantity_before,
                quantity_after=new_quantity,
                notes=notes or "Manual inventory adjustment",
                created_by=self.request.user,
            )
            messages.success(
                self.request,
                f"Stock adjusted from {quantity_before} to {new_quantity} successfully.",
            )
        else:
            messages.info(self.request, "No change in stock quantity was made.")

        return super().form_valid(form)

    def get_success_url(self):
        return reverse_lazy("inventory:detail", kwargs={"pk": self.product.pk})


# ── Stock Transfer ─────────────────────────────────────────────────────


class StockTransferView(RequiredPermissionMixin, CreateView):
    """CBV to transfer stock of a product from one store to another."""

    template_name = "inventory/transfer_form.html"
    required_permission = "inventory.add_stockmovement"
    model = StockMovement
    form_class = StockTransferForm

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.product = None

    def dispatch(self, request, *args, **kwargs):
        self.product = get_object_or_404(Product, pk=self.kwargs["pk"])
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["product"] = self.product
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = f"Transfer Stock: {self.product.part_name}"
        context["product"] = self.product
        return context

    @transaction.atomic
    def form_valid(self, form):
        movement = form.save(commit=False)
        movement.product = self.product
        movement.created_by = self.request.user
        movement.movement_type = form.Meta.model.MovementType.TRANSFER

        # 1. Update source inventory
        from_inv = Inventory.objects.get(
            product=self.product, store=movement.from_store
        )
        from_qty_before = from_inv.quantity
        from_inv.quantity -= movement.quantity
        from_inv.save(update_fields=["quantity", "updated_at"])

        # 2. Update destination inventory (create if doesn't exist)
        to_inv, _ = Inventory.objects.get_or_create(
            product=self.product, store=movement.to_store, defaults={"quantity": 0}
        )
        to_qty_before = to_inv.quantity
        to_inv.quantity += movement.quantity
        to_inv.save(update_fields=["quantity", "updated_at"])

        # Save movement record
        movement.save()

        # 3. Log source deduction
        InventoryLog.objects.create(
            product=self.product,
            store=movement.from_store,
            type=InventoryLog.TypeChoices.TRANSFER,
            quantity_change=-movement.quantity,
            quantity_before=from_qty_before,
            quantity_after=from_inv.quantity,
            transfer=movement,
            notes=f"Transferred out to {movement.to_store.name}. {movement.notes}",
            created_by=self.request.user,
        )

        # 4. Log destination addition
        InventoryLog.objects.create(
            product=self.product,
            store=movement.to_store,
            type=InventoryLog.TypeChoices.TRANSFER,
            quantity_change=movement.quantity,
            quantity_before=to_qty_before,
            quantity_after=to_inv.quantity,
            transfer=movement,
            notes=f"Transferred in from {movement.from_store.name}. {movement.notes}",
            created_by=self.request.user,
        )

        messages.success(
            self.request,
            f"Successfully transferred {movement.quantity} "
            f"{self.product.get_uom_display()} to {movement.to_store.name}.",
        )
        return super().form_valid(form)

    def get_success_url(self):
        return reverse_lazy("inventory:detail", kwargs={"pk": self.product.pk})


# ── Receive Stock (Purchase) ───────────────────────────────────────────
class StockReceiveView(RequiredPermissionMixin, CreateView):
    """CBV to receive newly purchased stock into a specific store."""

    template_name = "inventory/receive_form.html"
    required_permission = "inventory.add_stockmovement"
    model = StockMovement
    form_class = StockReceiveForm

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.product = None

    def dispatch(self, request, *args, **kwargs):
        self.product = get_object_or_404(Product, pk=self.kwargs["pk"])
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = f"Receive Stock: {self.product.part_name}"
        context["product"] = self.product
        return context

    @transaction.atomic
    def form_valid(self, form):
        movement = form.save(commit=False)
        movement.product = self.product
        movement.created_by = self.request.user
        movement.movement_type = form.Meta.model.MovementType.PURCHASE

        # 1. Update Destination Inventory (create if doesn't exist)
        to_inv, _ = Inventory.objects.get_or_create(
            product=self.product, store=movement.to_store, defaults={"quantity": 0}
        )
        to_qty_before = to_inv.quantity
        to_inv.quantity += movement.quantity
        to_inv.save(update_fields=["quantity", "updated_at"])

        # Save movement record
        movement.save()

        # 2. Log exact addition
        InventoryLog.objects.create(
            product=self.product,
            store=movement.to_store,
            type=InventoryLog.TypeChoices.PURCHASE,
            quantity_change=movement.quantity,
            quantity_before=to_qty_before,
            quantity_after=to_inv.quantity,
            transfer=movement,
            notes=movement.notes or f"Received new stock at {movement.to_store.name}.",
            created_by=self.request.user,
        )

        messages.success(
            self.request,
            f"Successfully received {movement.quantity} "
            f"{self.product.get_uom_display()} at {movement.to_store.name}.",
        )
        return super().form_valid(form)

    def get_success_url(self):
        return reverse_lazy("inventory:detail", kwargs={"pk": self.product.pk})


# ── Bulk Stock Transfer ────────────────────────────────────────────────


class BulkStockTransferView(RequiredPermissionMixin, TemplateView):
    """View to handle transferring multiple products simultaneously between stores."""

    template_name = "inventory/bulk_transfer.html"
    required_permission = "inventory.add_stockmovement"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = "Bulk Stock Transfer"
        context["stores"] = Store.objects.filter(is_active=True).order_by("name")
        context["products"] = Product.objects.filter(is_active=True).order_by(
            "part_name", "company_name"
        )
        return context

    @transaction.atomic
    def post(self, request, *_args, **_kwargs):
        """Handle the submission of a bulk transfer of items."""
        from_store_id = request.POST.get("from_store")
        to_store_id = request.POST.get("to_store")
        general_notes = request.POST.get("notes", "").strip()

        product_ids = request.POST.getlist("product_id[]")
        quantities = request.POST.getlist("quantity[]")

        # Validation checks
        if not from_store_id or not to_store_id:
            messages.error(request, "Please select both source and destination stores.")
            return self.render_to_response(self.get_context_data())

        if from_store_id == to_store_id:
            messages.error(request, "Source and destination stores cannot be the same.")
            return self.render_to_response(self.get_context_data())

        if not product_ids or not quantities:
            messages.error(request, "Please add at least one product to transfer.")
            return self.render_to_response(self.get_context_data())

        from_store = get_object_or_404(Store, pk=from_store_id)
        to_store = get_object_or_404(Store, pk=to_store_id)

        # Process each row
        transferred_count = 0

        for idx, p_id in enumerate(product_ids):
            qty_str = quantities[idx]

            if not p_id or not qty_str:
                continue

            try:
                qty = Decimal(qty_str)
            except InvalidOperation:
                continue

            if qty <= 0:
                continue

            product = get_object_or_404(Product, pk=p_id)

            # 1. Validate Source Inventory
            from_inv = Inventory.objects.filter(
                product=product, store=from_store
            ).first()
            if not from_inv or from_inv.quantity < qty:
                messages.error(
                    request,
                    f"Transfer failed: Insufficient stock for "
                    f"{product.part_name} in {from_store.name}. Process cancelled.",
                )
                transaction.set_rollback(True)
                return self.render_to_response(self.get_context_data())

            # 2. Update Source Inventory
            from_qty_before = from_inv.quantity
            from_inv.quantity -= qty
            from_inv.save(update_fields=["quantity", "updated_at"])

            # 3. Update Destination Inventory
            to_inv, _ = Inventory.objects.get_or_create(
                product=product, store=to_store, defaults={"quantity": 0}
            )
            to_qty_before = to_inv.quantity
            to_inv.quantity += qty
            to_inv.save(update_fields=["quantity", "updated_at"])

            # 4. Create Movement Record
            movement = StockMovement.objects.create(
                product=product,
                movement_type=StockMovement.MovementType.TRANSFER,
                from_store=from_store,
                to_store=to_store,
                quantity=qty,
                notes=general_notes,
                created_by=request.user,
            )

            # 5. Create Outgoing Log
            InventoryLog.objects.create(
                product=product,
                store=from_store,
                type=InventoryLog.TypeChoices.TRANSFER,
                quantity_change=-qty,
                quantity_before=from_qty_before,
                quantity_after=from_inv.quantity,
                transfer=movement,
                notes=f"Bulk transferred out to {to_store.name}. {general_notes}",
                created_by=request.user,
            )

            # 6. Create Incoming Log
            InventoryLog.objects.create(
                product=product,
                store=to_store,
                type=InventoryLog.TypeChoices.TRANSFER,
                quantity_change=qty,
                quantity_before=to_qty_before,
                quantity_after=to_inv.quantity,
                transfer=movement,
                notes=f"Bulk transferred in from {from_store.name}. {general_notes}",
                created_by=request.user,
            )

            transferred_count += 1

        if transferred_count > 0:
            messages.success(
                request,
                f"Successfully transferred {transferred_count} product type(s) "
                f"from {from_store.name} to {to_store.name}!",
            )
        else:
            messages.info(
                request, "No products were transferred. Check the quantities provided."
            )
            return self.render_to_response(self.get_context_data())

        return redirect("inventory:list")


# ── Store Inventory API ───────────────────────────────────────────────
def product_store_inventory_api(request):
    """Return products with inventory at a given store as JSON."""
    if not request.user.has_perm("inventory.view_inventory"):
        return JsonResponse({"success": False, "error": "Forbidden"}, status=403)

    store_id = request.GET.get("store_id", "").strip()
    if not store_id:
        return JsonResponse(
            {"success": False, "error": "store_id required"}, status=400
        )

    store = Store.objects.filter(pk=store_id).first()
    if not store:
        return JsonResponse({"success": False, "error": "Store not found"}, status=404)

    inventories = (
        Inventory.objects.filter(store=store, quantity__gt=0)
        .select_related("product")
        .order_by("product__part_name", "product__company_name")
    )

    products = []
    for inv in inventories:
        p = inv.product
        products.append(
            {
                "id": p.pk,
                "part_name": p.part_name,
                "company_name": p.company_name,
                "barcode": p.barcode or "",
                "stock": float(inv.available_quantity),
                "uom": p.get_uom_display(),
                "selling_price": str(p.selling_price),
            }
        )

    return JsonResponse({"success": True, "products": products})
