/**
 * QuoteFlow AI — Screen 5: Quotation Preview & Submission Controller
 * Renders print-ready A4 document, provides template quick-switch,
 * client-side demo PDF export (clearly separated from future Django endpoint),
 * and Submit Quotation workflow transitioning status to SENT.
 */
(function (window) {
  'use strict';

  /**
   * ------------------------------------------------------------------------
   * DemoPdfExporter — FRONTEND DEMONSTRATION ONLY
   * In production with Django 5, replace calls to DemoPdfExporter.download()
   * with a redirect/fetch to QuotationAPI.getExportPdfUrl(quotation.id)
   * which hits GET /api/quotations/{id}/export/ (WeasyPrint / ReportLab).
   * ------------------------------------------------------------------------
   */
  const DemoPdfExporter = {
    async download(element, filename) {
      if (!element) return;
      const safeName = (filename || 'quotation') + '.pdf';

      if (typeof window.html2pdf === 'function') {
        try {
          AppUI.toast('Generating demo PDF (' + safeName + ')...', 'info');
          await window.html2pdf()
            .set({
              margin: 0,
              filename: safeName,
              image: { type: 'jpeg', quality: 0.96 },
              html2canvas: { scale: 2, useCORS: true, logging: false },
              jsPDF: { unit: 'mm', format: 'a4', orientation: 'portrait' }
            })
            .from(element)
            .save();
          AppUI.toast('Demo PDF downloaded: ' + safeName, 'success');
          return;
        } catch (err) {
          console.warn('html2pdf export failed, falling back to browser print:', err);
        }
      }

      // Offline / fallback path using clean @media print A4 CSS
      AppUI.toast('PDF library unavailable offline — opening Print / Save as PDF dialog.', 'warning');
      setTimeout(function () { window.print(); }, 250);
    }
  };

  window.DemoPdfExporter = DemoPdfExporter;

  let activeQ = null;

  async function init() {
    AppUI.updateStepper(4);
    await QuoteStore.ready;
    activeQ = QuoteStore.getActiveQuotation();
    if (!activeQ) {
      const sheet = document.getElementById('a4DocumentSheet');
      if (sheet) {
        sheet.innerHTML = '<div class="p-5 text-center text-muted"><h5 class="fw-bold text-dark">No quotation selected</h5><p class="small mb-3">Create a quotation first to preview and export it.</p><a href="/quotations/create/?new=1" class="btn btn-primary-saas btn-sm">Create Quotation</a></div>';
      }
      return;
    }

    renderDocument();
    bindEvents();

    window.addEventListener('quotation:updated', function () {
      if (!activeQ) return;
      const refreshed = QuoteStore.getQuotation(activeQ.id);
      if (refreshed) {
        activeQ = refreshed;
        renderDocument();
      }
    });
  }

  function renderDocument() {
    if (!activeQ) return;
    document.getElementById('previewHeading').textContent = activeQ.number;
    document.getElementById('previewStatusBadge').innerHTML = AppUI.statusBadge(activeQ.status);
    document.getElementById('previewEditBtn').href = '/quotations/edit/?id=' + encodeURIComponent(activeQ.id);

    const sheet = document.getElementById('a4DocumentSheet');
    sheet.innerHTML = QuoteRenderer.render(activeQ, activeQ.templateId);

    // Highlight template pill
    document.querySelectorAll('#previewTplSwitch [data-tpl]').forEach(function (btn) {
      const isCur = btn.getAttribute('data-tpl') === (activeQ.templateId || 'modern');
      btn.classList.toggle('btn-primary-saas', isCur);
      btn.classList.toggle('btn-outline-saas', !isCur);
    });

    // Submitted state UI
    const isSent = activeQ.status === 'SENT';
    document.getElementById('submittedBanner').classList.toggle('d-none', !isSent);
    const submitBtn = document.getElementById('previewSubmitBtn');
    if (isSent) {
      submitBtn.innerHTML = '<i class="bi bi-check2-circle"></i> Submitted (Sent)';
      submitBtn.classList.remove('btn-success-saas');
      submitBtn.classList.add('btn-outline-saas');
    } else if (activeQ.status === 'ACCEPTED') {
      submitBtn.innerHTML = '<i class="bi bi-award"></i> Accepted';
      submitBtn.classList.remove('btn-success-saas');
      submitBtn.classList.add('btn-outline-saas');
    } else {
      submitBtn.innerHTML = '<i class="bi bi-send-check"></i> Submit Quotation';
      submitBtn.classList.add('btn-success-saas');
      submitBtn.classList.remove('btn-outline-saas');
    }
  }

  function bindEvents() {
    document.querySelectorAll('#previewTplSwitch [data-tpl]').forEach(function (btn) {
      btn.addEventListener('click', async function () {
        const tplId = btn.getAttribute('data-tpl');
        try {
          activeQ.templateId = tplId;
          activeQ = await QuoteStore.upsertQuotation(activeQ, { isDraft: activeQ.status === 'DRAFT' });
          AppUI.toast('Switched preview to ' + QuoteStore.getTemplateById(tplId).name + ' template.', 'info');
        } catch (err) {
          AppUI.toast(err.message || 'Could not save template change.', 'error');
        }
      });
    });

    document.getElementById('previewPrintBtn').addEventListener('click', function () {
      window.print();
    });

    document.getElementById('previewDownloadPdfBtn').addEventListener('click', async function () {
      const sheet = document.getElementById('a4DocumentSheet');
      try {
        const res = await fetch(QuotationAPI.getExportPdfUrl(activeQ.id), { credentials: 'same-origin' });
        if (res.ok && (res.headers.get('content-type') || '').includes('application/pdf')) {
          const blob = await res.blob();
          const url = URL.createObjectURL(blob);
          const a = document.createElement('a');
          a.href = url;
          a.download = (activeQ.number || 'quotation') + '.pdf';
          a.click();
          URL.revokeObjectURL(url);
          AppUI.toast('PDF exported from server.', 'success');
          return;
        }
      } catch (_) {}
      DemoPdfExporter.download(sheet, activeQ.number || 'quotation');
    });

    document.getElementById('previewSubmitBtn').addEventListener('click', async function () {
      if (activeQ.status === 'SENT') {
        AppUI.toast('This quotation is already marked as SENT.', 'info');
        return;
      }
      const ok = await AppUI.confirm({
        title: 'Submit quotation?',
        message: 'This will update ' + activeQ.number + ' status to SENT in the database.',
        confirmText: 'Submit Now',
        variant: 'primary',
        btnClass: 'btn-success'
      });
      if (!ok) return;
      try {
        const updated = await QuotationAPI.submitQuotation(activeQ.id);
        if (updated) {
          activeQ = QuoteStore.cacheQuotation(updated, { source: 'status' });
          renderDocument();
          AppUI.toast(activeQ.number + ' has been submitted! Status updated to SENT.', 'success', 'Quotation Submitted');
        }
      } catch (err) {
        AppUI.toast(err.message || 'Could not submit quotation.', 'error', 'Submission Failed');
      }
    });
  }

  document.addEventListener('DOMContentLoaded', init);
})(window);
