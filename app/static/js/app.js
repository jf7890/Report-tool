/* Shared client helpers for ITM Unified Report Studio */

function showToast(htmlMsg, type = 'info', duration = 4500) {
  let wrap = document.getElementById('toast-wrap');
  if (!wrap) {
    wrap = document.createElement('div');
    wrap.id = 'toast-wrap';
    document.body.appendChild(wrap);
  }
  const el = document.createElement('div');
  el.className = 'toast ' + (type === 'ok' ? 'ok' : type === 'err' ? 'err' : '');
  el.innerHTML = htmlMsg;
  wrap.appendChild(el);
  if (duration > 0) {
    setTimeout(() => { el.remove(); }, duration);
  }
  return el;
}

function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

/* Preview Modal Controller */
let _lastPreviewHtml = '';
let _activeExportCallback = null;

function openPreviewModal(htmlContent, title = 'Xem trước PDF (A4)', onExport = null) {
  _lastPreviewHtml = htmlContent;
  _activeExportCallback = onExport;
  const modal = document.getElementById('preview-modal');
  const frame = document.getElementById('preview-frame');
  const ttl = document.getElementById('preview-title');
  const expBtn = document.getElementById('preview-export-btn');
  if (!modal || !frame) return;
  ttl.textContent = title;
  if (expBtn) expBtn.style.display = onExport ? 'inline-flex' : 'none';
  frame.srcdoc = htmlContent;
  modal.classList.add('open');
}

function closePreviewModal() {
  const modal = document.getElementById('preview-modal');
  if (modal) modal.classList.remove('open');
}

function printPreviewFrame() {
  const frame = document.getElementById('preview-frame');
  if (frame && frame.contentWindow) {
    frame.contentWindow.focus();
    frame.contentWindow.print();
  }
}

function openPreviewNewTab() {
  if (!_lastPreviewHtml) return;
  const blob = new Blob([_lastPreviewHtml], { type: 'text/html;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  window.open(url, '_blank');
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

function triggerPreviewExport() {
  if (typeof _activeExportCallback === 'function') {
    _activeExportCallback();
  }
}

document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') closePreviewModal();
});
