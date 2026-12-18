"""Fee setting and collection (/api/fee/*).

Chandrakala's Fee screen had no backend, so this is new: the office sets fee heads per standard (and
optionally per batch, or only for hostel residents), records payments, and a student sees what they owe.
A student's fee is every head of their standard that is for everyone or for their batch.
"""

import secrets
from datetime import date
from decimal import Decimal, InvalidOperation

from django.db import IntegrityError, transaction
from django.db.models import Q, Sum
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import Batch, SchoolClass, StudentProfile
from apps.accounts.models import Role
from apps.common.permissions import roles

from .common import error, text
from .models import FeeHead, FeePayment

FEE_OFFICE = (Role.ADMIN, Role.PRINCIPAL, Role.STAFF)
IsFeeOffice = roles(*FEE_OFFICE)
CanReadFee = roles(*FEE_OFFICE, Role.STUDENT)
STANDARDS = {"11", "12", "LT"}
MODES = ["Cash", "UPI", "Card", "Bank transfer", "Cheque", "DD"]


def _money(value, label):
    try:
        amount = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise ValueError(f"{label} must be an amount in rupees.") from None
    if amount <= 0 or amount > Decimal("10000000"):
        raise ValueError(f"{label} must be more than 0.")
    return amount


def serialize_head(h: FeeHead) -> dict:
    return {
        "id": str(h.id),
        "standard": h.standard,
        "batch_id": str(h.batch_id) if h.batch_id else None,
        "batch_name": h.batch.name if h.batch_id else None,
        "name": h.name,
        "amount": float(h.amount),
        "due_date": h.due_date.isoformat() if h.due_date else None,
        "residents_only": h.residents_only,
    }


def heads_for(sp: StudentProfile):
    batch_id = sp.batch_id or sp.school_class.default_batch_id
    qs = FeeHead.objects.select_related("batch").filter(standard=sp.school_class.standard)
    qs = qs.filter(Q(batch__isnull=True) | Q(batch_id=batch_id))
    if sp.residence_status != "RESIDENT":
        qs = qs.filter(residents_only=False)
    return list(qs)


def serialize_payment(p: FeePayment) -> dict:
    return {
        "id": str(p.id),
        "receipt_number": p.receipt_number,
        "head_id": str(p.head_id) if p.head_id else None,
        "head_name": p.head.name if p.head_id else "Fee",
        "amount": float(p.amount),
        "mode": p.mode,
        "paid_on": p.paid_on.isoformat(),
        "recorded_by_name": p.recorded_by.full_name if p.recorded_by else "",
    }


def summary(sp: StudentProfile) -> dict:
    heads = heads_for(sp)
    payments = list(sp.fee_payments.select_related("head", "recorded_by"))
    paid_by_head = {}
    for p in payments:
        paid_by_head[p.head_id] = paid_by_head.get(p.head_id, Decimal("0")) + p.amount
    total = sum((h.amount for h in heads), Decimal("0"))
    paid = sum((p.amount for p in payments), Decimal("0"))
    rows = []
    for h in heads:
        got = paid_by_head.get(h.id, Decimal("0"))
        rows.append({**serialize_head(h), "paid": float(got), "due": float(max(h.amount - got, Decimal("0")))})
    return {
        "student_id": str(sp.id),
        "name": sp.user.full_name,
        "register_number": sp.register_number or str(sp.roll_number),
        "section_name": sp.school_class.name,
        "residence_status": sp.residence_status,
        "total": float(total),
        "paid": float(paid),
        "due": float(max(total - paid, Decimal("0"))),
        "heads": rows,
        "payments": [serialize_payment(p) for p in payments],
    }


class FeeOptionsView(APIView):
    permission_classes = [IsFeeOffice]

    def get(self, request):
        return Response(
            {
                "standards": [{"id": s, "name": n} for s, n in (("11", "11th Standard"), ("12", "12th Standard"), ("LT", "Long Term (LT)"))],
                "batches": [{"id": str(b.id), "name": b.name} for b in Batch.objects.all()],
                "sections": [
                    {"id": str(sc.id), "name": sc.name, "standard": sc.standard}
                    for sc in SchoolClass.objects.order_by("standard", "code")
                ],
                "modes": MODES,
            }
        )


class FeeHeadListView(APIView):
    permission_classes = [IsFeeOffice]

    def get(self, request):
        return Response({"heads": [serialize_head(h) for h in FeeHead.objects.select_related("batch")]})

    def post(self, request):
        try:
            head = _clean_head(request.data or {}, FeeHead())
        except ValueError as exc:
            return error(str(exc))
        head.save()
        return Response({"head": serialize_head(head)}, status=status.HTTP_201_CREATED)


def _clean_head(data, head):
    standard = str(data.get("standard") or "")
    if standard not in STANDARDS:
        raise ValueError("Choose the standard: 11, 12 or LT.")
    name = text(data, "name", 128)
    if not name:
        raise ValueError("Enter the fee name, for example Tuition fee.")
    amount = _money(data.get("amount"), "Amount")
    batch = None
    if data.get("batch_id"):
        bid = str(data.get("batch_id"))
        batch = Batch.objects.filter(pk=bid).first() if bid.isdigit() else None
        if batch is None:
            raise ValueError("That batch was not found.")
    due = None
    if data.get("due_date"):
        try:
            due = date.fromisoformat(str(data["due_date"])[:10])
        except ValueError:
            raise ValueError("Enter the due date as a date.") from None
    head.standard, head.name, head.amount, head.batch, head.due_date = standard, name, amount, batch, due
    head.residents_only = bool(data.get("residents_only"))
    return head


class FeeHeadDetailView(APIView):
    permission_classes = [IsFeeOffice]

    def put(self, request, pk):
        head = FeeHead.objects.filter(pk=pk).first()
        if head is None:
            return error("Fee not found.", status.HTTP_404_NOT_FOUND)
        try:
            _clean_head(request.data or {}, head)
        except ValueError as exc:
            return error(str(exc))
        head.save()
        return Response({"head": serialize_head(head)})

    def delete(self, request, pk):
        head = FeeHead.objects.filter(pk=pk).first()
        if head is None:
            return error("Fee not found.", status.HTTP_404_NOT_FOUND)
        if head.payments.exists():
            return error("Payments were recorded against this fee, so it cannot be deleted.", status.HTTP_409_CONFLICT)
        head.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class FeeStudentListView(APIView):
    """Students of one section with what each has paid and still owes."""

    permission_classes = [IsFeeOffice]

    def get(self, request):
        sid = str(request.query_params.get("section_id") or "")
        if not sid.isdigit():
            return error("Choose a section.")
        students = StudentProfile.objects.select_related("user", "school_class").filter(school_class_id=sid, user__is_active=True)
        rows = []
        for sp in students.order_by("roll_number"):
            s = summary(sp)
            rows.append({k: s[k] for k in ("student_id", "name", "register_number", "total", "paid", "due")})
        return Response({"students": rows})


class FeeSummaryView(APIView):
    """GET /fee/me for a student; GET /fee/students/<id> for the office."""

    permission_classes = [CanReadFee]

    def get(self, request, pk=None):
        user = request.user
        if pk is None:
            sp = StudentProfile.objects.select_related("user", "school_class").filter(user=user).first()
            if sp is None:
                return error("No student record is linked to this login.", status.HTTP_404_NOT_FOUND)
        else:
            if user.role not in FEE_OFFICE:
                return error("Your role cannot see other students' fees.", status.HTTP_403_FORBIDDEN)
            sp = StudentProfile.objects.select_related("user", "school_class").filter(pk=pk).first()
            if sp is None:
                return error("Student not found.", status.HTTP_404_NOT_FOUND)
        return Response({"summary": summary(sp)})


def _receipt_number():
    return f"RC-{date.today():%Y%m%d}-{secrets.token_hex(3).upper()}"


class FeePaymentListView(APIView):
    permission_classes = [IsFeeOffice]

    def post(self, request):
        data = request.data or {}
        sid = str(data.get("student_id") or "")
        sp = StudentProfile.objects.select_related("user", "school_class").filter(pk=sid).first() if sid.isdigit() else None
        if sp is None:
            return error("Choose a student.")
        try:
            amount = _money(data.get("amount"), "Amount")
        except ValueError as exc:
            return error(str(exc))
        head = None
        if data.get("head_id"):
            hid = str(data.get("head_id"))
            head = next((h for h in heads_for(sp) if str(h.id) == hid), None)
            if head is None:
                return error("That fee does not apply to this student.")
        mode = data.get("mode") if data.get("mode") in MODES else "Cash"
        try:
            paid_on = date.fromisoformat(str(data.get("paid_on"))[:10]) if data.get("paid_on") else date.today()
        except ValueError:
            return error("Enter the payment date as a date.")
        for _ in range(5):
            try:
                with transaction.atomic():
                    p = FeePayment.objects.create(
                        student=sp, head=head, amount=amount, mode=mode, paid_on=paid_on,
                        receipt_number=_receipt_number(), recorded_by=request.user,
                    )
                break
            except IntegrityError:
                continue
        else:
            return error("Could not make a receipt number. Try again.", status.HTTP_409_CONFLICT)
        return Response({"payment": serialize_payment(p), "summary": summary(sp)}, status=status.HTTP_201_CREATED)


__all__ = ["Sum"]
