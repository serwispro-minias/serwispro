(() => {
    const selector = document.getElementById('product-selector');
    const search = document.getElementById('product-search');
    const tbody = document.querySelector('#order-items tbody');
    const empty = document.getElementById('empty-items');
    const form = document.getElementById('purchase-order-form');
    if (!selector || !search || !tbody || !empty || !form) return;

    const renumber = () => {
        tbody.querySelectorAll('tr').forEach((row, index) => {
            row.querySelectorAll('[data-field]').forEach(input => {
                input.name = `items-${index}-${input.dataset.field}`;
            });
        });
        empty.classList.toggle('d-none', tbody.children.length > 0);
    };

    const addCell = (row, value = '', metric = null) => {
        const cell = document.createElement('td');
        if (metric) cell.dataset.metric = metric;
        cell.textContent = value;
        row.appendChild(cell);
        return cell;
    };

    const addInput = (row, { field, type, value = '', min, step, required = false, label }) => {
        const cell = document.createElement('td');
        const input = document.createElement('input');
        input.className = 'form-control';
        input.type = type;
        input.dataset.field = field;
        input.value = value;
        if (min !== undefined) input.min = String(min);
        if (step !== undefined) input.step = String(step);
        if (required) input.required = true;
        if (label) input.setAttribute('aria-label', label);
        cell.appendChild(input);
        row.appendChild(cell);
        return input;
    };

    const refreshTotals = row => {
        const quantity = Number(row.querySelector('[data-field="quantity_ordered"]').value || 0);
        const price = Number(row.querySelector('[data-field="unit_price_net"]').value || 0);
        row.querySelector('[data-metric="line-total"]').textContent = (quantity * price).toFixed(2);
    };

    const showSuggestion = (row, suggestion) => {
        row.querySelector('[data-metric="physical"]').textContent = suggestion.current_stock ?? '—';
        row.querySelector('[data-metric="reserved"]').textContent = suggestion.reserved_quantity
            ?? (suggestion.reservation_ambiguous ? 'Wymaga uzgodnienia' : '—');
        row.querySelector('[data-metric="demand"]').textContent = suggestion.demand_ambiguous
            ? 'Wymaga uzgodnienia' : (suggestion.unreserved_demand_quantity ?? '—');
        row.querySelector('[data-metric="incoming"]').textContent = suggestion.purchase_ambiguous
            ? 'Wymaga uzgodnienia' : (suggestion.pending_purchase_quantity ?? '—');
        const suggestionCell = row.querySelector('[data-metric="suggested"]');
        suggestionCell.textContent = suggestion.ambiguous
            ? (suggestion.message || 'Wymaga uzgodnienia')
            : (suggestion.suggested_quantity ?? '—');
        if (suggestion.ambiguous) suggestionCell.classList.add('text-danger', 'fw-semibold');

        const quantity = row.querySelector('[data-field="quantity_ordered"]');
        if (!suggestion.ambiguous && !quantity.dataset.userEdited) {
            const amount = Number(suggestion.suggested_quantity);
            quantity.value = Number.isFinite(amount) ? String(amount) : '';
            refreshTotals(row);
        }
    };

    const loadSuggestion = async (row, product) => {
        const quantityCell = row.querySelector('[data-metric="suggested"]');
        quantityCell.textContent = 'Obliczanie…';
        const url = new URL(form.dataset.suggestionUrl, window.location.href);
        url.searchParams.set('part_id', String(product.id));
        try {
            const response = await fetch(url, { headers: { 'X-Requested-With': 'XMLHttpRequest' } });
            if (!response.ok) throw new Error(`Suggestion request failed (${response.status})`);
            const data = await response.json();
            if (row.isConnected) showSuggestion(row, data);
        } catch {
            if (!row.isConnected) return;
            quantityCell.textContent = 'Nie udało się obliczyć';
            quantityCell.classList.add('text-danger');
        }
    };

    const addProduct = product => {
        if (tbody.querySelector(`tr[data-product-id="${product.id}"]`)) return;
        const row = document.createElement('tr');
        row.dataset.productId = String(product.id);
        const productCell = addCell(row, `${product.code} | ${product.name}`);
        productCell.classList.add('text-nowrap');
        addCell(row, String(product.current_stock ?? '—'), 'physical');
        addCell(row, 'Obliczanie…', 'reserved');
        addCell(row, 'Obliczanie…', 'demand');
        addCell(row, 'Obliczanie…', 'incoming');
        const suggestedCell = addCell(row, 'Obliczanie…', 'suggested');
        suggestedCell.classList.add('fw-semibold');
        const quantity = addInput(row, {
            field: 'quantity_ordered', type: 'number', value: '', min: 0, step: 1, required: true,
            label: `Ilość zamawiana: ${product.code}`,
        });
        quantity.addEventListener('input', () => {
            quantity.dataset.userEdited = 'true';
            refreshTotals(row);
        });
        addInput(row, {
            field: 'unit_price_net', type: 'number', value: product.purchase_price_net || '0.00',
            min: 0, step: '0.01', required: true, label: `Cena netto: ${product.code}`,
        }).addEventListener('input', () => refreshTotals(row));
        const total = addCell(row, '0.00', 'line-total');
        total.classList.add('line-total');
        const actions = document.createElement('td');
        const partId = document.createElement('input');
        partId.type = 'hidden';
        partId.dataset.field = 'part_id';
        partId.value = String(product.id);
        actions.appendChild(partId);
        const remove = document.createElement('button');
        remove.className = 'btn btn-sm btn-outline-danger';
        remove.type = 'button';
        remove.textContent = 'Usuń';
        remove.addEventListener('click', () => { row.remove(); renumber(); });
        actions.appendChild(remove);
        row.appendChild(actions);
        tbody.appendChild(row);
        renumber();
        refreshTotals(row);
        loadSuggestion(row, product);
    };

    search.addEventListener('live-search:select', event => {
        addProduct(event.detail);
        selector.classList.add('d-none');
        search.value = '';
    });
    document.getElementById('add-product').addEventListener('click', () => {
        selector.classList.remove('d-none');
        search.focus();
    });
    form.addEventListener('submit', event => {
        tbody.querySelectorAll('tr').forEach(row => {
            const amount = Number(row.querySelector('[data-field="quantity_ordered"]').value || 0);
            if (!Number.isFinite(amount) || amount <= 0) row.remove();
        });
        renumber();
        if (!tbody.children.length) {
            event.preventDefault();
            empty.classList.remove('d-none');
            empty.classList.add('text-danger');
        }
    });
})();
