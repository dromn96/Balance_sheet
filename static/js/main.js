document.addEventListener('DOMContentLoaded', () => {
  const saveButton = document.querySelector('#save-category-plans');
  const csrfToken = document.querySelector('#csrf-token input')?.value || '';

  function updateSaveButton() {
    saveButton.classList.toggle(
      'd-none',
      !document.querySelector('.planned-average-input.is-dirty')
    );
  }

  function updatePlannedTotal(table) {
    const rows = Array.from(table.querySelectorAll('.gridjs-tbody tr'));
    const totalCell = rows[rows.length - 1]?.querySelector('td:nth-child(2)');
    if (!totalCell) {
      return;
    }

    const totalCents = rows.slice(0, -1).reduce((sum, row) => {
      const text = row.querySelector('td:nth-child(2)')?.textContent || '';
      const value = Number(
        text.replace(/[₽\s\u00a0\u202f]/g, '').replace(',', '.')
      );
      return Number.isFinite(value) ? sum + Math.round(value * 100) : sum;
    }, 0);

    totalCell.textContent = `${(totalCents / 100).toLocaleString('ru-RU', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })}\u00a0₽`;
  }

  document.addEventListener('input', event => {
    const input = event.target.closest('.planned-average-input');
    if (!input) {
      return;
    }

    input.classList.toggle(
      'is-dirty',
      input.value !== input.dataset.originalValue
    );
    updateSaveButton();
  });

  saveButton.addEventListener('click', async () => {
    const changedCells = Array.from(
      document.querySelectorAll('.planned-average-input.is-dirty')
    );
    if (!changedCells.length) {
      updateSaveButton();
      return;
    }

    const invalidInput = changedCells
      .find(input => !input.checkValidity());
    if (invalidInput) {
      invalidInput.reportValidity();
      return;
    }

    const payload = {
      expenses: [],
      incomes: [],
    };
    changedCells.forEach(cell => {
      payload[cell.dataset.categoryType].push({
        id: Number(cell.dataset.categoryId),
        value: cell.value,
      });
    });

    if (!csrfToken) {
      window.alert('Не удалось получить CSRF-токен. Обновите страницу и попробуйте снова.');
      return;
    }

    saveButton.disabled = true;
    try {
      const response = await fetch('/save-category-plans/', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': csrfToken,
        },
        body: JSON.stringify(payload),
      });
      const result = await response.json();
      if (!response.ok) {
        throw new Error(result.error || 'Не удалось сохранить плановые суммы.');
      }

      const affectedTables = new Set(
        changedCells
          .map(cell => cell.closest('.gridjs-summary-table'))
          .filter(Boolean)
      );
      changedCells.forEach(cell => {
        const value = cell.value;
        const tableCell = cell.closest('td');
        tableCell.textContent = value
          ? `${Number(value).toLocaleString('ru-RU', {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
          })}\u00a0₽`
          : '';
      });
      affectedTables.forEach(updatePlannedTotal);
      updateSaveButton();
    } catch (error) {
      window.alert(error.message);
    } finally {
      saveButton.disabled = false;
    }
  });
});
