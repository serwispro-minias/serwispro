(() => {
    const orderId = document.getElementById('service_order_id');
    const orderSearch = document.getElementById('demand-order-search');
    const partId = document.getElementById('inventory_item_id');
    const partSearch = document.getElementById('demand-part-search');
    const itemId = document.getElementById('service_order_item_id');
    const itemSelect = document.getElementById('demand-item-select');
    const requested = document.getElementById('requested_quantity');
    const reservedText = document.querySelector('[data-demand-reserved]');
    const missingText = document.querySelector('[data-demand-missing]');
    const stockText = document.querySelector('[data-demand-stock]');
    const availableText = document.querySelector('[data-demand-available]');
    if (!orderId || !orderSearch || !partId || !partSearch || !itemId || !itemSelect) return;

    let confirmedReserved = Number(reservedText?.dataset.value || 0);
    let confirmedUsed = Number(reservedText?.dataset.used || 0);
    let allocationAmbiguous = reservedText?.dataset.ambiguous === 'true';

    const updateMissing = () => {
        if (!missingText) return;
        if (allocationAmbiguous) {
            missingText.textContent = 'Wymaga uzgodnienia';
            return;
        }
        const quantity = Number(requested?.value || 0);
        missingText.textContent = Math.max(0, quantity - confirmedReserved - confirmedUsed).toFixed(3);
    };
    const setPlaceholder = text => {
        itemSelect.replaceChildren();
        itemSelect.append(new Option(text, ''));
    };
    const clearItem = () => { itemId.value = ''; itemSelect.value = ''; };
    const clearPart = () => { partId.value = ''; partSearch.value = ''; clearItem(); };

    const updateStockInfo = item => {
        allocationAmbiguous = Boolean(item?.allocation_ambiguous);
        const availabilityAmbiguous = Boolean(item?.availability_ambiguous);
        confirmedReserved = allocationAmbiguous ? 0 : Number(item?.reserved_quantity || 0);
        confirmedUsed = Number(item?.used_quantity || 0);
        if (reservedText) {
            reservedText.dataset.value = allocationAmbiguous ? '' : String(confirmedReserved);
            reservedText.dataset.used = String(confirmedUsed);
            reservedText.dataset.ambiguous = String(allocationAmbiguous);
            reservedText.textContent = allocationAmbiguous ? 'Wymaga uzgodnienia' : confirmedReserved.toFixed(3);
        }
        if (stockText) stockText.textContent = item?.current_stock == null ? '—' : Number(item.current_stock).toFixed(3);
        if (availableText) availableText.textContent = availabilityAmbiguous ? 'Wymaga uzgodnienia'
            : (item?.available_quantity == null ? '—' : Number(item.available_quantity).toFixed(3));
        updateMissing();
    };

    const applyPosition = option => {
        if (!option?.value) {
            itemId.value = '';
            return;
        }
        itemId.value = option.value;
        partId.value = option.dataset.productId || '';
        partSearch.value = `${option.dataset.code || ''} | ${option.dataset.name || ''}`
            + (option.dataset.barcode ? ` | EAN ${option.dataset.barcode}` : '');
        updateStockInfo({
            reserved_quantity: option.dataset.reserved,
            used_quantity: option.dataset.used,
            current_stock: option.dataset.stock,
            available_quantity: option.dataset.available,
            allocation_ambiguous: option.dataset.allocationAmbiguous === 'true',
            availability_ambiguous: option.dataset.availabilityAmbiguous === 'true',
        });
    };

    const loadPositions = async () => {
        if (!orderId.value || itemSelect.disabled) return;
        const url = new URL(itemSelect.dataset.optionsUrl, window.location.href);
        url.searchParams.set('order_id', orderId.value);
        if (partId.value) url.searchParams.set('product_id', partId.value);
        try {
            const response = await fetch(url, { headers: { 'X-Requested-With': 'XMLHttpRequest' } });
            if (!response.ok) throw new Error(`Position lookup failed (${response.status})`);
            const options = (await response.json()).items || [];
            itemSelect.replaceChildren();
            const first = new Option(options.length > 1 ? 'Wszystkie'
                : (options.length === 0 ? 'Brak pozycji dla wybranej części' : 'Wybierz pozycję'), '');
            itemSelect.append(first);
            options.forEach(item => {
                const option = new Option(item.display, String(item.id));
                option.dataset.productId = String(item.product_id);
                option.dataset.code = item.code || '';
                option.dataset.name = item.name || '';
                option.dataset.barcode = item.barcode || '';
                option.dataset.reserved = item.reserved_quantity ?? '';
                option.dataset.used = item.used_quantity ?? '';
                option.dataset.stock = item.current_stock ?? '';
                option.dataset.available = item.available_quantity ?? '';
                option.dataset.allocationAmbiguous = String(Boolean(item.allocation_ambiguous));
                option.dataset.availabilityAmbiguous = String(Boolean(item.availability_ambiguous));
                itemSelect.append(option);
            });
            if (options.length === 1) {
                itemSelect.value = String(options[0].id);
                applyPosition(itemSelect.selectedOptions[0]);
            } else {
                itemSelect.value = '';
                itemId.value = '';
            }
        } catch {
            setPlaceholder('Nie udało się pobrać pozycji');
            itemId.value = '';
        }
    };

    orderSearch.addEventListener('input', () => {
        orderId.value = '';
        clearPart();
        updateStockInfo(null);
        setPlaceholder('Najpierw wybierz zlecenie');
    });
    orderSearch.addEventListener('live-search:select', async event => {
        orderId.value = String(event.detail.id);
        orderSearch.value = event.detail.display || event.detail.code;
        clearPart();
        updateStockInfo(null);
        await loadPositions();
    });
    partSearch.addEventListener('input', () => {
        partId.value = '';
        clearItem();
        updateStockInfo(null);
        loadPositions();
    });
    partSearch.addEventListener('live-search:select', async event => {
        partId.value = String(event.detail.id);
        partSearch.value = `${event.detail.code} | ${event.detail.name}`
            + (event.detail.barcode ? ` | EAN ${event.detail.barcode}` : '');
        updateStockInfo(event.detail);
        await loadPositions();
    });
    itemSelect.addEventListener('change', () => applyPosition(itemSelect.selectedOptions[0]));
    requested?.addEventListener('input', updateMissing);
    if (itemSelect.dataset.preserveSelection !== 'true' && orderId.value && !itemId.value) loadPositions();
    updateMissing();
})();