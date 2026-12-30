const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

class Element {
    constructor(value = '') {
        this.value = value;
        this.dataset = {};
        this.listeners = new Map();
        this.children = [];
        this.disabled = false;
        this.selectedOptions = [];
    }
    addEventListener(type, handler) {
        const handlers = this.listeners.get(type) || [];
        handlers.push(handler);
        this.listeners.set(type, handlers);
    }
    async dispatch(type, detail = {}) {
        for (const handler of this.listeners.get(type) || []) await handler({ detail });
    }
    replaceChildren(...children) { this.children = [...children]; this.selectedOptions = []; }
    append(child) {
        this.children.push(child);
        if (child.value === this.value) this.selectedOptions = [child];
    }
    set value(next) {
        this._value = next;
        this.selectedOptions = this.children?.filter(child => child.value === next) || [];
    }
    get value() { return this._value; }
}

class Option {
    constructor(text, value) { this.textContent = text; this.value = value; this.dataset = {}; }
}

function setup(responseItems = []) {
    const nodes = {
        service_order_id: new Element(),
        'demand-order-search': new Element(),
        inventory_item_id: new Element(),
        'demand-part-search': new Element(),
        service_order_item_id: new Element(),
        'demand-item-select': new Element(),
        requested_quantity: new Element('3'),
    };
    nodes['demand-item-select'].dataset.optionsUrl = '/part-demands/search/order-items';
    nodes['demand-item-select'].dataset.preserveSelection = 'false';
    const labels = {
        '[data-demand-reserved]': new Element('1.000'),
        '[data-demand-missing]': new Element('2.000'),
        '[data-demand-stock]': new Element('7.000'),
        '[data-demand-available]': new Element('4.000'),
    };
    labels['[data-demand-reserved]'].dataset.value = '1';
    labels['[data-demand-reserved]'].dataset.used = '0';
    labels['[data-demand-reserved]'].dataset.ambiguous = 'false';
    const urls = [];
    vm.runInNewContext(
        fs.readFileSync(path.join(__dirname, '../../app/static/js/part-demand-form.js'), 'utf8'),
        {
            document: {
                getElementById: id => nodes[id] || null,
                querySelector: selector => labels[selector] || null,
            },
            window: { location: { href: 'http://localhost/part-demands/new' } },
            URL,
            Option,
            fetch: async url => {
                urls.push(String(url));
                return { ok: true, json: async () => ({ items: responseItems }) };
            },
        },
    );
    return { nodes, labels, urls };
}

const position = (id, productId, overrides = {}) => ({
    id, product_id: productId, code: `P${productId}`, name: `Część ${productId}`,
    barcode: '', quantity: '2', reserved_quantity: '1', used_quantity: '0',
    current_stock: '7', available_quantity: '4', availability_ambiguous: false,
    display: `P${productId} | Część ${productId}`, ...overrides,
});

test('zmiana zlecenia czyści stare ID, a jedyna pozycja automatycznie ustawia część i metryki', async () => {
    const { nodes: n, labels, urls } = setup([position(42, 12)]);
    n['demand-order-search'].value = 'stare zlecenie';
    n.service_order_id.value = '7';
    n.inventory_item_id.value = '10';
    n.service_order_item_id.value = '20';
    await n['demand-order-search'].dispatch('live-search:select', { id: 8, display: 'SO-008' });
    assert.equal(n.service_order_id.value, '8');
    assert.equal(n['demand-order-search'].value, 'SO-008');
    assert.equal(n.inventory_item_id.value, '12');
    assert.equal(n.service_order_item_id.value, '42');
    assert.match(n['demand-part-search'].value, /P12/);
    assert.match(urls[0], /order_id=8/);
    assert.equal(labels['[data-demand-reserved]'].textContent, '1.000');
    assert.equal(labels['[data-demand-stock]'].textContent, '7.000');
    assert.equal(labels['[data-demand-available]'].textContent, '4.000');
    assert.equal(labels['[data-demand-missing]'].textContent, '2.000');
});

test('dropdown zależy od wybranej części, a pozycja aktualizuje rezerwację odrębnie od dostępności', async () => {
    const { nodes: n, labels, urls } = setup([position(42, 12)]);
    n.service_order_id.value = '8';
    n['demand-part-search'].value = 'stara część';
    await n['demand-part-search'].dispatch('live-search:select', {
        id: 12, code: 'P12', name: 'Część 12', reserved_quantity: '1',
        used_quantity: '0', current_stock: '7', available_quantity: '4',
        availability_ambiguous: false,
    });
    assert.match(urls[0], /order_id=8/);
    assert.match(urls[0], /product_id=12/);
    assert.equal(n.service_order_item_id.value, '42');
    assert.equal(labels['[data-demand-reserved]'].textContent, '1.000');
    assert.equal(labels['[data-demand-available]'].textContent, '4.000');
    assert.notEqual(labels['[data-demand-reserved]'].textContent, labels['[data-demand-available]'].textContent);
});

test('przy wielu pozycjach dropdown pozostaje na Wszystkie, a wybór pozycji ustawia hidden ID', async () => {
    const { nodes: n } = setup([position(42, 12), position(43, 13)]);
    n.service_order_id.value = '8';
    await n['demand-order-search'].dispatch('live-search:select', { id: 8, display: 'SO-008' });
    assert.equal(n['demand-item-select'].value, '');
    assert.equal(n.service_order_item_id.value, '');
    const chosen = n['demand-item-select'].children.find(option => option.value === '43');
    n['demand-item-select'].value = '43';
    n['demand-item-select'].selectedOptions = [chosen];
    await n['demand-item-select'].dispatch('change');
    assert.equal(n.service_order_item_id.value, '43');
    assert.equal(n.inventory_item_id.value, '13');
    assert.match(n['demand-part-search'].value, /P13/);
});

test('niejednoznaczna rezerwacja jest oznaczona, a nie liczona jako dostępność', async () => {
    const ambiguous = position(42, 12, {
        reserved_quantity: null, used_quantity: '0', allocation_ambiguous: true,
        availability_ambiguous: true,
        available_quantity: null,
    });
    const { nodes: n, labels } = setup([ambiguous]);
    n.service_order_id.value = '8';
    await n['demand-order-search'].dispatch('live-search:select', { id: 8, display: 'SO-008' });
    assert.equal(labels['[data-demand-reserved]'].textContent, 'Wymaga uzgodnienia');
    assert.equal(labels['[data-demand-available]'].textContent, 'Wymaga uzgodnienia');
});

test('nieznana dostępność nie przesłania znanej rzeczywistej rezerwacji', async () => {
    const option = position(42, 12, { availability_ambiguous: true, available_quantity: null });
    const { nodes: n, labels } = setup([option]);
    n.service_order_id.value = '8';
    await n['demand-order-search'].dispatch('live-search:select', { id: 8, display: 'SO-008' });
    assert.equal(labels['[data-demand-reserved]'].textContent, '1.000');
    assert.equal(labels['[data-demand-available]'].textContent, 'Wymaga uzgodnienia');
});
