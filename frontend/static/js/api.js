/**
 * QuoteFlow AI — Live Django 5 API Adapter Layer
 * ----------------------------------------------------------------------------
 * Communicates directly with the Django backend backed by Neon PostgreSQL
 * and server-side Groq AI. No API keys or mock data live in the browser.
 */
(function (window) {
  'use strict';

  const API_CONFIG = {
    useMock: false,
    baseUrl: '/api'
  };

  function getCsrfToken() {
    const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : '';
  }

  async function request(path, options) {
    const opts = Object.assign({ method: 'GET', credentials: 'same-origin', headers: {} }, options || {});
    opts.headers = Object.assign({
      'Accept': 'application/json',
      'X-CSRFToken': getCsrfToken()
    }, opts.headers);

    if (opts.body && !(opts.body instanceof FormData)) {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = typeof opts.body === 'string' ? opts.body : JSON.stringify(opts.body);
    }

    const res = await fetch(API_CONFIG.baseUrl + path, opts);
    if (res.status === 204) return null;

    const ct = res.headers.get('content-type') || '';
    const data = ct.includes('application/json') ? await res.json().catch(function () { return null; }) : null;

    if (!res.ok) {
      let msg = (data && data.detail) ? data.detail : '';
      if (!msg && data && data.errors) {
        msg = Object.keys(data.errors).map(function (k) { return data.errors[k]; }).join(' ');
      }
      if (!msg) msg = 'Request failed (' + res.status + '): ' + path;
      const err = new Error(msg);
      err.status = res.status;
      err.data = data;
      throw err;
    }

    return data !== null ? data : res;
  }

  const ENDPOINT_REGISTRY = [
    { method: 'POST', path: '/api/auth/register/', purpose: 'Create a real user account in PostgreSQL' },
    { method: 'POST', path: '/api/auth/login/', purpose: 'Authenticate with Django session cookie' },
    { method: 'POST', path: '/api/auth/logout/', purpose: 'End current server session' },
    { method: 'GET', path: '/api/workspace/', purpose: 'Load authenticated workspace from Neon PostgreSQL' },
    { method: 'GET/PUT', path: '/api/company-profile/', purpose: 'Read or update company profile and defaults' },
    { method: 'GET/POST', path: '/api/clients/', purpose: 'List or create saved clients' },
    { method: 'PUT/DELETE', path: '/api/clients/{id}/', purpose: 'Update or delete a saved client' },
    { method: 'GET/POST', path: '/api/quotations/', purpose: 'List or create quotations' },
    { method: 'GET/PUT/DELETE', path: '/api/quotations/{id}/', purpose: 'Read, update, or delete a quotation' },
    { method: 'POST', path: '/api/quotations/{id}/submit/', purpose: 'Submit draft quotation (status → SENT)' },
    { method: 'POST', path: '/api/quotations/{id}/status/', purpose: 'Change quotation status' },
    { method: 'POST', path: '/api/quotations/{id}/duplicate/', purpose: 'Duplicate an existing quotation' },
    { method: 'GET', path: '/api/quotations/{id}/history/', purpose: 'Fetch quotation revision history' },
    { method: 'GET/POST/DELETE', path: '/api/quotations/{id}/chat/', purpose: 'Real Groq AI chat & persisted messages' },
    { method: 'GET/POST/DELETE', path: '/api/ai/chat/', purpose: 'General Groq AI assistant chat' },
    { method: 'POST', path: '/api/ai/generate-quotation/', purpose: 'Generate structured draft quotation via Groq AI' },
    { method: 'GET', path: '/api/quotations/{id}/export/', purpose: 'Generate server-side A4 PDF' },
    { method: 'POST/DELETE', path: '/api/quotations/{id}/files/', purpose: 'Upload or remove company logo / signature' },
    { method: 'GET', path: '/api/templates/', purpose: 'List available quotation layout templates' }
  ];

  const QuotationAPI = {
    config: API_CONFIG,
    endpoints: ENDPOINT_REGISTRY,
    request: request,

    // Auth
    register(payload) {
      return request('/auth/register/', { method: 'POST', body: payload });
    },
    login(payload) {
      return request('/auth/login/', { method: 'POST', body: payload });
    },
    logout() {
      return request('/auth/logout/', { method: 'POST' });
    },
    me() {
      return request('/auth/me/', { method: 'GET' });
    },

    // Workspace & settings
    getWorkspace() {
      return request('/workspace/', { method: 'GET' });
    },
    getCompanyProfile() {
      return request('/company-profile/', { method: 'GET' });
    },
    saveCompanyProfile(payload) {
      return request('/company-profile/', { method: 'PUT', body: payload });
    },

    // Clients
    getClients() {
      return request('/clients/', { method: 'GET' });
    },
    createClient(payload) {
      return request('/clients/', { method: 'POST', body: payload });
    },
    updateClient(id, payload) {
      return request('/clients/' + encodeURIComponent(id) + '/', { method: 'PUT', body: payload });
    },
    deleteClient(id) {
      return request('/clients/' + encodeURIComponent(id) + '/', { method: 'DELETE' });
    },

    // Terms snippets
    getTerms() {
      return request('/terms/', { method: 'GET' });
    },
    saveTerm(payload) {
      return request('/terms/', { method: 'POST', body: payload });
    },
    deleteTerm(id) {
      return request('/terms/' + encodeURIComponent(id) + '/', { method: 'DELETE' });
    },

    // Notifications
    markAllNotificationsRead() {
      return request('/notifications/read-all/', { method: 'POST' });
    },

    // Quotations
    getQuotations() {
      return request('/quotations/', { method: 'GET' });
    },
    createQuotation(payload) {
      return request('/quotations/', { method: 'POST', body: payload });
    },
    getQuotation(id) {
      return request('/quotations/' + encodeURIComponent(id) + '/', { method: 'GET' });
    },
    updateQuotation(id, payload) {
      return request('/quotations/' + encodeURIComponent(id) + '/', { method: 'PUT', body: payload });
    },
    deleteQuotation(id) {
      return request('/quotations/' + encodeURIComponent(id) + '/', { method: 'DELETE' });
    },
    submitQuotation(id) {
      return request('/quotations/' + encodeURIComponent(id) + '/submit/', { method: 'POST' });
    },
    setQuotationStatus(id, status) {
      return request('/quotations/' + encodeURIComponent(id) + '/status/', {
        method: 'POST',
        body: { status: status }
      });
    },
    duplicateQuotation(id) {
      return request('/quotations/' + encodeURIComponent(id) + '/duplicate/', { method: 'POST' });
    },
    getQuotationHistory(id) {
      return request('/quotations/' + encodeURIComponent(id) + '/history/', { method: 'GET' });
    },

    // AI endpoints (Groq server-side)
    getAiStatus() {
      return request('/ai/status/', { method: 'GET' });
    },
    sendChatMessage(id, promptText) {
      return request('/quotations/' + encodeURIComponent(id) + '/chat/', {
        method: 'POST',
        body: { message: promptText }
      });
    },
    getChatHistory(id) {
      return request('/quotations/' + encodeURIComponent(id) + '/chat/', { method: 'GET' });
    },
    clearChatHistory(id) {
      return request('/quotations/' + encodeURIComponent(id) + '/chat/', { method: 'DELETE' });
    },
    sendGlobalChatMessage(promptText) {
      return request('/ai/chat/', { method: 'POST', body: { message: promptText } });
    },
    getGlobalChatHistory() {
      return request('/ai/chat/', { method: 'GET' });
    },
    clearGlobalChatHistory() {
      return request('/ai/chat/', { method: 'DELETE' });
    },
    generateQuotation(requirements, options) {
      const opts = options || {};
      return request('/ai/generate-quotation/', {
        method: 'POST',
        body: {
          requirements: requirements,
          allowEstimates: !!opts.allowEstimates,
          saveDraft: !!opts.saveDraft
        }
      });
    },

    // Export & Files
    getExportPdfUrl(id) {
      return API_CONFIG.baseUrl + '/quotations/' + encodeURIComponent(id) + '/export/';
    },
    uploadFile(id, fileType, rawFile, saveAsDefault) {
      const formData = new FormData();
      formData.append('kind', fileType);
      formData.append('file', rawFile);
      formData.append('saveAsDefault', saveAsDefault ? 'true' : 'false');
      return request('/quotations/' + encodeURIComponent(id) + '/files/', {
        method: 'POST',
        body: formData
      });
    },
    deleteFile(id, fileType, saveAsDefault) {
      const q = '?kind=' + encodeURIComponent(fileType) + (saveAsDefault ? '&saveAsDefault=true' : '');
      return request('/quotations/' + encodeURIComponent(id) + '/files/' + q, {
        method: 'DELETE'
      });
    },

    // Templates
    getTemplates() {
      return request('/templates/', { method: 'GET' });
    }
  };

  window.QuotationAPI = QuotationAPI;
})(window);
