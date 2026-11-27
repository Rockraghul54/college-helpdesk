const API = '/api';
const getToken = () => localStorage.getItem('token');

function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
const fmtDate = d => new Date(d.endsWith('Z') ? d : d + 'Z').toLocaleDateString('en-IN', {day:'2-digit', month:'short', year:'numeric'});

async function api(path, opts = {}) {
  const headers = {...(opts.headers || {})};
  if (opts.body && !(opts.body instanceof FormData)) headers['Content-Type'] = 'application/json';
  if (getToken()) headers['Authorization'] = 'Bearer ' + getToken();
  const res = await fetch(API + path, {...opts, headers, body: opts.body && !(opts.body instanceof FormData) ? JSON.stringify(opts.body) : opts.body});
  if (res.status === 401 && path.startsWith('/admin')) { localStorage.removeItem('token'); location.href = 'admin-login.html'; return; }
  let data = null;
  try { data = await res.json(); } catch (_) {}
  if (!res.ok) {
    const d = data && data.detail;
    throw new Error(Array.isArray(d) ? d.map(x => x.loc.slice(-1) + ': ' + x.msg).join('; ') : (d || 'Something went wrong'));
  }
  return data;
}

function toast(msg, type = 'primary') {
  let box = document.getElementById('toasts');
  if (!box) { box = document.createElement('div'); box.id = 'toasts'; box.className = 'toast-container position-fixed top-0 end-0 p-3'; document.body.appendChild(box); }
  const el = document.createElement('div');
  el.className = `toast align-items-center text-bg-${type} border-0 show`;
  el.innerHTML = `<div class="d-flex"><div class="toast-body"></div><button class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button></div>`;
  el.querySelector('.toast-body').textContent = msg;
  box.appendChild(el);
  setTimeout(() => el.remove(), 4000);
}
