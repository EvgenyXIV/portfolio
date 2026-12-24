import gevent.monkey

gevent.monkey.patch_all()  # ⚠️ Должно быть первым! Патчит все стандартные библиотеки.

from decimal import Decimal

from django.contrib.auth.models import User
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APITestCase

from .models import Collect, Payment
from .serializers import PaymentCreateSerializer

# Create your tests here.


class PaymentCreateAPITests(APITestCase):

    # Создание объектов для последующих запросов
    def setUp(self):
        # Пользователи
        self.author = User.objects.create_user(
            username="author",
            password="testpass123",
        )
        self.donor = User.objects.create_user(
            username="donor",
            password="testpass123",
        )
        self.other_donor = User.objects.create_user(
            username="other_donor",
            password="testpass123",
        )

        # Сборы
        self.collect = Collect.objects.create(
            author=self.author,
            title="Тестовый сбор",
            description="Описание тестового сбора",
        )
        self.collect_2 = Collect.objects.create(
            author=self.author,
            title="Второй сбор",
            description="Описание второго сбора",
        )

        # Платёж донора
        self.payment = Payment.objects.create(
            collect=self.collect,
            user=self.donor,
            amount=Decimal("100.00"),
        )

        # Платёж другого донора
        self.other_payment = Payment.objects.create(
            collect=self.collect,
            user=self.other_donor,
            amount=Decimal("50.00"),
        )

        self.client.force_authenticate(user=self.donor)

        self.url = reverse(
            "collect-donate",
            kwargs={"pk": self.collect.pk},
        )
        self.payment_url = reverse(
            "payment-detail",
            kwargs={"pk": self.payment.pk},
        )
        self.other_payment_url = reverse(
            "payment-detail",
            kwargs={"pk": self.other_payment.pk},
        )

        # URL для создания новых оплат через /payments/
        self.payments_url = reverse("payment-list")
        
    # 1. Создание платежей
    def test_create_payment_success(self):
        """PAY-001: Успешное создание платежа."""

        response = self.client.post(
            self.url,
            {
                "amount": "100.00",
                "comment": "Тестовый платёж",
                "is_anonymous": False,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        payment = Payment.objects.get(pk=response.data["id"])
        self.assertEqual(payment.user, self.donor)
        self.assertEqual(payment.amount, Decimal("100.00"))

        self.collect.refresh_from_db()
        self.assertEqual(
            self.collect.collected_amount,
            Decimal("250.00"),
        )

    def test_create_payment_with_zero_amount(self):
        """PAY-002: Нулевая сумма должна отклоняться."""

        response = self.client.post(
            self.url,
            {"amount": "0.00"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_payment_with_negative_amount(self):
        """PAY-003: Отрицательная сумма должна отклоняться."""

        response = self.client.post(
            self.url,
            {"amount": "-10.00"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_payment_without_amount(self):
        """PAY-004: Отсутствующая сумма должна отклоняться."""

        response = self.client.post(
            self.url,
            {"comment": "Платёж без суммы"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_donate_to_another_users_collect(self):
        """PAY-005: Пользователь может пополнить чужой сбор."""

        response = self.client.post(
            self.url,
            {"amount": "50.00"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        payment = Payment.objects.get(pk=response.data["id"])
        self.assertEqual(payment.user, self.donor)
        self.assertEqual(payment.collect, self.collect)

    def test_create_anonymous_payment(self):
        """PAY-006: Создание анонимного платежа."""

        response = self.client.post(
            self.url,
            {
                "amount": "75.00",
                "is_anonymous": True,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        payment = Payment.objects.get(pk=response.data["id"])
        self.assertTrue(payment.is_anonymous)
        self.assertEqual(payment.user, self.donor)

    def test_unauthenticated_user_cannot_donate(self):
        """PAY-007: Неавторизованный пользователь не может создать платёж."""

        self.client.force_authenticate(user=None)

        response = self.client.post(
            self.url,
            {"amount": "100.00"},
            format="json",
        )

        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    # 2. Изменение платежа
    def test_update_payment_amount(self):
        """PAY-008: Изменение суммы платежа пересчитывает сбор."""

        response = self.client.patch(
            self.payment_url,
            {"amount": "150.00"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.collect.refresh_from_db()
        self.assertEqual(
            self.collect.collected_amount,
            Decimal("200.00"),
        )

    def test_update_payment_comment(self):
        """PAY-009: Изменение комментария не меняет сумму сбора."""

        response = self.client.patch(
            self.payment_url,
            {"comment": "Новый комментарий"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.payment.refresh_from_db()
        self.assertEqual(self.payment.comment, "Новый комментарий")

        self.collect.refresh_from_db()
        self.assertEqual(
            self.collect.collected_amount,
            Decimal("150.00"),
        )

    def test_move_payment_to_another_collect(self):
        """PAY-010: Перенос платежа пересчитывает оба сбора."""

        response = self.client.patch(
            self.payment_url,
            {"collect": self.collect_2.pk},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.collect.refresh_from_db()
        self.collect_2.refresh_from_db()

        self.assertEqual(
            self.collect.collected_amount,
            Decimal("50.00"),
        )
        self.assertEqual(
            self.collect_2.collected_amount,
            Decimal("100.00"),
        )

    # 3. Права доступа к платежам. Удаление платежа
    def test_user_cannot_update_other_users_payment(self):
        """PAY-011: Пользователь не может изменить чужой платёж."""
        response = self.client.patch(
            self.other_payment_url,
            {"amount": "150.00"},
            format="json"
        )

        # 404_NOT_FOUND - чужой платёж не попадает в queryset
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        self.other_payment.refresh_from_db()
        self.collect.refresh_from_db()
        self.assertEqual(self.other_payment.amount, Decimal("50.00"))
        self.assertEqual(
            self.collect.collected_amount,
            Decimal("150.00")
        )

    def test_user_cannot_delete_other_users_payment(self):
        """PAY-012: Пользователь не может удалить чужой платёж."""
        response = self.client.delete(self.other_payment_url)

        # 404_NOT_FOUND - чужой платёж не попадает в queryset
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        self.assertTrue(
            Payment.objects.filter(pk=self.other_payment.pk).exists()
        )

        self.collect.refresh_from_db()
        self.assertEqual(
            self.collect.collected_amount,
            Decimal("150.00")
        )

    def test_user_can_delete_own_payment(self):
        """PAY-013: При удалении своего платежа сумма сбора пересчитывается."""
        response = self.client.delete(self.payment_url)

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        self.assertFalse(
            Payment.objects.filter(pk=self.payment.pk).exists()
        )

        self.collect.refresh_from_db()
        self.assertEqual(
            self.collect.collected_amount,
            Decimal("50.00")
        )

        # Второй платёж должен остаться в базе
        self.assertTrue(
            Payment.objects.filter(pk=self.other_payment.pk).exists()
        )

    def test_delete_last_payment_resets_collect_amount(self):
        """PAY-014: Удаление последнего платежа обнуляет сумму сбора."""

        # Удаляем первый платёж
        response = self.client.delete(self.payment_url)

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        self.collect.refresh_from_db()
        self.assertEqual(
            self.collect.collected_amount,
            Decimal("50.00")
        )

        # Авторизуем второго донора
        self.client.force_authenticate(user=self.other_donor)

        # Удаляем оставшийся платёж
        response = self.client.delete(self.other_payment_url)

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        self.collect.refresh_from_db()
        self.assertEqual(
            self.collect.collected_amount,
            Decimal("0.00")
        )


    def test_create_payment_with_zero_amount_via_payments_endpoint(self):
        """PAY-015: Нулевая сумма отклоняется через /payments/."""
        response = self.client.post(
            self.payments_url,
            {
                "collect": self.collect.pk,
                "amount": "0.00",
            },
            format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_payment_with_negative_amount_via_payments_endpoint(self):
        """PAY-016: Отрицательная сумма отклоняется через /payments/."""
        response = self.client.post(
            self.payments_url,
            {
                "collect": self.collect.pk,
                "amount": "-10.00",
            },
            format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)