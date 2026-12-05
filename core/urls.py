from django.urls import path
from .views import *

urlpatterns = [
    path('', main),
    path('save-category-plans/', save_category_plans, name='save_category_plans'),
    path('import-data/', import_transactions, name='import_transactions'),
    path('incomes', incomes),
    path('incomes/add', add_incomes),
    path('incomes/category', incomes_category),
    path('incomes/category/add', add_income_category),
    path('incomes/category/<int:category_id>/edit', edit_income_category, name='edit_income_category'),
    path('incomes/category/<int:category_id>/delete', delete_income_category, name='delete_income_category'),
    path('incomes/export', export_incomes_to_excel),
    path('incomes/<int:income_id>/edit', edit_income),
    path('incomes/<int:income_id>/delete', delete_income),
    path('huge_incomes/settings', huge_income_settings, name='huge_income_settings'),
    path('huge_incomes/settings/add', add_huge_income_setting, name='add_huge_income_setting'),
    path('huge_incomes/settings/<int:setting_id>/edit', edit_huge_income_setting, name='edit_huge_income_setting'),
    path('huge_incomes/settings/<int:setting_id>/delete', delete_huge_income_setting, name='delete_huge_income_setting'),
    path('huge_incomes', huge_incomes, name='huge_incomes'),
    path('expenses', expenses),
    path('expenses/add', add_expenses),
    path('expenses/category', expenses_category),
    path('expenses/export', export_expenses_to_excel),
    path('expenses/category/add', add_expenses_category),
    path('expenses/category/<int:category_id>/edit', edit_expenses_category, name='edit_expenses_category'),
    path('expenses/category/<int:category_id>/delete', delete_expenses_category, name='delete_expenses_category'),
    path('expenses/<int:expense_id>/edit', edit_expense),
    path('expenses/<int:expense_id>/delete', delete_expense),
    path('huge_expenses/settings', huge_expenses_settings, name='huge_expenses_settings'),
    path('huge_expenses/settings/add', add_huge_expenses_setting, name='add_huge_expenses_setting'),
    path('huge_expenses/settings/<int:setting_id>/edit', edit_huge_expenses_setting, name='edit_huge_expenses_setting'),
    path('huge_expenses/settings/<int:setting_id>/delete', delete_huge_expenses_setting, name='delete_huge_expenses_setting'),
    path('huge_expenses', huge_expenses),

    # path('expenses/category/delete', delete_expenses_category)
]