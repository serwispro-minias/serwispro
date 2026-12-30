const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

class FakeElement {
    constructor(tagName = 'div') {
        this.tagName = tagName.toUpperCase();
        this.children = [];
        this.parentNode = null;
        this.dataset = {};
        this.listeners = new Map();
        this.attributes = {};
        this.classNames = new Set();
        this.classList = {
            add: (...names) => names.forEach(name => this.classNames.add(name)),
            remove: (...names) => names.forEach(name => this.classNames.delete(name)),
            toggle: (name, force) => {
                const enabled = force === undefined ? !this.classNames.has(name) : force;
                if (enabled) this.classNames.add(name);
                else this.classNames.delete(name);
                return enabled;
            },
            contains: name => this.classNames.has(name),
        };
        this.textContent = '';
        this.value = '';
        this.isConnected = false;
    }
    appendChild(child) {
        child.parentNode = this;
        this.children.push(child);
        child.updateConnected(this.isConnected);
        return child;
    }
    updateConnected(connected) {
        this.isConnected = connected;
        this.children.forEach(child => child.updateConnected(connected));
    }
    addEventListener(type, handler) {
        const handlers = this.listeners.get(type) || [];
        handlers.push(handler);
        this.listeners.set(type, handlers);
    }
    async dispatch(type, detail = {}) {
        const event = { detail, defaultPrevented: false, preventDefault() { this.defaultPrevented = true; } };
        for (const handler of this.listeners.get(type) || []) await handler(event);
        return event;
    }
    setAttribute(name, value) { this.attributes[name] = String(value); }
    focus() { this.focused = true; }
    remove() {
        if (!this.parentNode) return;
        this.parentNode.children = this.parentNode.children.filter(child => child !== this);
        this.parentNode = null;
        this.updateConnected(false);
    }
    descendants() { return this.children.flatMap(child => [child, ...child.descendants()]); }
    matches(selector) {
        if (selector === 'tr') return this.tagName === 'TR';
        if (selector === '[data-field]') return Boolean(this.dataset.field);
        const field = selector.match(/^\[data-field="([^"]+)"\]$/);
        if (field) return this.dataset.field === field[1];
        const metric = selector.match(/^\[data-metric="([^"]+)"\]$/);
        if (metric) return this.dataset.metric === metric[1];
        const product = selector.match(/^tr\[data-product-id="([^"]+)"\]$/);
        if (product) return this.tagName === 'TR' && this.dataset.productId === product[1];
        return false;
    }
    querySelectorAll(selector) { return this.descendants().filter(item => item.matches(selector)); }
    querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
}

const defaultSuggestion = {
    current_stock: '10', reserved_quantity: '16', unreserved_demand_quantity: '0',
    pending_purchase_quantity: '4', suggested_quantity: '2', ambiguous: false, message: null,
};

function setup(suggestion = defaultSuggestion) {
    const selector = new FakeElement();
    const search = new FakeElement('input');
    const tbody = new FakeElement('tbody');
    const empty = new FakeElement();
    const form = new FakeElement('form');
    const addButton = new FakeElement('button');
    form.dataset.suggestionUrl = '/purchase-orders/catalog-suggestion';
    const nodes = {
        'product-selector': selector,
        'product-search': search,
        'empty-items': empty,
        'purchase-order-form': form,
        'add-product': addButton,
    };
    let resolveFetch;
    const fetchResponse = new Promise(resolve => {
        resolveFetch = () => resolve({ ok: true, json: async () => suggestion });
    });
    let fetchedUrl;
    vm.runInNewContext(
        fs.readFileSync(path.join(__dirname, '../../app/static/js/purchase-order-catalog-form.js'), 'utf8'),
        {
            document: {
                getElementById: id => nodes[id] || null,
                querySelector: query => query === '#order-items tbody' ? tbody : null,
                createElement: tag => new FakeElement(tag),
            },
            window: { location: { href: 'http://localhost/purchase-orders/new/catalog' } },
            URL,
            fetch: url => { fetchedUrl = String(url); return fetchResponse; },
        },
    );
    tbody.updateConnected(true);
    return { selector, search, tbody, empty, form, addButton, resolveFetch, get fetchedUrl() { return fetchedUrl; } };
}

const product = { id: 8, code: 'P-8', name: 'Łożysko', current_stock: 10, purchase_price_net: '5.00' };
const flushAsync = () => new Promise(resolve => setImmediate(resolve));

test('wybranie produktu pokazuje metryki, a ręczna zmiana ilości nie jest nadpisywana', async () => {
    const ui = setup();
    const { search, tbody, resolveFetch } = ui;
    await search.dispatch('live-search:select', product);
    const row = tbody.children[0];
    const quantity = row.querySelector('[data-field="quantity_ordered"]');
    quantity.value = '7';
    await quantity.dispatch('input');
    resolveFetch();
    await flushAsync();

    assert.match(ui.fetchedUrl, /part_id=8/);
    assert.equal(row.querySelector('[data-metric="physical"]').textContent, '10');
    assert.equal(row.querySelector('[data-metric="reserved"]').textContent, '16');
    assert.equal(row.querySelector('[data-metric="incoming"]').textContent, '4');
    assert.equal(row.querySelector('[data-metric="suggested"]').textContent, '2');
    assert.equal(quantity.value, '7');
});

test('bez ręcznej zmiany sugestia staje się edytowalną wartością domyślną', async () => {
    const { search, tbody, resolveFetch } = setup();
    await search.dispatch('live-search:select', product);
    const quantity = tbody.children[0].querySelector('[data-field="quantity_ordered"]');
    resolveFetch();
    await flushAsync();
    assert.equal(quantity.value, '2');
    assert.equal(quantity.disabled, undefined);
});

test('produkt z sugestią zero można pominąć zamiast wysyłać jako pozycję zamówienia', async () => {
    const suggestion = { ...defaultSuggestion, suggested_quantity: '0' };
    const { search, tbody, form, resolveFetch } = setup(suggestion);
    await search.dispatch('live-search:select', product);
    const row = tbody.children[0];
    resolveFetch();
    await flushAsync();
    assert.equal(row.querySelector('[data-field="quantity_ordered"]').value, '0');

    const event = await form.dispatch('submit');
    assert.equal(tbody.children.length, 0);
    assert.equal(event.defaultPrevented, true);
});

test('niejednoznaczna alokacja pokazuje uzgodnienie i nie wypełnia ilości', async () => {
    const suggestion = {
        ...defaultSuggestion, reserved_quantity: null,
        suggested_quantity: null, ambiguous: true, reservation_ambiguous: true,
        message: 'Wymaga uzgodnienia'
    };
    const { search, tbody, resolveFetch } = setup(suggestion);
    await search.dispatch('live-search:select', product);
    const row = tbody.children[0];
    resolveFetch();
    await flushAsync();
    assert.equal(row.querySelector('[data-metric="physical"]').textContent, '10');
    assert.equal(row.querySelector('[data-metric="reserved"]').textContent, 'Wymaga uzgodnienia');
    assert.equal(row.querySelector('[data-metric="suggested"]').textContent, 'Wymaga uzgodnienia');
    assert.equal(row.querySelector('[data-field="quantity_ordered"]').value, '');
});
