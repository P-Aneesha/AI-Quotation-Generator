/**
 * QuoteFlow AI — Live Django API adapter.
 * All quotation create/read/update/delete/submit operations are sent to Django.
 */
(function (window) {
  'use strict';

  const API_CONFIG = { useMock: false, baseUrl: '/api' };

  function csrfToken() {
    const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : '';
  }

  async function request(path, options) {
    const opts = Object.assign({ method: 'GET', headers: {} }, options || {});
    opts.headers = Object.assign({ 'Accept': 'application/json' }, opts.headers);
    if (opts.method !== 'GET' && opts.method !== 'HEAD') {
      opts.headers['X-CSRFToken'] = csrfToken();
    }
    if (opts.body !== undefined && !(opts.body instanceof FormData)) {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(opts.body);
    }
    const response = await fetch(API_CONFIG.baseUrl + path, opts);
    if (response.status === 204) return null;
    const contentType = response.headers.get('content-type') || '';
    const data = contentType.includes('application/json') ? await response.json() : null;
    if (!response.ok) {
      const detail = data && (data.detail || data.errors);
      throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail || ('HTTP ' + response.status)));
    }
    return data;
  }

  function cacheQuotation(q) {
    if (q && window.QuoteStore && typeof QuoteStore.upsertQuotation === 'function') {
      QuoteStore.upsertQuotation(q, { silent: true, source: 'server' });
    }
    return q;
  }

  const QuotationAPI = {
    config: API_CONFIG,
    endpoints: [
      { method: 'GET', path: '/api/quotations/', purpose: 'List quotations' },
      { method: 'POST', path: '/api/quotations/', purpose: 'Create quotation' },
      { method: 'GET', path: '/api/quotations/{id}/', purpose: 'Retrieve quotation' },
      { method: 'PUT', path: '/api/quotations/{id}/', purpose: 'Update quotation' },
      { method: 'DELETE', path: '/api/quotations/{id}/', purpose: 'Delete quotation' },
      { method: 'POST', path: '/api/quotations/{id}/submit/', purpose: 'Submit quotation' }
    ],

    async getQuotations() {
      const data = await request('/quotations/');
      const rows = data.results || [];
      rows.forEach(cacheQuotation);
      return rows;
    },

    async createQuotation(payload) {
      // The form autosaves repeatedly. Use POST for a new record and PUT once it exists.
      let existing = false;
      try {
        await request('/quotations/' + encodeURIComponent(payload.id) + '/');
        existing = true;
      } catch (err) {
        if (!String(err.message).includes('Quotation not found')) throw err;
      }
      const saved = existing
        ? await request('/quotations/' + encodeURIComponent(payload.id) + '/', { method: 'PUT', body: payload })
        : await request('/quotations/', { method: 'POST', body: payload });
      return cacheQuotation(saved);
    },

    async getQuotation(id) {
      return cacheQuotation(await request('/quotations/' + encodeURIComponent(id) + '/'));
    },

    async updateQuotation(id, payload) {
      return cacheQuotation(await request('/quotations/' + encodeURIComponent(id) + '/', {
        method: 'PUT', body: Object.assign({}, payload, { id: id })
      }));
    },

    async deleteQuotation(id) {
      await request('/quotations/' + encodeURIComponent(id) + '/', { method: 'DELETE' });
      if (window.QuoteStore) QuoteStore.deleteQuotation(id);
      return true;
    },

    async submitQuotation(id) {
      const updated = await request('/quotations/' + encodeURIComponent(id) + '/submit/', { method: 'POST' });
      cacheQuotation(updated);
      if (window.QuoteStore) {
        QuoteStore.addNotification({
          title: updated.number + ' submitted',
          message: 'Quotation status saved as SENT on the server.',
          icon: 'bi-send-check-fill',
          color: '#4f46e5'
        });
      }
      return updated;
    },

    // These two features remain local demo features and are outside the
    // assigned quotation CRUD/API module.
    async sendChatMessage(id, promptText) {
      return { mock: true, quotationId: id, prompt: promptText };
    },

    async uploadFile(id, fileType, dataUrl, meta) {
      const q = window.QuoteStore && QuoteStore.getQuotation(id);
      if (!q) return null;
      if (fileType === 'logo') {
        q.logoDataUrl = dataUrl;
        q.logoMeta = meta;
      } else if (fileType === 'signature') {
        q.signatureDataUrl = dataUrl;
        q.signatureMeta = meta;
      }
      try {
        const blob = await (await fetch(dataUrl)).blob();
        const form = new FormData();
        form.append('kind', fileType);
        form.append('file', blob, meta.name);
        await request('/quotations/' + encodeURIComponent(id) + '/files/', { method: 'POST', body: form });
      } catch (err) {
        alert('Upload failed: ' + err.message);
      }
      return QuoteStore.upsertQuotation(q);
    },

    getExportPdfUrl(id) {
      return API_CONFIG.baseUrl + '/quotations/' + encodeURIComponent(id) + '/export/';
    }
  };

  window.QuotationAPI = QuotationAPI;
})(window);
