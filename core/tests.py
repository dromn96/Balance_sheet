import json
from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from core.models import (
    CategoryExpenses,
    CategoryIncome,
    Expenses,
    HugeIncomeSettings,
    HugeExpensesSettings,
    Income,
    Months,
    Profile,
)
from core.services.zen_csv_import import parse_zen_csv


class ZenCsvImportTests(SimpleTestCase):
    def test_parses_metadata_decimal_amounts_and_both_transaction_types(self):
        content = (
            'zm_dump_2011,1793789242,,,"4,0",\n'
            '\n'
            'date,categoryName,payee,comment,outcomeAccountName,outcome,'
            'outcomeCurrencyShortTitle,incomeAccountName,income,'
            'incomeCurrencyShortTitle,createdDate,changedDate\n'
            '2026-10-01,Продукты,Магнит,Покупка,Alpha Pay,"448,00",RUB,,,,,\n'
            '2026-10-02,Кэшбэк,,Возврат,,,,Alpha Pay,"864,61",RUB,,\n'
        ).encode('utf-8')
        uploaded_file = SimpleUploadedFile('transactions.csv', content)

        records = parse_zen_csv(uploaded_file)

        self.assertEqual(len(records), 2)
        self.assertEqual(records[0], {
            'kind': 'expense',
            'date': '2026-10-01',
            'amount': '448.00',
            'category': 'Продукты',
            'description': 'Покупка',
            'payee': 'Магнит',
            'account_name': 'Alpha Pay',
            'currency': 'RUB',
        })
        self.assertEqual(records[1], {
            'kind': 'income',
            'date': '2026-10-02',
            'amount': '864.61',
            'category': 'Кэшбэк',
            'description': 'Возврат',
            'payee': '',
            'account_name': 'Alpha Pay',
            'currency': 'RUB',
        })

    def test_rejects_rows_with_both_income_and_expense(self):
        content = (
            'date,categoryName,payee,comment,outcomeAccountName,outcome,'
            'outcomeCurrencyShortTitle,incomeAccountName,income,'
            'incomeCurrencyShortTitle\n'
            '2026-10-01,,,,Alpha Pay,"10,00",RUB,Alpha Pay,"10,00",RUB\n'
        ).encode('utf-8')
        uploaded_file = SimpleUploadedFile('transactions.csv', content)

        with self.assertRaisesRegex(ValueError, 'одновременно указаны расход и доход'):
            parse_zen_csv(uploaded_file)


class CategoryPlanTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            username='plan-editor',
            password='test-password',
        )
        self.profile = Profile.objects.create(user=self.user)
        self.expense_category = CategoryExpenses.objects.create(
            category_name='Продукты',
            category_place_on_the_list=1,
        )
        self.income_category = CategoryIncome.objects.create(
            category_name='Зарплата',
            category_place_on_the_list=1,
        )
        self.client.force_login(self.user)
        self.url = reverse('save_category_plans')

    def test_saves_expense_and_income_plans(self):
        response = self.client.post(
            self.url,
            data=json.dumps({
                'expenses': [{'id': self.expense_category.pk, 'value': '12500.50'}],
                'incomes': [{'id': self.income_category.pk, 'value': '85000'}],
            }),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.expense_category.refresh_from_db()
        self.income_category.refresh_from_db()
        self.assertEqual(str(self.expense_category.planned_average), '12500.50')
        self.assertEqual(str(self.income_category.planned_average), '85000.00')

    def test_rejects_invalid_plan_without_saving_any_categories(self):
        response = self.client.post(
            self.url,
            data=json.dumps({
                'expenses': [{'id': self.expense_category.pk, 'value': '12500.50'}],
                'incomes': [{'id': self.income_category.pk, 'value': 'not-a-number'}],
            }),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.expense_category.refresh_from_db()
        self.assertIsNone(self.expense_category.planned_average)

    def test_main_displays_saved_plans_for_both_category_types(self):
        self.expense_category.planned_average = '12500.50'
        self.expense_category.save()
        self.income_category.planned_average = '85000.00'
        self.income_category.save()

        response = self.client.get('/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Среднее план')
        self.assertContains(response, 'data-value="12500.50"')
        self.assertContains(response, 'data-value="85000.00"')
        self.assertContains(response, 'id="csrf-token"')
        self.assertContains(response, 'name="csrfmiddlewaretoken"')

    def test_summary_fact_average_totals_sum_category_averages(self):
        second_expense_category = CategoryExpenses.objects.create(
            category_name='Транспорт',
            category_place_on_the_list=2,
        )
        second_income_category = CategoryIncome.objects.create(
            category_name='Премия',
            category_place_on_the_list=2,
        )
        january = Months.objects.create(month_name='Январь', month_number=1)
        transaction_date = date(date.today().year, 1, 1)

        Expenses.objects.create(
            profile=self.profile,
            category_name=self.expense_category,
            month_name=january,
            date_created=transaction_date,
            cash_expenses=30,
        )
        Expenses.objects.create(
            profile=self.profile,
            category_name=second_expense_category,
            month_name=january,
            date_created=transaction_date,
            cash_expenses=60,
        )
        Income.objects.create(
            profile=self.profile,
            category_name=self.income_category,
            month_name=january,
            date_created=transaction_date,
            amount=100,
        )
        Income.objects.create(
            profile=self.profile,
            category_name=second_income_category,
            month_name=january,
            date_created=transaction_date,
            amount=300,
        )

        response = self.client.get('/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['sum_average_expenses'], Decimal('90'))
        self.assertEqual(response.context['sum_average_incomes'], Decimal('400'))

    def test_summary_planned_totals_sum_category_plans(self):
        second_expense_category = CategoryExpenses.objects.create(
            category_name='Транспорт',
            category_place_on_the_list=2,
            planned_average=Decimal('5.75'),
        )
        second_income_category = CategoryIncome.objects.create(
            category_name='Премия',
            category_place_on_the_list=2,
            planned_average=Decimal('250.00'),
        )
        self.expense_category.planned_average = Decimal('10.25')
        self.expense_category.save()
        self.income_category.planned_average = Decimal('1000.00')
        self.income_category.save()

        response = self.client.get('/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['sum_planned_expenses'], Decimal('16.00'))
        self.assertEqual(response.context['sum_planned_incomes'], Decimal('1250.00'))


class TransactionFilterTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        user = user_model.objects.create_user(
            username='transaction-filter',
            password='test-password',
        )
        self.profile = Profile.objects.create(user=user)
        self.client.force_login(user)

        self.current_year = date.today().year
        self.expense_category = CategoryExpenses.objects.create(
            category_name='Продукты',
            category_place_on_the_list=17,
        )
        other_expense_category = CategoryExpenses.objects.create(
            category_name='Транспорт',
            category_place_on_the_list=18,
        )
        self.income_category = CategoryIncome.objects.create(
            category_name='Зарплата',
            category_place_on_the_list=27,
        )
        other_income_category = CategoryIncome.objects.create(
            category_name='Премия',
            category_place_on_the_list=28,
        )
        self.august = Months.objects.create(month_name='Август', month_number=8)
        september = Months.objects.create(month_name='Сентябрь', month_number=9)

        self.current_expense = Expenses.objects.create(
            profile=self.profile,
            category_name=self.expense_category,
            month_name=self.august,
            date_created=date(self.current_year, 8, 1),
            cash_expenses=100,
        )
        Expenses.objects.create(
            profile=self.profile,
            category_name=other_expense_category,
            month_name=september,
            date_created=date(self.current_year, 9, 1),
            cash_expenses=200,
        )
        self.previous_expense = Expenses.objects.create(
            profile=self.profile,
            category_name=self.expense_category,
            month_name=self.august,
            date_created=date(self.current_year - 1, 8, 1),
            cash_expenses=300,
        )

        self.current_income = Income.objects.create(
            profile=self.profile,
            category_name=self.income_category,
            month_name=self.august,
            date_created=date(self.current_year, 8, 1),
            amount=1000,
        )
        Income.objects.create(
            profile=self.profile,
            category_name=other_income_category,
            month_name=september,
            date_created=date(self.current_year, 9, 1),
            amount=2000,
        )
        self.previous_income = Income.objects.create(
            profile=self.profile,
            category_name=self.income_category,
            month_name=self.august,
            date_created=date(self.current_year - 2, 8, 1),
            amount=3000,
        )

    def test_expense_and_income_pages_default_to_current_year(self):
        pages = (
            ('/expenses', 'expenses_list', self.current_expense, self.previous_expense),
            ('/incomes', 'income_list', self.current_income, self.previous_income),
        )

        for url, list_key, current_record, older_record in pages:
            with self.subTest(url=url):
                response = self.client.get(url)

                self.assertEqual(response.context['selected_year'], self.current_year)
                self.assertIn(current_record, response.context[list_key])
                self.assertNotIn(older_record, response.context[list_key])
                self.assertContains(
                    response,
                    f'<option value="{self.current_year}" selected>{self.current_year}</option>',
                )

    def test_blank_year_shows_no_transactions_until_a_year_is_selected(self):
        pages = (
            ('/expenses', 'expenses_list'),
            ('/incomes', 'income_list'),
        )

        for url, list_key in pages:
            with self.subTest(url=url):
                response = self.client.get(url, {'year': ''})

                self.assertFalse(response.context[list_key].exists())
                self.assertIsNone(response.context['selected_year'])
                self.assertContains(
                    response,
                    '<option value="" selected>Выберите год</option>',
                )

    def test_category_and_month_filters_are_applied_and_remain_selected(self):
        pages = (
            (
                '/expenses',
                'expenses_list',
                self.expense_category,
                self.current_expense,
            ),
            (
                '/incomes',
                'income_list',
                self.income_category,
                self.current_income,
            ),
        )

        for url, list_key, category, matching_record in pages:
            with self.subTest(url=url):
                response = self.client.get(url, {
                    'category': category.category_place_on_the_list,
                    'month': self.august.month_number,
                    'year': self.current_year,
                })

                self.assertEqual(list(response.context[list_key]), [matching_record])
                self.assertEqual(
                    response.context['selected_category_place'],
                    category.category_place_on_the_list,
                )
                self.assertEqual(
                    response.context['selected_month_number'],
                    self.august.month_number,
                )
                self.assertContains(
                    response,
                    f'<option value="{category.category_place_on_the_list}" selected>{category.category_name}</option>',
                )
                self.assertContains(
                    response,
                    f'<option value="{self.august.month_number}" selected>{self.august.month_name}</option>',
                )

    def test_income_year_options_use_the_user_income_years(self):
        response = self.client.get('/incomes')

        self.assertIn(self.current_year - 2, response.context['year_list'])


class ExpensesCategoryManagementTests(TestCase):
    def setUp(self):
        self.later_category = CategoryExpenses.objects.create(
            category_name='Транспорт',
            category_place_on_the_list=2,
            limit=5000,
        )
        self.first_category = CategoryExpenses.objects.create(
            category_name='Продукты',
            category_place_on_the_list=1,
            limit=10000,
        )

    def test_category_list_is_sorted_as_a_two_column_borderless_list(self):
        response = self.client.get('/expenses/category')

        self.assertEqual(
            list(response.context['expenses_category_list']),
            [self.first_category, self.later_category],
        )
        self.assertContains(response, 'class="table table-borderless table-sm align-middle w-auto mt-2"')
        self.assertEqual(response.content.decode().count('<td'), 4)
        self.assertContains(response, 'Продукты')
        self.assertNotContains(response, 'Лимит расходов по категории')
        self.assertNotContains(response, '10000')
        self.assertContains(response, reverse(
            'edit_expenses_category',
            args=[self.first_category.pk],
        ))
        self.assertContains(response, reverse(
            'delete_expenses_category',
            args=[self.first_category.pk],
        ))
        self.assertNotContains(response, '<thead>')
        self.assertNotContains(response, '<th')

    def test_category_can_be_edited(self):
        response = self.client.post(
            reverse('edit_expenses_category', args=[self.first_category.pk]),
            data={
                'category_name': 'Продукты и товары',
                'category_place_on_the_list': '3',
                'limit': '12500',
                'planned_average': '',
            },
        )

        self.assertRedirects(response, '/expenses/category')
        self.first_category.refresh_from_db()
        self.assertEqual(self.first_category.category_name, 'Продукты и товары')
        self.assertEqual(self.first_category.category_place_on_the_list, 3)
        self.assertEqual(self.first_category.limit, 12500)

    def test_category_can_only_be_deleted_with_post(self):
        url = reverse('delete_expenses_category', args=[self.first_category.pk])

        self.assertEqual(self.client.get(url).status_code, 405)
        response = self.client.post(url)

        self.assertRedirects(response, '/expenses/category')
        self.assertFalse(
            CategoryExpenses.objects.filter(pk=self.first_category.pk).exists()
        )


class IncomeCategoryManagementTests(TestCase):
    def setUp(self):
        self.later_category = CategoryIncome.objects.create(
            category_name='Премия',
            category_place_on_the_list=2,
        )
        self.first_category = CategoryIncome.objects.create(
            category_name='Зарплата',
            category_place_on_the_list=1,
        )

    def test_category_list_matches_expenses_category_layout_and_order(self):
        response = self.client.get('/incomes/category')

        self.assertEqual(
            list(response.context['income_category_list']),
            [self.first_category, self.later_category],
        )
        self.assertContains(response, 'class="table table-borderless table-sm align-middle w-auto mt-2"')
        self.assertEqual(response.content.decode().count('<td'), 4)
        self.assertContains(response, 'Зарплата')
        self.assertContains(response, reverse(
            'edit_income_category',
            args=[self.first_category.pk],
        ))
        self.assertContains(response, reverse(
            'delete_income_category',
            args=[self.first_category.pk],
        ))
        self.assertNotContains(response, '<thead>')
        self.assertNotContains(response, '<th')

    def test_income_category_can_be_edited(self):
        response = self.client.post(
            reverse('edit_income_category', args=[self.first_category.pk]),
            data={
                'category_name': 'Основная зарплата',
                'category_place_on_the_list': '3',
                'planned_average': '',
            },
        )

        self.assertRedirects(response, '/incomes/category')
        self.first_category.refresh_from_db()
        self.assertEqual(self.first_category.category_name, 'Основная зарплата')
        self.assertEqual(self.first_category.category_place_on_the_list, 3)

    def test_income_category_can_only_be_deleted_with_post(self):
        url = reverse('delete_income_category', args=[self.first_category.pk])

        self.assertEqual(self.client.get(url).status_code, 405)
        response = self.client.post(url)

        self.assertRedirects(response, '/incomes/category')
        self.assertFalse(CategoryIncome.objects.filter(pk=self.first_category.pk).exists())


class HugeExpensesSettingsTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        user = user_model.objects.create_user(
            username='huge-expense-settings',
            password='test-password',
        )
        self.profile = Profile.objects.create(user=user)
        self.client.force_login(user)
        self.category = CategoryExpenses.objects.create(
            category_name='Техника',
            category_place_on_the_list=1,
        )
        self.month = Months.objects.create(month_name='Январь', month_number=1)
        current_year = date.today().year
        self.above_threshold = Expenses.objects.create(
            profile=self.profile,
            category_name=self.category,
            month_name=self.month,
            date_created=date(current_year, 1, 1),
            cash_expenses=50000,
        )
        Expenses.objects.create(
            profile=self.profile,
            category_name=self.category,
            month_name=self.month,
            date_created=date(current_year, 1, 2),
            cash_expenses=10000,
        )

    def test_form_creates_category_threshold_and_filters_expenses(self):
        page = self.client.get('/huge_expenses')
        self.assertContains(
            page,
            reverse('huge_expenses_settings'),
        )
        settings_page = self.client.get(reverse('huge_expenses_settings'))
        self.assertContains(settings_page, 'Настроек порогов пока нет.')

        form_page = self.client.get(reverse('add_huge_expenses_setting'))
        self.assertContains(form_page, 'Добавление порога крупного расхода')
        self.assertContains(form_page, 'Порог суммы')
        self.assertContains(form_page, '>Все категории</option>')

        response = self.client.post(reverse('add_huge_expenses_setting'), {
            'category': self.category.pk,
            'amount': 30000,
        })

        self.assertRedirects(response, reverse('huge_expenses_settings'))
        self.assertEqual(
            HugeExpensesSettings.objects.get(category=self.category).amount,
            30000,
        )
        settings_page = self.client.get(reverse('huge_expenses_settings'))
        self.assertContains(settings_page, 'Техника')
        self.assertContains(settings_page, '30000 ₽')

        response = self.client.get('/huge_expenses')
        self.assertEqual(
            list(response.context['huge_expenses_list']),
            [self.above_threshold],
        )

    def test_form_updates_existing_category_threshold_without_duplicates(self):
        HugeExpensesSettings.objects.create(category=self.category, amount=5000)

        response = self.client.post(reverse('add_huge_expenses_setting'), {
            'category': self.category.pk,
            'amount': 40000,
        })

        self.assertRedirects(response, reverse('huge_expenses_settings'))
        self.assertEqual(
            HugeExpensesSettings.objects.filter(category=self.category).count(),
            1,
        )
        self.assertEqual(
            HugeExpensesSettings.objects.get(category=self.category).amount,
            40000,
        )

    def test_expense_threshold_can_be_edited_and_deleted(self):
        setting = HugeExpensesSettings.objects.create(
            category=self.category,
            amount=5000,
        )
        edit_url = reverse('edit_huge_expenses_setting', args=[setting.pk])

        edit_page = self.client.get(edit_url)
        self.assertContains(edit_page, 'Редактирование порога крупного расхода')
        self.assertContains(edit_page, 'value="5000"')

        response = self.client.post(edit_url, {
            'category': self.category.pk,
            'amount': 25000,
        })
        self.assertRedirects(response, reverse('huge_expenses_settings'))
        setting.refresh_from_db()
        self.assertEqual(setting.amount, 25000)

        delete_url = reverse('delete_huge_expenses_setting', args=[setting.pk])
        self.assertEqual(self.client.get(delete_url).status_code, 405)
        response = self.client.post(delete_url)
        self.assertRedirects(response, reverse('huge_expenses_settings'))
        self.assertFalse(HugeExpensesSettings.objects.filter(pk=setting.pk).exists())

    def test_large_expense_table_does_not_have_an_action_column(self):
        HugeExpensesSettings.objects.create(category=self.category, amount=30000)
        page = self.client.get('/huge_expenses')

        self.assertNotContains(page, '<th scope="col">Действие</th>')
        self.assertNotContains(page, 'data-edit-base="/expenses/"')
        self.assertNotContains(page, 'data-delete-base="/expenses/"')

    def test_large_expense_table_includes_currency_column_like_large_incomes(self):
        HugeExpensesSettings.objects.create(category=self.category, amount=30000)
        self.above_threshold.outcome_currency_short_title = 'USD'
        self.above_threshold.save(update_fields=['outcome_currency_short_title'])

        page = self.client.get('/huge_expenses')

        self.assertContains(page, '<th scope="col">Сумма расхода</th>')
        self.assertContains(page, '<th scope="col">Валюта расхода</th>')
        self.assertContains(page, 'USD')

    def test_large_expenses_support_thresholds_for_multiple_categories(self):
        second_category = CategoryExpenses.objects.create(
            category_name='Путешествия',
            category_place_on_the_list=2,
        )
        second_above_threshold = Expenses.objects.create(
            profile=self.profile,
            category_name=second_category,
            month_name=self.month,
            date_created=date.today().replace(day=3),
            cash_expenses=60000,
        )
        Expenses.objects.create(
            profile=self.profile,
            category_name=second_category,
            month_name=self.month,
            date_created=date.today().replace(day=4),
            cash_expenses=10000,
        )
        HugeExpensesSettings.objects.create(category=self.category, amount=30000)
        HugeExpensesSettings.objects.create(category=second_category, amount=50000)

        response = self.client.get('/huge_expenses')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            set(response.context['huge_expenses_list']),
            {self.above_threshold, second_above_threshold},
        )


class HugeIncomeSettingsTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        user = user_model.objects.create_user(
            username='huge-income-settings',
            password='test-password',
        )
        self.profile = Profile.objects.create(user=user)
        self.client.force_login(user)
        self.category = CategoryIncome.objects.create(
            category_name='Премия',
            category_place_on_the_list=1,
        )
        self.month = Months.objects.create(month_name='Январь', month_number=1)
        current_year = date.today().year
        self.above_threshold = Income.objects.create(
            profile=self.profile,
            category_name=self.category,
            month_name=self.month,
            date_created=date(current_year, 1, 1),
            amount=Decimal('50000.00'),
        )
        Income.objects.create(
            profile=self.profile,
            category_name=self.category,
            month_name=self.month,
            date_created=date(current_year, 1, 2),
            amount=Decimal('10000.00'),
        )

    def test_form_creates_income_threshold_and_filters_income_list(self):
        page = self.client.get(reverse('huge_incomes'))
        self.assertContains(page, reverse('huge_income_settings'))
        settings_page = self.client.get(reverse('huge_income_settings'))
        self.assertContains(settings_page, 'Настроек порогов пока нет.')

        form_page = self.client.get(reverse('add_huge_income_setting'))
        self.assertContains(form_page, 'Добавление порога крупного дохода')
        self.assertContains(form_page, 'Порог суммы')
        self.assertContains(form_page, '>Все категории</option>')

        response = self.client.post(reverse('add_huge_income_setting'), {
            'category': self.category.pk,
            'amount': '30000.50',
        })

        self.assertRedirects(response, reverse('huge_income_settings'))
        self.assertEqual(
            HugeIncomeSettings.objects.get(category=self.category).amount,
            Decimal('30000.50'),
        )
        settings_page = self.client.get(reverse('huge_income_settings'))
        self.assertContains(settings_page, 'Премия')
        self.assertContains(settings_page, '30000.50 ₽')

        response = self.client.get(reverse('huge_incomes'))
        self.assertEqual(
            list(response.context['huge_incomes_list']),
            [self.above_threshold],
        )

    def test_form_updates_existing_income_threshold_without_duplicates(self):
        HugeIncomeSettings.objects.create(
            category=self.category,
            amount=Decimal('5000.00'),
        )

        response = self.client.post(reverse('add_huge_income_setting'), {
            'category': self.category.pk,
            'amount': '40000.75',
        })

        self.assertRedirects(response, reverse('huge_income_settings'))
        self.assertEqual(
            HugeIncomeSettings.objects.filter(category=self.category).count(),
            1,
        )
        self.assertEqual(
            HugeIncomeSettings.objects.get(category=self.category).amount,
            Decimal('40000.75'),
        )

    def test_income_threshold_can_be_edited_and_deleted(self):
        setting = HugeIncomeSettings.objects.create(
            category=self.category,
            amount=Decimal('5000.00'),
        )
        edit_url = reverse('edit_huge_income_setting', args=[setting.pk])

        edit_page = self.client.get(edit_url)
        self.assertContains(edit_page, 'Редактирование порога крупного дохода')
        self.assertContains(edit_page, 'value="5000.00"')

        response = self.client.post(edit_url, {
            'category': self.category.pk,
            'amount': '25000.75',
        })
        self.assertRedirects(response, reverse('huge_income_settings'))
        setting.refresh_from_db()
        self.assertEqual(setting.amount, Decimal('25000.75'))

        delete_url = reverse('delete_huge_income_setting', args=[setting.pk])
        self.assertEqual(self.client.get(delete_url).status_code, 405)
        response = self.client.post(delete_url)
        self.assertRedirects(response, reverse('huge_income_settings'))
        self.assertFalse(HugeIncomeSettings.objects.filter(pk=setting.pk).exists())

    def test_large_income_table_does_not_have_an_action_column(self):
        HugeIncomeSettings.objects.create(
            category=self.category,
            amount=Decimal('30000.00'),
        )
        page = self.client.get(reverse('huge_incomes'))

        self.assertNotContains(page, '<th scope="col">Действие</th>')
        self.assertNotContains(page, 'data-edit-base="/incomes/"')
        self.assertNotContains(page, 'data-delete-base="/incomes/"')
