/**
 * QuoteFlow AI — Workspace State Cache & Calculation Engine
 * --------------------------------------------------------------------------
 * Hydrates directly from the Django + Neon PostgreSQL API via api.js.
 * Contains ZERO demo/seed records. localStorage is used ONLY for the
 * temporary client UI preference `quoteflow_active_quote_id`.
 */
(function (window) {
  'use strict';

  const ACTIVE_QUOTE_KEY = 'quoteflow_active_quote_id';

  const CURRENCIES = {
    USD: { code: 'USD', symbol: '$', label: 'US Dollar ($)' },
    EUR: { code: 'EUR', symbol: '€', label: 'Euro (€)' },
    INR: { code: 'INR', symbol: '₹', label: 'Indian Rupee (₹)' },
    GBP: { code: 'GBP', symbol: '£', label: 'British Pound (£)' }
  };

  const DEFAULT_TEMPLATES = [
    { id: 'classic', name: 'Classic', tagline: 'Timeless black & white business format', description: 'Traditional single-column layout with crisp serif heading, bordered ledger table, and structured signature block.', badge: 'Traditional', hasLogoSlot: true, hasSignatureSlot: true, accent: '#111827', features: ['Monochrome B&W', 'Single Column', 'Print Classic'] },
    { id: 'modern', name: 'Modern', tagline: 'Vibrant indigo-violet header with top-right logo', description: 'Contemporary SaaS proposal aesthetic featuring a bold gradient header bar, top-right logo badge, and clean card strips.', badge: 'Most Popular', hasLogoSlot: true, hasSignatureSlot: true, accent: '#4f46e5', features: ['Gradient Header', 'Logo Top-Right', 'Modern Sans'] },
    { id: 'minimal', name: 'Minimal', tagline: 'Generous whitespace and whisper-thin dividers', description: 'Editorial, ultra-clean aesthetic that keeps the spotlight on scope, pricing clarity, and refined typography.', badge: 'Editorial', hasLogoSlot: true, hasSignatureSlot: true, accent: '#64748b', features: ['Airy Whitespace', 'Thin Rules', 'Elegant'] },
    { id: 'bold', name: 'Bold', tagline: 'High-impact dark hero with prominent grand total', description: 'Executive-ready presentation with deep navy contrast, strong indigo accents, and an unmistakable hero total callout.', badge: 'High Impact', hasLogoSlot: true, hasSignatureSlot: true, accent: '#0f172a', features: ['Strong Contrast', 'Hero Grand Total', 'Executive'] },
    { id: 'corporate', name: 'Corporate', tagline: 'Polished formal layout for established businesses', description: 'Professional monochrome presentation with structured party details, a ledger-style table, and a restrained signature area.', badge: 'Professional', hasLogoSlot: true, hasSignatureSlot: true, accent: '#334155', features: ['Formal Layout', 'Ledger Table', 'Business Ready'] },
    { id: 'creative', name: 'Creative', tagline: 'Energetic presentation for agencies and studios', description: 'Expressive dark-hero proposal with high-contrast totals and vivid accent cards for creative teams and campaigns.', badge: 'Creative', hasLogoSlot: true, hasSignatureSlot: true, accent: '#7c3aed', features: ['Accent Cards', 'Bold Hero', 'Agency Style'] }
  ];

  function escapeHtml(value) {
    if (value === null || value === undefined) return '';
    return String(value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function todayISO() {
    return new Date().toISOString().slice(0, 10);
  }

  function addDaysISO(dateStr, days) {
    const base = dateStr ? new Date(dateStr + 'T00:00:00') : new Date();
    base.setDate(base.getDate() + Number(days || 0));
    return base.toISOString().slice(0, 10);
  }

  function formatDate(dateStr) {
    if (!dateStr) return '—';
    const d = new Date(dateStr + 'T00:00:00');
    if (isNaN(d.getTime())) return dateStr;
    return d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' });
  }

  function formatMoney(amount, currencyCode) {
    const code = CURRENCIES[currencyCode] ? currencyCode : 'USD';
    const num = Number(amount) || 0;
    try {
      return new Intl.NumberFormat(code === 'INR' ? 'en-IN' : 'en-US', {
        style: 'currency',
        currency: code,
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
      }).format(num);
    } catch (_) {
      return CURRENCIES[code].symbol + num.toFixed(2);
    }
  }

  function uid(prefix) {
    return (prefix || 'id') + '_' + Math.random().toString(36).slice(2, 9) + Date.now().toString(36).slice(-4);
  }

  function getInitials(name) {
    if (!name) return 'QF';
    return name.trim().split(/\s+/).slice(0, 2).map(function (p) { return p.charAt(0).toUpperCase(); }).join('');
  }

  function round2(n) {
    return Math.round((Number(n) + Number.EPSILON) * 100) / 100;
  }

  function calcLine(item) {
    const qty = Math.max(0, Number(item.quantity) || 0);
    const unitPrice = Math.max(0, Number(item.unitPrice) || 0);
    const discountPct = Math.min(100, Math.max(0, Number(item.discountPct) || 0));
    const taxPct = Math.min(100, Math.max(0, Number(item.taxPct) || 0));
    const gross = qty * unitPrice;
    const discountAmount = gross * (discountPct / 100);
    const beforeTax = gross - discountAmount;
    const taxAmount = beforeTax * (taxPct / 100);
    return {
      gross: round2(gross),
      discountAmount: round2(discountAmount),
      beforeTax: round2(beforeTax),
      taxAmount: round2(taxAmount),
      total: round2(beforeTax + taxAmount)
    };
  }

  function calcTotals(items) {
    const list = Array.isArray(items) ? items : [];
    let subtotal = 0, discountTotal = 0, taxableTotal = 0, taxTotal = 0;
    list.forEach(function (item) {
      const c = calcLine(item);
      subtotal += c.gross;
      discountTotal += c.discountAmount;
      taxableTotal += c.beforeTax;
      taxTotal += c.taxAmount;
    });
    return {
      subtotal: round2(subtotal),
      discountTotal: round2(discountTotal),
      taxableTotal: round2(taxableTotal),
      taxTotal: round2(taxTotal),
      grandTotal: round2(taxableTotal + taxTotal)
    };
  }

  function readActiveQuotePref() {
    try { return localStorage.getItem(ACTIVE_QUOTE_KEY) || null; } catch (_) { return null; }
  }

  function writeActiveQuotePref(id) {
    try {
      if (id) localStorage.setItem(ACTIVE_QUOTE_KEY, id);
      else localStorage.removeItem(ACTIVE_QUOTE_KEY);
    } catch (_) {}
  }

  const _state = {
    user: null,
    companyProfile: {
      name: '', address: '', email: '', phone: '', taxId: '', website: '',
      defaultCurrency: 'USD', defaultTaxPct: 0, defaultValidityDays: 30,
      defaultPaymentTerms: '', defaultDeliveryTimeline: '', defaultNotes: '', defaultTerms: '',
      userName: '', userRole: 'Workspace Owner', userEmail: '',
      logoDataUrl: '', signatureDataUrl: ''
    },
    settings: {
      numberPrefix: 'QT-' + new Date().getFullYear() + '-',
      nextNumberSeq: 1001,
      autoSaveDrafts: true,
      nextNumber: 'QT-' + new Date().getFullYear() + '-1001'
    },
    clients: [],
    quotations: [],
    termsLibrary: [],
    notifications: [],
    templates: DEFAULT_TEMPLATES,
    aiStatus: { configured: false, provider: 'groq', model: '' },
    activeQuotationId: readActiveQuotePref(),
    hydrated: false
  };

  function emitUpdate(detail) {
    try {
      window.dispatchEvent(new CustomEvent('quotation:updated', { detail: detail || {} }));
    } catch (_) {}
  }

  let _hydratePromise = null;

  function hydrate(force) {
    if (_hydratePromise && !force) return _hydratePromise;
    if (document.body && document.body.getAttribute('data-requires-auth') !== 'true') {
      _hydratePromise = Promise.resolve(_state);
      return _hydratePromise;
    }
    _hydratePromise = (async function () {
      if (!window.QuotationAPI) return _state;
      try {
        const data = await QuotationAPI.getWorkspace();
        if (data) {
          _state.user = data.user || null;
          _state.companyProfile = Object.assign(_state.companyProfile, data.companyProfile || {});
          _state.settings = Object.assign(_state.settings, data.settings || {});
          _state.clients = Array.isArray(data.clients) ? data.clients : [];
          _state.quotations = Array.isArray(data.quotations) ? data.quotations : [];
          _state.termsLibrary = Array.isArray(data.termsLibrary) ? data.termsLibrary : [];
          _state.notifications = Array.isArray(data.notifications) ? data.notifications : [];
          if (Array.isArray(data.templates) && data.templates.length) _state.templates = data.templates;
          if (data.aiStatus) _state.aiStatus = data.aiStatus;
          _state.hydrated = true;

          const params = new URLSearchParams(window.location.search);
          const qParam = params.get('id');
          if (qParam && _state.quotations.some(function (q) { return q.id === qParam || q.number === qParam; })) {
            _state.activeQuotationId = qParam;
            writeActiveQuotePref(qParam);
          } else if (_state.activeQuotationId && !_state.quotations.some(function (q) { return q.id === _state.activeQuotationId; })) {
            _state.activeQuotationId = _state.quotations.length ? _state.quotations[0].id : null;
            writeActiveQuotePref(_state.activeQuotationId);
          } else if (!_state.activeQuotationId && _state.quotations.length) {
            _state.activeQuotationId = _state.quotations[0].id;
            writeActiveQuotePref(_state.activeQuotationId);
          }

          emitUpdate({ type: 'hydrate' });
        }
      } catch (err) {
        if (err && err.status === 401) {
          window.location.replace('/login/');
          return _state;
        }
        console.error('Failed to load workspace from backend:', err);
        if (window.AppUI && window.AppUI.toast) {
          window.AppUI.toast(err.message || 'Could not load data from server.', 'error', 'Database Connection Error');
        }
      }
      return _state;
    })();
    return _hydratePromise;
  }

  const Store = {
    CURRENCIES: CURRENCIES,
    TEMPLATES: DEFAULT_TEMPLATES,
    escapeHtml: escapeHtml,
    todayISO: todayISO,
    addDaysISO: addDaysISO,
    formatDate: formatDate,
    formatMoney: formatMoney,
    getInitials: getInitials,
    uid: uid,
    calcLine: calcLine,
    calcTotals: calcTotals,

    get ready() {
      return hydrate(false);
    },
    hydrate: hydrate,
    reload: function () { return hydrate(true); },

    getState: function () { return _state; },
    getUser: function () { return _state.user; },
    getAiStatus: function () { return _state.aiStatus; },

    getCompanyProfile: function () { return _state.companyProfile; },
    setCompanyProfileCache: function (profile) {
      _state.companyProfile = Object.assign({}, _state.companyProfile, profile || {});
      emitUpdate({ type: 'company' });
    },
    async saveCompanyProfile(profile) {
      const saved = await QuotationAPI.saveCompanyProfile(profile);
      _state.companyProfile = Object.assign({}, _state.companyProfile, saved);
      if (saved.numberPrefix !== undefined) _state.settings.numberPrefix = saved.numberPrefix;
      if (saved.nextNumberSeq !== undefined) _state.settings.nextNumberSeq = saved.nextNumberSeq;
      if (saved.autoSaveDrafts !== undefined) _state.settings.autoSaveDrafts = saved.autoSaveDrafts;
      emitUpdate({ type: 'company' });
      return saved;
    },

    getSettings: function () { return _state.settings; },
    async saveSettings(settings) {
      const saved = await QuotationAPI.saveCompanyProfile(settings);
      _state.settings = Object.assign({}, _state.settings, {
        numberPrefix: saved.numberPrefix,
        nextNumberSeq: saved.nextNumberSeq,
        autoSaveDrafts: saved.autoSaveDrafts
      });
      _state.companyProfile = Object.assign({}, _state.companyProfile, saved);
      emitUpdate({ type: 'settings' });
      return _state.settings;
    },

    getTemplates: function () { return _state.templates; },
    getTemplateById: function (id) {
      return _state.templates.find(function (t) { return t.id === id; }) || _state.templates[1];
    },

    getClients: function () { return _state.clients; },
    async saveClient(client) {
      const saved = client.id
        ? await QuotationAPI.updateClient(client.id, client)
        : await QuotationAPI.createClient(client);
      const idx = _state.clients.findIndex(function (c) { return c.id === saved.id; });
      if (idx >= 0) _state.clients[idx] = saved;
      else _state.clients.unshift(saved);
      emitUpdate({ type: 'clients' });
      return saved;
    },
    async deleteClient(id) {
      await QuotationAPI.deleteClient(id);
      _state.clients = _state.clients.filter(function (c) { return c.id !== id; });
      emitUpdate({ type: 'clients' });
    },

    getTermsLibrary: function () { return _state.termsLibrary; },
    async saveTermSnippet(name, content) {
      const saved = await QuotationAPI.saveTerm({ name: name, content: content });
      _state.termsLibrary.push(saved);
      emitUpdate({ type: 'terms' });
      return saved;
    },
    async deleteTermSnippet(id) {
      await QuotationAPI.deleteTerm(id);
      _state.termsLibrary = _state.termsLibrary.filter(function (t) { return t.id !== id; });
      emitUpdate({ type: 'terms' });
    },

    getQuotations: function () { return _state.quotations; },
    getQuotation: function (id) {
      if (!id) return null;
      return _state.quotations.find(function (q) { return q.id === id || q.number === id; }) || null;
    },

    getActiveQuotationId: function () {
      const params = new URLSearchParams(window.location.search);
      const qParam = params.get('id');
      if (qParam && this.getQuotation(qParam)) {
        _state.activeQuotationId = qParam;
        writeActiveQuotePref(qParam);
        return qParam;
      }
      if (_state.activeQuotationId && this.getQuotation(_state.activeQuotationId)) {
        return _state.activeQuotationId;
      }
      if (_state.quotations.length > 0) {
        _state.activeQuotationId = _state.quotations[0].id;
        writeActiveQuotePref(_state.activeQuotationId);
        return _state.activeQuotationId;
      }
      return null;
    },

    setActiveQuotationId: function (id) {
      _state.activeQuotationId = id;
      writeActiveQuotePref(id);
      emitUpdate({ type: 'active', id: id });
    },

    getActiveQuotation: function () {
      const id = this.getActiveQuotationId();
      return this.getQuotation(id);
    },

    generateNextNumber: function () {
      const prefix = (_state.settings && _state.settings.numberPrefix) || ('QT-' + new Date().getFullYear() + '-');
      let seq = Number(_state.settings && _state.settings.nextNumberSeq) || 1001;
      while (_state.quotations.some(function (q) { return q.number === prefix + seq || q.id === prefix + seq; })) {
        seq++;
      }
      return prefix + seq;
    },

    createBlankQuotation: function (prefillClient) {
      const cp = _state.companyProfile;
      const number = this.generateNextNumber();
      const today = todayISO();
      const validityDays = Number(cp.defaultValidityDays) || 30;
      return {
        id: number,
        number: number,
        reference: '',
        issueDate: today,
        validUntil: addDaysISO(today, validityDays),
        currency: cp.defaultCurrency || 'USD',
        status: 'DRAFT',
        templateId: 'modern',
        company: {
          name: cp.name || '',
          address: cp.address || '',
          email: cp.email || '',
          phone: cp.phone || '',
          taxId: cp.taxId || ''
        },
        client: prefillClient ? {
          id: prefillClient.id || '',
          name: prefillClient.name || '',
          contactPerson: prefillClient.contactPerson || '',
          address: prefillClient.address || '',
          email: prefillClient.email || '',
          phone: prefillClient.phone || ''
        } : {
          id: '', name: '', contactPerson: '', address: '', email: '', phone: ''
        },
        items: [
          {
            id: uid('li'),
            description: '',
            quantity: 1,
            unitPrice: 0,
            discountPct: 0,
            taxPct: Number(cp.defaultTaxPct) || 0
          }
        ],
        paymentTerms: cp.defaultPaymentTerms || '',
        deliveryTimeline: cp.defaultDeliveryTimeline || '',
        notes: cp.defaultNotes || '',
        terms: cp.defaultTerms || '',
        logoDataUrl: cp.logoDataUrl || '',
        signatureDataUrl: cp.signatureDataUrl || '',
        _isNew: true
      };
    },

    cacheQuotation: function (quotation, options) {
      if (!quotation || !quotation.id) return null;
      const opts = options || {};
      const copy = JSON.parse(JSON.stringify(quotation));
      const idx = _state.quotations.findIndex(function (q) { return q.id === copy.id; });
      if (idx >= 0) _state.quotations[idx] = copy;
      else _state.quotations.unshift(copy);
      _state.activeQuotationId = copy.id;
      writeActiveQuotePref(copy.id);
      if (!opts.silent) {
        emitUpdate({ type: 'save', id: copy.id, source: opts.source || 'ui' });
      }
      return copy;
    },

    async upsertQuotation(quotation, options) {
      const opts = options || {};
      const exists = !!(quotation.id && !quotation._isNew && this.getQuotation(quotation.id));
      const payload = JSON.parse(JSON.stringify(quotation));
      delete payload._isNew;
      if (opts.isDraft) payload.isDraft = true;
      const saved = exists
        ? await QuotationAPI.updateQuotation(quotation.id, payload)
        : await QuotationAPI.createQuotation(payload);
      return this.cacheQuotation(saved, opts);
    },

    async duplicateQuotation(id) {
      const copy = await QuotationAPI.duplicateQuotation(id);
      return this.cacheQuotation(copy, { source: 'ui' });
    },

    async deleteQuotation(id) {
      await QuotationAPI.deleteQuotation(id);
      _state.quotations = _state.quotations.filter(function (q) { return q.id !== id; });
      if (_state.activeQuotationId === id) {
        _state.activeQuotationId = _state.quotations.length ? _state.quotations[0].id : null;
        writeActiveQuotePref(_state.activeQuotationId);
      }
      emitUpdate({ type: 'delete', id: id });
    },

    async setQuotationStatus(id, status) {
      const updated = await QuotationAPI.setQuotationStatus(id, status);
      return this.cacheQuotation(updated, { source: 'status' });
    },

    getNotifications: function () { return _state.notifications || []; },
    async markAllNotificationsRead() {
      await QuotationAPI.markAllNotificationsRead();
      _state.notifications.forEach(function (n) { n.unread = false; });
      emitUpdate({ type: 'notifications' });
    },

    getStats: function () {
      const qs = _state.quotations || [];
      return {
        total: qs.length,
        draft: qs.filter(function (q) { return q.status === 'DRAFT'; }).length,
        sent: qs.filter(function (q) { return q.status === 'SENT'; }).length,
        accepted: qs.filter(function (q) { return q.status === 'ACCEPTED'; }).length,
        rejected: qs.filter(function (q) { return q.status === 'REJECTED'; }).length
      };
    }
  };

  window.QuoteStore = Store;
})(window);
